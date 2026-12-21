"""Configuração explícita do cliente desktop."""
from __future__ import annotations

import os
import ssl
from dataclasses import dataclass
from pathlib import Path
from urllib.parse import urlsplit

from app.client.errors import ClientConfigError

LOOPBACK_HOSTS = {"127.0.0.1", "localhost", "::1"}


def _env_float(name: str, default: float) -> float:
    raw = os.environ.get(name)
    if raw is None or raw.strip() == "":
        return default
    try:
        value = float(raw)
    except ValueError as exc:
        raise ClientConfigError(f"Configuração inválida em {name}.") from exc
    if value <= 0:
        raise ClientConfigError(f"Configuração inválida em {name}.")
    return value


def _env_int(name: str, default: int) -> int:
    raw = os.environ.get(name)
    if raw is None or raw.strip() == "":
        return default
    try:
        value = int(raw)
    except ValueError as exc:
        raise ClientConfigError(f"Configuração inválida em {name}.") from exc
    if value < 1:
        raise ClientConfigError(f"Configuração inválida em {name}.")
    return value


def _env_bool(name: str, default: bool = False) -> bool:
    raw = os.environ.get(name)
    if raw is None or raw.strip() == "":
        return default
    value = raw.strip().lower()
    if value in ("1", "true", "sim", "yes", "on"):
        return True
    if value in ("0", "false", "nao", "não", "no", "off"):
        return False
    raise ClientConfigError(f"Configuração inválida em {name}.")


@dataclass(frozen=True)
class ClientConfig:
    server_url: str = "https://127.0.0.1:8445"
    ca_bundle: Path | None = None
    connect_timeout: float = 3.0
    read_timeout: float = 10.0
    write_timeout: float = 10.0
    pool_timeout: float = 3.0
    allow_http_loopback: bool = False
    health_interval_ms: int = 15000
    worker_threads: int = 2

    def validated(self) -> "ClientConfig":
        try:
            parsed = urlsplit(self.server_url)
            hostname = parsed.hostname
            parsed.port
        except ValueError as exc:
            raise ClientConfigError("Endereço do servidor inválido.") from exc
        if parsed.username or parsed.password:
            raise ClientConfigError("Não informe credenciais na URL do servidor.")
        if parsed.query or parsed.fragment:
            raise ClientConfigError("A URL do servidor não pode conter consulta ou fragmento.")
        if parsed.path not in ("", "/"):
            raise ClientConfigError("Informe apenas a origem do servidor, sem caminho adicional.")
        if not hostname:
            raise ClientConfigError("Endereço do servidor inválido.")
        if parsed.scheme == "https":
            pass
        elif parsed.scheme == "http":
            if parsed.hostname not in LOOPBACK_HOSTS or not self.allow_http_loopback:
                raise ClientConfigError(
                    "HTTPS é obrigatório. HTTP sem TLS é aceito apenas em loopback "
                    "com SST_ALLOW_HTTP_LOOPBACK=1 para testes controlados."
                )
        else:
            raise ClientConfigError("Use HTTPS para comunicar com o servidor.")
        for value in (
            self.connect_timeout,
            self.read_timeout,
            self.write_timeout,
            self.pool_timeout,
        ):
            if value <= 0:
                raise ClientConfigError("Timeouts devem ser positivos.")
        if self.health_interval_ms < 250:
            raise ClientConfigError("Intervalo de verificação de conexão inválido.")
        if self.worker_threads < 1 or self.worker_threads > 4:
            raise ClientConfigError("Quantidade de threads de rede inválida.")
        if self.ca_bundle is not None:
            bundle = Path(self.ca_bundle)
            if not bundle.is_file():
                raise ClientConfigError("Arquivo de certificado CA não encontrado.")
        return self

    @property
    def base_url(self) -> str:
        return self.server_url.rstrip("/")

    @property
    def verify(self):
        # Nunca desabilita a verificação TLS: True usa o armazenamento do
        # sistema; um arquivo aponta a CA de teste explicitamente confiável.
        if self.ca_bundle is not None:
            return ssl.create_default_context(cafile=str(Path(self.ca_bundle)))
        return True

    @classmethod
    def from_env(cls) -> "ClientConfig":
        ca_raw = os.environ.get("SST_CA_BUNDLE", "").strip()
        config = cls(
            server_url=os.environ.get(
                "SST_SERVER_URL", "https://127.0.0.1:8445"
            ).strip(),
            ca_bundle=Path(ca_raw).expanduser() if ca_raw else None,
            connect_timeout=_env_float("SST_CONNECT_TIMEOUT", 3.0),
            read_timeout=_env_float("SST_READ_TIMEOUT", 10.0),
            write_timeout=_env_float("SST_WRITE_TIMEOUT", 10.0),
            pool_timeout=_env_float("SST_POOL_TIMEOUT", 3.0),
            allow_http_loopback=_env_bool("SST_ALLOW_HTTP_LOOPBACK", False),
            health_interval_ms=_env_int("SST_HEALTH_INTERVAL_MS", 15000),
            worker_threads=_env_int("SST_WORKER_THREADS", 2),
        )
        return config.validated()
