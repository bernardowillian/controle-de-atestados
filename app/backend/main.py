"""Aplicação FastAPI v2.0 — SQLite central acessado exclusivamente pelo backend."""
from __future__ import annotations

import logging
import sqlite3
import time
import uuid
from contextlib import asynccontextmanager

from fastapi import FastAPI, Request
from fastapi.exceptions import RequestValidationError
from fastapi.responses import JSONResponse
from starlette.exceptions import HTTPException as StarletteHTTPException

from app.backend import auth_service, idempotency
from app.backend.backup_service import BackupManager
from app.backend.config import Settings
from app.backend.errors import ApiError
from app.backend.routes import audit as audit_routes
from app.backend.routes import auth as auth_routes
from app.backend.routes import catalogs as catalog_routes
from app.backend.routes import health as health_routes
from app.backend.routes import management as management_routes
from app.backend.routes import records as record_routes
from app.backend.routes import system as system_routes
from app.backend.routes import users as user_routes
from app.backend.limits import BodyLimitMiddleware
from app.database.connection import connect, initialize, require_existing
from app.services.errors import RuleError

logger = logging.getLogger("controle_atestados.backend")


def _apply_common_headers(response, request_id: str) -> None:
    response.headers["X-Request-ID"] = request_id
    response.headers.setdefault("Cache-Control", "no-store")
    response.headers.setdefault("X-Content-Type-Options", "nosniff")
    response.headers.setdefault("Referrer-Policy", "no-referrer")


def check_storage(settings: Settings) -> None:
    """Em produção a inicialização normal nunca cria o banco nem os diretórios."""
    if settings.storage_marker is not None and not settings.storage_marker.is_file():
        logger.error("armazenamento_indisponivel")
        raise RuntimeError("Armazenamento esperado indisponível: marcador ausente.")
    require_existing(settings.database_path, settings.require_existing_database)
    if settings.require_existing_database and not settings.database_path.is_file():
        logger.error("banco_ausente")
        raise RuntimeError("Banco operacional ausente. O provisionamento é um passo explícito.")


def create_app(settings: Settings | None = None) -> FastAPI:
    effective = (settings or Settings.from_env()).validated()

    @asynccontextmanager
    async def lifespan(application: FastAPI):
        started = time.perf_counter()
        check_storage(effective)
        initialize(effective.database_path)
        with connect(effective.database_path) as db:
            db.execute("BEGIN IMMEDIATE")
            now = time.time()
            auth_service.cleanup_sessions(db, now)
            auth_service.cleanup_attempts(db, effective, now)
            idempotency.cleanup(db, effective, now)
        application.state.backups = BackupManager(effective)
        application.state.backups.startup()
        logger.info(
            "backend_iniciado | %.1fms",
            (time.perf_counter() - started) * 1000,
        )
        try:
            yield
        finally:
            application.state.backups.close()
            logger.info("backend_encerrado")

    app = FastAPI(
        title="Gaúcha Controle de Atestados API",
        version="2.0.0",
        docs_url=None,
        redoc_url=None,
        openapi_url=None,
        lifespan=lifespan,
    )
    app.state.settings = effective

    @app.middleware("http")
    async def request_middleware(request: Request, call_next):
        request_id = uuid.uuid4().hex
        started = time.perf_counter()
        try:
            response = await call_next(request)
        except Exception as exc:
            logger.error(
                "requisicao_falhou | %s %s | %s",
                request.method,
                getattr(request.scope.get("route"), "path", "<rota desconhecida>"),
                type(exc).__name__,
            )
            raise
        _apply_common_headers(response, request_id)
        logger.info(
            "requisicao | %s %s | status=%s | %.1fms | rid=%s",
            request.method,
            getattr(request.scope.get("route"), "path", "<rota desconhecida>"),
            response.status_code,
            (time.perf_counter() - started) * 1000,
            request_id,
        )
        return response

    @app.exception_handler(ApiError)
    async def api_error_handler(request: Request, exc: ApiError):
        response = JSONResponse(
            status_code=exc.status_code,
            content=exc.payload(),
            headers=exc.headers,
        )
        _apply_common_headers(response, uuid.uuid4().hex)
        return response

    @app.exception_handler(RuleError)
    async def rule_error_handler(request: Request, exc: RuleError):
        response = JSONResponse(
            status_code=exc.status,
            content=ApiError(exc.status, exc.code, str(exc), details=exc.details).payload(),
        )
        _apply_common_headers(response, uuid.uuid4().hex)
        return response

    @app.exception_handler(RequestValidationError)
    async def validation_error_handler(request: Request, exc: RequestValidationError):
        logger.info(
            "validacao_rejeitada | %s %s | erros=%d",
            request.method,
            getattr(request.scope.get("route"), "path", "<rota desconhecida>"),
            len(exc.errors()),
        )
        response = JSONResponse(
            status_code=400,
            content={
                "erro": {
                    "codigo": "requisicao_invalida",
                    "mensagem": "Dados da requisição inválidos.",
                }
            },
        )
        _apply_common_headers(response, uuid.uuid4().hex)
        return response

    @app.exception_handler(StarletteHTTPException)
    async def http_error_handler(request: Request, exc: StarletteHTTPException):
        if exc.status_code == 404:
            code, message = "nao_encontrado", "Recurso não encontrado."
        elif exc.status_code == 405:
            code, message = "metodo_nao_permitido", "Método não permitido."
        elif exc.status_code == 401:
            code, message = "sessao_invalida", "Sessão inválida ou expirada."
        else:
            code, message = "requisicao_invalida", "Não foi possível processar a requisição."
        response = JSONResponse(
            status_code=exc.status_code,
            content={"erro": {"codigo": code, "mensagem": message}},
        )
        _apply_common_headers(response, uuid.uuid4().hex)
        return response

    @app.exception_handler(sqlite3.OperationalError)
    async def sqlite_unavailable_handler(request: Request, exc: sqlite3.OperationalError):
        logger.warning(
            "banco_indisponivel | %s %s | %s",
            request.method,
            getattr(request.scope.get("route"), "path", "<rota desconhecida>"),
            type(exc).__name__,
        )
        response = JSONResponse(
            status_code=503,
            content={
                "erro": {
                    "codigo": "banco_indisponivel",
                    "mensagem": "Banco de dados temporariamente indisponível.",
                }
            },
            headers={"Retry-After": "1"},
        )
        _apply_common_headers(response, uuid.uuid4().hex)
        return response

    @app.exception_handler(sqlite3.DatabaseError)
    async def sqlite_database_error_handler(request: Request, exc: sqlite3.DatabaseError):
        logger.error(
            "banco_invalido | %s %s | %s",
            request.method,
            getattr(request.scope.get("route"), "path", "<rota desconhecida>"),
            type(exc).__name__,
        )
        response = JSONResponse(
            status_code=503,
            content={
                "erro": {
                    "codigo": "banco_indisponivel",
                    "mensagem": "Banco de dados temporariamente indisponível.",
                }
            },
            headers={"Retry-After": "1"},
        )
        _apply_common_headers(response, uuid.uuid4().hex)
        return response

    @app.exception_handler(Exception)
    async def unhandled_error_handler(request: Request, exc: Exception):
        logger.error(
            "erro_interno | %s %s | %s",
            request.method,
            getattr(request.scope.get("route"), "path", "<rota desconhecida>"),
            type(exc).__name__,
        )
        response = JSONResponse(
            status_code=500,
            content={
                "erro": {
                    "codigo": "erro_interno",
                    "mensagem": "Erro interno do servidor.",
                }
            },
        )
        _apply_common_headers(response, uuid.uuid4().hex)
        return response

    app.include_router(health_routes.router, prefix="/api/v1")
    app.include_router(auth_routes.router, prefix="/api/v1")
    app.include_router(user_routes.router, prefix="/api/v1")
    app.include_router(audit_routes.router, prefix="/api/v1")
    app.include_router(catalog_routes.router, prefix="/api/v1")
    app.include_router(record_routes.router, prefix="/api/v1")
    app.include_router(management_routes.router, prefix="/api/v1")
    app.include_router(system_routes.router, prefix="/api/v1")
    app.add_middleware(BodyLimitMiddleware)
    return app
