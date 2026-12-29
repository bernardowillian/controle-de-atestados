"""Unidades, cargos, médicos, funcionários, CID, importação e revisão."""
import re
from typing import Annotated, Literal

from fastapi import APIRouter, Depends, Header, Path, Query, Response

from app.backend import catalog_service, import_service
from app.backend.auth_service import Authenticated
from app.backend.config import Settings
from app.backend.dependencies import get_settings, passive_user, ready_user
from app.backend.errors import invalid_request
from app.services.gestao import today_operational
from app.backend.schemas import (
    CatalogRequest, CatalogUpdateRequest, CidImportConfirmRequest, CidImportRequest,
    DoctorRequest, DoctorUpdateRequest,
    EmployeeRequest, EmployeeSearchRequest, EmployeeUpdateRequest, ImportConfirmRequest, ImportRequest,
    ManualCidRequest, VersionRequest,
)

router = APIRouter(tags=["cadastros"])

RecordId = Annotated[int, Path(ge=1, le=2**62)]
# Obrigatória em todas as mutações destes módulos.
Key = Annotated[str, Header(alias="Idempotency-Key")]
Config = Annotated[Settings, Depends(get_settings)]
User = Annotated[Authenticated, Depends(ready_user)]


def _reply(response: Response, outcome):
    response.status_code, body = outcome
    return body


def _catalog_routes(kind: str, create_model, update_model):
    @router.get(f"/{kind}")
    def list_items(settings: Config, session: User) -> dict:
        return catalog_service.list_catalog(settings, session, kind)

    @router.post(f"/{kind}", status_code=201)
    def create_item(payload: create_model, response: Response, key: Key,
                    settings: Config, session: User) -> dict:
        return _reply(response, catalog_service.save_catalog(
            settings, session, kind, payload.model_dump(), key))

    @router.put(f"/{kind}/{{record_id}}")
    def update_item(record_id: RecordId, payload: update_model, response: Response, key: Key,
                    settings: Config, session: User) -> dict:
        return _reply(response, catalog_service.save_catalog(
            settings, session, kind, payload.model_dump(), key, record_id))

    @router.delete(f"/{kind}/{{record_id}}")
    def delete_item(record_id: RecordId, payload: VersionRequest, response: Response, key: Key,
                    settings: Config, session: User) -> dict:
        return _reply(response, catalog_service.delete_catalog(
            settings, session, kind, record_id, payload.versao, key))


_catalog_routes("unidades", CatalogRequest, CatalogUpdateRequest)
_catalog_routes("cargos", CatalogRequest, CatalogUpdateRequest)
_catalog_routes("medicos", DoctorRequest, DoctorUpdateRequest)


@router.get("/revisao")
def revision(settings: Config, session: Annotated[Authenticated, Depends(passive_user)]) -> dict:
    # A data operacional permite ao painel perceber a virada do dia.
    return {"revisao": catalog_service.revision(settings, session),
            "hoje": today_operational().isoformat()}


@router.get("/funcionarios")
def list_employees(
    settings: Config,
    session: User,
    unidade_id: Annotated[int | None, Query(ge=1, le=2**62)] = None,
    cargo_id: Annotated[int | None, Query(ge=1, le=2**62)] = None,
    situacao: Literal["ativo", "inativo"] | None = None,
    busca: Annotated[str, Query(max_length=200)] = "",
) -> dict:
    if re.fullmatch(r"(?=(?:\D*\d){3})[0-9.\-\s]+", busca):
        # Sequência numérica pode ser um CPF: não deve trafegar na URL.
        raise invalid_request("Pesquise números pelo endpoint funcionarios/pesquisa.")
    return catalog_service.list_employees(
        settings, session, unit_id=unidade_id, role_id=cargo_id, status=situacao, query=busca)


@router.post("/funcionarios/pesquisa")
def search_employees(payload: EmployeeSearchRequest, settings: Config, session: User) -> dict:
    return catalog_service.list_employees(
        settings, session, unit_id=payload.unidade_id, role_id=payload.cargo_id,
        status=payload.situacao, query=payload.busca)


@router.post("/funcionarios/import/previa")
def import_preview(payload: ImportRequest, settings: Config, session: User) -> dict:
    return import_service.preview(settings, session, payload.model_dump())


@router.post("/funcionarios/import")
def import_apply(payload: ImportConfirmRequest, response: Response, key: Key,
                 settings: Config, session: User) -> dict:
    return _reply(response, import_service.apply(settings, session, payload.model_dump(), key))


@router.post("/funcionarios", status_code=201)
def create_employee(payload: EmployeeRequest, response: Response, key: Key,
                    settings: Config, session: User) -> dict:
    return _reply(response, catalog_service.save_employee(
        settings, session, payload.model_dump(), key))


@router.put("/funcionarios/{record_id}")
def update_employee(record_id: RecordId, payload: EmployeeUpdateRequest, response: Response,
                    key: Key, settings: Config, session: User) -> dict:
    return _reply(response, catalog_service.save_employee(
        settings, session, payload.model_dump(), key, record_id))


@router.delete("/funcionarios/{record_id}")
def delete_employee(record_id: RecordId, payload: VersionRequest, response: Response, key: Key,
                    settings: Config, session: User) -> dict:
    return _reply(response, catalog_service.delete_employee(
        settings, session, record_id, payload.versao, key))


@router.get("/funcionarios/{record_id}/dependencias")
def employee_dependencies(record_id: RecordId, settings: Config, session: User) -> dict:
    return catalog_service.dependencies(settings, session, record_id)


@router.get("/cid/search")
def search_cid(
    settings: Config,
    session: User,
    q: Annotated[str, Query(max_length=200)] = "",
    origem: Literal["", "importado", "manual"] = "",
    limit: Annotated[int, Query(ge=1, le=200)] = 200,
) -> dict:
    return catalog_service.search_cid(settings, session, q, origem, limit)


@router.post("/cid/manual", status_code=201)
def manual_cid(payload: ManualCidRequest, response: Response, key: Key,
               settings: Config, session: User) -> dict:
    return _reply(response, catalog_service.add_manual_cid(
        settings, session, payload.model_dump(), key))


@router.get("/cid/status")
def cid_status(settings: Config, session: User) -> dict:
    return catalog_service.cid_status(settings, session)


@router.post("/cid/import/previa")
def cid_import_preview(payload: CidImportRequest, settings: Config, session: User) -> dict:
    return catalog_service.preview_cid_import(settings, session, payload.model_dump())


@router.post("/cid/import")
def cid_import(payload: CidImportConfirmRequest, response: Response, key: Key,
               settings: Config, session: User) -> dict:
    return _reply(response, catalog_service.apply_cid_import(
        settings, session, payload.model_dump(), key))
