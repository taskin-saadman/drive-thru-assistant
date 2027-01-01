"""The FastAPI app: the static page and the `/ws` endpoint."""

from pathlib import Path
from urllib.parse import urlsplit

from fastapi import FastAPI, WebSocket
from fastapi.staticfiles import StaticFiles

from drivethru.web.session import Services, WebSession

STATIC_DIR = Path(__file__).parent / "static"


def create_app(services: Services) -> FastAPI:
    """Build the app around loaded models, so tests can pass fakes."""
    app = FastAPI(docs_url=None, redoc_url=None, openapi_url=None)

    @app.websocket("/ws")
    async def order_socket(socket: WebSocket) -> None:
        # Browsers let any website open a socket to localhost, so check who is asking.
        origin = socket.headers.get("origin")
        if origin is not None and urlsplit(origin).netloc != socket.headers.get("host"):
            await socket.close(code=1008)
            return
        await WebSession(socket, services).run()

    app.mount("/", StaticFiles(directory=STATIC_DIR, html=True))
    return app
