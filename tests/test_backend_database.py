"""Esquema v10, WAL, foreign keys, busy timeout, migração e concorrência."""
from concurrent.futures import ThreadPoolExecutor
import sqlite3
import os
import stat
import threading
import time

import pytest

from app.database.connection import (
    BUSY_TIMEOUT_MS,
    SCHEMA_VERSION,
    connect,
    initialize,
    migrate_v2_auth,
)


def test_schema_v10_wal_foreign_keys_and_busy_timeout(tmp_path):
    path = tmp_path / "dados" / "controle.db"
    initialize(path)
    with connect(path) as db:
        assert SCHEMA_VERSION == 10
        assert db.execute("PRAGMA user_version").fetchone()[0] == SCHEMA_VERSION
        assert db.execute("PRAGMA journal_mode").fetchone()[0].lower() == "wal"
        assert db.execute("PRAGMA foreign_keys").fetchone()[0] == 1
        assert db.execute("PRAGMA busy_timeout").fetchone()[0] == BUSY_TIMEOUT_MS
        tables = {
            row[0]
            for row in db.execute(
                "SELECT name FROM sqlite_master WHERE type='table'"
            )
        }
        assert {"usuarios", "sessoes", "tentativas_login", "auditoria", "idempotencia"} <= tables
        # Integridade referencial ativa: sessão sem conta é rejeitada.
        with pytest.raises(sqlite3.IntegrityError):
            db.execute(
                """INSERT INTO sessoes(
                       usuario_id,token_hash,criada_em,ultimo_acesso_em,
                       expira_absoluta_em,expira_inatividade_em)
                   VALUES (999,?,0,0,1,1)""",
                ("a" * 64,),
            )
    if os.name == "posix":
        assert stat.S_IMODE(path.stat().st_mode) == 0o600


def test_connections_are_independent_and_begin_immediate_serializes(tmp_path):
    path = tmp_path / "controle.db"
    initialize(path)
    with connect(path) as first, connect(path) as second:
        assert first is not second
        first.execute("CREATE TABLE IF NOT EXISTS concorrencia_teste (id INTEGER)")
        first.execute("BEGIN IMMEDIATE")
        first.execute("INSERT INTO concorrencia_teste VALUES (1)")

        def competing_writer():
            started = time.monotonic()
            with connect(path) as other:
                other.execute("BEGIN IMMEDIATE")
                other.execute("INSERT INTO concorrencia_teste VALUES (2)")
            return time.monotonic() - started

        result = {}
        thread = threading.Thread(target=lambda: result.setdefault("elapsed", competing_writer()))
        thread.start()
        time.sleep(0.15)
        # O segundo escritor aguarda o commit do primeiro, sem erro de lock.
        assert thread.is_alive()
        first.commit()
        thread.join(timeout=5)
        assert not thread.is_alive()
        assert result["elapsed"] >= 0.1
        assert second.execute("SELECT count(*) FROM concorrencia_teste").fetchone()[0] == 2


def test_concurrent_initialize_on_new_database(tmp_path):
    path = tmp_path / "dados" / "novo.db"
    with ThreadPoolExecutor(max_workers=6) as executor:
        futures = [executor.submit(initialize, path) for _ in range(6)]
        for future in futures:
            future.result()
    with connect(path) as db:
        assert db.execute("PRAGMA user_version").fetchone()[0] == SCHEMA_VERSION
        assert db.execute("PRAGMA journal_mode").fetchone()[0].lower() == "wal"
        assert db.execute("PRAGMA foreign_key_check").fetchone() is None
        assert db.execute("PRAGMA integrity_check").fetchone()[0] == "ok"


def test_migration_v8_to_v10_preserves_legacy_data_and_is_idempotent(tmp_path):
    path = tmp_path / "legado.db"
    initialize(path)
    # Simula um banco v1.1.0 (v8) sem as tabelas de autenticação da v2.0.
    with connect(path) as db:
        db.execute("DROP TABLE idempotencia")
        db.execute("DROP TABLE sessoes")
        db.execute("DROP TABLE tentativas_login")
        db.execute("DROP TABLE usuarios")
        db.execute(
            "INSERT INTO unidades(nome,ativo) VALUES ('Unidade legada ficticia',1)"
        )
        db.execute("PRAGMA user_version=8")
    initialize(path)
    with connect(path) as db:
        assert db.execute("PRAGMA user_version").fetchone()[0] == SCHEMA_VERSION
        assert db.execute(
            "SELECT nome FROM unidades WHERE nome='Unidade legada ficticia'"
        ).fetchone()[0] == "Unidade legada ficticia"
        for table in ("usuarios", "sessoes", "tentativas_login", "idempotencia"):
            assert db.execute(
                "SELECT count(*) FROM sqlite_master WHERE type='table' AND name=?",
                (table,),
            ).fetchone()[0] == 1
        # Idempotente: rodar inicialização e migração de novo não altera nada.
        assert migrate_v2_auth(db) is False
    initialize(path)
    with connect(path) as db:
        assert db.execute("PRAGMA user_version").fetchone()[0] == SCHEMA_VERSION
        assert db.execute("SELECT count(*) FROM unidades").fetchone()[0] == 1
