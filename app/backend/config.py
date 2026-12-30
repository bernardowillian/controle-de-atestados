"""Configuração explícita do backend por variáveis de ambiente."""
from __future__ import annotations

import ipaddress
import os
from dataclasses import dataclass, field
from pathlib import Path


def _env_int(name: str, default: int, minimum: int = 1) -> int:
    raw = os.environ.get(name)
    if raw is None or raw.strip() == "":
        return default
    try:
        value = int(raw)
    except ValueError as exc:
        raise ValueError(f"Configuração inválida em {name}.") from exc
    if value < minimum:
        raise ValueError(f"Configuração inválida em {name}.")
    return value


def _env_bool(name: str, default: bool = False) -> bool:
    raw = os.environ.get(name)
    if raw is None or raw.strip() == "":
        return default
    normalized = raw.strip().lower()
    if normalized in ("1", "true", "sim", "yes", "on"):
        return True
    if normalized in ("0", "false", "nao", "não", "no", "off"):
        return False
    raise ValueError(f"Configuração inválida em {name}.")


def _env_path(name: str, default: Path | None = None) -> Path | None:
    raw = os.environ.get(name)
    if raw is None or raw.strip() == "":
        return default
    return Path(raw).expanduser()


def _env_text(name: str, default: str) -> str:
    raw = os.environ.get(name)
    return raw.strip() if raw is not None and raw.strip() else default


def _env_float(name: str, default: float, minimum: float = 0.1) -> float:
    raw = os.environ.get(name)
    if raw is None or raw.strip() == "":
        return default
    try:
        value = float(raw)
    except ValueError as exc:
        raise ValueError(f"Configuração inválida em {name}.") from exc
    if value < minimum:
        raise ValueError(f"Configuração inválida em {name}.")
    return value


def _env_list(name: str, default: tuple[str, ...]) -> tuple[str, ...]:
    raw = os.environ.get(name)
    if raw is None or raw.strip() == "":
        return default
    items = tuple(part.strip() for part in raw.split(",") if part.strip())
    if not items:
        raise ValueError(f"Configuração inválida em {name}.")
    return items


@dataclass(frozen=True)
class Settings:
    """Valores efetivos do backend (desenvolvimento, homologação e produção)."""

    database_path: Path = Path("data/v2-dev/controle.db")
    host: str = "127.0.0.1"
    port: int = 8002
    session_absolute_seconds: int = 8 * 60 * 60
    session_inactivity_seconds: int = 30 * 60
    lockout_max_failures_account_origin: int = 5
    lockout_max_failures_account: int = 10
    lockout_max_failures_origin: int = 20
    lockout_base_seconds: int = 30
    lockout_max_seconds: int = 900
    lockout_retention_seconds: int = 24 * 60 * 60
    lockout_max_records: int = 20000
    trust_proxy_headers: bool = False
    trusted_proxies: tuple[str, ...] = ("127.0.0.1", "::1", "localhost")
    crypto_max_concurrency: int = 2
    crypto_wait_seconds: float = 3.0
    session_touch_interval_seconds: float = 5.0
    idempotency_retention_seconds: int = 24 * 60 * 60
    idempotency_max_records: int = 20000
    idempotency_secret: str | None = field(default=None, repr=False)
    # Importação do CID pela tela: desligada até a administração técnica habilitar.
    cid_import_enabled: bool = False
    tls_certfile: Path | None = None
    tls_keyfile: Path | None = None
    log_level: str = "INFO"
    environment: str = "desenvolvimento"
    # Produção: o banco precisa existir (provisionamento é um comando à parte) e,
    # quando informado, o marcador do disco precisa estar presente.
    require_existing_database: bool = False
    storage_marker: Path | None = None
    backup_public_key: Path | None = None
    backup_tmp_dir: Path | None = None
    backup_ttl_seconds: int = 10 * 60

    def validated(self) -> "Settings":
        if self.session_absolute_seconds < 60:
            raise ValueError("Sessão absoluta mínima de 60 segundos.")
        if self.session_inactivity_seconds < 30:
            raise ValueError("Inatividade mínima de 30 segundos.")
        if self.session_inactivity_seconds > self.session_absolute_seconds:
            raise ValueError("Inatividade não pode exceder a expiração absoluta.")
        for name in (
            "lockout_max_failures_account_origin",
            "lockout_max_failures_account",
            "lockout_max_failures_origin",
            "lockout_base_seconds",
            "lockout_max_seconds",
            "lockout_retention_seconds",
            "lockout_max_records",
            "crypto_max_concurrency",
            "idempotency_retention_seconds",
            "idempotency_max_records",
        ):
            if getattr(self, name) < 1:
                raise ValueError(f"Configuração inválida: {name}.")
        if self.idempotency_secret is not None and len(self.idempotency_secret) < 16:
            raise ValueError("Segredo de idempotência muito curto.")
        if self.crypto_max_concurrency > 16:
            raise ValueError("Concorrência máxima de criptografia inválida.")
        if self.crypto_wait_seconds < 0.1:
            raise ValueError("Espera máxima para criptografia inválida.")
        if self.session_touch_interval_seconds < 0.0:
            raise ValueError("Intervalo de atualização de sessão inválido.")
        if not isinstance(self.trusted_proxies, tuple) or not self.trusted_proxies:
            raise ValueError("Lista de proxies confiáveis inválida.")
        for entry in self.trusted_proxies:
            raw = str(entry or "").strip()
            if not raw:
                raise ValueError("Lista de proxies confiáveis inválida.")
            if raw.lower() == "localhost":
                continue
            try:
                ipaddress.ip_network(raw, strict=False)
            except ValueError as exc:
                raise ValueError(
                    "Proxy confiável deve ser IP, CIDR ou localhost."
                ) from exc
        if self.lockout_max_seconds < self.lockout_base_seconds:
            raise ValueError("Bloqueio máximo menor que o bloqueio base.")
        if (self.tls_certfile is None) != (self.tls_keyfile is None):
            raise ValueError("Informe certificado e chave TLS em conjunto.")
        if self.environment not in ("desenvolvimento", "homologacao", "producao"):
            raise ValueError("Ambiente inválido (desenvolvimento, homologacao ou producao).")
        if self.backup_ttl_seconds < 1:
            raise ValueError("Configuração inválida: backup_ttl_seconds.")
        if self.port < 1 or self.port > 65535:
            raise ValueError("Porta inválida.")
        return self

    @classmethod
    def from_env(cls) -> "Settings":
        settings = cls(
            database_path=_env_path("SST_DATABASE_PATH", Path("data/v2-dev/controle.db")),
            host=_env_text("SST_HOST", "127.0.0.1"),
            port=_env_int("SST_PORT", 8002),
            session_absolute_seconds=_env_int("SST_SESSION_ABSOLUTE_SECONDS", 8 * 60 * 60),
            session_inactivity_seconds=_env_int("SST_SESSION_INACTIVITY_SECONDS", 30 * 60),
            lockout_max_failures_account_origin=_env_int(
                "SST_LOCKOUT_ACCOUNT_ORIGIN_LIMIT", 5),
            lockout_max_failures_account=_env_int("SST_LOCKOUT_ACCOUNT_LIMIT", 10),
            lockout_max_failures_origin=_env_int("SST_LOCKOUT_ORIGIN_LIMIT", 20),
            lockout_base_seconds=_env_int("SST_LOCKOUT_BASE_SECONDS", 30),
            lockout_max_seconds=_env_int("SST_LOCKOUT_MAX_SECONDS", 900),
            lockout_retention_seconds=_env_int(
                "SST_LOCKOUT_RETENTION_SECONDS", 24 * 60 * 60),
            lockout_max_records=_env_int("SST_LOCKOUT_MAX_RECORDS", 20000),
            trust_proxy_headers=_env_bool("SST_TRUST_PROXY_HEADERS", False),
            trusted_proxies=_env_list(
                "SST_TRUSTED_PROXIES",
                ("127.0.0.1", "::1", "localhost"),
            ),
            crypto_max_concurrency=_env_int("SST_CRYPTO_MAX_CONCURRENCY", 2),
            crypto_wait_seconds=_env_float("SST_CRYPTO_WAIT_SECONDS", 3.0),
            session_touch_interval_seconds=_env_float(
                "SST_SESSION_TOUCH_INTERVAL_SECONDS", 5.0, minimum=0.0
            ),
            idempotency_retention_seconds=_env_int(
                "SST_IDEMPOTENCY_RETENTION_SECONDS", 24 * 60 * 60
            ),
            idempotency_max_records=_env_int("SST_IDEMPOTENCY_MAX_RECORDS", 20000),
            idempotency_secret=(
                os.environ.get("SST_IDEMPOTENCY_SECRET") or None
            ),
            cid_import_enabled=_env_bool("SST_CID_IMPORT_ENABLED", False),
            tls_certfile=_env_path("SST_TLS_CERTFILE"),
            tls_keyfile=_env_path("SST_TLS_KEYFILE"),
            log_level=_env_text("SST_LOG_LEVEL", "INFO").upper(),
            environment=_env_text("SST_ENVIRONMENT", "desenvolvimento").lower(),
            require_existing_database=_env_bool("SST_REQUIRE_EXISTING_DATABASE", False),
            storage_marker=_env_path("SST_STORAGE_MARKER"),
            backup_public_key=_env_path("SST_BACKUP_PUBLIC_KEY"),
            backup_tmp_dir=_env_path("SST_BACKUP_TMP_DIR"),
            backup_ttl_seconds=_env_int("SST_BACKUP_TTL_SECONDS", 10 * 60),
        )
        return settings.validated()
