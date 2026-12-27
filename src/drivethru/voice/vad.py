"""End-of-turn detection: Silero speech probabilities plus endpointing rules.

Silero v6 is run directly from the ONNX file bundled with faster-whisper (D11).
faster-whisper's own wrapper resets the model on every call, which suits whole
recordings but not a live stream.
"""

import math
from collections import deque
from pathlib import Path
from typing import Protocol

import numpy as np
import onnxruntime
from faster_whisper.utils import get_assets_path

from drivethru.voice.audio import SAMPLE_RATE
from drivethru.voice.errors import VoiceError

FRAME_SAMPLES = 512  # fixed by Silero at 16 kHz: 32 ms
_CONTEXT_SAMPLES = 64  # tail of the previous frame, which Silero wants prepended
_MODEL_FILE = "silero_vad_v6.onnx"


class SpeechDetector(Protocol):
    """Gives the probability of speech for consecutive frames of one stream."""

    def probability(self, frame: np.ndarray) -> float: ...

    def reset(self) -> None:
        """Forget the stream so far; call before unrelated audio."""
        ...


class SileroVad:
    """Silero VAD on the CPU, keeping its state from one frame to the next."""

    def __init__(self) -> None:
        options = onnxruntime.SessionOptions()
        options.inter_op_num_threads = 1
        options.intra_op_num_threads = 1
        try:
            self._session = onnxruntime.InferenceSession(
                str(Path(get_assets_path()) / _MODEL_FILE),
                providers=["CPUExecutionProvider"],
                sess_options=options,
            )
        except Exception as e:  # onnxruntime errors share no public base class
            raise VoiceError(f"cannot load the Silero VAD model: {e}") from e
        self.reset()

    def reset(self) -> None:
        self._h = np.zeros((1, 1, 128), dtype=np.float32)
        self._c = np.zeros((1, 1, 128), dtype=np.float32)
        self._context = np.zeros(_CONTEXT_SAMPLES, dtype=np.float32)

    def probability(self, frame: np.ndarray) -> float:
        frame = frame.astype(np.float32, copy=False)
        window = np.concatenate([self._context, frame])[np.newaxis, :]
        output, self._h, self._c = self._session.run(
            None, {"input": window, "h": self._h, "c": self._c}
        )
        self._context = frame[-_CONTEXT_SAMPLES:].copy()
        return float(np.ravel(output)[0])


class Endpointer:
    """Cuts a stream of audio into utterances.

    Call `feed` with chunks of any size. It returns the utterance once the
    customer has spoken and then been silent for `end_silence_ms`. The rest of
    that chunk is dropped and the state is reset, because the mic is closed
    from the end of a turn until the agent has replied.
    """

    def __init__(
        self,
        detector: SpeechDetector,
        *,
        threshold: float = 0.5,
        release_threshold: float = 0.35,
        end_silence_ms: int = 800,
        min_speech_ms: int = 160,
        pre_roll_ms: int = 300,
        max_utterance_ms: int = 30_000,
    ) -> None:
        """`threshold` starts speech and `release_threshold` ends it, so a level
        between the two does not flicker. Speech shorter than `min_speech_ms`
        is ignored as a blip. `pre_roll_ms` is kept from before the speech so
        the first word is not clipped. `max_utterance_ms` ends a turn that
        never goes quiet.
        """
        self._detector = detector
        self._threshold = threshold
        self._release = release_threshold
        self._end_frames = _frames(end_silence_ms)
        self._min_frames = _frames(min_speech_ms)
        self._max_frames = _frames(max_utterance_ms)
        self._pre_roll: deque[np.ndarray] = deque(maxlen=_frames(pre_roll_ms))
        self.reset()

    def reset(self) -> None:
        """Drop buffered audio and start listening afresh."""
        self._detector.reset()
        self._pre_roll.clear()
        self._partial = np.zeros(0, dtype=np.float32)
        self._forget_utterance()

    def feed(self, chunk: np.ndarray) -> np.ndarray | None:
        """Take the next audio and return an utterance if one just ended."""
        audio = np.concatenate([self._partial, chunk])
        whole = len(audio) - len(audio) % FRAME_SAMPLES
        self._partial = audio[whole:]
        for start in range(0, whole, FRAME_SAMPLES):
            utterance = self._step(audio[start : start + FRAME_SAMPLES])
            if utterance is not None:
                self.reset()
                return utterance
        return None

    def flush(self) -> np.ndarray | None:
        """End of the stream: return the utterance in progress, if there is one."""
        utterance = None
        if self._speech_frames >= self._min_frames:
            utterance = np.concatenate([*self._utterance, self._partial])
        self.reset()
        return utterance

    def _step(self, frame: np.ndarray) -> np.ndarray | None:
        """Handle one frame; return the utterance if this frame ended it."""
        probability = self._detector.probability(frame)
        if not self._utterance:
            if probability < self._threshold:
                self._pre_roll.append(frame)
                return None
            self._utterance = list(self._pre_roll)
            self._pre_roll.clear()

        self._utterance.append(frame)
        # Between the two thresholds, the frame counts as whatever came before it.
        in_speech = self._silent_frames == 0
        if probability >= (self._release if in_speech else self._threshold):
            self._speech_frames += 1
            self._silent_frames = 0
        else:
            self._silent_frames += 1

        ended = self._silent_frames >= self._end_frames
        if ended and self._speech_frames < self._min_frames:
            # A blip. Its last frames may lead into real speech, so keep them.
            self._pre_roll.extend(self._utterance)
            self._forget_utterance()
            return None
        if ended or len(self._utterance) >= self._max_frames:
            return np.concatenate(self._utterance)
        return None

    def _forget_utterance(self) -> None:
        self._utterance: list[np.ndarray] = []
        self._speech_frames = 0
        self._silent_frames = 0


def _frames(ms: int) -> int:
    """Frames needed to cover `ms`, at least one."""
    return max(1, math.ceil(ms * SAMPLE_RATE / 1000 / FRAME_SAMPLES))
