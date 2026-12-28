"""Dependências FastAPI: sessão autenticada, origem e contexto de auditoria."""
from __future__ import annotations

from collections.abc import AsyncIterator

from fastapi import Depends, Header, Request
from fastapi.concurrency import run_in_threadpool

from app.backend.audit import actor_label
from app.backend.auth_service import Authenticated, get_session
from app.backend.config import Settings
from app.backend.errors import pin_change_required, session_invalid
from app.services.session import actor
from app.backend.proxy import _normalize_ip, is_trusted_proxy


def get_settings(request: Request) -> Settings:
    return request.app.state.settings


def get_origin(
    request: Request, settings: Settings = Depends(get_settings)
) -> str:
    peer = request.client.host if request.client and request.client.host else ""
    if settings.trust_proxy_headers and is_trusted_proxy(settings, peer):
        values = request.headers.getlist("x-forwarded-for")
        forwarded = values[0] if len(values) == 1 else ""
        if forwarded and len(forwarded) <= 2048:
            entries = [part.strip() for part in forwarded.split(",")]
            if len(entries) <= 16 and all(entries):
                # Percorre da direita para a esquerda: o proxy confiável anexa
                # o cliente real; valores prepended pelo cliente são ignorados.
                for raw in reversed(entries):
                    normalized = _normalize_ip(raw)
                    if normalized is None:
                        break
                    if is_trusted_proxy(settings, normalized):
                        continue
                    return normalized
    return (peer or "desconhecido")[:128]


def _bearer_token(authorization: str | None) -> str:
    if not authorization:
        raise session_invalid()
    scheme, separator, token = authorization.partition(" ")
    if not separator or scheme.lower() != "bearer":
        raise session_invalid()
    token = token.strip()
    if not token or " " in token:
        raise session_invalid()
    return token


async def authenticated(
    authorization: str | None = Header(default=None),
    settings: Settings = Depends(get_settings),
) -> AsyncIterator[Authenticated]:
    token = _bearer_token(authorization)
    session = await run_in_threadpool(get_session, settings, token)
    context_token = actor.set(
        actor_label(session.user["id"], session.user["login"])
    )
    try:
        yield session
    finally:
        actor.reset(context_token)


def ready_user(
    session: Authenticated = Depends(authenticated),
) -> Authenticated:
    if session.user["trocar_pin"]:
        raise pin_change_required()
    return session


def passive_user(
    authorization: str | None = Header(default=None),
    settings: Settings = Depends(get_settings),
) -> Authenticated:
    """Sessão válida sem renovar a inatividade: para consultas periódicas automáticas."""
    session = get_session(settings, _bearer_token(authorization), touch=False)
    if session.user["trocar_pin"]:
        raise pin_change_required()
    return session
