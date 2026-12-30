"""Backups, preferências e informações do sistema."""
from typing import Annotated

from fastapi import APIRouter, Depends, Header, Path, Query, Request
from fastapi.responses import StreamingResponse

from app import __version__
from app.backend import preference_service
from app.backend.auth_service import get_session
from app.backend.dependencies import _bearer_token
from app.backend.routes.catalogs import Config, Key, User
from app.backend.routes.management import Viewer
from app.backend.schemas import BackupConfirmRequest, PreferencesRequest
from app.services import operational_time

router = APIRouter(tags=["sistema"])

Operation = Annotated[str, Path(pattern="^[0-9a-f]{32}$")]


def _manager(request: Request):
    return request.app.state.backups


@router.get("/sistema")
def system_info(settings: Config, session: User) -> dict:
    """Somente o que a tela "Sobre o sistema" exibe; nada de caminhos ou segredos."""
    return {"versao": __version__, "versao_api": "v1", "ambiente": settings.environment,
            "fuso": operational_time.ZONE_NAME}


@router.get("/preferencias")
def get_preferences(settings: Config, session: User) -> dict:
    return preference_service.get(settings, session)


@router.put("/preferencias")
def save_preferences(payload: PreferencesRequest, settings: Config, session: User) -> dict:
    return preference_service.save(settings, session, payload.model_dump())


@router.get("/backups")
def backup_history(request: Request, session: Viewer,
                   pagina: int = Query(default=1, ge=1, le=100000)) -> dict:
    return _manager(request).history(session, pagina)


@router.post("/backups", status_code=202)
def request_backup(request: Request, key: Key, session: User) -> dict:
    return _manager(request).request(session, key)


@router.get("/backups/{operacao}")
def backup_status(operacao: Operation, request: Request, session: User) -> dict:
    return _manager(request).status(session, operacao)


@router.get("/backups/{operacao}/conteudo")
def backup_content(operacao: Operation, request: Request, settings: Config, session: User,
                   authorization: str | None = Header(default=None)):
    token = _bearer_token(authorization)
    row, blocks = _manager(request).content(
        session, operacao, lambda: get_session(settings, token, touch=False))
    return StreamingResponse(blocks, media_type="application/octet-stream", headers={
        "Content-Disposition": "attachment",
        "Content-Length": str(row["tamanho"]),
        "X-Arquivo-SHA256": row["sha256"]})


@router.post("/backups/{operacao}/cancelar")
def cancel_backup(operacao: Operation, request: Request, session: User) -> dict:
    return _manager(request).cancel(session, operacao)


@router.post("/backups/{operacao}/confirmar")
def confirm_backup(operacao: Operation, payload: BackupConfirmRequest, request: Request,
                   session: User) -> dict:
    return _manager(request).confirm(session, operacao, payload.sha256, payload.tamanho)
