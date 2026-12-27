"""Endpointing tests with scripted speech probabilities, plus Silero on silence."""

import numpy as np
import pytest

from drivethru.voice import Endpointer, SileroVad
from drivethru.voice.vad import FRAME_SAMPLES

FRAME_MS = 32


class ScriptedDetector:
    """Returns the given probabilities in order, then silence."""

    def __init__(self, probabilities):
        self.probabilities = list(probabilities)
        self.resets = 0

    def probability(self, frame):
        assert len(frame) == FRAME_SAMPLES
        return self.probabilities.pop(0) if self.probabilities else 0.0

    def reset(self):
        self.resets += 1


def audio(frames: int) -> np.ndarray:
    """Audio in which every sample of frame n has the value n."""
    return np.repeat(np.arange(frames, dtype=np.float32), FRAME_SAMPLES)


def endpointer(probabilities, **kwargs) -> Endpointer:
    options = {
        "end_silence_ms": 4 * FRAME_MS,
        "min_speech_ms": 3 * FRAME_MS,
        "pre_roll_ms": 2 * FRAME_MS,
        "max_utterance_ms": 50 * FRAME_MS,
    }
    return Endpointer(ScriptedDetector(probabilities), **(options | kwargs))


def frame_ids(utterance: np.ndarray) -> list[int]:
    return [int(v) for v in utterance[::FRAME_SAMPLES]]


def test_utterance_has_pre_roll_and_ends_after_silence():
    ep = endpointer([0] * 5 + [0.9] * 6)
    assert frame_ids(ep.feed(audio(20))) == list(range(3, 15))


def test_silence_gives_nothing():
    ep = endpointer([])
    assert ep.feed(audio(40)) is None
    assert ep.flush() is None


def test_pause_inside_a_sentence_does_not_end_the_turn():
    ep = endpointer([0.9] * 4 + [0] * 3 + [0.9] * 4)
    assert frame_ids(ep.feed(audio(30))) == list(range(15))


def test_blip_is_ignored_and_later_speech_is_heard():
    ep = endpointer([0.9] * 2 + [0] * 10 + [0.9] * 5)
    assert frame_ids(ep.feed(audio(40)))[:3] == [10, 11, 12]


def test_turn_is_cut_at_the_maximum_length():
    ep = endpointer([0.9] * 100, max_utterance_ms=10 * FRAME_MS)
    assert len(ep.feed(audio(100))) == 10 * FRAME_SAMPLES


def test_level_between_thresholds_continues_speech_but_does_not_start_it():
    assert endpointer([0.4] * 30).feed(audio(30)) is None
    ep = endpointer([0.9] + [0.4] * 5)
    assert frame_ids(ep.feed(audio(20))) == list(range(10))


@pytest.mark.parametrize("size", [1, 160, 512, 700, 4096])
def test_chunk_size_does_not_change_the_utterance(size):
    ep = endpointer([0] * 5 + [0.9] * 6)
    samples = audio(15)
    found = [ep.feed(samples[i : i + size]) for i in range(0, len(samples), size)]
    utterances = [u for u in found if u is not None]
    assert [frame_ids(u) for u in utterances] == [list(range(3, 15))]


def test_flush_returns_speech_cut_off_by_the_end_of_the_stream():
    ep = endpointer([0.9] * 5)
    assert ep.feed(audio(5)) is None
    assert frame_ids(ep.flush()) == list(range(5))
    assert ep.flush() is None


def test_state_is_reset_between_turns():
    detector = ScriptedDetector([0.9] * 4 + [0] * 4 + [0.9] * 4)
    ep = Endpointer(detector, end_silence_ms=4 * FRAME_MS, min_speech_ms=3 * FRAME_MS)
    before = detector.resets
    assert ep.feed(audio(8)) is not None
    assert detector.resets == before + 1
    assert frame_ids(ep.feed(audio(8))) == list(range(8))


def test_silero_hears_no_speech_in_silence_or_a_tone():
    vad = SileroVad()
    silence = np.zeros(FRAME_SAMPLES, dtype=np.float32)
    assert max(vad.probability(silence) for _ in range(30)) < 0.3
    vad.reset()
    t = np.arange(30 * FRAME_SAMPLES) / 16_000
    tone = (0.3 * np.sin(2 * np.pi * 440 * t)).astype(np.float32).reshape(-1, FRAME_SAMPLES)
    assert np.mean([vad.probability(f) for f in tone]) < 0.5


def test_silero_reset_restores_the_starting_state():
    vad = SileroVad()
    noise = np.random.default_rng(0).normal(0, 0.1, (5, FRAME_SAMPLES)).astype(np.float32)
    first = [vad.probability(f) for f in noise]
    vad.reset()
    assert [vad.probability(f) for f in noise] == pytest.approx(first)
