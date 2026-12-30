from datetime import date
from pathlib import Path
from app.database.connection import connect
from app.services.atestados import AFASTAMENTO_SQL
from app.services import operational_time

def summary(path: Path, today: date | None = None) -> dict[str, int]:
    today = today or operational_time.today()
    first = today.replace(day=1).isoformat()
    next_month = (date(today.year + 1, 1, 1) if today.month == 12
                  else date(today.year, today.month + 1, 1)).isoformat()
    current = today.isoformat()
    with connect(path) as db:
        return {
            "atestados_mes": db.execute(
                "SELECT count(*) FROM atestados WHERE inicio >= ? AND inicio < ?",
                (first, next_month)).fetchone()[0],
            "afastados": db.execute(
                f"""SELECT count(DISTINCT funcionario_id) FROM atestados
                   WHERE inicio <= ? AND termino >= ?
                     AND {AFASTAMENTO_SQL}""",
                (current, current)).fetchone()[0],
            "funcionarios": db.execute(
                "SELECT count(*) FROM funcionarios WHERE ativo = 1").fetchone()[0],
            "cats_mes": db.execute(
                """SELECT count(*) FROM cats WHERE status='emitida'
                   AND data_emissao >= ? AND data_emissao < ?""",
                (first, next_month)).fetchone()[0],
        }
