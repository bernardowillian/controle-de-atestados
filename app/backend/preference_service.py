"""Preferências por usuário (identificador imutável), guardadas no banco central."""
from __future__ import annotations

from app.backend.auth_service import authorized_read, run_session_mutation
from app.backend.errors import invalid_request
from app.database.connection import connect
from app.services import preference_rules


def read(db, user_id: int) -> dict:
    row = db.execute("SELECT menu_recolhido,tela_inicial FROM preferencias WHERE usuario_id=?",
                     (user_id,)).fetchone()
    return preference_rules.normalize(
        {"menu_recolhido": bool(row["menu_recolhido"]), "tela_inicial": row["tela_inicial"]}
        if row else None)


def for_login(config, user_id: int) -> dict:
    with connect(config.database_path) as db:
        return read(db, user_id)


def get(config, session) -> dict:
    with authorized_read(config, session) as db:
        return read(db, session.user["id"])


def save(config, session, data: dict) -> dict:
    """Repetir o mesmo pedido leva ao mesmo estado: dispensa chave de idempotência."""
    if data["tela_inicial"] not in preference_rules.SCREENS:
        raise invalid_request("Tela inicial desconhecida.")

    def apply(db):
        user_id = session.user["id"]
        db.execute(
            """INSERT INTO preferencias(usuario_id,menu_recolhido,tela_inicial)
               VALUES (?,?,?)
               ON CONFLICT(usuario_id) DO UPDATE SET menu_recolhido=excluded.menu_recolhido,
                   tela_inicial=excluded.tela_inicial, atualizado_em=CURRENT_TIMESTAMP""",
            (user_id, int(data["menu_recolhido"]), data["tela_inicial"]))
        return 200, read(db, user_id)

    return run_session_mutation(
        config, session, method="PUT", operation="/api/v1/preferencias", payload=data,
        idempotency_key=None, require_key=False, apply=apply)[1]
