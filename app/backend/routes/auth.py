from datetime import datetime, timezone

from fastapi import APIRouter, Depends, Request

from app.backend import auth_service, preference_service
from app.backend.auth_service import Authenticated
from app.backend.config import Settings
from app.backend.dependencies import authenticated, get_origin, get_settings
from app.backend.schemas import ChangePinRequest, LoginRequest

router = APIRouter(prefix="/auth", tags=["autenticacao"])


def _iso(timestamp: float) -> str:
    return datetime.fromtimestamp(timestamp, tz=timezone.utc).isoformat()


@router.post("/login")
def login(
    payload: LoginRequest,
    request: Request,
    settings: Settings = Depends(get_settings),
    origin: str = Depends(get_origin),
) -> dict:
    result = auth_service.login(
        settings, payload.username, payload.pin, origin=origin
    )
    return {
        "token": result.token,
        "id_usuario": result.user["id"],
        "usuario": result.user["login"],
        "nome": result.user["nome"],
        "trocar_pin": result.user["trocar_pin"],
        "expira_em": _iso(result.expira_absoluta_em),
        "expira_inatividade_em": _iso(result.expira_inatividade_em),
        "preferencias": preference_service.for_login(settings, result.user["id"]),
    }


@router.post("/logout")
def logout(
    request: Request,
    settings: Settings = Depends(get_settings),
    session: Authenticated = Depends(authenticated),
) -> dict:
    auth_service.logout(settings, session)
    request.app.state.backups.cancel_for_session(session)
    return {"status": "ok"}


@router.get("/me")
def me(
    session: Authenticated = Depends(authenticated),
) -> dict:
    user = session.user
    return {
        "id_usuario": user["id"],
        "nome": user["nome"],
        "usuario": user["login"],
        "ativo": user["ativo"],
        "trocar_pin": user["trocar_pin"],
        "criado_em": user["criado_em"],
        "atualizado_em": user["atualizado_em"],
        "sessao": {
            "id": session.session_id,
            "expira_em": _iso(session.expira_absoluta_em),
            "expira_inatividade_em": _iso(session.expira_inatividade_em),
        },
    }


@router.post("/change-pin")
def change_pin(
    payload: ChangePinRequest,
    settings: Settings = Depends(get_settings),
    session: Authenticated = Depends(authenticated),
    origin: str = Depends(get_origin),
) -> dict:
    auth_service.change_own_pin(
        settings,
        session,
        payload.pin_atual,
        payload.novo_pin,
        origin=origin,
    )
    return {"status": "ok", "trocar_pin": False}
