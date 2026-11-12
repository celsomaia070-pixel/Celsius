"""Smoke test for a *real* WebSocket upgrade in an isolated local runtime.

The ASGI application and its data are synthetic. Server binds to localhost on
a temporary port. No Celsius database, model, credentials or LAN is used.
"""

from __future__ import annotations

import importlib.metadata
import socket
import subprocess
import sys
import tempfile
import time
from pathlib import Path

APP_SOURCE = """
from starlette.applications import Starlette
from starlette.routing import WebSocketRoute

async def echo(ws):
    await ws.accept()
    await ws.send_text("celsius-websocket-ready")
    await ws.close()

app = Starlette(routes=[WebSocketRoute("/check", echo)])
"""


def verify() -> None:
    from websockets.sync.client import connect

    version = importlib.metadata.version("websockets")
    if not version.startswith("16."):
        raise RuntimeError(f"Backend inesperado: websockets {version}")
    import uvicorn  # noqa: F401

    with tempfile.TemporaryDirectory(prefix="celsius-ws-smoke-") as directory:
        root = Path(directory)
        (root / "smoke_asgi.py").write_text(APP_SOURCE, encoding="utf-8")
        with socket.socket() as probe:
            probe.bind(("127.0.0.1", 0))
            port = probe.getsockname()[1]
        command = [
            sys.executable,
            "-m",
            "uvicorn",
            "smoke_asgi:app",
            "--ws",
            "websockets",
            "--host",
            "127.0.0.1",
            "--port",
            str(port),
            "--log-level",
            "warning",
        ]
        server = subprocess.Popen(
            command,
            cwd=root,
            stdin=subprocess.DEVNULL,
            stdout=subprocess.DEVNULL,
            stderr=subprocess.DEVNULL,
        )
        try:
            deadline = time.monotonic() + 12
            while time.monotonic() < deadline:
                if server.poll() is not None:
                    raise RuntimeError(f"Servidor Uvicorn falhou: {server.returncode}")
                try:
                    with socket.create_connection(("127.0.0.1", port), timeout=0.5):
                        break
                except OSError:
                    time.sleep(0.1)
            else:
                raise TimeoutError("Servidor Uvicorn não abriu a porta local")
            with connect(
                f"ws://127.0.0.1:{port}/check",
                open_timeout=4,
                close_timeout=4,
            ) as websocket:
                payload = websocket.recv(timeout=4)
            if payload != "celsius-websocket-ready":
                raise AssertionError(f"Resposta WebSocket inesperada: {payload!r}")
            print(f"WEBSOCKET_UPGRADE_OK backend={version} host=127.0.0.1")
        finally:
            if server.poll() is None:
                server.terminate()
                try:
                    server.wait(timeout=5)
                except subprocess.TimeoutExpired:
                    server.kill()
                    server.wait(timeout=5)


if __name__ == "__main__":
    verify()
