"""One browser connection: owns the agent state and runs orders over a WebSocket.

Server to browser: JSON `state`, `transcript`, `reply`, `order` and `error`
messages, and each reply's audio as a binary WAV file. Browser to server: JSON
`start` and `playback_done`, and mic audio as binary 16 kHz mono int16. The
browser renders the state it is sent and never works one out (PLAN section 4).
"""

import asyncio
import json
import logging
from collections.abc import Callable
from dataclasses import dataclass, field
from enum import Enum
from typing import Any

import numpy as np
from fastapi import WebSocket, WebSocketDisconnect

from drivethru.agent import Agent, OrderPhase
from drivethru.cart import CartTools, Order
from drivethru.llm import LLMClient, LLMError
from drivethru.menu import REGULAR, Menu
from drivethru.retrieval import BM25Retriever, Retriever
from drivethru.voice import (
    Endpointer,
    SileroVad,
    Speech,
    SpeechDetector,
    SpeechToText,
    TextToSpeech,
    VoiceSession,
    wav_bytes,
)

_log = logging.getLogger(__name__)

GREETING = "Hi, what would you like to order?"
FAILED = "Something went wrong. Please start again."
_SEND_TIMEOUT_S = 5.0
_MAX_FAILED_TURNS = 2  # in a row; one may be a hiccup, so the customer is asked to repeat


class WebState(Enum):
    """The five agent states the screen can show."""

    IDLE = "idle"
    LISTENING = "listening"
    THINKING = "thinking"
    SPEAKING = "speaking"
    DONE = "done"


@dataclass(frozen=True)
class Services:
    """The loaded models and menu, shared by every connection."""

    menu: Menu
    llm: LLMClient
    stt: SpeechToText
    tts: TextToSpeech
    # A detector keeps the state of one stream, so each order gets its own.
    new_detector: Callable[[], SpeechDetector] = SileroVad
    done_seconds: float = 15.0  # how long a confirmed order stays on screen
    playback_grace_seconds: float = 5.0  # wait beyond the reply's length for playback_done
    retriever: Retriever = field(init=False)

    def __post_init__(self) -> None:
        object.__setattr__(self, "retriever", BM25Retriever(self.menu))


class WebSession:
    """Serves one page: waits for a start, runs the order, goes back to idle."""

    def __init__(self, socket: WebSocket, services: Services) -> None:
        self._socket = socket
        self._services = services
        self._state = WebState.IDLE
        self._start = asyncio.Event()
        self._playback_done = asyncio.Event()
        self._mic: asyncio.Queue[np.ndarray] = asyncio.Queue()

    async def run(self) -> None:
        """Serve the connection until the browser goes away."""
        await self._socket.accept()
        # Receiving is its own task, so a page that closes mid-turn is noticed at once.
        tasks = [asyncio.create_task(self._receive()), asyncio.create_task(self._serve())]
        try:
            await asyncio.wait(tasks, return_when=asyncio.FIRST_COMPLETED)
        finally:
            for task in tasks:
                task.cancel()
            # Not gather: if this session is itself cancelled here, gather raises a new
            # CancelledError that the caller cannot recognise as its own.
            await asyncio.wait(tasks)
        for task in tasks:
            error = None if task.cancelled() else task.exception()
            if error is not None and not isinstance(error, WebSocketDisconnect):
                _log.error("web session ended by an error", exc_info=error)

    # Incoming messages.

    async def _receive(self) -> None:
        """Sort incoming messages until the browser disconnects.

        Anything that does not fit the current state is dropped. In particular,
        mic audio only counts while listening.
        """
        while True:
            message = await self._socket.receive()
            if message["type"] == "websocket.disconnect":
                return
            audio = message.get("bytes")
            if audio is not None:
                if self._state is WebState.LISTENING and len(audio) % 2 == 0:
                    samples = np.frombuffer(audio, dtype="<i2").astype(np.float32) / 32768
                    self._mic.put_nowait(samples)
                continue
            kind = _message_type(message.get("text"))
            if kind == "start" and self._state is WebState.IDLE:
                self._start.set()
            elif kind == "playback_done" and self._state is WebState.SPEAKING:
                self._playback_done.set()

    # The order.

    async def _serve(self) -> None:
        """Take one order after another. A failed order is dropped with a message."""
        while True:
            self._start.clear()
            await self._set_state(WebState.IDLE)
            await self._start.wait()
            try:
                await self._take_order()
            except WebSocketDisconnect:
                raise
            except Exception:
                _log.exception("order abandoned")
                await self._send({"type": "error", "message": FAILED})

    async def _take_order(self) -> None:
        """Run one order from the greeting until it is confirmed."""
        services = self._services
        order = Order(services.menu)
        voice = VoiceSession(
            Agent(services.llm, order, services.retriever), services.stt, services.tts
        )
        endpointer = Endpointer(services.new_detector())
        loop = asyncio.get_running_loop()

        def show_transcript(text: str) -> None:
            # Called from the worker thread. Waiting keeps the messages in order, and
            # raises if the page is gone, which stops a turn nobody is there for.
            sending = self._send({"type": "transcript", "text": text})
            asyncio.run_coroutine_threadsafe(sending, loop).result(_SEND_TIMEOUT_S)

        await self._send(order_message(order, services.retriever))
        greeting = await asyncio.to_thread(services.tts.synthesize, GREETING)
        await self._speak(GREETING, greeting)
        phase = OrderPhase.TAKING_ITEMS
        failed_turns = 0
        while phase is not OrderPhase.DONE:
            utterance = await self._listen(endpointer)
            await self._set_state(WebState.THINKING)
            turn = await asyncio.to_thread(voice.handle_utterance, utterance, show_transcript)
            failed_turns = failed_turns + 1 if turn.failed else 0
            if failed_turns >= _MAX_FAILED_TURNS:
                raise LLMError(f"the model backend failed {failed_turns} turns in a row")
            await self._send(order_message(order, services.retriever))
            await self._speak(turn.reply, turn.speech)
            phase = turn.phase
        await self._set_state(WebState.DONE)
        await asyncio.sleep(services.done_seconds)

    async def _listen(self, endpointer: Endpointer) -> np.ndarray:
        """Open the mic and return the customer's next utterance."""
        endpointer.reset()
        while not self._mic.empty():  # left over from the end of the last turn
            self._mic.get_nowait()
        await self._set_state(WebState.LISTENING)
        while True:
            utterance = endpointer.feed(await self._mic.get())
            if utterance is not None:
                return utterance

    async def _speak(self, text: str, speech: Speech) -> None:
        """Play a reply and wait until the browser says it has finished."""
        self._playback_done.clear()
        await self._set_state(WebState.SPEAKING)
        await self._send({"type": "reply", "text": text})
        await self._socket.send_bytes(wav_bytes(speech))
        limit = speech.seconds + self._services.playback_grace_seconds
        try:
            await asyncio.wait_for(self._playback_done.wait(), limit)
        except TimeoutError:
            _log.warning("the browser did not report the end of playback; moving on")

    # Outgoing messages.

    async def _set_state(self, state: WebState) -> None:
        self._state = state
        await self._send({"type": "state", "state": state.value})

    async def _send(self, message: dict[str, Any]) -> None:
        await self._socket.send_json(message)


def order_message(order: Order, retriever: Retriever | None = None) -> dict[str, Any]:
    """The order as the panel shows it. Amounts are formatted here, not in the browser."""
    summary = CartTools(order, retriever).call("get_order")
    return {
        "type": "order",
        "lines": [
            {
                "quantity": line["quantity"],
                "name": line["name"],
                "size": _size_text(line["size"], line["meal"]),
                "modifiers": [m["name"] for m in line["modifiers"]],
                "total": line["line_total"],
            }
            for line in summary["lines"]
        ],
        "total": summary["total"],
    }


def _size_text(size: str, meal: bool) -> str:
    """ "Large", "Large meal", or "" for an item that comes in one size."""
    if meal:
        return f"{size} meal".capitalize()
    return "" if size == REGULAR else size.capitalize()


def _message_type(text: str | None) -> str | None:
    try:
        message = json.loads(text or "")
    except ValueError:
        return None
    return message.get("type") if isinstance(message, dict) else None
