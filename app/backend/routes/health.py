"""Saúde do serviço, sem autenticação, sem gravações e sem detalhes internos.

`/health`: a API responde. `/health/ready`: banco e armazenamento também.
"""
import logging
import shutil
import sqlite3
from contextlib import closing
from pathlib import Path

from fastapi import APIRouter, Request
from fastapi.responses import JSONResponse

from app.compat import API_CONTRACT, SERVICE

router = APIRouter(tags=["servico"])
logger = logging.getLogger("controle_atestados.saude")
MIN_FREE_BYTES = 256 * 1024 * 1024
_OK = {"status": "ok", "servico": SERVICE, "versao_api": "v1", "contrato": API_CONTRACT}


def _body(request: Request) -> dict:
    """O rótulo do ambiente é o único dado de configuração exposto sem autenticação: o
    cliente precisa dele antes de enviar credenciais."""
    return {**_OK, "ambiente": request.app.state.settings.environment}


@router.get("/")
def api_root(request: Request) -> dict:
    return _body(request)


@router.get("/health")
def health(request: Request) -> dict:
    return _body(request)


def problem(settings) -> str | None:
    """Motivo (apenas para o log) de o serviço não estar pronto para operar."""
    database = Path(settings.database_path)
    try:
        if settings.storage_marker is not None and not settings.storage_marker.is_file():
            return "marcador_de_armazenamento_ausente"
        if not database.is_file():
            return "banco_ausente"
        # mode=rw não cria o arquivo; a consulta não grava nada.
        with closing(sqlite3.connect(database.absolute().as_uri() + "?mode=rw",
                                     uri=True, timeout=2)) as db:
            db.execute("SELECT 1 FROM usuarios LIMIT 1").fetchone()
        if shutil.disk_usage(database.parent).free < MIN_FREE_BYTES:
            return "pouco_espaco"
    except (sqlite3.Error, OSError) as exc:
        return type(exc).__name__
    return None


@router.get("/health/ready")
def ready(request: Request):
    reason = problem(request.app.state.settings)
    if reason is None:
        return _body(request)
    logger.warning("nao_pronto | %s", reason)
    return JSONResponse(status_code=503, content={**_body(request), "status": "indisponivel"})
