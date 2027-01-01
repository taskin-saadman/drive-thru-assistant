"""WAV conversion, price wording and missing-model errors."""

import wave
from types import SimpleNamespace

import numpy as np
import pytest

from drivethru.voice import PiperTTS, Speech, VoiceError, WhisperSTT, read_wav, write_wav
from drivethru.voice.stt import spoken_segments
from drivethru.voice.tts import spoken_text


def test_write_then_read_keeps_the_signal(tmp_path):
    samples = np.linspace(-0.5, 0.5, 16_000, dtype=np.float32)
    write_wav(tmp_path / "a.wav", Speech(samples, 16_000))
    assert read_wav(tmp_path / "a.wav") == pytest.approx(samples, abs=1e-3)


def test_read_converts_stereo_44k_to_16k_mono(tmp_path):
    path = tmp_path / "stereo.wav"
    with wave.open(str(path), "wb") as f:
        f.setnchannels(2)
        f.setsampwidth(2)
        f.setframerate(44_100)
        f.writeframes(np.full(2 * 44_100, 8000, dtype="<i2").tobytes())
    audio = read_wav(path)
    assert audio.dtype == np.float32 and audio.ndim == 1
    assert len(audio) == pytest.approx(16_000, abs=50)


def test_loud_samples_are_clipped_not_wrapped(tmp_path):
    write_wav(tmp_path / "loud.wav", Speech(np.full(1600, 2.0, dtype=np.float32), 16_000))
    assert read_wav(tmp_path / "loud.wav").min() > 0.99


def test_unreadable_files_raise_voice_error(tmp_path):
    (tmp_path / "text.wav").write_text("not audio")
    for name in ("missing.wav", "text.wav"):
        with pytest.raises(VoiceError, match=name):
            read_wav(tmp_path / name)


@pytest.mark.parametrize(
    ("text", "expected"),
    [
        ("Your total is $24.05. Is that right?",
         "Your total is 24 dollars and 5 cents. Is that right?"),
        ("$8.00", "8 dollars"),
        ("$1.01", "1 dollar and 1 cent"),
        ("$0.50", "50 cents"),
        ("$0.00", "0 dollars"),
        ("Added 2 Fries large.", "Added 2 Fries large."),
    ],
)
def test_prices_are_written_as_spoken(text, expected):
    assert spoken_text(text) == expected


def test_missing_models_name_the_download_command(tmp_path, monkeypatch):
    monkeypatch.setenv("XDG_CACHE_HOME", str(tmp_path))
    with pytest.raises(VoiceError, match="--download"):
        PiperTTS()
    with pytest.raises(VoiceError, match="--download"):
        WhisperSTT("no-such-org/no-such-model")


def test_segments_scored_as_noise_are_dropped():
    def segment(text, no_speech_prob):
        return SimpleNamespace(text=text, no_speech_prob=no_speech_prob)

    invented = segment(" Three burgers, four drinks.", 0.7)
    assert spoken_segments([segment(" Two large fries.", 0.1), invented]) == "Two large fries."
    assert spoken_segments([invented]) == ""


def test_unknown_codec_raises_voice_error(tmp_path):
    path = tmp_path / "odd.wav"
    write_wav(path, Speech(np.zeros(1600, dtype=np.float32), 16_000))
    data = bytearray(path.read_bytes())
    data[20:22] = b"\xee\xee"  # the WAV format tag
    path.write_bytes(data)
    with pytest.raises(VoiceError, match="odd.wav"):
        read_wav(path)
