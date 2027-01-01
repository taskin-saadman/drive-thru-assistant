"""Voice session and script tests with fake speech models and a scripted LLM."""

from pathlib import Path

import numpy as np
import pytest

from drivethru.agent import Agent, OrderPhase
from drivethru.cart import Order
from drivethru.llm import ChatResponse, ToolCall
from drivethru.menu import load_menu
from drivethru.voice import Endpointer, Speech, VoiceSession, read_wav
from drivethru.voice import __main__ as script
from drivethru.voice.session import NOT_HEARD
from drivethru.voice.vad import FRAME_SAMPLES

FIXTURE = Path(__file__).resolve().parents[1] / "data" / "fixtures" / "menu_sample.json"


class FakeLLM:
    def __init__(self, *replies):
        self.replies = list(replies)
        self.calls = 0

    def chat(self, messages, tools=()):
        self.calls += 1
        return self.replies.pop(0) if self.replies else ChatResponse(content="")


class FakeSTT:
    def __init__(self, *texts):
        self.texts = list(texts)

    def transcribe(self, audio):
        return self.texts.pop(0)


class FakeTTS:
    def __init__(self):
        self.spoken = []

    def synthesize(self, text):
        self.spoken.append(text)
        return Speech(np.zeros(2205, dtype=np.float32), 22_050)


class LoudnessDetector:
    """Calls any non-zero frame speech."""

    def probability(self, frame):
        return float(np.abs(frame).max() > 0)

    def reset(self):
        pass


def add_big_mac() -> ChatResponse:
    call = ToolCall(name="add_item", arguments={"item_id": "big-mac", "quantity": 1})
    return ChatResponse(content="", tool_calls=(call,))


def make_session(*texts, llm=None):
    order = Order(load_menu(FIXTURE))
    llm = llm or FakeLLM(add_big_mac())
    tts = FakeTTS()
    return VoiceSession(Agent(llm, order), FakeSTT(*texts), tts), order, tts, llm


def speech(seconds=0.5):
    return np.full(int(seconds * 16_000), 0.5, dtype=np.float32)


def silence(seconds=1.2):
    return np.zeros(int(seconds * 16_000), dtype=np.float32)


def test_turn_carries_transcript_reply_phase_and_audio():
    session, order, tts, _ = make_session("A Big Mac, please.")
    turn = session.handle_utterance(speech())
    assert turn.transcript == "A Big Mac, please."
    assert turn.phase is OrderPhase.CONFIRMING_END
    assert "Anything else?" in turn.reply
    assert tts.spoken == [turn.reply]
    assert turn.speech.seconds == pytest.approx(0.1)
    assert len(order.lines()) == 1


def test_transcript_is_passed_on_before_the_agent_runs():
    session, _, _, llm = make_session("A Big Mac, please.")
    seen = []
    session.handle_utterance(speech(), lambda text: seen.append((text, llm.calls)))
    assert seen == [("A Big Mac, please.", 0)]


@pytest.mark.parametrize("text", ["", " ", "...", "?"])
def test_blank_transcript_asks_again_without_calling_the_agent(text):
    session, order, _, llm = make_session(text)
    turn = session.handle_utterance(speech())
    assert turn.reply == NOT_HEARD
    assert turn.phase is OrderPhase.TAKING_ITEMS
    assert llm.calls == 0 and not order.lines()


def test_one_recording_with_pauses_is_a_whole_order(tmp_path, capsys):
    session, order, _, _ = make_session("a big mac", "No.", "Yes.", "never reached")
    recording = np.concatenate([silence(), speech(), silence(), speech(), silence(),
                                speech(), silence(), speech(), silence()])
    turns = script.utterances([recording], Endpointer(LoudnessDetector()))
    assert script.take_order(session, turns, tmp_path) is OrderPhase.DONE
    assert sorted(p.name for p in tmp_path.iterdir()) == [
        "reply-01.wav", "reply-02.wav", "reply-03.wav",
    ]
    assert len(read_wav(tmp_path / "reply-01.wav")) == pytest.approx(1600, abs=20)
    script.print_order(order)
    assert "total $8.55" in capsys.readouterr().out


def test_one_file_per_turn_needs_no_trailing_silence():
    turns = list(script.utterances([speech(), speech()], Endpointer(LoudnessDetector())))
    assert len(turns) == 2


def test_recording_is_not_read_ahead_while_the_agent_answers():
    fed = []

    class Recorder(LoudnessDetector):
        def probability(self, frame):
            fed.append(1)
            return super().probability(frame)

    recording = np.concatenate([speech(), silence(), speech(), silence()])
    turns = script.utterances([recording], Endpointer(Recorder()))
    next(turns)
    assert len(fed) < len(recording) / FRAME_SAMPLES / 2 + 1


def test_silent_recordings_give_no_turns(tmp_path):
    session, _, tts, _ = make_session()
    turns = script.utterances([silence()], Endpointer(LoudnessDetector()))
    assert script.take_order(session, turns, tmp_path) is None
    assert not tts.spoken


def test_script_reports_a_missing_recording(tmp_path, capsys):
    assert script.main([str(tmp_path / "none.wav")]) == 1
    assert "none.wav" in capsys.readouterr().err


def test_script_needs_a_recording_or_download():
    with pytest.raises(SystemExit):
        script.main([])
