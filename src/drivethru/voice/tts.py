"""Text-to-speech: the interface and the Piper implementation."""

import os
import re
import threading
from pathlib import Path
from typing import Protocol

import numpy as np
from piper_tts import PiperVoice
from piper_tts.download_voices import download_voice

from drivethru.voice.audio import Speech
from drivethru.voice.errors import DOWNLOAD_HINT, VoiceError

DEFAULT_VOICE = "en_GB-cori-medium"  # D12
_SENTENCE_GAP_S = 0.25
_PRICE = re.compile(r"\$(\d+)\.(\d{2})\b")


class TextToSpeech(Protocol):
    def synthesize(self, text: str) -> Speech:
        """Speak `text`."""
        ...


class PiperTTS:
    """Piper on the CPU, with a voice already downloaded to `voice_dir()`."""

    def __init__(self, voice: str = DEFAULT_VOICE) -> None:
        self._lock = threading.Lock()  # espeak, which Piper uses, keeps global state
        path = voice_dir() / f"{voice}.onnx"
        if not path.exists():
            raise VoiceError(f"the Piper voice {voice} is not in {path.parent}; {DOWNLOAD_HINT}")
        try:
            self._voice = PiperVoice.load(path)
        except Exception as e:  # onnxruntime errors share no public base class
            raise VoiceError(f"cannot load the Piper voice {voice}: {e}") from e

    def synthesize(self, text: str) -> Speech:
        try:
            with self._lock:
                chunks = list(self._voice.synthesize(spoken_text(text)))
        except Exception as e:  # as above
            raise VoiceError(f"speech synthesis failed: {e}") from e
        if not chunks:
            raise VoiceError(f"nothing to speak in {text!r}")
        rate = chunks[0].sample_rate
        gap = np.zeros(int(_SENTENCE_GAP_S * rate), dtype=np.float32)
        parts = [part for chunk in chunks for part in (chunk.audio_float_array, gap)]
        return Speech(np.concatenate(parts[:-1]), rate)


def spoken_text(text: str) -> str:
    """Write prices the way they are said: "$24.05" is "24 dollars and 5 cents".

    Only the audio uses this. The amounts still come from the cart.
    """
    return _PRICE.sub(_spoken_price, text)


def _spoken_price(match: re.Match[str]) -> str:
    dollars, cents = int(match[1]), int(match[2])
    parts = []
    if dollars or not cents:
        parts.append(f"{dollars} dollar{'' if dollars == 1 else 's'}")
    if cents:
        parts.append(f"{cents} cent{'' if cents == 1 else 's'}")
    return " and ".join(parts)


def voice_dir() -> Path:
    """Where Piper voices are kept, outside the repo."""
    cache = os.environ.get("XDG_CACHE_HOME") or Path.home() / ".cache"
    return Path(cache) / "drivethru" / "voices"


def download_tts(voice: str = DEFAULT_VOICE) -> None:
    """Fetch the voice into `voice_dir()`. Does nothing if it is there."""
    try:
        voice_dir().mkdir(parents=True, exist_ok=True)
        download_voice(voice, voice_dir())
    except (OSError, ValueError) as e:  # urllib errors are OSErrors
        raise VoiceError(f"cannot download the Piper voice {voice}: {e}") from e
