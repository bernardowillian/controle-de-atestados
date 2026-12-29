"""Atestados, CAT e anexos. Texto de pesquisa vai no corpo, nunca na URL."""
import base64
import binascii
import hashlib
from typing import Annotated, Literal

from fastapi import APIRouter, Depends, Header, Path, Query, Request, Response
from fastapi.concurrency import run_in_threadpool
from starlette.requests import ClientDisconnect

from app.backend import records_service as service
from app.backend.errors import ApiError, invalid_request
from app.backend.routes.catalogs import Config, Key, RecordId, User, _reply
from app.backend.schemas import (
    AtestadoDeleteRequest, AtestadoRequest, AtestadoSearchRequest, AtestadoUpdateRequest,
    CatRequest, CatSearchRequest, CatUpdateRequest,
)
from app.services.anexo_rules import MAX_FILE, check_file, check_name

router = APIRouter(tags=["registros"])
AttachmentId = Annotated[int, Path(ge=1, le=2**62)]


@router.get("/atestados")
def list_atestados(settings: Config, session: User) -> dict:
    return service.list_atestados(settings, session)


@router.post("/atestados/pesquisa")
def search_atestados(payload: AtestadoSearchRequest, settings: Config, session: User) -> dict:
    return service.list_atestados(settings, session, payload.model_dump())


@router.post("/atestados", status_code=201)
def create_atestado(payload: AtestadoRequest, response: Response, key: Key,
                    settings: Config, session: User) -> dict:
    return _reply(response, service.save_atestado(settings, session, payload.model_dump(), key))


@router.get("/atestados/{record_id}")
def atestado_detail(record_id: RecordId, settings: Config, session: User) -> dict:
    return service.detail(settings, session, "atestados", record_id)


@router.put("/atestados/{record_id}")
def update_atestado(record_id: RecordId, payload: AtestadoUpdateRequest, response: Response,
                    key: Key, settings: Config, session: User) -> dict:
    return _reply(response, service.save_atestado(
        settings, session, payload.model_dump(), key, record_id))


@router.delete("/atestados/{record_id}")
def delete_atestado(record_id: RecordId, payload: AtestadoDeleteRequest, response: Response,
                    key: Key, settings: Config, session: User) -> dict:
    return _reply(response, service.delete_atestado(
        settings, session, record_id, payload.model_dump(), key))


@router.get("/cats")
def list_cats(settings: Config, session: User) -> dict:
    return service.list_cats(settings, session)


@router.post("/cats/pesquisa")
def search_cats(payload: CatSearchRequest, settings: Config, session: User) -> dict:
    return service.list_cats(settings, session, payload.model_dump())


@router.get("/cats/atestados-vinculaveis")
def cat_targets(settings: Config, session: User) -> dict:
    return service.cat_targets(settings, session)


@router.post("/cats", status_code=201)
def create_cat(payload: CatRequest, response: Response, key: Key,
               settings: Config, session: User) -> dict:
    return _reply(response, service.save_cat(settings, session, payload.model_dump(), key))


@router.get("/cats/{record_id}")
def cat_detail(record_id: RecordId, settings: Config, session: User) -> dict:
    return service.detail(settings, session, "cats", record_id)


@router.put("/cats/{record_id}")
def update_cat(record_id: RecordId, payload: CatUpdateRequest, response: Response, key: Key,
               settings: Config, session: User) -> dict:
    return _reply(response, service.save_cat(
        settings, session, payload.model_dump(), key, record_id))


def _decode_name(value: str) -> str:
    # O nome viaja em cabeçalho codificado: não aparece em URL nem em log de acesso.
    try:
        return base64.urlsafe_b64decode(value.encode("ascii")).decode("utf-8")
    except (UnicodeError, binascii.Error, ValueError):
        raise invalid_request("Nome de arquivo inválido.") from None


async def _read_file(request: Request) -> bytes:
    """Lê o corpo somente depois da autenticação, interrompendo ao passar do limite."""
    declared = request.headers.get("content-length", "")
    if not declared.isdigit():
        raise invalid_request("Informe o tamanho do arquivo.")
    data = bytearray()
    try:
        async for chunk in request.stream():
            data.extend(chunk)
            if len(data) > MAX_FILE:
                raise ApiError(413, "requisicao_muito_grande",
                               "O arquivo deve ter até 10 MiB.")
    except ClientDisconnect:
        raise invalid_request("Envio interrompido.") from None
    if len(data) != int(declared):
        raise invalid_request("Envio incompleto.")
    return bytes(data)


def _attachment_routes(resource: str):
    @router.get(f"/{resource}/{{record_id}}/anexos")
    def list_items(record_id: RecordId, settings: Config, session: User) -> dict:
        return service.list_attachments(settings, session, resource, record_id)

    @router.post(f"/{resource}/{{record_id}}/anexos", status_code=201)
    async def upload(record_id: RecordId, request: Request, response: Response, key: Key,
                     settings: Config, session: User,
                     name: Annotated[str, Header(alias="X-Arquivo-Nome", max_length=1500)],
                     digest: Annotated[str, Header(alias="X-Arquivo-SHA256", max_length=64)]) -> dict:
        filename = _decode_name(name)
        check_name(filename)
        data = await _read_file(request)
        if hashlib.sha256(data).hexdigest() != digest.lower():
            raise invalid_request("O arquivo recebido difere do enviado. Envie novamente.")

        def store():
            check_file(filename, data)
            return service.add_attachment(
                settings, session, resource, record_id, filename, data, key)

        return _reply(response, await run_in_threadpool(store))

    @router.get(f"/{resource}/{{record_id}}/anexos/{{attachment_id}}/conteudo")
    def content(record_id: RecordId, attachment_id: AttachmentId, settings: Config, session: User,
                finalidade: Literal["visualizar", "salvar"] = Query("salvar")):
        data = service.download(settings, session, resource, record_id, attachment_id, finalidade)
        return Response(data, media_type="application/octet-stream", headers={
            "Content-Disposition": "attachment",
            "X-Arquivo-SHA256": hashlib.sha256(data).hexdigest()})

    @router.delete(f"/{resource}/{{record_id}}/anexos/{{attachment_id}}")
    def remove(record_id: RecordId, attachment_id: AttachmentId, response: Response, key: Key,
               settings: Config, session: User) -> dict:
        return _reply(response, service.remove_attachment(
            settings, session, resource, record_id, attachment_id, key))


_attachment_routes("atestados")
_attachment_routes("cats")
