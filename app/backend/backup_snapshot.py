"""Instantâneo consistente do banco e validação do conteúdo de um backup.

Incluído: todas as tabelas (cadastros, atestados, CATs, anexos, CID, usuários e
hashes de PIN, preferências, auditoria e histórico de backups).
Removido antes de cifrar e novamente ao restaurar: sessões, tentativas de login
e idempotência, que não podem voltar a valer.
Fora do backup: segredo de idempotência (regenerado), chaves e certificados.
"""
from __future__ import annotations

import hashlib
import sqlite3
from contextlib import closing
from pathlib import Path

from app.database.connection import connect

TRANSIENT_TABLES = ("sessoes", "tentativas_login", "idempotencia")
COUNTED_TABLES = ("usuarios", "unidades", "cargos", "medicos", "funcionarios", "cid_catalogo",
                  "cid_importacoes", "atestados", "atestado_cids", "cats", "anexos", "cat_anexos",
                  "auditoria", "backups", "preferencias")


class SnapshotError(ValueError):
    pass


def take_snapshot(source: Path, destination: Path) -> None:
    """API de backup do SQLite em um único passo: no modo WAL, os gravadores seguem."""
    with connect(source) as live, closing(sqlite3.connect(destination)) as copy:
        live.backup(copy, pages=-1)
    destination.chmod(0o600)
    with closing(sqlite3.connect(destination)) as copy:
        copy.execute("PRAGMA secure_delete=ON")
        for table in TRANSIENT_TABLES:
            copy.execute(f"DELETE FROM {table}")
        copy.commit()
        copy.execute("PRAGMA journal_mode=DELETE")  # arquivo único, sem -wal


def check_database(db) -> None:
    """Integridade, vínculos e conteúdo dos anexos. Levanta SnapshotError."""
    if db.execute("PRAGMA quick_check").fetchone()[0] != "ok":
        raise SnapshotError("O banco apresenta falha de integridade.")
    if db.execute("PRAGMA foreign_key_check").fetchone():
        raise SnapshotError("O banco apresenta vínculos inválidos entre registros.")
    for table in ("anexos", "cat_anexos"):
        for data, digest in db.execute(f"SELECT conteudo,sha256 FROM {table}"):
            if data is None or hashlib.sha256(data).hexdigest() != digest:
                raise SnapshotError("Há anexo indisponível ou corrompido no banco.")


def counts(db) -> dict:
    return {t: db.execute(f"SELECT count(*) FROM {t}").fetchone()[0] for t in COUNTED_TABLES}
