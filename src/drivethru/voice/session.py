"""One spoken turn: transcribe, let the agent answer, speak the reply."""

import time
from collections.abc import Callable
from dataclasses import dataclass

import numpy as np

from drivethru.agent import Agent, OrderPhase, TurnResult
from drivethru.voice.audio import Speech
from drivethru.voice.stt import SpeechToText
from drivethru.voice.tts import TextToSpeech

NOT_HEARD = "Sorry, I didn't catch that. Could you say that again?"


@dataclass(frozen=True)
class VoiceTurn:
    """What was heard, what is said back, and how long each stage took."""

    transcript: str
    reply: str
    phase: OrderPhase
    speech: Speech
    stt_seconds: float
    agent_seconds: float
    tts_seconds: float
    failed: bool = False  # the model backend failed; the reply is an apology


class VoiceSession:
    """Runs one order by voice. Call `handle_utterance` once per customer turn."""

    def __init__(self, agent: Agent, stt: SpeechToText, tts: TextToSpeech) -> None:
        self._agent = agent
        self._stt = stt
        self._tts = tts

    def handle_utterance(
        self, audio: np.ndarray, on_transcript: Callable[[str], None] | None = None
    ) -> VoiceTurn:
        """Answer one utterance of 16 kHz mono audio.

        If no words were recognised, the customer is asked to repeat and the
        agent is not called, so noise cannot change the order. `on_transcript`
        gets the transcript before the agent starts, so it can be shown early.
        """
        started = time.perf_counter()
        transcript = self._stt.transcribe(audio)
        heard = time.perf_counter()
        if on_transcript is not None:
            on_transcript(transcript)
        if any(c.isalnum() for c in transcript):
            result = self._agent.handle_turn(transcript)
        else:
            result = TurnResult(NOT_HEARD, self._agent.phase)
        answered = time.perf_counter()
        speech = self._tts.synthesize(result.reply)
        spoken = time.perf_counter()
        return VoiceTurn(
            transcript=transcript,
            reply=result.reply,
            phase=result.phase,
            speech=speech,
            stt_seconds=heard - started,
            agent_seconds=answered - heard,
            tts_seconds=spoken - answered,
            failed=result.failed,
        )
