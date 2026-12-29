"""Visão Geral, relatórios e exportações. Filtros sempre no corpo, nunca na URL."""
import hashlib
from typing import Annotated

from fastapi import APIRouter, Depends, Header, Response

from app.backend import gestao_service as service
from app.backend.auth_service import Authenticated, get_session
from app.backend.dependencies import _bearer_token, get_settings, passive_user
from app.backend.errors import pin_change_required
from app.backend.routes.catalogs import Config, User
from app.backend.schemas import (CalendarRequest, ExportRequest, IndicatorRequest,
                                 OverviewRequest, ReportRequest)

router = APIRouter(tags=["gestao"])

XLSX = "application/vnd.openxmlformats-officedocument.spreadsheetml.sheet"


def management_user(
    authorization: str | None = Header(default=None),
    settings=Depends(get_settings),
    automatic: str | None = Header(default=None, alias="X-Consulta-Automatica"),
) -> Authenticated:
    """Como `ready_user`; a atualização automática do painel não renova a inatividade."""
    if automatic == "1":
        return passive_user(authorization, settings)
    session = get_session(settings, _bearer_token(authorization))
    if session.user["trocar_pin"]:
        raise pin_change_required()
    return session


Viewer = Annotated[Authenticated, Depends(management_user)]


@router.get("/gestao/opcoes")
def options(settings: Config, session: User) -> dict:
    return service.options(settings, session)


@router.post("/visao-geral")
def overview(payload: OverviewRequest, settings: Config, session: Viewer) -> dict:
    return service.overview(settings, session, payload.model_dump())


@router.post("/visao-geral/calendario")
def calendar(payload: CalendarRequest, settings: Config, session: Viewer) -> dict:
    return service.calendar(settings, session, payload.model_dump())


@router.post("/visao-geral/detalhes")
def detail(payload: IndicatorRequest, settings: Config, session: User) -> dict:
    return service.detail(settings, session, payload.model_dump())


@router.post("/relatorios")
def report(payload: ReportRequest, settings: Config, session: User) -> dict:
    return service.report(settings, session, payload.model_dump())


@router.post("/relatorios/exportar")
def export(payload: ExportRequest, settings: Config, session: User) -> Response:
    content, name = service.export(settings, session, payload.model_dump())
    return Response(content, media_type=XLSX if payload.formato == "xlsx" else "application/pdf",
                    headers={"Content-Disposition": f'attachment; filename="{name}"',
                             "X-Arquivo-SHA256": hashlib.sha256(content).hexdigest()})
