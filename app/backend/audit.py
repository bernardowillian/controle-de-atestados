"""Metadados de auditoria: nunca armazenar credenciais, tokens ou conteúdo clínico."""
from __future__ import annotations

from app.database.connection import connect
from app.services.text_rules import normalize_name


def actor_label(user_id: int, login: str) -> str:
    """Identificador imutável (id interno) acompanhado do login no evento."""
    return f"usuario:{int(user_id)}:{login}"


def attempted_actor(login: str) -> str:
    safe = normalize_name(login)[:80] if isinstance(login, str) else ""
    return "tentativa:" + (safe or "invalida")


def record(db, actor: str, action: str, entity: str = "sistema", record_id: int | None = None) -> None:
    db.execute(
        "INSERT INTO auditoria(ator,acao,entidade,registro_id) VALUES (?,?,?,?)",
        (actor, action, entity, record_id),
    )


def list_events(config, limit: int = 200, *, session=None) -> list[dict]:
    from app.backend.auth_service import authorized_read
    with (authorized_read(config, session) if session else connect(config.database_path)) as db:
        rows = db.execute(
            """SELECT id, criado_em, ator, acao, entidade, registro_id
               FROM auditoria ORDER BY id DESC LIMIT ?""",
            (limit,),
        )
        return [dict(row) for row in rows]
