"""Comandos administrativos locais do backend (sem PIN em argumentos)."""
from __future__ import annotations

import argparse
import getpass
import os
import sys
from dataclasses import replace
from pathlib import Path

from app.backend.config import Settings
from app.backend.errors import ApiError
from app.backend.recovery import find_account, recover_access
from app.backend.user_service import create_first_account
from app.database.connection import initialize, require_existing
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
    recover = subparsers.add_parser(
        "recuperar-acesso",
        help="Define um PIN provisório para uma conta ativa (uso excepcional, no servidor).")
    recover.add_argument("--login", required=True, help="Conta a recuperar.")
    recover.add_argument("--database", default=None, help="Caminho do SQLite.")
    provision = subparsers.add_parser(
        "provisionar", help="Cria, uma única vez, o banco vazio e o marcador do armazenamento.")
    provision.add_argument("--database", default=None, help="Caminho do SQLite.")
    provision.add_argument("--marcador", default=None, help="Arquivo marcador do disco.")
    args = parser.parse_args(argv)

    settings = Settings.from_env()
    if args.database:
        settings = replace(settings, database_path=Path(args.database))
    settings = settings.validated()

    if args.command == "provisionar":
        return _provision(settings, args.marcador)
    # Os demais comandos nunca criam um banco onde o esperado está ausente.
    require_existing(settings.database_path, settings.require_existing_database)
    if args.command == "importar-cid":
        return _import_cid(settings, args.arquivo)
    if args.command == "recuperar-acesso":
        return _recover(settings, args.login)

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


def _recover(settings, login) -> int:
    if not sys.stdin.isatty():
        print("Recuperação recusada: execute em um terminal interativo no servidor.")
        return 1
    database = Path(settings.database_path)
    if not database.is_file() or (os.name == "posix" and database.stat().st_uid != os.getuid()):
        print("Recuperação recusada: execute com o usuário dono do banco operacional.")
        return 1
    try:
        account = find_account(settings, login)
        print(f"Conta: {account['nome']} (login {account['login']}).")
        print("Todas as sessões serão encerradas e a troca do PIN será exigida no próximo acesso.")
        if input("Para confirmar, digite o login novamente: ").strip().casefold() \
                != account["login"].casefold():
            print("Operação cancelada. Nada foi alterado.")
            return 1
        recover_access(settings, account["login"], _prompt_pin())
    except (KeyboardInterrupt, EOFError):
        print("\nOperação cancelada. Nada foi alterado.")
        return 1
    except ApiError as exc:
        print(f"Não foi possível recuperar o acesso: {exc.message}")
        return 1
    except ValueError as exc:
        print(f"Não foi possível recuperar o acesso: {exc}")
        return 1
    print("PIN provisório definido e sessões revogadas.")
    return 0


def _provision(settings, marker) -> int:
    database = Path(settings.database_path)
    marker = Path(marker) if marker else settings.storage_marker
    if database.exists():
        print("Provisionamento recusado: o banco já existe.")
        return 1
    require_existing(database, False)
    os.umask(0o077)
    initialize(database)
    if marker is not None:
        marker.parent.mkdir(parents=True, exist_ok=True, mode=0o700)
        marker.write_text("armazenamento do controle de atestados\n", encoding="utf-8")
    print("Banco vazio criado. Em seguida: criar-primeira-conta.")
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
