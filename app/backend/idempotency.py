"""Idempotência persistente para mutações intencionais da API.

Escopo: usuário autenticado + método + operação/recurso + chave enviada pelo
cliente. O conteúdo da requisição é identificado por HMAC-SHA256 com segredo
protegido do servidor; PINs, tokens e o corpo original nunca são persistidos.
"""
from __future__ import annotations

import hashlib
import hmac
import json
import os
import secrets
import threading
from pathlib import Path

from app.backend.errors import ApiError, invalid_request
from app.services.storage import private_file

KEY_MAX_LENGTH = 128
_SECRET_CACHE: dict[str, bytes] = {}
_SECRET_LOCK = threading.Lock()
_FORBIDDEN_RESPONSE_KEYS = {
    "token",
    "authorization",
    "pin",
    "pin_hash",
    "pin_salt",
    "senha",
}


def normalize_key(value) -> str:
    if not isinstance(value, str):
        raise invalid_request("Chave de idempotência inválida.")
    key = value.strip()
    if not 1 <= len(key) <= KEY_MAX_LENGTH or not key.isprintable() or " " in key:
        raise invalid_request("Chave de idempotência inválida.")
    return hashlib.sha256(key.encode("utf-8")).hexdigest()


def _secret_from_file(path: Path) -> bytes:
    key = str(path)
    cached = _SECRET_CACHE.get(key)
    if cached is not None:
        return cached
    with _SECRET_LOCK:
        cached = _SECRET_CACHE.get(key)
        if cached is not None:
            return cached
        path.parent.mkdir(parents=True, exist_ok=True, mode=0o700)
        # Publicar exclusivamente com modo privado. Não substituir um segredo
        # truncado por outro efêmero, pois o replay depende dele após reinício.
        try:
            fd = os.open(path, os.O_CREAT | os.O_EXCL | os.O_WRONLY, 0o600)
        except FileExistsError:
            pass
        else:
            with os.fdopen(fd, "wb") as stream:
                stream.write(secrets.token_bytes(32))
                stream.flush()
                os.fsync(stream.fileno())
        private_file(path)
        data = path.read_bytes()
        if len(data) != 32:
            raise ValueError("Segredo de idempotência inválido.")
        _SECRET_CACHE[key] = data
        return data


def _secret(config) -> bytes:
    configured = getattr(config, "idempotency_secret", None)
    if configured:
        if not isinstance(configured, str) or len(configured) < 16:
            raise ValueError(
                "SST_IDEMPOTENCY_SECRET deve ter ao menos 16 caracteres."
            )
        return hashlib.sha256(configured.encode("utf-8")).digest()
    path = Path(config.database_path).parent / "idempotencia.secret"
    return _secret_from_file(path)


def fingerprint(config, method: str, operation: str, payload) -> str:
    canonical = json.dumps(
        {
            "metodo": str(method).upper(),
            "operacao": str(operation),
            "conteudo": payload,
        },
        ensure_ascii=False,
        sort_keys=True,
        separators=(",", ":"),
        default=str,
    ).encode("utf-8")
    return hmac.new(_secret(config), canonical, hashlib.sha256).hexdigest()


def _validate_response(value) -> None:
    if isinstance(value, dict):
        for key, item in value.items():
            if str(key).lower() in _FORBIDDEN_RESPONSE_KEYS:
                raise ValueError("Resposta idempotente contém campo sensível.")
            _validate_response(item)
    elif isinstance(value, list):
        for item in value:
            _validate_response(item)


def cleanup(db, config, now: float) -> None:
    db.execute("DELETE FROM idempotencia WHERE expira_em <= ?", (now,))


def lookup(
    db,
    config,
    *,
    user_id: int,
    method: str,
    operation: str,
    key: str,
    request_fingerprint: str,
    now: float,
):
    row = db.execute(
        """SELECT requisicao_hmac, status_http, resposta_json, expira_em
           FROM idempotencia
           WHERE usuario_id=? AND metodo=? AND operacao=? AND chave=?""",
        (int(user_id), str(method).upper(), operation, key),
    ).fetchone()
    if row is None:
        return None
    if float(row["expira_em"]) <= now:
        db.execute(
            """DELETE FROM idempotencia
               WHERE usuario_id=? AND metodo=? AND operacao=? AND chave=?""",
            (int(user_id), str(method).upper(), operation, key),
        )
        return None
    if not hmac.compare_digest(str(row["requisicao_hmac"]), request_fingerprint):
        raise ApiError(
            409,
            "chave_idempotencia_reutilizada",
            "Chave de idempotência reutilizada com conteúdo diferente.",
        )
    data = json.loads(row["resposta_json"])
    return int(row["status_http"]), data


def store(
    db,
    config,
    *,
    user_id: int,
    method: str,
    operation: str,
    key: str,
    request_fingerprint: str,
    status_http: int,
    response,
    now: float,
) -> None:
    _validate_response(response)
    serialized = json.dumps(
        response, ensure_ascii=False, sort_keys=True, separators=(",", ":")
    )
    cleanup(db, config, now)
    if db.execute("SELECT count(*) FROM idempotencia").fetchone()[0] >= config.idempotency_max_records:
        # A exceção reverte também a mutação e sua auditoria.
        raise ApiError(503, "idempotencia_cheia", "Serviço temporariamente ocupado.")
    db.execute(
        """INSERT INTO idempotencia(
               usuario_id, metodo, operacao, chave, requisicao_hmac,
               status_http, resposta_json, criado_em, expira_em)
           VALUES (?,?,?,?,?,?,?,?,?)""",
        (
            int(user_id),
            str(method).upper(),
            operation,
            key,
            request_fingerprint,
            int(status_http),
            serialized,
            now,
            now + float(config.idempotency_retention_seconds),
        ),
    )
