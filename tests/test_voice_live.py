"""Live pipeline tests: real VAD, Whisper, Piper and Ollama.

Opt-in: `uv run pytest -m voice`. Add `-s` to read the conversations. Piper also
speaks the customer's lines, so these check the wiring, not how well a real
voice is recognised.
"""

from pathlib import Path

import numpy as np
import pytest

from drivethru.agent import Agent, OrderPhase
from drivethru.cart import Order
from drivethru.llm import OllamaClient
from drivethru.menu import load_menu
from drivethru.voice import Endpointer, PiperTTS, SileroVad, VoiceSession, WhisperSTT
from drivethru.voice import read_wav, write_wav
from drivethru.voice.__main__ import LLM_OPTIONS, take_order, utterances

pytestmark = pytest.mark.voice

FIXTURE = Path(__file__).resolve().parents[1] / "data" / "fixtures" / "menu_sample.json"
PAUSE = np.zeros(int(1.5 * 16_000), dtype=np.float32)


@pytest.fixture(scope="module")
def tts():
    return PiperTTS()


@pytest.fixture(scope="module")
def stt():
    return WhisperSTT()


@pytest.fixture
def order_by_voice(tts, stt, tmp_path):
    """Speak the lines as one recording with pauses; return the phase and the cart."""

    def run(*lines: str):
        parts = [PAUSE]
        for i, line in enumerate(lines):
            path = tmp_path / f"customer-{i}.wav"
            write_wav(path, tts.synthesize(line))
            parts += [read_wav(path), PAUSE]
        order = Order(load_menu(FIXTURE))
        with OllamaClient(options=LLM_OPTIONS) as llm:
            session = VoiceSession(Agent(llm, order), stt, tts)
            turns = utterances([np.concatenate(parts)], Endpointer(SileroVad()))
            phase = take_order(session, turns, tmp_path)
        cart = sorted((x.item_id, x.size, x.quantity, x.meal) for x in order.lines())
        return phase, cart

    return run


def test_multi_item_order(order_by_voice):
    phase, cart = order_by_voice(
        "Can I get a Big Mac please?",
        "Yes, two large fries.",
        "And a small Coke.",
        "No, that's all.",
        "Yes, that's right.",
    )
    assert cart == [
        ("big-mac", "regular", 1, False),
        ("coke", "small", 1, False),
        ("fries", "large", 2, False),
    ]
    assert phase is OrderPhase.DONE


def test_correction_at_the_read_back(order_by_voice):
    phase, cart = order_by_voice(
        "I'd like a large fries.",
        "No, that's all.",
        "No, make the fries medium.",
        "No thanks.",
        "Yes.",
    )
    assert cart == [("fries", "medium", 1, False)]
    assert phase is OrderPhase.DONE


def test_reply_audio_says_the_price_correctly(tts, stt, tmp_path):
    write_wav(tmp_path / "r.wav", tts.synthesize("Your total is $24.05. Is that right?"))
    heard = stt.transcribe(read_wav(tmp_path / "r.wav"))
    assert "24" in heard and "5" in heard


@pytest.mark.parametrize("line", ["Yes, two large fries.", "And two cheeseburgers."])
def test_spoken_quantities_are_not_heard_as_to_or_for(tts, stt, tmp_path, line):
    write_wav(tmp_path / "q.wav", tts.synthesize(line))
    heard = stt.transcribe(read_wav(tmp_path / "q.wav")).lower()
    assert "two" in heard or "2" in heard


def test_noise_is_not_turned_into_an_order(stt):
    noise = np.random.default_rng(0).normal(0, 0.05, 24_000).astype(np.float32)
    assert stt.transcribe(noise) == ""
