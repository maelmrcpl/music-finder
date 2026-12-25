"""Lance le serveur : `python -m backend.app --port 8000`."""

from __future__ import annotations

import argparse
from types import FrameType

import uvicorn

from .main import app


class Server(uvicorn.Server):
    """Termine d'abord les flux de résultats ouverts : sans cela, l'arrêt attendrait leur fin."""

    def handle_exit(self, sig: int, frame: FrameType | None) -> None:
        loop, finder = getattr(app.state, "loop", None), getattr(app.state, "finder", None)
        if loop and finder:
            loop.call_soon_threadsafe(finder.stop_searches)
        super().handle_exit(sig, frame)


def main() -> None:
    parser = argparse.ArgumentParser(prog="backend.app", description="Music Finder")
    parser.add_argument("--host", default="127.0.0.1")
    parser.add_argument("--port", type=int, default=8000)
    options = parser.parse_args()
    server = Server(uvicorn.Config(app, host=options.host, port=options.port, timeout_graceful_shutdown=3))
    try:
        server.run()
    except KeyboardInterrupt:
        pass


if __name__ == "__main__":
    main()
