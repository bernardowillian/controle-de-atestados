"""Gerenciamento transacional de contas operacionais."""
from __future__ import annotations

from app.backend import audit
from app.backend.account_rules import (
    safe_user,
    validate_login,
    validate_name,
    validate_new_pin,
)
from app.backend.auth_service import (
    Authenticated,
    authorized_read,
    revoke_user_sessions,
    run_authorized_mutation,
)
from app.backend.errors import ApiError, invalid_request
from app.backend.security import hash_pin_with_new_salt_guarded
from app.database.connection import connect, initialize


def list_users(config, session=None) -> list[dict]:
    with (authorized_read(config, session) if session else connect(config.database_path)) as db:
        rows = db.execute("SELECT * FROM usuarios ORDER BY id").fetchall()
        return [safe_user(row) for row in rows]


def _fetch_user(db, user_id: int):
    return db.execute("SELECT * FROM usuarios WHERE id=?", (user_id,)).fetchone()


def _require_target(db, target_id: int):
    target = _fetch_user(db, target_id)
    if target is None:
        raise ApiError(404, "usuario_nao_encontrado", "Conta não encontrada.")
    return target


def create_user(
    config,
    nome: str,
    login: str,
    pin: str,
    responsible: Authenticated,
    confirmacao_pin: str,
    origin="desconhecido",
    now: float | None = None,
    idempotency_key: str | None = None,
) -> dict:
    clean_nome = validate_name(nome)
    clean_login = validate_login(login)
    validate_new_pin(pin)
    salt, digest = hash_pin_with_new_salt_guarded(config, pin)

    def apply(db, actor_row, tx_now):
        duplicate = db.execute(
            "SELECT id FROM usuarios WHERE login=? COLLATE NOCASE", (clean_login,)
        ).fetchone()
        if duplicate is not None:
            raise ApiError(409, "login_duplicado", "Já existe uma conta com esse login.")
        new_id = db.execute("SELECT COALESCE(max(id),0)+1 FROM usuarios").fetchone()[0]
        db.execute(
            """INSERT INTO usuarios(
                   id,nome,login,pin_hash,pin_salt,ativo,trocar_pin)
               VALUES (?,?,?,?,?,1,0)""",
            (new_id, clean_nome, clean_login, digest, salt),
        )
        audit.record(
            db,
            audit.actor_label(actor_row["user_id"], actor_row["login"]),
            "usuario_criado",
            "usuarios",
            new_id,
        )
        return 201, {"usuario": safe_user(_fetch_user(db, new_id))}

    response = run_authorized_mutation(
        config,
        responsible,
        confirmacao_pin,
        origin,
        now,
        allow_pin_change=False,
        method="POST",
        operation="/api/v1/users",
        payload={
            "nome": nome,
            "login": login,
            "pin": pin,
            "confirmacao_pin": confirmacao_pin,
        },
        idempotency_key=idempotency_key,
        apply=apply,
    )
    return response["usuario"]


def _update_user_impl(
    config,
    target_id: int,
    responsible: Authenticated,
    confirmacao_pin: str,
    *,
    nome: str | None,
    login: str | None,
    ativo: bool | None,
    origin,
    now: float | None,
    idempotency_key: str | None,
    method: str,
    operation: str,
) -> dict:
    if nome is None and login is None and ativo is None:
        raise invalid_request("Informe ao menos um campo para alterar.")
    clean_nome = validate_name(nome) if nome is not None else None
    clean_login = validate_login(login) if login is not None else None
    payload = {"confirmacao_pin": confirmacao_pin}
    if nome is not None:
        payload["nome"] = nome
    if login is not None:
        payload["login"] = login
    if ativo is not None:
        payload["ativo"] = ativo

    def apply(db, actor_row, tx_now):
        target = _require_target(db, target_id)
        desired_nome = clean_nome if clean_nome is not None else target["nome"]
        desired_login = clean_login if clean_login is not None else target["login"]
        desired_ativo = int(ativo) if ativo is not None else int(target["ativo"])
        if desired_login != target["login"]:
            duplicate = db.execute(
                "SELECT id FROM usuarios WHERE login=? COLLATE NOCASE AND id<>?",
                (desired_login, target_id),
            ).fetchone()
            if duplicate is not None:
                raise ApiError(
                    409, "login_duplicado", "Já existe uma conta com esse login."
                )
        if target["ativo"] and not desired_ativo:
            active_count = db.execute(
                "SELECT count(*) FROM usuarios WHERE ativo=1"
            ).fetchone()[0]
            if active_count <= 1:
                raise ApiError(
                    409,
                    "ultima_conta_ativa",
                    "Não é possível desativar a última conta ativa.",
                )
        identity_changed = (
            desired_nome != target["nome"] or desired_login != target["login"]
        )
        status_changed = int(target["ativo"]) != desired_ativo
        if identity_changed or status_changed:
            db.execute(
                """UPDATE usuarios SET nome=?, login=?, ativo=?,
                       atualizado_em=CURRENT_TIMESTAMP WHERE id=?""",
                (desired_nome, desired_login, desired_ativo, target_id),
            )
            actor = audit.actor_label(actor_row["user_id"], actor_row["login"])
            if identity_changed:
                audit.record(db, actor, "usuario_editado", "usuarios", target_id)
            if status_changed:
                if desired_ativo:
                    audit.record(db, actor, "usuario_ativado", "usuarios", target_id)
                else:
                    audit.record(db, actor, "usuario_desativado", "usuarios", target_id)
                    revoked = revoke_user_sessions(
                        db, target_id, "conta_desativada", tx_now
                    )
                    if revoked:
                        audit.record(
                            db, actor, "sessoes_revogadas", "usuarios", target_id
                        )
        return 200, {"usuario": safe_user(_fetch_user(db, target_id))}

    response = run_authorized_mutation(
        config,
        responsible,
        confirmacao_pin,
        origin,
        now,
        allow_pin_change=False,
        method=method,
        operation=operation,
        payload=payload,
        idempotency_key=idempotency_key,
        apply=apply,
    )
    return response["usuario"]


def update_user(
    config,
    target_id: int,
    responsible: Authenticated,
    confirmacao_pin: str,
    *,
    nome: str | None = None,
    login: str | None = None,
    ativo: bool | None = None,
    origin="desconhecido",
    now: float | None = None,
    idempotency_key: str | None = None,
) -> dict:
    return _update_user_impl(
        config,
        target_id,
        responsible,
        confirmacao_pin,
        nome=nome,
        login=login,
        ativo=ativo,
        origin=origin,
        now=now,
        idempotency_key=idempotency_key,
        method="PUT",
        operation=f"/api/v1/users/{int(target_id)}",
    )


def deactivate_user(
    config,
    target_id: int,
    responsible: Authenticated,
    confirmacao_pin: str,
    origin="desconhecido",
    now: float | None = None,
    idempotency_key: str | None = None,
) -> dict:
    return _update_user_impl(
        config,
        target_id,
        responsible,
        confirmacao_pin,
        nome=None,
        login=None,
        ativo=False,
        origin=origin,
        now=now,
        idempotency_key=idempotency_key,
        method="DELETE",
        operation=f"/api/v1/users/{int(target_id)}",
    )


def reset_pin(
    config,
    target_id: int,
    novo_pin: str,
    responsible: Authenticated,
    confirmacao_pin: str,
    origin="desconhecido",
    now: float | None = None,
    idempotency_key: str | None = None,
) -> dict:
    validate_new_pin(novo_pin)
    salt, digest = hash_pin_with_new_salt_guarded(config, novo_pin)

    def apply(db, actor_row, tx_now):
        target = _require_target(db, target_id)
        db.execute(
            """UPDATE usuarios SET pin_hash=?, pin_salt=?, trocar_pin=1,
                   atualizado_em=CURRENT_TIMESTAMP WHERE id=?""",
            (digest, salt, target["id"]),
        )
        revoked = revoke_user_sessions(db, target["id"], "pin_redefinido", tx_now)
        actor = audit.actor_label(actor_row["user_id"], actor_row["login"])
        audit.record(db, actor, "pin_redefinido", "usuarios", target["id"])
        if revoked:
            audit.record(db, actor, "sessoes_revogadas", "usuarios", target["id"])
        return 200, {"usuario": safe_user(_fetch_user(db, target["id"]))}

    response = run_authorized_mutation(
        config,
        responsible,
        confirmacao_pin,
        origin,
        now,
        allow_pin_change=False,
        method="POST",
        operation=f"/api/v1/users/{int(target_id)}/reset-pin",
        payload={"novo_pin": novo_pin, "confirmacao_pin": confirmacao_pin},
        idempotency_key=idempotency_key,
        apply=apply,
    )
    return response["usuario"]


def create_first_account(
    config, nome: str, login: str, pin: str, now: float | None = None
) -> dict:
    """Procedimento local administrativo; recusa-se a rodar após a primeira conta."""
    clean_nome = validate_name(nome)
    clean_login = validate_login(login)
    validate_new_pin(pin)
    salt, digest = hash_pin_with_new_salt_guarded(config, pin)
    initialize(config.database_path)
    outcome = None
    result = None
    with connect(config.database_path) as db:
        db.execute("BEGIN IMMEDIATE")
        if db.execute("SELECT count(*) FROM usuarios").fetchone()[0] > 0:
            outcome = ApiError(
                409,
                "primeira_conta_ja_definida",
                "A conta inicial já foi definida. Use o gerenciamento de usuários.",
            )
        else:
            new_id = db.execute(
                "SELECT COALESCE(max(id),0)+1 FROM usuarios"
            ).fetchone()[0]
            db.execute(
                """INSERT INTO usuarios(id,nome,login,pin_hash,pin_salt,ativo,trocar_pin)
                   VALUES (?,?,?,?,?,1,0)""",
                (new_id, clean_nome, clean_login, digest, salt),
            )
            audit.record(db, "cli:primeira_conta", "usuario_criado", "usuarios", new_id)
            result = safe_user(_fetch_user(db, new_id))
    if outcome is not None:
        raise outcome
    return result
