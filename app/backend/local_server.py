"""Servidor Uvicorn local em thread, restrito a loopback (uso dev/testes)."""
from __future__ import annotations

import socket
import threading
import time
from pathlib import Path

import uvicorn


def free_loopback_port() -> int:
    with socket.socket(socket.AF_INET, socket.SOCK_STREAM) as sock:
        sock.bind(("127.0.0.1", 0))
        return int(sock.getsockname()[1])


class LocalUvicornServer:
    """Executa a aplicação em thread daemon; nunca expõe além de loopback."""

    def __init__(
        self,
        application,
        *,
        host: str = "127.0.0.1",
        port: int | None = None,
        certfile: Path | str | None = None,
        keyfile: Path | str | None = None,
        startup_timeout: float = 15.0,
    ):
        if host not in ("127.0.0.1", "localhost", "::1"):
            raise ValueError("Servidor local aceita somente loopback.")
        self.host = host
        self.port = int(port if port is not None else free_loopback_port())
        self.certfile = Path(certfile) if certfile else None
        self.keyfile = Path(keyfile) if keyfile else None
        self.startup_timeout = startup_timeout
        if (self.certfile is None) != (self.keyfile is None):
            raise ValueError("Informe certificado e chave TLS em conjunto.")
        self._server = uvicorn.Server(
            uvicorn.Config(
                application,
                host=self.host,
                port=self.port,
                ssl_certfile=str(self.certfile) if self.certfile else None,
                ssl_keyfile=str(self.keyfile) if self.keyfile else None,
                log_level="critical",
                access_log=False,
                log_config=None,
                lifespan="on",
                server_header=False,
                proxy_headers=False,
            )
        )
        self._thread: threading.Thread | None = None

    @property
    def scheme(self) -> str:
        return "https" if self.certfile else "http"

    @property
    def base_url(self) -> str:
        return f"{self.scheme}://{self.host}:{self.port}"

    def start(self) -> "LocalUvicornServer":
        if self._thread is not None and self._thread.is_alive():
            return self
        self._thread = threading.Thread(
            target=self._server.run, name="sst-uvicorn-local", daemon=True
        )
        self._thread.start()
        deadline = time.monotonic() + self.startup_timeout
        while time.monotonic() < deadline:
            if self._server.started:
                return self
            if not self._thread.is_alive():
                break
            time.sleep(0.02)
        self.stop()
        raise RuntimeError("O servidor local não iniciou dentro do prazo.")

    def stop(self) -> None:
        self._server.should_exit = True
        thread = self._thread
        if thread is not None:
            thread.join(timeout=8)
            if thread.is_alive():
                self._server.force_exit = True
                thread.join(timeout=3)
        self._thread = None

    def __enter__(self) -> "LocalUvicornServer":
        return self.start()

    def __exit__(self, exc_type, exc, tb) -> bool:
        self.stop()
        return False
