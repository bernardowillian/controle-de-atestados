"""Ferramenta técnica de chaves, verificação e restauração (somente no servidor).

    python -m app.backend.backup_admin gerar-chave --saida PASTA
    python -m app.backend.backup_admin inspecionar ARQUIVO
    python -m app.backend.backup_admin verificar ARQUIVO --chave PRIVADA.pem
    python -m app.backend.backup_admin restaurar ARQUIVO --chave PRIVADA.pem --destino PASTA

A frase da chave privada é digitada de forma oculta; nunca vai por argumento ou
variável de ambiente. A restauração grava em uma pasta nova e jamais substitui o
banco operacional: a troca é um procedimento manual, com o backend parado.
"""
from __future__ import annotations

import argparse
import getpass
import json
import os
import sqlite3
import tempfile
import time
from contextlib import closing
from pathlib import Path

from app.backend import audit
from app.backend.backup_snapshot import TRANSIENT_TABLES, SnapshotError, check_database, counts
from app.backend.config import Settings
from app.database.connection import SCHEMA_VERSION, connect, initialize
from app.services import sstbackup
from app.services.storage import private_directory

PRIVATE_NAME = "chave-recuperacao-privada.pem"
PUBLIC_NAME = "chave-backup-publica.pem"
# Primeiro schema que o formato 3 pode conter.
OLDEST_SCHEMA = 14


def _schema(db):
    return sorted(tuple(r) for r in db.execute(
        "SELECT type,name,tbl_name,sql FROM sqlite_master WHERE name NOT LIKE 'sqlite_%'"))


def _write_new(path: Path, data: bytes) -> None:
    fd = os.open(path, os.O_WRONLY | os.O_CREAT | os.O_EXCL, 0o600)
    with os.fdopen(fd, "wb") as out:
        out.write(data)
        out.flush()
        os.fsync(out.fileno())


def create_keys(directory, passphrase: str) -> str:
    directory = Path(directory)
    private_pem, public_pem, identifier = sstbackup.generate_key_pair(passphrase)
    private_directory(directory)
    for name in (PRIVATE_NAME, PUBLIC_NAME):
        if (directory / name).exists():
            raise sstbackup.BackupFormatError(
                "Já existe uma chave nesta pasta. Use uma pasta nova para não perder a anterior.")
    _write_new(directory / PRIVATE_NAME, private_pem)
    _write_new(directory / PUBLIC_NAME, public_pem)
    return identifier


def _prepare(source, private_key, folder: Path) -> tuple[dict, Path]:
    """Decifra e valida tudo em `folder`; só então o arquivo pode ser usado."""
    raw = folder / "entrada.db"
    header = sstbackup.decrypt_file(source, raw, private_key)
    reference = folder / "referencia.db"
    initialize(reference)
    try:
        with closing(sqlite3.connect(raw)) as db:
            db.execute("PRAGMA trusted_schema=OFF")
            version = db.execute("PRAGMA user_version").fetchone()[0]
            if not OLDEST_SCHEMA <= version <= SCHEMA_VERSION:
                raise sstbackup.BackupFormatError(
                    f"Schema {version} incompatível com esta versão (aceita {OLDEST_SCHEMA} a "
                    f"{SCHEMA_VERSION}).")
        with connect(raw) as db, connect(reference) as expected:
            db.execute("PRAGMA trusted_schema=OFF")
            # Versões futuras: aplicar aqui as migrações de `version` até SCHEMA_VERSION.
            if _schema(db) != _schema(expected):
                raise sstbackup.BackupFormatError("Estrutura do banco diferente da esperada.")
            check_database(db)
            if not db.execute("SELECT 1 FROM usuarios WHERE ativo=1 LIMIT 1").fetchone():
                raise sstbackup.BackupFormatError("O backup não contém nenhuma conta ativa.")
    except (sqlite3.DatabaseError, SnapshotError) as exc:
        raise sstbackup.BackupFormatError(f"Conteúdo inválido: {exc}") from exc
    return header, raw


def verify(source, private_key) -> dict:
    with tempfile.TemporaryDirectory(prefix=".sst-verificar-") as folder:
        header, raw = _prepare(source, private_key, Path(folder))
        with connect(raw) as db:
            return {"cabecalho": _public(header), "registros": counts(db)}


def _public(header: dict) -> dict:
    return {k: v for k, v in header.items() if k != "chave_cifrada"}


def _check_destination(destination: Path, operational: Path | None) -> None:
    if destination.is_symlink():
        raise sstbackup.BackupFormatError("O destino não pode ser um link simbólico.")
    if destination.exists() and (not destination.is_dir() or any(destination.iterdir())):
        raise sstbackup.BackupFormatError("O destino precisa ser uma pasta nova ou vazia.")
    if operational is not None:
        folder = operational.resolve().parent
        target = destination.resolve()
        if target == folder or folder in target.parents:
            raise sstbackup.BackupFormatError(
                "Destino não autorizado: é a pasta do banco operacional.")


def restore(source, private_key, destination, *, operational: Path | None = None,
            actor: str = "cli:restauracao") -> dict:
    destination = Path(destination)
    _check_destination(destination, operational)
    private_directory(destination)
    with tempfile.TemporaryDirectory(prefix=".sst-restaurar-", dir=destination) as folder:
        header, raw = _prepare(source, private_key, Path(folder))
        with connect(raw) as db:
            db.execute("BEGIN IMMEDIATE")
            for table in TRANSIENT_TABLES:
                db.execute(f"DELETE FROM {table}")
            # Operações em aberto no instante do backup não continuam no banco recuperado.
            db.execute("""UPDATE backups SET estado='expirado', atualizado_em=?
                          WHERE estado IN ('solicitado','preparando','gerado','transferindo')""",
                       (time.time(),))
            audit.record(db, actor, "backup_restaurado", "sistema")
            recovered = counts(db)
        final = destination / "controle.db"
        os.replace(raw, final)
    final.chmod(0o600)
    return {"banco": str(final), "cabecalho": _public(header), "registros": recovered}


def _ask_key(path):
    return sstbackup.load_private_key(path, getpass.getpass("Frase da chave privada (oculta): "))


def main(argv=None) -> int:
    parser = argparse.ArgumentParser(prog="python -m app.backend.backup_admin")
    commands = parser.add_subparsers(dest="command", required=True)
    generate = commands.add_parser("gerar-chave", help="Cria o par de chaves de recuperação.")
    generate.add_argument("--saida", required=True)
    commands.add_parser("inspecionar", help="Mostra o cabeçalho público.").add_argument("arquivo")
    for name, text in (("verificar", "Decifra e valida sem restaurar."),
                       ("restaurar", "Recupera em uma pasta nova.")):
        command = commands.add_parser(name, help=text)
        command.add_argument("arquivo")
        command.add_argument("--chave", required=True)
        if name == "restaurar":
            command.add_argument("--destino", required=True)
    args = parser.parse_args(argv)
    try:
        if args.command == "gerar-chave":
            first = getpass.getpass("Frase de proteção da chave privada (mín. 12, oculta): ")
            if first != getpass.getpass("Repita a frase: "):
                print("As frases não coincidem.")
                return 1
            identifier = create_keys(args.saida, first)
            print(f"Chave {identifier} criada em {args.saida}.\n"
                  f"  {PUBLIC_NAME}: instalar no servidor (SST_BACKUP_PUBLIC_KEY).\n"
                  f"  {PRIVATE_NAME}: guardar FORA do servidor e do pendrive, com a frase em "
                  "local separado. Sem as duas, os backups não podem ser recuperados.")
        elif args.command == "inspecionar":
            with open(args.arquivo, "rb") as stream:
                print(json.dumps(_public(sstbackup.read_header(stream)[0]), indent=2,
                                 ensure_ascii=False))
        elif args.command == "verificar":
            print(json.dumps(verify(args.arquivo, _ask_key(args.chave)), indent=2,
                             ensure_ascii=False))
            print("Backup íntegro e recuperável com esta chave.")
        else:
            report = restore(args.arquivo, _ask_key(args.chave), args.destino,
                             operational=Settings.from_env().database_path)
            print(json.dumps(report, indent=2, ensure_ascii=False))
            print("Recuperação concluída em pasta separada. O banco operacional não foi alterado.")
    except (ValueError, OSError) as exc:
        print(f"Operação recusada: {exc}")
        return 1
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
