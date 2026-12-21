"""Concorrência controlada, persistência e recuperação com dados sintéticos."""
from concurrent.futures import ThreadPoolExecutor
from dataclasses import replace
import os
import subprocess
import sys
import threading

import pytest
from fastapi import Depends
from fastapi.testclient import TestClient

from app.backend import auth_service as auth, user_service as users, security, idempotency
from app.backend.config import Settings
from app.backend.dependencies import ready_user
from app.backend.errors import ApiError
from app.backend.main import create_app
from app.database.connection import connect
from app.services import backups


@pytest.fixture
def account(tmp_path):
    cfg = Settings(database_path=tmp_path / "dados" / "sintetico.db")
    users.create_first_account(cfg, "Operadora", "teste", "083619")
    token = auth.login(cfg, "teste", "083619").token
    return cfg, token, auth.get_session(cfg, token)


def create(cfg, session, key="intencao", pin="245731", confirm="083619"):
    return users.create_user(cfg, "Pessoa", "segunda", pin, session, confirm,
                             idempotency_key=key)


def test_concurrent_replay_restart_and_revocation(account):
    cfg, token, session = account
    barrier = threading.Barrier(2)

    def send(_):
        barrier.wait(timeout=5)
        return create(cfg, session)

    with ThreadPoolExecutor(2) as pool:
        first, second = pool.map(send, range(2))
    assert first == second and first["id"] == 2
    # Outro processo tem cache vazio e usa a mesma base, sem receber token no argv.
    subprocess.run([sys.executable, "-c", """
from app.backend import auth_service as a, user_service as u
from app.backend.config import Settings
from pathlib import Path
import sys
cfg = Settings(database_path=Path(sys.argv[1]))
session = a.get_session(cfg, a.login(cfg, "teste", "083619").token)
assert u.create_user(cfg, "Pessoa", "segunda", "245731", session, "083619",
                     idempotency_key="intencao")["id"] == 2
""", str(cfg.database_path)], check=True)
    secret = cfg.database_path.parent / "idempotencia.secret"
    assert len(secret.read_bytes()) == 32
    if os.name == "posix":
        assert secret.stat().st_mode & 0o777 == 0o600
    with connect(cfg.database_path) as db:
        assert db.execute("SELECT count(*) FROM auditoria WHERE acao='usuario_criado' AND registro_id=2").fetchone()[0] == 1
        rows = db.execute("SELECT * FROM idempotencia").fetchall()
        assert len(rows) == 1
        row = rows[0]
        assert len(row["requisicao_hmac"]) == 64 and row["status_http"] == 201
        assert "pin_hash" not in row["resposta_json"]
        for sensitive in ("245731", "083619", token, "Authorization", "intencao"):
            assert sensitive not in row["resposta_json"] and row["chave"] != sensitive
    with pytest.raises(ApiError) as conflict:
        create(cfg, session, pin="542123")
    assert conflict.value.status_code == 409 and conflict.value.code == "chave_idempotencia_reutilizada"
    with pytest.raises(ApiError) as wrong:
        create(cfg, session, confirm="000000")
    assert wrong.value.code == "confirmacao_invalida"
    auth.logout(cfg, session)
    with pytest.raises(ApiError) as denied:
        create(cfg, session)
    assert denied.value.status_code == 401


def test_capacity_rolls_back_and_expiration_releases_key(account):
    cfg, _, session = account
    cfg = replace(cfg, idempotency_max_records=1)
    create(cfg, session)
    with pytest.raises(ApiError) as error:
        users.update_user(cfg, 2, session, "083619", nome="Outra", idempotency_key="outra")
    assert error.value.status_code == 503
    with connect(cfg.database_path) as db:
        assert db.execute("SELECT nome FROM usuarios WHERE id=2").fetchone()[0] == "PESSOA"
        assert not db.execute("SELECT 1 FROM auditoria WHERE acao='usuario_editado'").fetchone()
        expires = db.execute("SELECT expira_em FROM idempotencia").fetchone()[0]
        idempotency.cleanup(db, cfg, expires - 1)
        assert db.execute("SELECT count(*) FROM idempotencia").fetchone()[0] == 1
        idempotency.cleanup(db, cfg, expires)
        assert db.execute("SELECT count(*) FROM idempotencia").fetchone()[0] == 0
    assert users.update_user(cfg, 2, session, "083619", nome="Outra", idempotency_key="outra")["nome"] == "OUTRA"


@pytest.mark.parametrize("action", ["logout", "reset", "disable", "mandatory", "expire", "credentials"])
def test_revocation_before_transaction(account, monkeypatch, action):
    cfg, _, admin = account
    create(cfg, admin)
    victim = auth.get_session(cfg, auth.login(cfg, "segunda", "245731").token)
    entered, release = threading.Event(), threading.Event()
    real = auth.verify_pin_guarded

    def pause(config, pin, *args):
        result = real(config, pin, *args)
        if pin == "245731":
            entered.set()
            assert release.wait(5)
        return result

    monkeypatch.setattr(auth, "verify_pin_guarded", pause)
    with ThreadPoolExecutor(1) as pool:
        future = pool.submit(users.update_user, cfg, 1, victim, "245731", nome="Indevido")
        try:
            assert entered.wait(5)
            if action == "logout":
                auth.logout(cfg, victim)
            elif action == "reset":
                users.reset_pin(cfg, 2, "618432", admin, "083619")
            elif action == "disable":
                users.deactivate_user(cfg, 2, admin, "083619")
            else:
                with connect(cfg.database_path) as db:
                    db.execute("PRAGMA busy_timeout=100")
                    db.execute("BEGIN IMMEDIATE")
                    if action == "mandatory":
                        db.execute("UPDATE usuarios SET trocar_pin=1 WHERE id=2")
                    elif action == "expire":
                        db.execute("UPDATE sessoes SET expira_absoluta_em=1 WHERE usuario_id=2")
                    else:
                        db.execute("UPDATE usuarios SET pin_hash=randomblob(32) WHERE id=2")
        finally:
            release.set()
        with pytest.raises(ApiError) as denied:
            future.result()
        assert denied.value.status_code == (403 if action == "mandatory" else 401)
    assert users.list_users(cfg)[0]["nome"] == "OPERADORA"


def test_simultaneous_actor_context(account):
    cfg, token, admin = account
    create(cfg, admin)
    second = auth.login(cfg, "segunda", "245731").token
    app = create_app(cfg)
    barrier = threading.Barrier(2)

    @app.get("/_actor")
    def record(session=Depends(ready_user)):
        barrier.wait(timeout=5)
        with connect(cfg.database_path) as db:
            db.execute("INSERT INTO unidades(nome) VALUES (?)", (session.user["login"],))
        return {"ok": True}

    with TestClient(app) as client, ThreadPoolExecutor(2) as pool:
        def call(value):
            return client.get("/_actor", headers={"Authorization": "Bearer " + value}).status_code
        assert list(pool.map(call, [token, second])) == [200, 200]
    with connect(cfg.database_path) as db:
        assert dict(db.execute("""SELECT u.nome,a.ator FROM auditoria a JOIN unidades u
            ON u.id=a.registro_id WHERE a.entidade='unidades'""")) == {
                "TESTE": "usuario:1:TESTE", "SEGUNDA": "usuario:2:SEGUNDA"}


def test_shared_origin_and_bounded_attempts(account):
    cfg, _, session = account
    create(cfg, session)
    cfg = replace(cfg, lockout_max_failures_origin=1, lockout_max_failures_account_origin=2,
                  lockout_max_records=6)
    for i in range(7):
        with pytest.raises(ApiError) as failed:
            auth.login(cfg, f"ausente{i}", "000000", "127.0.0.1", now=100+i)
        assert failed.value.status_code == 401
    with pytest.raises(ApiError) as locked:
        auth.login(cfg, "ausente6", "000000", "127.0.0.1", now=107)
    assert locked.value.status_code == 429
    assert auth.login(cfg, "segunda", "245731", "127.0.0.1", now=108).user["id"] == 2
    with connect(cfg.database_path) as db:
        assert db.execute("SELECT count(*) FROM tentativas_login").fetchone()[0] <= 6
        auth.cleanup_attempts(db, cfg, 108 + cfg.lockout_retention_seconds)
        assert db.execute("SELECT count(*) FROM tentativas_login").fetchone()[0] == 0


def test_crypto_saturation_and_recovery(account):
    cfg, _, _ = account
    cfg = replace(cfg, crypto_max_concurrency=1, crypto_wait_seconds=0.1)
    with security.crypto_slot(cfg), ThreadPoolExecutor(1) as pool:
        with pytest.raises(ApiError) as busy:
            pool.submit(auth.login, cfg, "teste", "083619").result()
        assert busy.value.status_code == 503 and busy.value.code == "servico_ocupado"
    assert auth.login(cfg, "teste", "083619").user["id"] == 1


def test_reject_unencrypted_incoming_auth(account, tmp_path):
    cfg, token, _ = account
    raw = tmp_path / "raw.db"
    archive = tmp_path / "inseguro.sstbackup"
    backups._snapshot_to(cfg.database_path, raw)
    backups._write_archive(raw, archive, "")
    for operation in (backups.verify_backup, backups.restore_backup):
        with pytest.raises(ValueError, match="criptografia"):
            operation(cfg.database_path, archive)
    assert auth.get_session(cfg, token).user["id"] == 1


def test_revoked_read_and_mandatory_replay(account):
    from app.backend import audit
    cfg, token, session = account
    create(cfg, session)
    with connect(cfg.database_path) as db:
        db.execute("UPDATE usuarios SET trocar_pin=1 WHERE id=1")
    for operation in (lambda: create(cfg, session), lambda: users.list_users(cfg, session),
                      lambda: audit.list_events(cfg, session=session)):
        with pytest.raises(ApiError) as error:
            operation()
        assert error.value.status_code == 403
    auth.logout(cfg, session)
    with pytest.raises(ApiError) as denied:
        users.list_users(cfg, session)
    assert denied.value.status_code == 401


def test_legacy_without_accounts_cannot_replace_v2(account, tmp_path):
    from app.database.connection import initialize
    cfg, token, _ = account
    path = tmp_path / "sem_contas.db"
    initialize(path)
    archive = tmp_path / "legado.sstbackup"
    backups.create_backup(path, archive, "SenhaDeTeste")
    with pytest.raises(ValueError, match="incompatível"):
        backups.restore_backup(cfg.database_path, archive, "SenhaDeTeste")
    assert auth.get_session(cfg, token).user["id"] == 1


def test_touch_interval_and_idle_cleanup(account):
    cfg, _, _ = account
    cfg = replace(cfg, session_inactivity_seconds=30, session_touch_interval_seconds=5)
    token = auth.login(cfg, "teste", "083619", now=100).token
    for now in range(101, 110):
        session = auth.get_session(cfg, token, now=now)
        with connect(cfg.database_path) as db:
            assert db.execute("SELECT ultimo_acesso_em FROM sessoes WHERE id=?",
                              (session.session_id,)).fetchone()[0] == (100 if now < 105 else 105)
    # O acesso em memória de 109 ainda é válido durante outro login em 136.
    auth.login(cfg, "teste", "083619", now=136)
    assert auth.get_session(cfg, token, now=137).session_id == session.session_id
    with pytest.raises(ApiError):
        auth.get_session(cfg, token, now=167)


def test_sqlite_error_does_not_leak_path(account, monkeypatch):
    import sqlite3
    cfg, token, _ = account
    def unavailable(*args, **kwargs):
        raise sqlite3.OperationalError("database is locked SELECT " + str(cfg.database_path))
    monkeypatch.setattr(users, "list_users", unavailable)
    with TestClient(create_app(cfg)) as client:
        response = client.get("/api/v1/users", headers={"Authorization": f"Bearer {token}"})
    assert response.status_code == 503 and response.headers["Retry-After"] == "1"
    assert str(cfg.database_path) not in response.text and "SELECT" not in response.text
