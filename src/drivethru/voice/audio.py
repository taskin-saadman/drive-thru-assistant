"""Audio format shared by the pipeline, and WAV reading and writing.

Speech going in is 16 kHz mono float32 in [-1, 1], which Silero and Whisper
both expect. Speech coming out keeps the voice's own sample rate.
"""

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
    except (OSError, ValueError, IndexError) as e:  # PyAV errors subclass these
        raise VoiceError(f"cannot read audio from {path}: {e}") from e


def write_wav(path: str | Path, speech: Speech) -> None:
    """Write 16-bit mono PCM.
    Converts float32 in [-1, 1] to int16 in [-32767, 32767] (as is standard for WAV files), clipping if necessary."""
    # pcm means pulse-code modulation, the standard way to store audio in WAV files. It is an array of int16 samples, one per frame.
    pcm = (np.clip(speech.samples, -1.0, 1.0) * 32767).astype("<i2")
    try:
        with wave.open(str(path), "wb") as f:
            f.setnchannels(1)   # mono
            f.setsampwidth(2)   # 16-bit
            f.setframerate(speech.sample_rate) # keep the voice's own sample rate
            f.writeframes(pcm.tobytes())   # write the PCM data as bytes
    except OSError as e:
        raise VoiceError(f"cannot write audio to {path}: {e}") from e
