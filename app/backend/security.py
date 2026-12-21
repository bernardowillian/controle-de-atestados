"""PIN (6 dígitos ASCII), hash scrypt e tokens opacos de sessão."""
from __future__ import annotations

import hashlib
import hmac
import secrets
import threading
from contextlib import contextmanager

from app.backend.errors import ApiError
from app.services.auth import hash_pin as _scrypt_hash

# Parâmetros aprovados/reaproveitados da v1.1.0: scrypt n=32768, r=8, p=1,
# maxmem=64 MiB, dklen=32, salt individual aleatório de 16 bytes.
SALT_BYTES = 16
TOKEN_BYTES = 32  # 256 bits de entropia; token_urlsafe gera 43 caracteres.

# Valores fixos usados apenas para igualar o custo de verificação quando a
# conta não existe (mitiga enumeração por tempo). Não correspondem a PIN algum.
_DUMMY_SALT = bytes.fromhex("6f1d5b0a3e6c497d8a2b1c4d5e6f7081")
_DUMMY_HASH = bytes.fromhex("00112233445566778899aabbccddeeff00112233445566778899aabbccddeeff")


def validate_pin(pin: str) -> str:
    if (not isinstance(pin, str) or len(pin) != 6 or not pin.isascii()
            or not all("0" <= char <= "9" for char in pin)):
        raise ValueError("Informe um PIN de exatamente 6 dígitos numéricos.")
    return pin


def new_salt() -> bytes:
    return secrets.token_bytes(SALT_BYTES)


def hash_pin(pin: str, salt: bytes) -> bytes:
    return _scrypt_hash(pin, salt)


def hash_pin_with_new_salt(pin: str) -> tuple[bytes, bytes]:
    salt = new_salt()
    return salt, hash_pin(pin, salt)


def verify_pin(pin: str, salt: bytes, digest: bytes) -> bool:
    candidate = pin if isinstance(pin, str) else ""
    if len(candidate) > 256:
        candidate = candidate[:256]
    computed = hash_pin(candidate, salt)
    return hmac.compare_digest(computed, digest)


def burn_dummy_verification(pin: str) -> None:
    candidate = pin if isinstance(pin, str) else ""
    if len(candidate) > 256:
        candidate = candidate[:256]
    computed = hash_pin(candidate, _DUMMY_SALT)
    hmac.compare_digest(computed, _DUMMY_HASH)


_LIMITERS: dict[int, threading.BoundedSemaphore] = {}
_LIMITERS_LOCK = threading.Lock()


def _limiter(limit: int) -> threading.BoundedSemaphore:
    with _LIMITERS_LOCK:
        semaphore = _LIMITERS.get(limit)
        if semaphore is None:
            semaphore = threading.BoundedSemaphore(limit)
            _LIMITERS[limit] = semaphore
        return semaphore


@contextmanager
def crypto_slot(config):
    """Limita o custo scrypt concorrente sem fila ilimitada.

    A espera é curta e limitada; saturação devolve 503 genérico, sem detalhes
    internos nem ampliação artificial de timeout.
    """
    semaphore = _limiter(int(config.crypto_max_concurrency))
    if not semaphore.acquire(timeout=float(config.crypto_wait_seconds)):
        raise ApiError(
            503,
            "servico_ocupado",
            "Serviço temporariamente ocupado. Tente novamente.",
            headers={"Retry-After": "1"},
        )
    try:
        yield
    finally:
        semaphore.release()


def hash_pin_guarded(config, pin: str, salt: bytes) -> bytes:
    with crypto_slot(config):
        return hash_pin(pin, salt)


def hash_pin_with_new_salt_guarded(config, pin: str) -> tuple[bytes, bytes]:
    salt = new_salt()
    with crypto_slot(config):
        return salt, hash_pin(pin, salt)


def verify_pin_guarded(config, pin: str, salt: bytes, digest: bytes) -> bool:
    with crypto_slot(config):
        return verify_pin(pin, salt, digest)


def burn_dummy_verification_guarded(config, pin: str) -> None:
    with crypto_slot(config):
        burn_dummy_verification(pin)


def generate_token() -> str:
    return secrets.token_urlsafe(TOKEN_BYTES)


def hash_token(token: str) -> str:
    return hashlib.sha256(token.encode("utf-8")).hexdigest()
