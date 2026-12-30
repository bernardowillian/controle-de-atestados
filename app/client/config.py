"""Configuração explícita do cliente desktop."""
from __future__ import annotations

import json
import os
import ssl
import sys
from dataclasses import dataclass
from pathlib import Path
from urllib.parse import urlsplit

from app.client.errors import ClientConfigError
from app.compat import ENVIRONMENTS
from app.paths import build_info, client_root

LOOPBACK_HOSTS = {"127.0.0.1", "localhost", "::1"}
CONFIG_NAME = "cliente.json"
CONFIG_FORMAT = 1
MAX_CONFIG_BYTES = 16 * 1024
_FILE_KEYS = {"formato", "ambiente", "servidor_url", "certificado_ca"}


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


def _check_ca(bundle: Path) -> None:
    """Só certificado público: recusa chave privada e arquivo que o TLS não aceite."""
    if not bundle.is_file():
        raise ClientConfigError("Arquivo de certificado CA não encontrado.")
    try:
        if b"PRIVATE KEY" in bundle.read_bytes():
            raise ClientConfigError(
                "O arquivo de CA contém uma chave privada. Use somente o certificado público.")
        ssl.create_default_context(cafile=str(bundle))
    except (OSError, ssl.SSLError) as exc:
        raise ClientConfigError("Arquivo de certificado CA inválido.") from exc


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
    # Ambiente exigido do servidor. None só existe fora do pacote (desenvolvimento).
    ambiente: str | None = None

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
        if self.ambiente is not None and self.ambiente not in ENVIRONMENTS:
            raise ClientConfigError("Ambiente inválido na configuração.")
        if self.ca_bundle is not None:
            _check_ca(Path(self.ca_bundle))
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
            ambiente=os.environ.get("SST_CLIENT_ENVIRONMENT", "").strip().lower() or None,
        )
        return config.validated()

    @classmethod
    def from_file(cls, path: Path, *, required_environment: str | None = None,
                  require_ca: bool = False) -> "ClientConfig":
        """Lê `cliente.json`. Não há campo para PIN, token ou chave, e campos extras são
        recusados. `certificado_ca` relativo é resolvido ao lado do próprio arquivo."""
        path = Path(path)
        try:
            with open(path, "rb") as stream:
                raw = stream.read(MAX_CONFIG_BYTES + 1)
        except FileNotFoundError as exc:
            raise ClientConfigError(f"Configuração de conexão não encontrada: {path}") from exc
        except OSError as exc:
            raise ClientConfigError(f"Não foi possível ler a configuração: {path}") from exc
        try:
            if len(raw) > MAX_CONFIG_BYTES:
                raise ValueError
            data = json.loads(raw.decode("utf-8-sig"))
            if not isinstance(data, dict):
                raise ValueError
        except ValueError as exc:
            raise ClientConfigError(f"Configuração de conexão inválida: {path}") from exc
        if data.get("formato") != CONFIG_FORMAT:
            raise ClientConfigError(
                f"Formato de configuração incompatível com esta versão do aplicativo: {path}")
        if set(data) - _FILE_KEYS:
            raise ClientConfigError(f"Há campos não reconhecidos na configuração: {path}")
        environment, url = data.get("ambiente"), data.get("servidor_url")
        ca = data.get("certificado_ca")
        if environment not in ENVIRONMENTS or not isinstance(url, str) or not (
                ca is None or isinstance(ca, str) and ca.strip()):
            raise ClientConfigError(f"Configuração de conexão incompleta: {path}")
        if required_environment and environment != required_environment:
            raise ClientConfigError(
                f"Esta instalação é de {required_environment}, mas a configuração é de "
                f"{environment}: {path}")
        if require_ca and ca is None:
            raise ClientConfigError(f"Falta o certificado público da CA na configuração: {path}")
        bundle = None
        if ca is not None:
            bundle = Path(ca).expanduser()
            if not bundle.is_absolute():
                bundle = path.parent / bundle
        return cls(server_url=url.strip(), ca_bundle=bundle, ambiente=environment).validated()

    @classmethod
    def load(cls) -> "ClientConfig":
        """Cliente instalado: arquivo técnico do usuário ou o distribuído com o aplicativo,
        sem variáveis de ambiente. No código-fonte: `SST_CLIENT_CONFIG` ou as variáveis."""
        info = build_info()
        if info is None:
            if getattr(sys, "frozen", False):
                raise ClientConfigError("Pacote sem identificação de ambiente. Reinstale.")
            chosen = os.environ.get("SST_CLIENT_CONFIG", "").strip()
            return cls.from_file(Path(chosen).expanduser()) if chosen else cls.from_env()
        environment = info["ambiente"]
        override = client_root(environment) / CONFIG_NAME
        path = override if override.exists() else (
            Path(sys.executable).parent / "config" / CONFIG_NAME)
        return cls.from_file(path, required_environment=environment,
                             require_ca=environment != "desenvolvimento")
