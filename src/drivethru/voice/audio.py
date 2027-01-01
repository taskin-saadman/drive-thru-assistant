"""Audio format shared by the pipeline, and WAV reading and writing.

Speech going in is 16 kHz mono float32 in [-1, 1], which Silero and Whisper
both expect. Speech coming out keeps the voice's own sample rate.
"""

import io
import wave
from dataclasses import dataclass
from pathlib import Path

import numpy as np
from faster_whisper import decode_audio

from drivethru.voice.errors import VoiceError

SAMPLE_RATE = 16_000


@dataclass(frozen=True)
class Speech:
    """Synthesised mono float32 audio and its sample rate."""

    samples: np.ndarray
    sample_rate: int

    @property
    def seconds(self) -> float:
        return len(self.samples) / self.sample_rate


def read_wav(path: str | Path) -> np.ndarray:
    """Read a recording of any rate or channel count as 16 kHz mono float32."""
    try:
        return decode_audio(str(path), sampling_rate=SAMPLE_RATE)
    except Exception as e:  # PyAV errors share no built-in base class
        raise VoiceError(f"cannot read audio from {path}: {e}") from e


def wav_bytes(speech: Speech) -> bytes:
    """Encode speech as a 16-bit mono PCM WAV file, clipping samples outside [-1, 1]."""
    # PCM is an array of int16 samples, one per frame: the standard way to store audio in WAV.
    pcm = (np.clip(speech.samples, -1.0, 1.0) * 32767).astype("<i2")
    buffer = io.BytesIO()
    with wave.open(buffer, "wb") as f:
        f.setnchannels(1)  # mono
        f.setsampwidth(2)  # 16-bit
        f.setframerate(speech.sample_rate)  # keep the voice's own sample rate
        f.writeframes(pcm.tobytes())
    return buffer.getvalue()


def write_wav(path: str | Path, speech: Speech) -> None:
    """Write speech to a WAV file."""
    try:
        Path(path).write_bytes(wav_bytes(speech))
    except OSError as e:
        raise VoiceError(f"cannot write audio to {path}: {e}") from e
