"""The one error type for the audio pipeline."""

DOWNLOAD_HINT = "run `uv run python -m drivethru.voice --download`"


class VoiceError(Exception):
    """Any failure reading audio or loading or running a speech model."""
