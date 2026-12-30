"""Execução do backend Uvicorn (processo único, loopback por padrão)."""
from __future__ import annotations

import argparse
import logging
import os
from dataclasses import replace
from pathlib import Path

import uvicorn

from app.backend.config import Settings
from app.backend.main import create_app

LOOPBACK = {"127.0.0.1", "localhost", "::1"}


def build_settings(args) -> Settings:
    settings = Settings.from_env()
    changes = {}
    if args.host is not None:
        changes["host"] = args.host
    if args.port is not None:
        changes["port"] = args.port
    if args.database is not None:
        changes["database_path"] = Path(args.database)
    if args.certfile is not None:
        changes["tls_certfile"] = Path(args.certfile)
    if args.keyfile is not None:
        changes["tls_keyfile"] = Path(args.keyfile)
    if changes:
        settings = replace(settings, **changes)
    settings = settings.validated()
    if settings.host not in LOOPBACK:
        raise SystemExit(
            "Nesta entrega o backend aceita apenas endereços de loopback (127.0.0.1/localhost)."
        )
    if settings.tls_certfile is not None:
        if not settings.tls_certfile.is_file() or not settings.tls_keyfile.is_file():
            raise SystemExit("Certificado ou chave TLS não encontrados.")
    return settings


def main(argv=None) -> int:
    parser = argparse.ArgumentParser(description="Backend Controle de Atestados 2.0")
    parser.add_argument("--host", default=None)
    parser.add_argument("--port", type=int, default=None)
    parser.add_argument("--database", default=None)
    parser.add_argument("--certfile", default=None)
    parser.add_argument("--keyfile", default=None)
    args = parser.parse_args(argv)
    settings = build_settings(args)
    logging.basicConfig(
        level=getattr(logging, settings.log_level, logging.INFO),
        format="%(asctime)s | %(levelname)s | %(name)s | %(message)s",
    )
    os.umask(0o077)  # temporários, WAL, SHM e logs nascem restritos ao serviço
    application = create_app(settings)
    uvicorn.run(
        application,
        host=settings.host,
        port=settings.port,
        log_level=settings.log_level.lower(),
        access_log=False,
        limit_concurrency=64,
        server_header=False,
        proxy_headers=False,
        ssl_certfile=str(settings.tls_certfile) if settings.tls_certfile else None,
        ssl_keyfile=str(settings.tls_keyfile) if settings.tls_keyfile else None,
        timeout_graceful_shutdown=10,
    )
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
