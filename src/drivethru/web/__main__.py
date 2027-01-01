"""Serve the ordering page on this computer.

    uv run python -m drivethru.web [--port 8000]

Needs the speech models (`uv run python -m drivethru.voice --download`) and a
running Ollama.
"""

import argparse
import sys
from pathlib import Path

import uvicorn

from drivethru.llm import LLM_OPTIONS, LLMError, Message, OllamaClient
from drivethru.menu import DEFAULT_MENU, MenuError, load_menu
from drivethru.voice import PiperTTS, VoiceError, WhisperSTT
from drivethru.web.app import create_app
from drivethru.web.session import Services

HOST = "127.0.0.1"  # local only; browsers also allow the mic here without HTTPS


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(
        prog="python -m drivethru.web", description=__doc__.splitlines()[0]
    )
    parser.add_argument("--port", type=int, default=8000)
    parser.add_argument("--menu", type=Path, default=DEFAULT_MENU)
    args = parser.parse_args(argv)

    with OllamaClient(options=LLM_OPTIONS) as llm:
        try:
            menu = load_menu(args.menu)
            print("loading the models...")
            services = Services(menu=menu, llm=llm, stt=WhisperSTT(), tts=PiperTTS())
            # Loads the model now, so the first customer does not wait for it, and
            # fails here rather than mid-order if Ollama is not running.
            llm.chat([Message(role="user", content="Hello")])
        except (VoiceError, MenuError, LLMError) as e:
            print(f"error: {e}", file=sys.stderr)
            return 1
        print(f"open http://{HOST}:{args.port} in a browser")
        uvicorn.run(create_app(services), host=HOST, port=args.port, log_level="warning")
    return 0


if __name__ == "__main__":
    sys.exit(main())
