"""Recuperação técnica de acesso, executada somente no servidor.

Fronteira de confiança: quem administra o sistema operacional já alcança o banco
e esta ferramenta. Não existe rota HTTP, conta oculta, PIN universal nem senha
mestra; a operação fica na auditoria e obriga a troca do PIN no próximo acesso.
"""
from __future__ import annotations

import time

from app.backend import audit, auth_service
from app.backend.account_rules import safe_user, validate_login, validate_new_pin
from app.backend.errors import ApiError
from app.backend.security import hash_pin_with_new_salt_guarded
from app.database.connection import connect

ACTOR = "cli:recuperacao"


def find_account(config, login: str) -> dict:
    with connect(config.database_path) as db:
        row = db.execute("SELECT * FROM usuarios WHERE login=? COLLATE NOCASE",
                         (validate_login(login),)).fetchone()
    if row is None:
        raise ApiError(404, "usuario_nao_encontrado", "Conta não encontrada.")
    if not row["ativo"]:
        raise ApiError(409, "conta_inativa",
                       "A conta está desativada e não é reativada por este comando.")
    return safe_user(row)


def recover_access(config, login: str, new_pin: str) -> dict:
    """Define novo PIN, revoga sessões e libera apenas os bloqueios desta conta."""
    validate_new_pin(new_pin)
    account = find_account(config, login)
    salt, digest = hash_pin_with_new_salt_guarded(config, new_pin)
    with connect(config.database_path) as db:
        db.execute("BEGIN IMMEDIATE")
        row = db.execute("SELECT * FROM usuarios WHERE id=? AND ativo=1",
                         (account["id"],)).fetchone()
        if row is None:
            raise ApiError(409, "conta_inativa", "A conta mudou durante a operação.")
        db.execute("""UPDATE usuarios SET pin_hash=?, pin_salt=?, trocar_pin=1,
                          atualizado_em=CURRENT_TIMESTAMP WHERE id=?""",
                   (digest, salt, row["id"]))
        revoked = auth_service.revoke_user_sessions(db, row["id"], "recuperacao", time.time())
        db.execute("DELETE FROM idempotencia WHERE usuario_id=?", (row["id"],))
        by_origin = (f"conta_origem:{row['login']}:", f"reauth:{row['id']}:")
        for prefix in by_origin:
            db.execute("DELETE FROM tentativas_login WHERE substr(chave,1,?)=?",
                       (len(prefix), prefix))
        db.execute("DELETE FROM tentativas_login WHERE chave IN (?,?)",
                   (f"conta:{row['login']}", f"reauth_conta:{row['id']}"))
        audit.record(db, ACTOR, "recuperacao_de_acesso", "usuarios", row["id"])
        if revoked:
            audit.record(db, ACTOR, "sessoes_revogadas", "usuarios", row["id"])
    return {**account, "trocar_pin": True, "sessoes_revogadas": revoked}
