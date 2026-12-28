"""Autenticação multiusuário, proteção de tentativas e sessões opacas."""
from __future__ import annotations

from contextlib import contextmanager
from dataclasses import dataclass
import ipaddress
import threading

from app.backend import audit, idempotency
from app.backend.account_rules import (
    now_ts,
    safe_user,
    validate_login,
    validate_new_pin,
)
from app.backend.errors import (
    ApiError,
    authentication_failed,
    pin_change_required,
    session_invalid,
    too_many_attempts,
)
from app.backend.security import (
    burn_dummy_verification_guarded,
    generate_token,
    hash_pin_with_new_salt_guarded,
    hash_token,
    verify_pin_guarded,
)
from app.backend.proxy import is_trusted_proxy
from app.services.session import actor
from app.database.connection import connect
from app.services.text_rules import normalize_name


@dataclass(frozen=True)
class LoginResult:
    token: str
    user: dict
    session_id: int
    expira_absoluta_em: float
    expira_inatividade_em: float


@dataclass(frozen=True)
class Authenticated:
    user: dict
    session_id: int
    token_hash: str
    expira_absoluta_em: float
    expira_inatividade_em: float


@dataclass(frozen=True)
class _ReauthPrep:
    origin: str
    snapshot: tuple | None
    pin_ok: bool | None
    outcome: ApiError | None = None


@dataclass(frozen=True)
class _ReauthRetry:
    pass


_RETRY = _ReauthRetry()

# Último instante de acesso observado em memória; reduz escritas em leituras
# autenticadas frequentes sem antecipar a expiração por inatividade.
_TOUCH_CACHE: dict[str, float] = {}
_TOUCH_LOCK = threading.Lock()


def _origin(origin) -> str:
    value = str(origin or "desconhecido").strip()
    return value[:128] or "desconhecido"


def is_shared_origin(origin) -> bool:
    value = _origin(origin)
    try:
        address = ipaddress.ip_address(value)
        return bool(address.is_loopback or address.is_unspecified)
    except ValueError:
        pass
    return value.lower() in {"desconhecido", "invalido", "inválido", "testclient"}


def login_attempt_keys(login: str, origin: str) -> list[tuple[str, int]]:
    keys = [
        (f"conta_origem:{login}:{_origin(origin)}", 0),
        (f"conta:{login}", 0),
    ]
    # Origens compartilhadas (loopback/desconhecida) não recebem bloqueio
    # global de origem, para não derrubar todos os usuários do mesmo ambiente.
    if not is_shared_origin(origin):
        keys.append((f"origem:{_origin(origin)}", 0))
    return keys


def reauth_attempt_keys(user_id: int, origin: str) -> list[tuple[str, int]]:
    return [
        (f"reauth:{int(user_id)}:{_origin(origin)}", 0),
        (f"reauth_conta:{int(user_id)}", 0),
    ]


def _limits(keys, config, reauth: bool = False) -> list[tuple[str, int]]:
    result = []
    for key, _ in keys:
        if reauth:
            if key.startswith("reauth_conta:"):
                limit = config.lockout_max_failures_account
            else:
                limit = config.lockout_max_failures_account_origin
        elif key.startswith("conta_origem:"):
            limit = config.lockout_max_failures_account_origin
        elif key.startswith("conta:"):
            limit = config.lockout_max_failures_account
        else:
            limit = config.lockout_max_failures_origin
        result.append((key, limit))
    return result


def lockout_retry_after(db, keys, now: float) -> float:
    if not keys:
        return 0.0
    placeholders = ",".join("?" for _ in keys)
    row = db.execute(
        f"SELECT max(bloqueado_ate) FROM tentativas_login WHERE chave IN ({placeholders})",
        tuple(key for key, _ in keys),
    ).fetchone()
    blocked_until = float(row[0] or 0) if row else 0.0
    return max(0.0, blocked_until - now)


def register_attempt_failure(
    db, keys, config, now: float, reauth: bool = False
) -> float:
    blocked_until = 0.0
    for key, limit in _limits(keys, config, reauth=reauth):
        row = db.execute(
            "SELECT falhas FROM tentativas_login WHERE chave=?", (key,)
        ).fetchone()
        failures = (int(row["falhas"]) if row else 0) + 1
        until = 0.0
        if failures >= limit:
            excess = failures - limit
            duration = min(
                config.lockout_base_seconds * (2 ** min(excess, 10)),
                config.lockout_max_seconds,
            )
            until = now + duration
            blocked_until = max(blocked_until, until)
        db.execute(
            """INSERT INTO tentativas_login(chave,falhas,bloqueado_ate,atualizado_em)
               VALUES (?,?,?,?)
               ON CONFLICT(chave) DO UPDATE SET
                   falhas=excluded.falhas,
                   bloqueado_ate=excluded.bloqueado_ate,
                   atualizado_em=excluded.atualizado_em""",
            (key, failures, until, now),
        )
    cleanup_attempts(db, config, now)
    if db.execute("SELECT count(*) FROM tentativas_login").fetchone()[0] > config.lockout_max_records:
        # Não remover bloqueios ativos para liberar espaço a outra origem.
        raise too_many_attempts(config.lockout_base_seconds)
    return blocked_until


def clear_attempt_keys(db, keys) -> None:
    if not keys:
        return
    placeholders = ",".join("?" for _ in keys)
    db.execute(
        f"DELETE FROM tentativas_login WHERE chave IN ({placeholders})",
        tuple(key for key, _ in keys),
    )


def cleanup_attempts(db, config, now: float) -> None:
    cutoff = now - config.lockout_retention_seconds
    db.execute(
        "DELETE FROM tentativas_login WHERE bloqueado_ate <= ? AND atualizado_em <= ?",
        (now, cutoff),
    )
    count = db.execute("SELECT count(*) FROM tentativas_login").fetchone()[0]
    if count > config.lockout_max_records:
        excess = count - config.lockout_max_records
        db.execute(
            """DELETE FROM tentativas_login WHERE chave IN (
                   SELECT chave FROM tentativas_login
                   WHERE bloqueado_ate <= ? ORDER BY atualizado_em ASC LIMIT ?)""",
            (now, excess),
        )


def cleanup_sessions(db, now: float) -> None:
    # Expiradas são removidas; revogadas permanecem por até 7 dias para
    # conferência operacional antes da limpeza.
    db.execute(
        """DELETE FROM sessoes
           WHERE expira_absoluta_em <= ?
              OR (revogada_em IS NOT NULL AND revogada_em <= ?)""",
        (now, now - 7 * 24 * 60 * 60),
    )
    with _TOUCH_LOCK:
        for token_hash in list(_TOUCH_CACHE):
            # A limpeza definitiva do cache é oportunista; entradas são
            # sobrescritas/descartadas ao revalidar a sessão.
            if len(_TOUCH_CACHE) > 10000:
                _TOUCH_CACHE.pop(token_hash, None)


def revoke_user_sessions(
    db, user_id: int, reason: str, now: float, keep_session_id: int | None = None
) -> int:
    if keep_session_id is None:
        cursor = db.execute(
            """UPDATE sessoes SET revogada_em=?, motivo_revogacao=?
               WHERE usuario_id=? AND revogada_em IS NULL""",
            (now, reason, user_id),
        )
    else:
        cursor = db.execute(
            """UPDATE sessoes SET revogada_em=?, motivo_revogacao=?
               WHERE usuario_id=? AND id<>? AND revogada_em IS NULL""",
            (now, reason, user_id, keep_session_id),
        )
    with _TOUCH_LOCK:
        for token_hash, row in list(_session_touch_rows(db, user_id)):
            _TOUCH_CACHE.pop(token_hash, None)
    return cursor.rowcount


def _session_touch_rows(db, user_id: int):
    for row in db.execute(
        "SELECT token_hash FROM sessoes WHERE usuario_id=?", (user_id,)
    ):
        yield row["token_hash"], row


def _effective_last_access(token_hash: str, persisted: float) -> float:
    with _TOUCH_LOCK:
        cached = _TOUCH_CACHE.get(token_hash)
    return max(float(persisted), float(cached)) if cached is not None else float(persisted)


def _session_expired(row, config, now: float, token_hash: str) -> bool:
    if row["revogada_em"] is not None:
        return True
    if now >= float(row["expira_absoluta_em"]):
        return True
    effective = _effective_last_access(token_hash, row["ultimo_acesso_em"])
    return now >= effective + float(config.session_inactivity_seconds)


def _session_row(db, session_id, token_hash, user_id=None):
    sql = """SELECT s.id AS session_id, s.usuario_id, s.revogada_em,
                    s.expira_absoluta_em, s.expira_inatividade_em,
                    s.ultimo_acesso_em, s.token_hash,
                    u.id AS user_id, u.nome, u.login, u.ativo, u.trocar_pin,
                    u.pin_hash, u.pin_salt, u.criado_em, u.atualizado_em
             FROM sessoes s JOIN usuarios u ON u.id=s.usuario_id
             WHERE s.id=? AND s.token_hash=?"""
    params: list = [int(session_id), str(token_hash)]
    if user_id is not None:
        sql += " AND s.usuario_id=?"
        params.append(int(user_id))
    return db.execute(sql, tuple(params)).fetchone()


def check_session_in_tx(
    db,
    config,
    auth: Authenticated,
    now: float,
    *,
    allow_pin_change: bool = False,
    account_row=None,
):
    """Revalida a sessão e a conta dentro da transação corrente.

    Retorna (linha_usuario, None) ou (None, ApiError). Revogação/expiração e
    evento de conta inativa são aplicados no banco da transação para commit
    junto com a contabilização de falhas, quando houver.
    """
    row = _session_row(db, auth.session_id, auth.token_hash, auth.user["id"])
    if row is None:
        return None, session_invalid()
    if _session_expired(row, config, now, auth.token_hash):
        if row["revogada_em"] is None and now >= float(row["expira_absoluta_em"]):
            db.execute("DELETE FROM sessoes WHERE id=?", (row["session_id"],))
        with _TOUCH_LOCK:
            _TOUCH_CACHE.pop(auth.token_hash, None)
        return None, session_invalid()
    if not row["ativo"]:
        db.execute(
            """UPDATE sessoes SET revogada_em=?, motivo_revogacao='conta_inativa'
               WHERE id=? AND revogada_em IS NULL""",
            (now, row["session_id"]),
        )
        with _TOUCH_LOCK:
            _TOUCH_CACHE.pop(auth.token_hash, None)
        return None, session_invalid()
    if row["trocar_pin"] and not allow_pin_change:
        return None, pin_change_required()
    return row, None


@contextmanager
def authorized_read(config, session):
    """A autorização e a consulta observam o mesmo snapshot WAL."""
    with connect(config.database_path) as db:
        db.execute("BEGIN")
        row = _session_row(db, session.session_id, session.token_hash, session.user["id"])
        if row is None or not row["ativo"] or _session_expired(row, config, now_ts(None), session.token_hash):
            raise session_invalid()
        if row["trocar_pin"]:
            raise pin_change_required()
        yield db


def _prepare_reauth(
    config,
    auth: Authenticated,
    confirmacao_pin: str,
    origin,
    now: float,
    *,
    allow_pin_change: bool,
) -> _ReauthPrep:
    origin = _origin(origin)
    with connect(config.database_path) as db:
        row = _session_row(db, auth.session_id, auth.token_hash, auth.user["id"])
        retry = lockout_retry_after(db, reauth_attempt_keys(auth.user["id"], origin), now)
    if row is None:
        return _ReauthPrep(origin, None, False, session_invalid())
    if _session_expired(row, config, now, auth.token_hash):
        return _ReauthPrep(origin, None, False, session_invalid())
    if not row["ativo"]:
        return _ReauthPrep(origin, None, False, session_invalid())
    if row["trocar_pin"] and not allow_pin_change:
        return _ReauthPrep(origin, None, False, pin_change_required())
    snapshot = (
        int(row["user_id"]),
        row["login"],
        bytes(row["pin_hash"]),
        bytes(row["pin_salt"]),
        int(row["ativo"]),
        int(row["trocar_pin"]),
    )
    pin_text = confirmacao_pin if isinstance(confirmacao_pin, str) else ""
    pin_ok = None if retry > 0 else verify_pin_guarded(
        config, pin_text, bytes(row["pin_salt"]), bytes(row["pin_hash"])
    )
    return _ReauthPrep(origin, snapshot, pin_ok)


def _authorize_reauth_in_tx(
    db,
    config,
    auth: Authenticated,
    prep: _ReauthPrep,
    now: float,
    *,
    allow_pin_change: bool,
):
    actor_row, error = check_session_in_tx(
        db, config, auth, now, allow_pin_change=allow_pin_change
    )
    if error is not None:
        return None, error
    fresh = (
        int(actor_row["user_id"]),
        actor_row["login"],
        bytes(actor_row["pin_hash"]),
        bytes(actor_row["pin_salt"]),
        int(actor_row["ativo"]),
        int(actor_row["trocar_pin"]),
    )
    if prep.snapshot is None or fresh != prep.snapshot:
        # Credencial/conta mudou entre a verificação fora do lock e a
        # transação; refazer a verificação antes de qualquer efeito.
        return None, _RETRY
    keys = _limits(
        reauth_attempt_keys(actor_row["user_id"], prep.origin), config, reauth=True
    )
    retry = lockout_retry_after(db, keys, now)
    actor = audit.actor_label(actor_row["user_id"], actor_row["login"])
    if retry > 0:
        audit.record(db, actor, "reautenticacao_falhou", "usuarios", actor_row["user_id"])
        return None, too_many_attempts(retry)
    if prep.pin_ok is None:
        return None, _RETRY
    if prep.pin_ok:
        clear_attempt_keys(db, keys)
        return actor_row, None
    blocked = register_attempt_failure(db, keys, config, now, reauth=True)
    audit.record(db, actor, "reautenticacao_falhou", "usuarios", actor_row["user_id"])
    if blocked > now:
        return None, too_many_attempts(blocked - now)
    return None, ApiError(401, "confirmacao_invalida", "PIN de confirmação inválido.")


def run_authorized_mutation(
    config,
    auth: Authenticated,
    confirmacao_pin: str,
    origin,
    now: float | None,
    *,
    allow_pin_change: bool,
    method: str,
    operation: str,
    payload,
    idempotency_key: str | None,
    apply,
):
    """Reautentica fora do lock e aplica mutação em transação curta.

    `apply(db, actor_row, now)` devolve `(status_http, resposta)` ou levanta
    ApiError que deve reverter a transação. A idempotência, quando presente,
    é gravada na mesma transação do efeito e da auditoria.
    """
    current = now_ts(now)
    key = idempotency.normalize_key(idempotency_key) if idempotency_key is not None else None
    request_fp = (
        idempotency.fingerprint(config, method, operation, payload) if key else None
    )
    for attempt in range(3):
        prep = _prepare_reauth(
            config,
            auth,
            confirmacao_pin,
            origin,
            current,
            allow_pin_change=allow_pin_change,
        )
        if prep.outcome is not None:
            raise prep.outcome
        outcome = None
        result = None
        retry_needed = False
        with connect(config.database_path) as db:
            db.execute("BEGIN IMMEDIATE")
            current = now_ts(now)
            actor_row, auth_error = _authorize_reauth_in_tx(
                db, config, auth, prep, current, allow_pin_change=allow_pin_change
            )
            if isinstance(auth_error, _ReauthRetry):
                retry_needed = True
            elif auth_error is not None:
                outcome = auth_error
            else:
                if key:
                    replay = idempotency.lookup(
                        db,
                        config,
                        user_id=actor_row["user_id"],
                        method=method,
                        operation=operation,
                        key=key,
                        request_fingerprint=request_fp,
                        now=current,
                    )
                    if replay is not None:
                        _, result = replay
                    else:
                        status_code, response = apply(db, actor_row, current)
                        idempotency.store(
                            db,
                            config,
                            user_id=actor_row["user_id"],
                            method=method,
                            operation=operation,
                            key=key,
                            request_fingerprint=request_fp,
                            status_http=status_code,
                            response=response,
                            now=current,
                        )
                        result = response
                else:
                    _, result = apply(db, actor_row, current)
        if retry_needed:
            if attempt == 2:
                raise session_invalid()
            continue
        if outcome is not None:
            raise outcome
        return result
    raise session_invalid()


def run_session_mutation(
    config,
    auth: Authenticated,
    *,
    method: str,
    operation: str,
    payload,
    idempotency_key: str | None,
    apply,
    now: float | None = None,
    require_key: bool = True,
):
    """Mutação operacional (sem reautenticação por PIN) em transação única.

    Sob BEGIN IMMEDIATE: revalida sessão e conta, resolve o replay, executa
    `apply(db)` -> (status_http, resposta) e grava a idempotência. Auditoria,
    versão e revisão são gravadas na mesma transação; qualquer erro reverte tudo.
    """
    # Cadastros exigem a chave; as contas continuam a aceitá-la como opcional.
    key = (idempotency.normalize_key(idempotency_key)
           if require_key or idempotency_key is not None else None)
    request_fp = idempotency.fingerprint(config, method, operation, payload) if key else None
    with connect(config.database_path) as db:
        db.execute("BEGIN IMMEDIATE")
        current = now_ts(now)
        actor_row, error = check_session_in_tx(db, config, auth, current)
        if error is None:
            scope = dict(user_id=actor_row["user_id"], method=method, operation=operation, key=key)
            replay = idempotency.lookup(
                db, config, request_fingerprint=request_fp, now=current, **scope) if key else None
            if replay is not None:
                result = replay
            else:
                context = actor.set(audit.actor_label(actor_row["user_id"], actor_row["login"]))
                try:
                    result = apply(db)
                finally:
                    actor.reset(context)
                if key:
                    idempotency.store(
                        db, config, request_fingerprint=request_fp, status_http=result[0],
                        response=result[1], now=current, **scope)
    if error is not None:
        raise error
    return result


def _validated_attempt_login(username) -> str:
    try:
        return validate_login(username)
    except ApiError:
        if isinstance(username, str):
            return normalize_name(username)[:80] or "invalido"
        return "invalido"


def login(
    config, username, pin: str, origin="desconhecido", now: float | None = None
) -> LoginResult:
    current = now_ts(now)
    login_norm = _validated_attempt_login(username)
    origin = _origin(origin)
    pin_text = pin if isinstance(pin, str) else ""
    outcome = None
    result = None
    attempt_keys = login_attempt_keys(login_norm, origin)
    if config.trust_proxy_headers:
        if is_trusted_proxy(config, origin):
            attempt_keys = [pair for pair in attempt_keys if not pair[0].startswith("origem:")]
    for _attempt in range(3):
        keys = _limits(attempt_keys, config)
        with connect(config.database_path) as db:
            row = db.execute(
                "SELECT * FROM usuarios WHERE login=? COLLATE NOCASE", (login_norm,)
            ).fetchone()
            retry = lockout_retry_after(db, keys, current)
        snapshot = None if row is None else (
            int(row["id"]),
            row["login"],
            int(row["ativo"]),
            bytes(row["pin_hash"]),
            bytes(row["pin_salt"]),
        )
        if retry > 0:
            with connect(config.database_path) as db:
                db.execute("BEGIN IMMEDIATE")
                cleanup_attempts(db, config, current)
                keys = _limits(attempt_keys, config)
                retry = lockout_retry_after(db, keys, current)
                if retry > 0:
                    audit.record(
                        db,
                        audit.attempted_actor(login_norm),
                        "login_bloqueado",
                        "autenticacao",
                        row["id"] if row is not None else None,
                    )
                    outcome = too_many_attempts(retry)
            if outcome is not None:
                break
            continue
        # Verificação scrypt fora de qualquer transação de escrita.
        if row is not None:
            valid_pin = verify_pin_guarded(
                config, pin_text, bytes(row["pin_salt"]), bytes(row["pin_hash"])
            )
        else:
            burn_dummy_verification_guarded(config, pin_text)
            valid_pin = False
        changed = False
        outcome = None
        result = None
        with connect(config.database_path) as db:
            db.execute("BEGIN IMMEDIATE")
            current = now_ts(now)
            cleanup_attempts(db, config, current)
            keys = _limits(attempt_keys, config)
            retry = lockout_retry_after(db, keys, current)
            fresh = db.execute(
                "SELECT * FROM usuarios WHERE login=? COLLATE NOCASE", (login_norm,)
            ).fetchone()
            fresh_snapshot = None if fresh is None else (
                int(fresh["id"]),
                fresh["login"],
                int(fresh["ativo"]),
                bytes(fresh["pin_hash"]),
                bytes(fresh["pin_salt"]),
            )
            if fresh_snapshot != snapshot:
                changed = True
            elif retry > 0:
                audit.record(
                    db,
                    audit.attempted_actor(login_norm),
                    "login_bloqueado",
                    "autenticacao",
                    fresh["id"] if fresh is not None else None,
                )
                outcome = too_many_attempts(retry)
            elif fresh is None or not fresh["ativo"] or not valid_pin:
                blocked = register_attempt_failure(db, keys, config, current)
                audit.record(
                    db,
                    audit.attempted_actor(login_norm),
                    "login_falhou",
                    "autenticacao",
                    fresh["id"] if fresh is not None else None,
                )
                if blocked > current:
                    audit.record(
                        db,
                        audit.attempted_actor(login_norm),
                        "login_bloqueado",
                        "autenticacao",
                        fresh["id"] if fresh is not None else None,
                    )
                    outcome = too_many_attempts(blocked - current)
                else:
                    outcome = authentication_failed()
            else:
                # Sucesso limpa conta+origem e conta global, mas não o
                # contador global de origem (evita reset por conta própria).
                account_keys = [pair for pair in keys if not pair[0].startswith("origem:")]
                clear_attempt_keys(db, account_keys)
                cleanup_sessions(db, current)
                token = generate_token()
                token_hash = hash_token(token)
                exp_abs = current + config.session_absolute_seconds
                exp_inat = current + config.session_inactivity_seconds
                cursor = db.execute(
                    """INSERT INTO sessoes(
                           usuario_id,token_hash,criada_em,ultimo_acesso_em,
                           expira_absoluta_em,expira_inatividade_em)
                       VALUES (?,?,?,?,?,?)""",
                    (fresh["id"], token_hash, current, current, exp_abs, exp_inat),
                )
                audit.record(
                    db,
                    audit.actor_label(fresh["id"], fresh["login"]),
                    "login",
                    "usuarios",
                    fresh["id"],
                )
                result = LoginResult(
                    token=token,
                    user=safe_user(fresh),
                    session_id=cursor.lastrowid,
                    expira_absoluta_em=exp_abs,
                    expira_inatividade_em=exp_inat,
                )
        if changed:
            continue
        break
    if outcome is not None:
        raise outcome
    if result is None:
        raise authentication_failed()
    return result


def get_session(
    config, token: str, now: float | None = None, *, touch: bool = True
) -> Authenticated:
    """`touch=False` valida sem renovar a inatividade (consultas automáticas)."""
    current = now_ts(now)
    if not isinstance(token, str) or not token or len(token) > 512:
        raise session_invalid()
    token_hash = hash_token(token)
    with connect(config.database_path) as db:
        row = db.execute(
            """SELECT s.id AS session_id, s.revogada_em, s.expira_absoluta_em,
                      s.expira_inatividade_em, s.ultimo_acesso_em, s.token_hash,
                      u.id AS user_id, u.nome, u.login, u.ativo, u.trocar_pin,
                      u.criado_em, u.atualizado_em
               FROM sessoes s JOIN usuarios u ON u.id=s.usuario_id
               WHERE s.token_hash=?""",
            (token_hash,),
        ).fetchone()
    if row is None:
        raise session_invalid()
    if _session_expired(row, config, current, token_hash):
        if row["revogada_em"] is None:
            with connect(config.database_path) as db:
                db.execute("BEGIN IMMEDIATE")
                db.execute(
                    """DELETE FROM sessoes WHERE id=? AND token_hash=? AND revogada_em IS NULL
                       AND (expira_absoluta_em <= ? OR expira_inatividade_em <= ?)""",
                    (row["session_id"], token_hash, current, current),
                )
        with _TOUCH_LOCK:
            _TOUCH_CACHE.pop(token_hash, None)
        raise session_invalid()
    if not row["ativo"]:
        with connect(config.database_path) as db:
            db.execute("BEGIN IMMEDIATE")
            db.execute(
                """UPDATE sessoes SET revogada_em=?, motivo_revogacao='conta_inativa'
                   WHERE id=? AND token_hash=? AND revogada_em IS NULL""",
                (current, row["session_id"], token_hash),
            )
        with _TOUCH_LOCK:
            _TOUCH_CACHE.pop(token_hash, None)
        raise session_invalid()

    if not touch:
        return _authenticated(row, float(row["expira_inatividade_em"]))
    new_inactivity = min(
        current + config.session_inactivity_seconds,
        float(row["expira_absoluta_em"]),
    )
    effective_last = _effective_last_access(
        token_hash, float(row["ultimo_acesso_em"])
    )
    interval = float(config.session_touch_interval_seconds)
    should_persist = (
        current > float(row["ultimo_acesso_em"])
        and (
            interval <= 0
            or current - float(row["ultimo_acesso_em"]) >= interval
            or current > float(row["expira_inatividade_em"])
        )
    )
    if should_persist:
        with connect(config.database_path) as db:
            db.execute("BEGIN IMMEDIATE")
            current = now_ts(now)
            fresh = _session_row(
                db, row["session_id"], token_hash, row["user_id"]
            )
            if fresh is None or _session_expired(fresh, config, current, token_hash):
                if fresh is not None and fresh["revogada_em"] is None:
                    db.execute("DELETE FROM sessoes WHERE id=?", (fresh["session_id"],))
                with _TOUCH_LOCK:
                    _TOUCH_CACHE.pop(token_hash, None)
                raise session_invalid()
            if not fresh["ativo"]:
                db.execute(
                    """UPDATE sessoes SET revogada_em=?, motivo_revogacao='conta_inativa'
                       WHERE id=? AND revogada_em IS NULL""",
                    (current, fresh["session_id"]),
                )
                with _TOUCH_LOCK:
                    _TOUCH_CACHE.pop(token_hash, None)
                raise session_invalid()
            new_inactivity = min(
                current + config.session_inactivity_seconds,
                float(fresh["expira_absoluta_em"]),
            )
            db.execute(
                """UPDATE sessoes SET ultimo_acesso_em=?, expira_inatividade_em=?
                   WHERE id=? AND revogada_em IS NULL AND ultimo_acesso_em < ?""",
                (current, new_inactivity, fresh["session_id"], current),
            )
            row = fresh
    with _TOUCH_LOCK:
        if len(_TOUCH_CACHE) > 10000:
            _TOUCH_CACHE.clear()
        _TOUCH_CACHE[token_hash] = max(
            current, float(row["ultimo_acesso_em"]), effective_last, _TOUCH_CACHE.get(token_hash, 0)
        )
    return _authenticated(row, new_inactivity)


def _authenticated(row, inactivity: float) -> Authenticated:
    user = {
        "id": row["user_id"],
        "nome": row["nome"],
        "login": row["login"],
        "ativo": True,
        "trocar_pin": bool(row["trocar_pin"]),
        "criado_em": row["criado_em"],
        "atualizado_em": row["atualizado_em"],
    }
    return Authenticated(
        user=user,
        session_id=row["session_id"],
        token_hash=row["token_hash"],
        expira_absoluta_em=float(row["expira_absoluta_em"]),
        expira_inatividade_em=inactivity,
    )


def logout(config, auth: Authenticated, now: float | None = None) -> None:
    outcome = None
    with connect(config.database_path) as db:
        db.execute("BEGIN IMMEDIATE")
        current = now_ts(now)
        row, outcome = check_session_in_tx(db, config, auth, current, allow_pin_change=True)
        if outcome is None:
            cursor = db.execute(
                """UPDATE sessoes SET revogada_em=?, motivo_revogacao='logout'
                   WHERE id=? AND token_hash=? AND revogada_em IS NULL""",
                (current, auth.session_id, auth.token_hash),
            )
            if cursor.rowcount != 1:
                outcome = session_invalid()
            else:
                audit.record(
                    db,
                    audit.actor_label(row["user_id"], row["login"]),
                    "logout",
                    "usuarios",
                    row["user_id"],
                )
                with _TOUCH_LOCK:
                    _TOUCH_CACHE.pop(auth.token_hash, None)
    if outcome is not None:
        raise outcome


def change_own_pin(
    config,
    auth: Authenticated,
    current_pin: str,
    new_pin: str,
    origin="desconhecido",
    now: float | None = None,
) -> dict:
    validate_new_pin(new_pin)
    new_salt, new_hash = hash_pin_with_new_salt_guarded(config, new_pin)
    current = now_ts(now)
    origin = _origin(origin)
    for attempt in range(3):
        prep = _prepare_reauth(
            config, auth, current_pin, origin, current, allow_pin_change=True
        )
        if prep.outcome is not None:
            raise prep.outcome
        outcome = None
        updated_user = None
        retry_needed = False
        with connect(config.database_path) as db:
            db.execute("BEGIN IMMEDIATE")
            current = now_ts(now)
            actor_row, auth_error = _authorize_reauth_in_tx(
                db, config, auth, prep, current, allow_pin_change=True
            )
            if isinstance(auth_error, _ReauthRetry):
                retry_needed = True
            elif auth_error is not None:
                outcome = auth_error
            else:
                db.execute(
                    """UPDATE usuarios SET pin_hash=?, pin_salt=?, trocar_pin=0,
                           atualizado_em=CURRENT_TIMESTAMP WHERE id=?""",
                    (new_hash, new_salt, actor_row["user_id"]),
                )
                revoked = revoke_user_sessions(
                    db,
                    actor_row["user_id"],
                    "pin_alterado",
                    current,
                    keep_session_id=auth.session_id,
                )
                actor = audit.actor_label(actor_row["user_id"], actor_row["login"])
                audit.record(db, actor, "pin_alterado", "usuarios", actor_row["user_id"])
                if revoked:
                    audit.record(
                        db, actor, "sessoes_revogadas", "usuarios", actor_row["user_id"]
                    )
                fresh = db.execute(
                    "SELECT * FROM usuarios WHERE id=?", (actor_row["user_id"],)
                ).fetchone()
                updated_user = safe_user(fresh)
        if retry_needed:
            if attempt == 2:
                raise session_invalid()
            continue
        if outcome is not None:
            raise outcome
        return updated_user
    raise session_invalid()
