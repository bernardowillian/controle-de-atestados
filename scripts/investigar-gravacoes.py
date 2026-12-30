"""INT-01..04: o que cada operação grava no SQLite. Usa somente um banco descartável.

    python scripts/investigar-gravacoes.py

Para cada cenário informa se o arquivo principal mudou (bytes), se o mtime mudou e
quais tabelas mudaram logicamente. O relógio do backend é avançado artificialmente
quando o cenário depende de tempo.
"""
from __future__ import annotations

import hashlib
import sqlite3
import sys
import tempfile
import time
from contextlib import closing
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path[:0] = [str(ROOT), str(ROOT / "tests"), str(ROOT / "scripts")]

from fastapi.testclient import TestClient  # noqa: E402

from app.backend import auth_service  # noqa: E402
from app.backend.main import create_app  # noqa: E402
from app.backend.user_service import create_first_account  # noqa: E402
from delivery5_support import PASSPHRASE, populate, wait, write_keys  # noqa: E402
from catalog_support import Api, PIN, build_settings  # noqa: E402
from app.services import sstbackup  # noqa: E402
from app.backend import backup_admin  # noqa: E402


def tables(path: Path) -> dict:
    with closing(sqlite3.connect(path.absolute().as_uri() + "?mode=rw", uri=True)) as db:
        names = [r[0] for r in db.execute("SELECT name FROM sqlite_master WHERE type='table'")]
        return {n: hashlib.sha256(repr(db.execute(f"SELECT * FROM {n}").fetchall()).encode())
                .hexdigest() for n in names}


def physical(path: Path):
    wal = Path(f"{path}-wal")
    return (hashlib.sha256(path.read_bytes()).hexdigest(), path.stat().st_mtime_ns,
            wal.stat().st_size if wal.exists() else None)


def measure(path, label, action):
    logical = tables(path)
    before = physical(path)
    time.sleep(0.02)
    action()
    after = physical(path)
    changed = sorted(n for n, h in tables(path).items() if logical.get(n) != h)
    print(f"| {label} | {'sim' if before[0] != after[0] else 'não'} "
          f"| {'sim' if before[1] != after[1] else 'não'} | {', '.join(changed) or '—'} |")


def main() -> int:
    with tempfile.TemporaryDirectory() as folder:
        folder = Path(folder)
        private, public = write_keys(folder / "chaves")
        settings = build_settings(folder, backup_public_key=public)
        create_first_account(settings, "Operadora Teste", "operadora teste", PIN)
        path = settings.database_path
        offset = [0.0]
        real = time.time
        auth_service.now_ts = lambda now=None: float(now if now is not None
                                                     else real() + offset[0])
        with TestClient(create_app(settings)) as client:
            api = Api(client, settings, None)
            api.token = api.login()
            populate(api)
            print("| Cenário | Arquivo principal mudou | mtime mudou | Tabelas alteradas |")
            print("|---|---|---|---|")
            run = lambda label, action: measure(path, label, action)
            run("Sem atividade", lambda: time.sleep(0.2))
            run("GET /health", lambda: client.get("/api/v1/health"))
            run("GET /health/ready", lambda: client.get("/api/v1/health/ready"))
            run("Consulta de cadastro em menos de 5 s", lambda: api.get("/unidades"))
            offset[0] += 10
            run("Consulta de cadastro após 5 s (renova a sessão)", lambda: api.get("/unidades"))
            offset[0] += 10
            run("Atualização automática da Visão geral", lambda: client.post(
                "/api/v1/visao-geral", json={"inicio": "2025-01-01", "fim": "2025-01-31"},
                headers={"Authorization": f"Bearer {api.token}", "X-Consulta-Automatica": "1"}))
            run("Consulta de atestado (dado sensível, auditada)",
                lambda: api.get("/atestados/1"))
            run("Histórico de backups", lambda: api.get("/backups"))
            run("Login", lambda: api.login())
            extra = api.login()
            run("Logout", lambda: api.call("POST", "/auth/logout", token=extra))
            idle = api.login()
            offset[0] += settings.session_inactivity_seconds + 1
            run("Uso de sessão expirada por inatividade (apaga a sessão)",
                lambda: api.call("GET", "/auth/me", token=idle))
            api.token = api.login()

            def backup():
                operation = api.call("POST", "/backups").json()["operacao"]
                status = wait(api, operation)
                content = api.call("GET", f"/backups/{operation}/conteudo").content
                (folder / "copia.sstbackup").write_bytes(content)
                api.call("POST", f"/backups/{operation}/confirmar",
                         {"sha256": status["sha256"], "tamanho": status["tamanho"]})

            run("Backup completo", backup)
            run("Restauração em pasta separada", lambda: backup_admin.restore(
                folder / "copia.sstbackup", sstbackup.load_private_key(private, PASSPHRASE),
                folder / "recuperado"))
            # Com outra conexão aberta, a gravação fica no WAL e o arquivo não muda.
            holder = sqlite3.connect(path)
            holder.execute("SELECT 1 FROM usuarios").fetchone()
            run("Gravação com outra conexão aberta (fica no WAL)",
                lambda: api.create("unidades", nome="Unidade no WAL"))
            run("Fechamento da última conexão (checkpoint)", holder.close)
        run("Encerramento e reinício do backend sem sessão vencida",
            lambda: TestClient(create_app(settings)).__enter__().__exit__(None, None, None))
        offset[0] += settings.session_absolute_seconds + 1
        real_time = time.time
        time.time = lambda: real_time() + offset[0]
        try:
            def restart():
                with TestClient(create_app(settings)):
                    pass
            run("Reinício do backend após expiração absoluta (limpeza)", restart)
        finally:
            time.time = real_time
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
