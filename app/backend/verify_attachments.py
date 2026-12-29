"""Conferência de integridade dos anexos, somente leitura.

    SST_DATABASE_PATH=... python -m app.backend.verify_attachments

Imprime apenas tabela, identificador e problema: nunca nomes nem conteúdo.
Termina com código 1 quando encontra inconsistência.
"""
from app.backend.config import Settings
from app.database.connection import connect
from app.services.anexos import verify_attachments_in


def main() -> int:
    path = Settings.from_env().database_path
    if not path.exists():
        print("Banco não encontrado.")
        return 2
    with connect(path) as db:
        db.execute("BEGIN")
        problems = verify_attachments_in(db)
    for table, record_id, problem in problems:
        print(f"{table} #{record_id}: {problem}")
    print(f"{len(problems)} inconsistência(s).")
    return 1 if problems else 0


if __name__ == "__main__":
    raise SystemExit(main())
