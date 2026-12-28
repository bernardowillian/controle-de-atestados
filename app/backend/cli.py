"""Comandos administrativos locais do backend (sem PIN em argumentos)."""
from __future__ import annotations

import argparse
import getpass
from dataclasses import replace
from pathlib import Path

from app.backend.config import Settings
from app.backend.errors import ApiError
from app.backend.user_service import create_first_account
from app.database.connection import initialize
from app.services.cid import import_catalog
from app.services.session import actor


def _prompt_pin() -> str:
    first = getpass.getpass("PIN inicial (exatamente 6 dígitos, oculto): ")
    second = getpass.getpass("Confirme o PIN inicial (oculto): ")
    if first != second:
        raise ValueError("Os PINs informados não coincidem.")
    return first


def create_first_account_command(argv=None) -> int:
    parser = argparse.ArgumentParser(
        prog="python -m app.backend.cli",
        description="Criação segura da primeira conta (administração local).",
    )
    subparsers = parser.add_subparsers(dest="command", required=True)
    create = subparsers.add_parser(
        "criar-primeira-conta",
        help="Cria a primeira conta; solicita o PIN de forma oculta.",
    )
    create.add_argument("--nome", default=None, help="Nome completo da responsável.")
    create.add_argument("--login", default=None, help="Login único (3 a 80 caracteres).")
    create.add_argument("--database", default=None, help="Caminho do SQLite de desenvolvimento.")
    load = subparsers.add_parser(
        "importar-cid", help="Carrega o dicionário CID-10 do ZIP oficial CID10CSV do DATASUS."
    )
    load.add_argument("arquivo", help="Caminho local do CID10CSV.zip.")
    load.add_argument("--database", default=None, help="Caminho do SQLite de desenvolvimento.")
    args = parser.parse_args(argv)

    settings = Settings.from_env()
    if args.database:
        settings = replace(settings, database_path=Path(args.database))
    settings = settings.validated()

    if args.command == "importar-cid":
        return _import_cid(settings, args.arquivo)

    nome = args.nome
    login = args.login
    if not nome:
        nome = input("Nome completo: ")
    if not login:
        login = input("Login: ")
    try:
        pin = _prompt_pin()
        user = create_first_account(settings, nome, login, pin)
    except ApiError as exc:
        print(f"Não foi possível criar a primeira conta: {exc.message}")
        return 1
    except ValueError as exc:
        print(f"Não foi possível criar a primeira conta: {exc}")
        return 1
    print(f"Primeira conta criada: id={user['id']} login={user['login']}.")
    return 0


def _import_cid(settings, source) -> int:
    context = actor.set("cli:importar_cid")
    try:
        initialize(settings.database_path)
        count = import_catalog(settings.database_path, source)
    except (ValueError, OSError) as exc:
        print(f"Não foi possível importar o CID: {exc}")
        return 1
    finally:
        actor.reset(context)
    print(f"{count} códigos CID-10 importados.")
    return 0


def main(argv=None) -> int:
    return create_first_account_command(argv)


if __name__ == "__main__":
    raise SystemExit(main())
