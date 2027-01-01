"""Web session tests over a real WebSocket, with fake speech models and a scripted LLM."""

import json
import re
import threading
from pathlib import Path

import numpy as np
import pytest
from fastapi import WebSocketDisconnect
from fastapi.testclient import TestClient

from drivethru.llm import ChatResponse, LLMError, ToolCall
from drivethru.menu import load_menu
from drivethru.voice import Speech, VoiceError
from drivethru.web import Services, create_app
from drivethru.web.app import STATIC_DIR
from drivethru.web.session import FAILED, GREETING

FIXTURE = Path(__file__).resolve().parents[1] / "data" / "fixtures" / "menu_sample.json"
NO_CALLS = ChatResponse(content="")


def tool(name, **arguments):
    return ChatResponse(content="", tool_calls=(ToolCall(name=name, arguments=arguments),))


class FakeLLM:
    def __init__(self, *replies):
        self.replies = list(replies)

    def chat(self, messages, tools=()):
        return self.replies.pop(0) if self.replies else NO_CALLS


class FakeSTT:
    """Returns the next line; an exception in the list is raised."""

    def __init__(self, *lines):
        self.lines = list(lines)
        self.heard = []

    def transcribe(self, audio):
        self.heard.append(audio)
        line = self.lines.pop(0)
        if isinstance(line, Exception):
            raise line
        return line


class FakeTTS:
    def synthesize(self, text):
        return Speech(np.zeros(2205, dtype=np.float32), 22_050)


class LoudnessDetector:
    """Calls any non-zero frame speech."""

    def probability(self, frame):
        return float(np.abs(frame).max() > 0)

    def reset(self):
        pass


def pcm(level, seconds):
    return np.full(int(seconds * 16_000), level * 32767, dtype="<i2").tobytes()


UTTERANCE = pcm(0.5, 0.5) + pcm(0, 1.2)


class Page:
    """Plays the browser's part: reads messages and answers like app.js."""

    def __init__(self, socket):
        self.socket = socket
        self.states = []
        self.order = None
        self.wavs = 0

    def next(self):
        """Return the next message as (type, value); audio is ("audio", bytes)."""
        raw = self.socket.receive()
        if raw.get("bytes") is not None:
            self.wavs += 1
            return "audio", raw["bytes"]
        message = json.loads(raw["text"])
        kind = message["type"]
        if kind == "state":
            self.states.append(message["state"])
            return kind, message["state"]
        if kind == "order":
            self.order = message
            return kind, message
        return kind, message.get("text", message.get("message"))

    def until(self, kind, value=None):
        """Read up to the given message and return everything read."""
        seen = []
        while True:
            seen.append(self.next())
            if seen[-1][0] == kind and value in (None, seen[-1][1]):
                return seen

    def send(self, kind):
        self.socket.send_json({"type": kind})

    def start(self):
        """Click the button and let the greeting play."""
        self.until("state", "idle")
        self.send("start")
        self.until("audio")
        self.send("playback_done")
        self.until("state", "listening")

    def say(self):
        """Speak one utterance, let the reply play, and return the messages."""
        self.socket.send_bytes(UTTERANCE)
        seen = self.until("audio")
        self.send("playback_done")
        seen += [self.next()]
        return seen


def client(*lines, llm=None, **options):
    options.setdefault("done_seconds", 0.01)
    services = Services(
        menu=load_menu(FIXTURE),
        llm=llm or FakeLLM(tool("add_item", item_id="big-mac"), NO_CALLS),
        stt=options.pop("stt", None) or FakeSTT(*lines),
        tts=FakeTTS(),
        new_detector=LoudnessDetector,
        **options,
    )
    return TestClient(create_app(services, ["testserver"]))


def test_full_order_with_a_correction_shows_every_state():
    llm = FakeLLM(
        tool("add_item", item_id="fries", size="large"),
        NO_CALLS,
        tool("update_item", line_id=1, size="medium"),
        NO_CALLS,
    )
    lines = ["Large fries.", "No.", "No, change the fries to medium.", "No.", "Yes."]
    with client(*lines, llm=llm).websocket_connect("/ws") as socket:
        page = Page(socket)
        page.start()
        assert page.order["lines"] == []

        added = page.say()
        assert page.order["lines"] == [
            {"quantity": 1, "name": "Fries", "size": "Large", "modifiers": [], "total": "$5.50"}
        ]
        assert "Anything else?" in dict(added)["reply"]
        assert "$5.50" in dict(page.say())["reply"]  # read-back
        page.say()
        assert page.order["total"] == "$4.40"
        assert "$4.40" in dict(page.say())["reply"]
        assert page.say()[-1] == ("state", "done")
        page.until("state", "idle")

    turn = ["thinking", "speaking"]
    assert page.states == [
        "idle", "speaking", *(["listening", *turn] * 5), "done", "idle",
    ]
    assert page.wavs == 6


def test_messages_of_one_turn_come_in_order():
    with client("A Big Mac.").websocket_connect("/ws") as socket:
        page = Page(socket)
        page.start()
        seen = page.say()
    assert [kind for kind, _ in seen] == [
        "state", "transcript", "order", "state", "reply", "audio", "state",
    ]
    assert seen[0][1] == "thinking" and seen[1][1] == "A Big Mac."
    assert seen[5][1].startswith(b"RIFF")


def test_the_agent_greets_first():
    with client().websocket_connect("/ws") as socket:
        page = Page(socket)
        page.until("state", "idle")
        page.send("start")
        seen = page.until("audio")
    assert ("reply", GREETING) in seen


def test_a_new_order_starts_empty():
    with client("A Big Mac.", "No.", "Yes.").websocket_connect("/ws") as socket:
        page = Page(socket)
        page.start()
        for _ in range(3):
            page.say()
        assert len(page.order["lines"]) == 1
        page.start()
        assert page.order["lines"] == [] and page.order["total"] == "$0.00"


def test_audio_outside_listening_is_dropped():
    stt = FakeSTT("A Big Mac.")
    with client(stt=stt).websocket_connect("/ws") as socket:
        page = Page(socket)
        page.until("state", "idle")
        socket.send_bytes(UTTERANCE)
        page.send("start")
        page.until("audio")
        socket.send_bytes(UTTERANCE)  # the agent is speaking
        page.send("playback_done")
        page.until("state", "listening")
        assert stt.heard == []
        page.say()
    assert len(stt.heard) == 1


def test_bad_messages_are_ignored():
    with client("A Big Mac.").websocket_connect("/ws") as socket:
        page = Page(socket)
        page.start()
        for text in ["not json", "[]", '{"type": "nonsense"}', '{"type": "start"}']:
            socket.send_text(text)
        socket.send_bytes(b"\x01")  # half a sample
        page.say()
        assert len(page.order["lines"]) == 1


def test_order_goes_on_if_the_browser_never_reports_playback():
    with client(playback_grace_seconds=0.01).websocket_connect("/ws") as socket:
        page = Page(socket)
        page.until("state", "idle")
        page.send("start")
        page.until("state", "listening")


@pytest.mark.parametrize("error", [VoiceError("broken"), RuntimeError("bug")])
def test_a_failure_shows_a_message_and_allows_a_new_order(error):
    with client("A Big Mac.", error).websocket_connect("/ws") as socket:
        page = Page(socket)
        page.start()
        page.say()
        socket.send_bytes(UTTERANCE)
        assert page.until("error")[-1] == ("error", FAILED)
        page.start()
        assert page.order["lines"] == []


def test_order_is_dropped_after_two_model_failures_in_a_row():
    class FlakyLLM:
        """Fails where told to, otherwise adds nothing."""

        def __init__(self, *fails):
            self.fails = list(fails)

        def chat(self, messages, tools=()):
            if self.fails.pop(0):
                raise LLMError("no backend")
            return NO_CALLS

    llm = FlakyLLM(True, False, True, True)
    with client(*["A Big Mac."] * 4, llm=llm).websocket_connect("/ws") as socket:
        page = Page(socket)
        page.start()
        assert "having trouble" in dict(page.say())["reply"]
        page.say()  # works again, so the count starts over
        assert "having trouble" in dict(page.say())["reply"]
        socket.send_bytes(UTTERANCE)
        assert page.until("error")[-1] == ("error", FAILED)


def test_closing_the_page_mid_turn_stops_the_turn():
    thinking, release = threading.Event(), threading.Event()
    calls = []

    class SlowSTT:
        def transcribe(self, audio):
            thinking.set()
            release.wait(5)
            return "A Big Mac."

    class CountingLLM(FakeLLM):
        def chat(self, messages, tools=()):
            calls.append(1)
            return super().chat(messages, tools)

    app = client(stt=SlowSTT(), llm=CountingLLM())
    with app:  # one event loop for the whole test
        with app.websocket_connect("/ws") as socket:
            page = Page(socket)
            page.start()
            socket.send_bytes(UTTERANCE)
            assert thinking.wait(5)
            threading.Timer(0.2, release.set).start()
        with app.websocket_connect("/ws") as socket:
            Page(socket).until("state", "idle")
    assert calls == []


def test_two_pages_have_separate_orders():
    app = client("A Big Mac.")
    with app, app.websocket_connect("/ws") as one, app.websocket_connect("/ws") as two:
        first, second = Page(one), Page(two)
        first.start()
        second.start()
        first.say()
        assert len(first.order["lines"]) == 1
        assert second.order["lines"] == []


def test_order_lines_show_meals_and_extras():
    llm = FakeLLM(
        tool("add_item", item_id="big-mac", size="large", meal=True, modifiers=["bacon"]),
    )
    with client("A large Big Mac meal with bacon.", llm=llm).websocket_connect("/ws") as socket:
        page = Page(socket)
        page.start()
        page.say()
    (line,) = page.order["lines"]
    assert (line["size"], line["modifiers"]) == ("Large meal", ["Bacon"])


def test_other_websites_cannot_connect():
    with pytest.raises(WebSocketDisconnect):
        with client().websocket_connect("/ws", headers={"origin": "http://evil.example"}):
            pass
    with client().websocket_connect("/ws", headers={"origin": "http://testserver"}) as socket:
        Page(socket).until("state", "idle")


def test_only_local_host_names_are_served():
    app = create_app(
        Services(menu=load_menu(FIXTURE), llm=FakeLLM(), stt=FakeSTT(), tts=FakeTTS())
    )
    assert TestClient(app, base_url="http://127.0.0.1:8000").get("/").status_code == 200
    rebound = TestClient(app, base_url="http://evil.example:8000")
    assert rebound.get("/").status_code == 400
    with pytest.raises(WebSocketDisconnect):  # its Host is "testserver"
        with rebound.websocket_connect("/ws"):
            pass


def test_page_has_one_button_no_inputs_and_no_brand():
    page = client().get("/").text
    assert page.count("<button") == 1
    for path in STATIC_DIR.iterdir():
        text = path.read_text().lower()
        assert not re.search(r"<input|<textarea|contenteditable|mcdonald", text), path.name
