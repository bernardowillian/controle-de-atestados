"""Diagnóstico local somente leitura, sem retornar nomes ou dados clínicos."""
import hashlib
import hmac
import shutil
from pathlib import Path
from app.database.connection import connect
from app.services.storage import storage_permissions

def diagnose(path):
    path = Path(path)
    if not path.is_file():
        raise ValueError("Banco de dados não encontrado.")
    with connect(path) as db:
        db.execute("PRAGMA query_only=ON")
        db.execute("BEGIN")
        version = db.execute("PRAGMA user_version").fetchone()[0]
        integrity = all(r[0]=="ok" for r in db.execute("PRAGMA integrity_check"))
        foreign_keys = db.execute("PRAGMA foreign_key_check").fetchone() is None
        count = invalid = size = 0
        for row in db.execute("SELECT conteudo,sha256 FROM anexos UNION ALL SELECT conteudo,sha256 FROM cat_anexos"):
            count += 1
            data = row["conteudo"]
            size += len(data) if data is not None else 0
            if data is None or not row["sha256"] or not hmac.compare_digest(hashlib.sha256(data).hexdigest(),row["sha256"]):
                invalid += 1
    return {"version":version,"integrity":integrity,"foreign_keys":foreign_keys,
            "attachments":count,"invalid_attachments":invalid,"attachment_bytes":size,
            "database_bytes":path.stat().st_size,"free_bytes":shutil.disk_usage(path.parent).free,
            "permissions":storage_permissions(path)}
