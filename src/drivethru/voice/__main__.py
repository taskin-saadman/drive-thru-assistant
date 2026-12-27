"""Take an order from recordings (M5 done criterion).

    uv run python -m drivethru.voice --download
    uv run python -m drivethru.voice order.wav [more.wav ...] [--out-dir DIR]

Pass one recording of the whole order with a pause after each turn, or one file
per turn. Replies are written to DIR as reply-01.wav, reply-02.wav and so on.
Exits 0 if the order was confirmed, 1 otherwise.
"""

import argparse
import sys
from collections.abc import Iterable, Iterator
from pathlib import Path

import numpy as np

from drivethru.agent import Agent, OrderPhase
from drivethru.cart import Order
from drivethru.llm import OllamaClient
from drivethru.menu import MenuError, format_cents, load_menu
from drivethru.voice.audio import read_wav, write_wav
from drivethru.voice.errors import VoiceError
from drivethru.voice.session import VoiceSession
from drivethru.voice.stt import DEFAULT_STT_MODEL, WhisperSTT, download_stt
from drivethru.voice.tts import DEFAULT_VOICE, PiperTTS, download_tts
from drivethru.voice.vad import FRAME_SAMPLES, Endpointer, SileroVad

DEFAULT_MENU = Path("data/fixtures/menu_sample.json")
# The settings the agent was tested with in M4. With Ollama's default sampling the
# model sometimes ignores a clear order (2 of 14 tries at "Can I get a Big Mac").
LLM_OPTIONS = {"temperature": 0, "seed": 0}


def utterances(recordings: Iterable[np.ndarray], endpointer: Endpointer) -> Iterator[np.ndarray]:
    """Yield each customer turn, reading no further until the next is asked for.

    Audio is fed frame by frame, as a live mic would send it, so the recording
    waits while the agent is answering. A recording that stops straight after
    speech still counts as a turn.
    """
    for audio in recordings:
        for start in range(0, len(audio), FRAME_SAMPLES):
            utterance = endpointer.feed(audio[start : start + FRAME_SAMPLES])
            if utterance is not None:
                yield utterance
        last = endpointer.flush()
        if last is not None:
            yield last


def take_order(
    session: VoiceSession, turns: Iterable[np.ndarray], out_dir: Path
) -> OrderPhase | None:
    """Answer turns until the order is done. Returns the last phase, or None if no one spoke."""
    phase = None
    for number, audio in enumerate(turns, start=1):
        turn = session.handle_utterance(audio)
        phase = turn.phase
        path = out_dir / f"reply-{number:02d}.wav"
        write_wav(path, turn.speech)
        print(f"\ncustomer: {turn.transcript or '(nothing recognised)'}")
        print(f"agent [{phase.value}]: {turn.reply}")
        print(
            f"  {path} ({turn.speech.seconds:.1f}s audio; stt {turn.stt_seconds:.1f}s, "
            f"agent {turn.agent_seconds:.1f}s, tts {turn.tts_seconds:.1f}s)"
        )
        if phase is OrderPhase.DONE:
            break
    return phase


def print_order(order: Order) -> None:
    print("\norder:")
    for line in order.lines():
        meal = " meal" if line.meal else ""
        extras = f" ({', '.join(line.modifiers)})" if line.modifiers else ""
        price = format_cents(order.line_total_cents(line))
        print(f"  {line.quantity} x {line.item_id} {line.size}{meal}{extras}  {price}")
    print(f"  total {format_cents(order.total_cents())}")


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(
        prog="python -m drivethru.voice", description=__doc__.splitlines()[0]
    )
    parser.add_argument("wavs", nargs="*", type=Path, help="recordings, in order")
    parser.add_argument("--download", action="store_true", help="download the speech models")
    parser.add_argument("--out-dir", type=Path, default=Path("/tmp/drivethru-replies"))
    parser.add_argument("--menu", type=Path, default=DEFAULT_MENU)
    parser.add_argument("--stt-model", default=DEFAULT_STT_MODEL)
    parser.add_argument("--voice", default=DEFAULT_VOICE)
    args = parser.parse_args(argv)
    if not args.wavs and not args.download:
        parser.error("give at least one recording, or --download")

    try:
        if args.download:
            download_stt(args.stt_model)
            download_tts(args.voice)
            print("speech models are ready")
            if not args.wavs:
                return 0
        # Read everything first, so a bad path fails before the models load.
        recordings = [read_wav(path) for path in args.wavs]
        order = Order(load_menu(args.menu))
        args.out_dir.mkdir(parents=True, exist_ok=True)
        with OllamaClient(options=LLM_OPTIONS) as llm:
            session = VoiceSession(
                Agent(llm, order), WhisperSTT(args.stt_model), PiperTTS(args.voice)
            )
            turns = utterances(recordings, Endpointer(SileroVad()))
            phase = take_order(session, turns, args.out_dir)
    except (VoiceError, MenuError, OSError) as e:
        print(f"error: {e}", file=sys.stderr)
        return 1

    if phase is None:
        print("error: no speech found in the recordings", file=sys.stderr)
        return 1
    print_order(order)
    if phase is not OrderPhase.DONE:
        print("error: the recordings ended before the order was confirmed", file=sys.stderr)
        return 1
    return 0


if __name__ == "__main__":
    sys.exit(main())
