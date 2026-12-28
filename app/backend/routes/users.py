from fastapi import APIRouter, Depends, Header

from app.backend import user_service
from app.backend.auth_service import Authenticated
from app.backend.config import Settings
from app.backend.dependencies import get_origin, get_settings, ready_user
from app.backend.schemas import (
    CreateUserRequest,
    DeactivateUserRequest,
    ResetPinRequest,
    UpdateUserRequest,
)

router = APIRouter(prefix="/users", tags=["usuarios"])


@router.get("")
def list_users(
    settings: Settings = Depends(get_settings),
    session: Authenticated = Depends(ready_user),
) -> dict:
    return {"usuarios": user_service.list_users(settings, session)}


@router.post("", status_code=201)
def create_user(
    payload: CreateUserRequest,
    settings: Settings = Depends(get_settings),
    session: Authenticated = Depends(ready_user),
    origin: str = Depends(get_origin),
    idempotency_key: str | None = Header(default=None, alias="Idempotency-Key"),
) -> dict:
    user = user_service.create_user(
        settings,
        payload.nome,
        payload.login,
        payload.pin,
        session,
        payload.confirmacao_pin,
        origin=origin,
        idempotency_key=idempotency_key,
    )
    return {"usuario": user}


@router.put("/{user_id}")
def update_user(
    user_id: int,
    payload: UpdateUserRequest,
    settings: Settings = Depends(get_settings),
    session: Authenticated = Depends(ready_user),
    origin: str = Depends(get_origin),
    idempotency_key: str | None = Header(default=None, alias="Idempotency-Key"),
) -> dict:
    user = user_service.update_user(
        settings,
        user_id,
        session,
        nome=payload.nome,
        login=payload.login,
        ativo=payload.ativo,
        confirmacao_pin=payload.confirmacao_pin,
        origin=origin,
        idempotency_key=idempotency_key,
    )
    return {"usuario": user}


@router.delete("/{user_id}")
def deactivate_user(
    user_id: int,
    payload: DeactivateUserRequest,
    settings: Settings = Depends(get_settings),
    session: Authenticated = Depends(ready_user),
    origin: str = Depends(get_origin),
    idempotency_key: str | None = Header(default=None, alias="Idempotency-Key"),
) -> dict:
    user = user_service.deactivate_user(
        settings,
        user_id,
        session,
        payload.confirmacao_pin,
        origin=origin,
        idempotency_key=idempotency_key,
    )
    return {"usuario": user}


@router.post("/{user_id}/reset-pin")
def reset_pin(
    user_id: int,
    payload: ResetPinRequest,
    settings: Settings = Depends(get_settings),
    session: Authenticated = Depends(ready_user),
    origin: str = Depends(get_origin),
    idempotency_key: str | None = Header(default=None, alias="Idempotency-Key"),
) -> dict:
    user = user_service.reset_pin(
        settings,
        user_id,
        payload.novo_pin,
        session,
        payload.confirmacao_pin,
        origin=origin,
        idempotency_key=idempotency_key,
    )
    return {"usuario": user}
