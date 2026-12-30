"""Copia um banco já homologado para o ambiente da Entrega 5 e migra somente a cópia.

    .venv/bin/python scripts/preparar-homologacao-entrega5.py \
        --origem data-v2/entrega4/controle.db --destino data-v2/entrega5

A origem é aberta somente para leitura e não é migrada. O destino não pode já ter um banco.
Rode apenas com o backend da origem parado.
"""
from __future__ import annotations

import argparse
import os
import shutil
import sqlite3
import sys
from contextlib import closing
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))

from app.database import connection

TABLES = ("usuarios", "funcionarios", "atestados", "cats", "anexos", "cat_anexos")


def read_only(path: Path):
    """Sem WAL pendente, abre como imutável para não criar arquivos ao lado da origem."""
    wal = path.with_name(path.name + "-wal")
    mode = "mode=ro" if wal.is_file() and wal.stat().st_size else "immutable=1"
    return sqlite3.connect(f"{path.resolve().as_uri()}?{mode}", uri=True)


def summary(path: Path) -> dict:
    with closing(read_only(path)) as db:
        result = {"schema": db.execute("PRAGMA user_version").fetchone()[0],
                  "integridade": db.execute("PRAGMA quick_check").fetchone()[0]}
        for table in TABLES:
            result[table] = db.execute(f"SELECT count(*) FROM {table}").fetchone()[0]
    return result


def copy(origin: Path, destination: Path) -> tuple[dict, dict]:
    target = destination / "controle.db"
    if not origin.is_file():
        raise SystemExit(f"Banco de origem não encontrado: {origin}")
    if target.exists():
        raise SystemExit(f"Já existe um banco em {target}. Nada foi alterado.")
    destination.mkdir(mode=0o700, parents=True, exist_ok=True)
    before = summary(origin)
    os.close(os.open(target, os.O_WRONLY | os.O_CREAT | os.O_EXCL, 0o600))
    with closing(read_only(origin)) as source, \
            closing(sqlite3.connect(target)) as copied:
        source.backup(copied)
    secret = origin.parent / "idempotencia.secret"
    if secret.is_file():
        shutil.copyfile(secret, destination / secret.name)
        (destination / secret.name).chmod(0o600)
    connection.initialize(target)
    return before, summary(target)


def main(argv=None) -> int:
    parser = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    parser.add_argument("--origem", required=True, type=Path)
    parser.add_argument("--destino", required=True, type=Path)
    args = parser.parse_args(argv)
    before, after = copy(args.origem, args.destino)
    print(f"{'item':14}{'origem':>10}{'cópia':>10}")
    for key in before:
        print(f"{key:14}{before[key]!s:>10}{after[key]!s:>10}")
    changed = [t for t in TABLES if before[t] != after[t]]
    if changed or after["integridade"] != "ok":
        print("ATENÇÃO: a cópia diverge da origem:", ", ".join(changed) or after["integridade"])
        return 1
    print(f"Cópia pronta em {args.destino / 'controle.db'}. A origem não foi alterada.")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
