"""Live web test: a real server, WebSocket, VAD, Whisper, Piper and Ollama.

Opt-in: `uv run pytest -m voice`. Piper speaks the customer's lines, so this
checks the wiring, not the browser or how well a real voice is recognised.
"""

import json
import threading
import time
from pathlib import Path

import numpy as np
import pytest
import uvicorn
from websockets.sync.client import connect

from drivethru.llm import LLM_OPTIONS, OllamaClient
from drivethru.menu import load_menu
from drivethru.voice import PiperTTS, WhisperSTT, read_wav, write_wav
from drivethru.web import Services, create_app

pytestmark = pytest.mark.voice

FIXTURE = Path(__file__).resolve().parents[1] / "data" / "fixtures" / "menu_sample.json"
CHUNK = 512


@pytest.fixture(scope="module")
def tts():
    return PiperTTS()


@pytest.fixture(scope="module")
def address(tts):
    with OllamaClient(options=LLM_OPTIONS) as llm:
        services = Services(
            menu=load_menu(FIXTURE), llm=llm, stt=WhisperSTT(), tts=tts, done_seconds=0.5
        )
        config = uvicorn.Config(create_app(services), host="127.0.0.1", port=0)
        server = uvicorn.Server(config)
        thread = threading.Thread(target=server.run)
        thread.start()
        while not server.started:
            assert thread.is_alive(), "the server did not start"
            time.sleep(0.05)
        port = server.servers[0].sockets[0].getsockname()[1]
        yield f"ws://127.0.0.1:{port}/ws"
        server.should_exit = True
        thread.join()


def test_full_order_over_the_socket(address, tts, tmp_path):
    lines = [
        "I'd like a large fries.",
        "Yes, a Big Mac please.",
        "No, that's all.",
        "No, make the fries medium.",
        "No thanks.",
        "Yes, that's right.",
    ]
    states, order = [], None
    with connect(address) as socket:
        while not (states and states[-1] == "idle" and len(states) > 1):
            raw = socket.recv(timeout=120)
            if isinstance(raw, bytes):
                socket.send(json.dumps({"type": "playback_done"}))
                continue
            message = json.loads(raw)
            if message["type"] == "order":
                order = message
            elif message["type"] != "state":
                print(message)
            else:
                states.append(message["state"])
                if message["state"] == "idle" and len(states) == 1:
                    socket.send(json.dumps({"type": "start"}))
                elif message["state"] == "listening":
                    path = tmp_path / "line.wav"
                    write_wav(path, tts.synthesize(lines.pop(0)))
                    audio = np.concatenate([read_wav(path), np.zeros(24_000, np.float32)])
                    samples = (audio * 32767).astype("<i2")
                    for start in range(0, len(samples), CHUNK):
                        socket.send(samples[start : start + CHUNK].tobytes())

    assert states == [
        "idle", "speaking", *(["listening", "thinking", "speaking"] * 6), "done", "idle",
    ]
    cart = sorted((x["name"], x["size"], x["quantity"]) for x in order["lines"])
    assert cart == [("Big Mac", "", 1), ("Fries", "Medium", 1)]
    assert order["total"] == "$12.95"
