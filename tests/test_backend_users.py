"""Gerenciamento de contas: CRUD, reautenticação, lockout e última conta ativa."""
from concurrent.futures import ThreadPoolExecutor
import threading

import pytest
from fastapi.testclient import TestClient

from app.backend import auth_service, user_service
from app.backend.config import Settings
from app.backend.errors import ApiError
from app.backend.main import create_app
from app.backend.user_service import create_first_account, create_user
from app.database.connection import connect


def settings_for(directory, **overrides):
    values = dict(database_path=directory / "dados" / "controle.db")
    values.update(overrides)
    return Settings(**values).validated()


def _login(settings, login="cintia", pin="111111", origin="teste", now=None):
    result = auth_service.login(settings, login, pin, origin=origin, now=now)
    return auth_service.get_session(settings, result.token, now=now)


def test_user_crud_validation_and_audit_without_secrets(tmp_path):
    settings = settings_for(tmp_path)
    create_first_account(settings, "Cíntia Teste", "cintia", "111111")
    auth = _login(settings)

    with pytest.raises(ApiError) as info:
        create_user(settings, "RH Teste", "rh1", "222222", auth, "000000")
    assert info.value.status_code == 401 and info.value.code == "confirmacao_invalida"
    with pytest.raises(ApiError) as info:
        create_user(settings, "RH Teste", "rh1", "222", auth, "111111")
    assert info.value.status_code == 400
    with pytest.raises(ApiError) as info:
        create_user(settings, " ", "rh1", "222222", auth, "111111")
    assert info.value.status_code == 400
    # Confirmação correta cria a conta e limpa falhas de reautenticação.
    created = create_user(settings, "RH Teste", "rh1", "222222", auth, "111111")
    assert created["id"] == 2 and created["login"] == "RH1"
    assert created["ativo"] is True and created["trocar_pin"] is False
    assert set(created) == {
        "id",
        "nome",
        "login",
        "ativo",
        "trocar_pin",
        "criado_em",
        "atualizado_em",
    }

    with pytest.raises(ApiError) as info:
        create_user(settings, "Outra", "RH1", "333333", auth, "111111")
    assert info.value.status_code == 409 and info.value.code == "login_duplicado"

    users = user_service.list_users(settings)
    assert [u["id"] for u in users] == [1, 2]
    assert all("pin_hash" not in u and "pin_salt" not in u for u in users)

    updated = user_service.update_user(
        settings, 2, auth, "111111", nome="RH Editado", login="rh editado"
    )
    assert updated["nome"] == "RH EDITADO" and updated["login"] == "RH EDITADO"
    with pytest.raises(ApiError) as info:
        user_service.update_user(
            settings, 2, auth, "111111", login="cintia"
        )
    assert info.value.status_code == 409 and info.value.code == "login_duplicado"
    with pytest.raises(ApiError) as info:
        user_service.update_user(settings, 2, auth, "111111")
    assert info.value.status_code == 400
    with pytest.raises(ApiError) as info:
        user_service.update_user(
            settings, 999, auth, "111111", nome="Inexistente"
        )
    assert info.value.status_code == 404 and info.value.code == "usuario_nao_encontrado"

    # Edição sem mudanças não gera evento nem altera a conta.
    before = user_service.list_users(settings)[1]
    same = user_service.update_user(
        settings,
        2,
        auth,
        "111111",
        nome=before["nome"],
        login=before["login"],
        ativo=True,
    )
    assert same == before

    with connect(settings.database_path) as db:
        events = db.execute(
            "SELECT ator, acao, entidade, registro_id FROM auditoria ORDER BY id"
        ).fetchall()
        actions = [row["acao"] for row in events]
        assert "usuario_criado" in actions
        assert "usuario_editado" in actions
        created_event = next(
            e for e in events if e["acao"] == "usuario_criado" and e["registro_id"] == 2
        )
        assert created_event["ator"] == "usuario:1:CINTIA"
        assert created_event["entidade"] == "usuarios"
        text = " ".join(str(tuple(row)) for row in events)
        for secret in ("111111", "222222", "pin_hash", "pin_salt", "salt"):
            assert secret not in text
        account = db.execute("SELECT pin_hash, pin_salt FROM usuarios WHERE id=2").fetchone()
        assert len(account["pin_hash"]) == 32 and len(account["pin_salt"]) == 16


def test_last_active_account_is_never_deactivated_even_concurrently(tmp_path):
    settings = settings_for(tmp_path)
    create_first_account(settings, "Cíntia Teste", "cintia", "111111")
    auth1 = _login(settings, origin="um")
    with pytest.raises(ApiError) as info:
        user_service.deactivate_user(settings, 1, auth1, "111111")
    assert info.value.status_code == 409 and info.value.code == "ultima_conta_ativa"
    assert user_service.list_users(settings)[0]["ativo"] is True

    create_user(settings, "RH Teste", "rh1", "222222", auth1, "111111")
    auth2 = _login(settings, "rh1", "222222", origin="dois")
    barrier = threading.Barrier(2)

    def deactivate(target, responsible):
        barrier.wait(timeout=5)
        try:
            user_service.deactivate_user(settings, target, responsible, responsible_pin[responsible.user["id"]])
            return ("ok", target)
        except ApiError as exc:
            return (exc.status_code, exc.code)

    responsible_pin = {1: "111111", 2: "222222"}
    with ThreadPoolExecutor(max_workers=2) as executor:
        futures = [
            executor.submit(deactivate, 2, auth1),
            executor.submit(deactivate, 1, auth2),
        ]
        outcomes = [future.result(timeout=10) for future in futures]

    successes = [item for item in outcomes if item[0] == "ok"]
    failures = [item for item in outcomes if item[0] != "ok"]
    assert len(successes) == 1
    assert len(failures) == 1
    assert failures[0][0] == 401
    users = {u["id"]: u for u in user_service.list_users(settings)}
    assert sum(1 for u in users.values() if u["ativo"]) == 1
    active_id = next(uid for uid, u in users.items() if u["ativo"])
    active_auth = auth1 if active_id == 1 else auth2
    with pytest.raises(ApiError) as info:
        user_service.deactivate_user(
            settings, active_id, active_auth, responsible_pin[active_id]
        )
    assert info.value.status_code == 409 and info.value.code == "ultima_conta_ativa"
    # IDs de usuários desativados nunca são reutilizados.
    third = create_user(
        settings, "Terceira Pessoa", "terceira", "333333", active_auth,
        responsible_pin[active_id], origin="tres",
    )
    assert third["id"] == 3
    assert users[2 if active_id == 1 else 1]["ativo"] is False
    inactive_id = 2 if active_id == 1 else 1
    inactive_login, inactive_pin = {
        1: ("cintia", "111111"),
        2: ("rh1", "222222"),
    }[inactive_id]
    with pytest.raises(ApiError) as info:
        auth_service.login(settings, inactive_login, inactive_pin, origin="origem")
    assert info.value.status_code == 401
    assert info.value.code == "credenciais_invalidas"


def test_http_password_reset_mandatory_change_logout_and_deactivation(tmp_path):
    settings = settings_for(tmp_path)
    create_first_account(settings, "Cíntia Teste", "cintia", "111111")
    application = create_app(settings)
    with TestClient(application) as client:
        login1 = client.post(
            "/api/v1/auth/login", json={"username": "cintia", "pin": "111111"}
        )
        assert login1.status_code == 200
        token1 = login1.json()["token"]
        h1 = {"Authorization": f"Bearer {token1}"}

        response = client.post(
            "/api/v1/users",
            headers=h1,
            json={
                "nome": "RH Teste",
                "login": "rh1",
                "pin": "222222",
                "confirmacao_pin": "111111",
            },
        )
        assert response.status_code == 201
        created_body = response.json()["usuario"]
        assert created_body["id"] == 2
        assert set(created_body) == {
            "id",
            "nome",
            "login",
            "ativo",
            "trocar_pin",
            "criado_em",
            "atualizado_em",
        }
        assert "222222" not in response.text and "111111" not in response.text

        reset = client.post(
            "/api/v1/users/2/reset-pin",
            headers=h1,
            json={"novo_pin": "654321", "confirmacao_pin": "111111"},
        )
        assert reset.status_code == 200
        assert reset.json()["usuario"]["trocar_pin"] is True

        old = client.post(
            "/api/v1/auth/login", json={"username": "rh1", "pin": "222222"}
        )
        assert old.status_code == 401
        new = client.post(
            "/api/v1/auth/login", json={"username": "rh1", "pin": "654321"}
        )
        assert new.status_code == 200
        new_body = new.json()
        assert new_body["trocar_pin"] is True
        h2 = {"Authorization": f"Bearer {new_body['token']}"}

        blocked = client.get("/api/v1/users", headers=h2)
        assert blocked.status_code == 403
        assert blocked.json()["erro"]["codigo"] == "troca_pin_obrigatoria"
        assert client.get("/api/v1/auditoria", headers=h2).status_code == 403
        assert client.get("/api/v1/auth/me", headers=h2).status_code == 200

        changed = client.post(
            "/api/v1/auth/change-pin",
            headers=h2,
            json={"pin_atual": "654321", "novo_pin": "333333"},
        )
        assert changed.status_code == 200
        assert changed.json() == {"status": "ok", "trocar_pin": False}
        listed = client.get("/api/v1/users", headers=h2)
        assert listed.status_code == 200
        assert len(listed.json()["usuarios"]) == 2
        assert "111111" not in listed.text and "222222" not in listed.text

        token2 = client.post(
            "/api/v1/auth/login", json={"username": "rh1", "pin": "333333"}
        ).json()["token"]
        h2_fresh = {"Authorization": f"Bearer {token2}"}

        wrong = client.request(
            "DELETE",
            "/api/v1/users/2",
            headers=h1,
            json={"confirmacao_pin": "000000"},
        )
        assert wrong.status_code == 401
        assert wrong.json()["erro"]["codigo"] == "confirmacao_invalida"
        assert client.get("/api/v1/auth/me", headers=h1).status_code == 200

        deactivated = client.request(
            "DELETE",
            "/api/v1/users/2",
            headers=h1,
            json={"confirmacao_pin": "111111"},
        )
        assert deactivated.status_code == 200
        assert deactivated.json()["usuario"]["ativo"] is False
        assert client.get("/api/v1/auth/me", headers=h2_fresh).status_code == 401
        assert client.post(
            "/api/v1/auth/login", json={"username": "rh1", "pin": "333333"}
        ).status_code == 401

        # Histórico permanece e a conta pode ser reativada; troca de PIN mantida.
        reactivated = client.put(
            "/api/v1/users/2",
            headers=h1,
            json={"ativo": True, "confirmacao_pin": "111111"},
        )
        assert reactivated.status_code == 200
        assert reactivated.json()["usuario"]["ativo"] is True
        relogin = client.post(
            "/api/v1/auth/login", json={"username": "rh1", "pin": "333333"}
        )
        assert relogin.status_code == 200
        assert relogin.json()["trocar_pin"] is False

        duplicate = client.post(
            "/api/v1/users",
            headers=h1,
            json={
                "nome": "Outra",
                "login": "CINTIA",
                "pin": "444444",
                "confirmacao_pin": "111111",
            },
        )
        assert duplicate.status_code == 409
        assert duplicate.json()["erro"]["codigo"] == "login_duplicado"
        missing = client.put(
            "/api/v1/users/999",
            headers=h1,
            json={"nome": "Ninguém", "confirmacao_pin": "111111"},
        )
        assert missing.status_code == 404

        audit = client.get("/api/v1/auditoria?limit=100", headers=h1)
        assert audit.status_code == 200
        text = audit.text
        actions = {e["acao"] for e in audit.json()["eventos"]}
        assert {
            "usuario_criado",
            "pin_redefinido",
            "sessoes_revogadas",
            "pin_alterado",
            "usuario_desativado",
            "usuario_ativado",
        } <= actions
        for secret in ("111111", "222222", "333333", "654321", token1, token2):
            assert secret not in text
        assert "pin_hash" not in text and "pin_salt" not in text


def test_reauth_lockout_is_scoped_and_keeps_session_valid(tmp_path):
    settings = settings_for(
        tmp_path,
        lockout_max_failures_account_origin=2,
        lockout_max_failures_account=5,
        lockout_base_seconds=30,
        lockout_max_seconds=120,
        log_level="CRITICAL",
    )
    create_first_account(settings, "Cíntia Teste", "cintia", "111111")
    login_result = auth_service.login(settings, "cintia", "111111", origin="O", now=1000)
    auth = auth_service.get_session(settings, login_result.token, now=1000)

    first = pytest.raises(
        ApiError,
        create_user,
        settings,
        "Nova",
        "nova",
        "222222",
        auth,
        "000000",
        "O",
        1000,
    ).value
    assert first.status_code == 401 and first.code == "confirmacao_invalida"
    second = pytest.raises(
        ApiError,
        create_user,
        settings,
        "Nova",
        "nova",
        "222222",
        auth,
        "000000",
        "O",
        1000,
    ).value
    assert second.status_code == 429
    assert second.headers["Retry-After"] == "30"
    still_blocked = pytest.raises(
        ApiError,
        create_user,
        settings,
        "Nova",
        "nova",
        "222222",
        auth,
        "111111",
        "O",
        1005,
    ).value
    assert still_blocked.status_code == 429
    assert still_blocked.headers["Retry-After"] == "25"
    # Bloqueio de reautenticação não derruba a sessão válida.
    assert auth_service.get_session(settings, login_result.token, now=1005).user["id"] == 1

    created = create_user(
        settings, "Nova", "nova", "222222", auth, "111111", "O", 1031
    )
    assert created["id"] == 2
    with connect(settings.database_path) as db:
        events = db.execute(
            "SELECT ator, acao FROM auditoria WHERE acao='reautenticacao_falhou'"
        ).fetchall()
        assert len(events) == 3
        assert all(e["ator"] == "usuario:1:CINTIA" for e in events)
        assert db.execute(
            "SELECT count(*) FROM tentativas_login WHERE chave LIKE 'reauth:%'"
        ).fetchone()[0] == 0


def test_session_invalid_when_responsible_account_deactivated(tmp_path):
    settings = settings_for(tmp_path)
    create_first_account(settings, "Cíntia Teste", "cintia", "111111")
    auth1 = _login(settings, origin="a")
    create_user(settings, "RH Teste", "rh1", "222222", auth1, "111111")
    auth2 = _login(settings, "rh1", "222222", origin="b")
    user_service.deactivate_user(settings, 2, auth1, "111111")
    # Mesmo com objeto Authenticated antigo, o serviço revalida a conta responsável.
    with pytest.raises(ApiError) as info:
        create_user(settings, "Outra", "outra", "333333", auth2, "222222")
    assert info.value.status_code == 401 and info.value.code == "sessao_invalida"
    # Sessão do responsável que desativou a outra conta continua válida.
    login1 = auth_service.login(settings, "cintia", "111111", origin="a")
    assert auth_service.get_session(settings, login1.token).user["id"] == 1
