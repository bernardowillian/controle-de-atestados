"""Normalização e contratos públicos de contas (sem hashes de PIN)."""
from __future__ import annotations

import time

from app.backend.errors import invalid_request
from app.backend.security import validate_pin
from app.services.text_rules import normalize_name


def now_ts(now: float | None = None) -> float:
    return float(time.time() if now is None else now)


def validate_login(value) -> str:
    if not isinstance(value, str) or not value.isprintable():
        raise invalid_request("Informe um login válido.")
    normalized = normalize_name(value)
    if not 3 <= len(normalized) <= 80 or not normalized.isprintable():
        raise invalid_request("Informe um login de 3 a 80 caracteres.")
    return normalized


def validate_name(value) -> str:
    if not isinstance(value, str) or not value.isprintable():
        raise invalid_request("Informe um nome válido.")
    normalized = " ".join(normalize_name(value).split())
    if not 2 <= len(normalized) <= 120 or not normalized.isprintable():
        raise invalid_request("Informe um nome de 2 a 120 caracteres.")
    return normalized


def validate_new_pin(value) -> str:
    try:
        return validate_pin(value)
    except ValueError as exc:
        raise invalid_request("Informe um PIN de exatamente 6 dígitos numéricos.") from exc


def safe_user(row) -> dict:
    return {
        "id": row["id"],
        "nome": row["nome"],
        "login": row["login"],
        "ativo": bool(row["ativo"]),
        "trocar_pin": bool(row["trocar_pin"]),
        "criado_em": row["criado_em"],
        "atualizado_em": row["atualizado_em"],
    }
