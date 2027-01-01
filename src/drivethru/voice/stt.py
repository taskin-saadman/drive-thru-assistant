"""Speech-to-text: the interface and the faster-whisper implementation."""

from collections.abc import Iterable
from typing import Any, Protocol

import numpy as np
from faster_whisper import WhisperModel, download_model

from drivethru.voice.errors import DOWNLOAD_HINT, VoiceError

DEFAULT_STT_MODEL = "small.en"  # D12

# Shows Whisper that numbers belong in orders. Without it, "two large fries" often
# comes out as "to large fries" and the customer gets one. No menu items are named.
_QUANTITY_HINT = "Two burgers, four drinks and one dessert."
# On noise Whisper may repeat the hint, which would be an order nobody made. In
# trials speech scored up to 0.12 and noise 0.55 or more.
_MAX_NO_SPEECH = 0.4


class SpeechToText(Protocol):
    def transcribe(self, audio: np.ndarray) -> str:
        """Return the text of one 16 kHz mono utterance, or "" if nothing was said."""
        ...


class WhisperSTT:
    """faster-whisper on the CPU with int8 weights; the GPU belongs to the LLM."""

    def __init__(self, model: str = DEFAULT_STT_MODEL) -> None:
        try:
            # Local files only: nothing is fetched while taking an order.
            self._model = WhisperModel(
                model, device="cpu", compute_type="int8", local_files_only=True
            )
        except (OSError, ValueError, RuntimeError) as e:
            raise VoiceError(
                f"cannot load the speech recognition model {model}; {DOWNLOAD_HINT} ({e})"
            ) from e

    def transcribe(self, audio: np.ndarray) -> str:
        try:
            segments, _ = self._model.transcribe(
                audio,
                language="en",
                condition_on_previous_text=False, # one 30 s window should not influence the next
                initial_prompt=_QUANTITY_HINT,  # nudge Whisper to treat "two" not as "to" and "four" not as "for"
            )
            return spoken_segments(segments)  # segments (a generator) are decoded as they are read
        except (ValueError, RuntimeError) as e:
            raise VoiceError(f"speech recognition failed: {e}") from e


def spoken_segments(segments: Iterable[Any]) -> str:
    """Join the segments' text, leaving out those Whisper scores as noise."""
    return " ".join(
        s.text.strip() for s in segments if s.no_speech_prob <= _MAX_NO_SPEECH
    ).strip()


def download_stt(model: str = DEFAULT_STT_MODEL) -> None:
    """Fetch the model into the Hugging Face cache. Does nothing if it is there."""
    try:
        download_model(model)
    except Exception as e:  # hub and network errors share no base class
        raise VoiceError(f"cannot download the speech recognition model {model}: {e}") from e
