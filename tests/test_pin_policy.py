"""Política definitiva do PIN de confirmação (Entrega 2.1.1), pela API."""
import threading
from concurrent.futures import ThreadPoolExecutor

import pytest
from fastapi.testclient import TestClient

from app.backend import auth_service, idempotency
from app.backend.main import create_app
from app.backend.user_service import create_first_account
from app.database.connection import connect

PIN, NEW = "083619", "245731"


@pytest.fixture
def api(tmp_path):
    from test_backend_users import settings_for
    settings = settings_for(tmp_path)
    create_first_account(settings, "Operadora Teste", "operadora", PIN)
    with TestClient(create_app(settings), base_url="https://testserver") as client:
        yield Api(client, settings)


class Api:
    def __init__(self, client, settings):
        self.client, self.settings = client, settings
        self.headers = self.login("operadora", PIN)

    def login(self, user, pin):
        response = self.client.post("/api/v1/auth/login", json={"username": user, "pin": pin})
        return {"Authorization": f"Bearer {response.json()['token']}"}

    def call(self, method, path, body=None, *, key=None, headers=None):
        extra = {"Idempotency-Key": key} if key else {}
        return self.client.request(method, f"/api/v1{path}", json=body,
                                   headers={**(headers or self.headers), **extra})

    def create(self, login="segunda", confirm=PIN, **kwargs):
        body = {"nome": "Pessoa", "login": login, "pin": NEW}
        if confirm is not None:
            body["confirmacao_pin"] = confirm
        return self.call("POST", "/users", body, **kwargs)

    def rows(self, sql):
        with connect(self.settings.database_path) as db:
            return [tuple(r) for r in db.execute(sql)]

    def accounts(self):
        return self.rows("SELECT nome, login, ativo, trocar_pin, pin_hash FROM usuarios ORDER BY id")


def _refused(response, status, code=None):
    assert response.status_code == status, response.text
    if code:
        assert response.json()["erro"]["codigo"] == code


def test_creation_requires_the_responsible_pin(api):
    _refused(api.create(confirm=None), 400)
    _refused(api.create(confirm="000000"), 401, "confirmacao_invalida")
    assert len(api.accounts()) == 1
    assert api.create().status_code == 201
    assert api.call("GET", "/users").status_code == 200  # a sessão segue válida


def test_only_a_name_change_is_free_of_confirmation(api):
    api.create()
    assert api.call("PUT", "/users/2", {"nome": "Outro nome"}).status_code == 200
    # Valores iguais aos persistidos não são alteração.
    same = {"nome": "Mais um nome", "login": "segunda", "ativo": True}
    assert api.call("PUT", "/users/2", same).status_code == 200
    before = api.accounts()
    for body in ({"login": "tomada"}, {"ativo": False}, {"nome": "Junto", "login": "tomada"},
                 {"nome": "Junto", "ativo": False}, {"login": "operadora"}):
        _refused(api.call("PUT", "/users/2", body), 403, "confirmacao_obrigatoria")
        _refused(api.call("PUT", "/users/2", {**body, "confirmacao_pin": "000000"}), 401,
                 "confirmacao_invalida")
        with connect(api.settings.database_path) as db:  # não acumular bloqueio no laço
            db.execute("DELETE FROM tentativas_login")
    assert api.accounts() == before
    changed = api.call("PUT", "/users/2", {"nome": "Junto", "login": "nova", "ativo": False,
                                           "confirmacao_pin": PIN})
    assert changed.status_code == 200
    _refused(api.call("PUT", "/users/2", {"ativo": True}), 403, "confirmacao_obrigatoria")
    assert api.call("PUT", "/users/2", {"ativo": True, "confirmacao_pin": PIN}).status_code == 200


def test_deactivation_reset_and_own_pin_require_confirmation(api):
    api.create()
    _refused(api.call("DELETE", "/users/2"), 400)
    _refused(api.call("DELETE", "/users/2", {"confirmacao_pin": "000000"}), 401)
    _refused(api.call("POST", "/users/2/reset-pin", {"novo_pin": "908172"}), 400)
    _refused(api.call("POST", "/auth/change-pin", {"novo_pin": "908172"}), 400)
    _refused(api.call("POST", "/auth/change-pin", {"pin_atual": "000000", "novo_pin": "908172"}),
             401)
    assert api.accounts()[1][2] == 1
    assert api.call("DELETE", "/users/2", {"confirmacao_pin": PIN}).status_code == 200


def test_open_session_cannot_take_over_accounts(api):
    """A brecha da 2.1: criar uma conta conhecida para depois redefinir os PINs alheios."""
    api.create("alvo")
    before = api.accounts()
    _refused(api.create("intrusa", confirm=None), 400)
    _refused(api.call("PUT", "/users/2", {"login": "intrusa"}), 403)
    _refused(api.call("POST", "/users/2/reset-pin", {"novo_pin": "908172"}), 400)
    assert api.accounts() == before


def test_resend_never_skips_confirmation_and_applies_once(api):
    first = api.create(key="criar")
    assert first.status_code == 201
    assert api.create(key="criar").json() == first.json()
    _refused(api.create(key="criar", confirm=None), 400)
    _refused(api.create(key="criar", confirm="000000"), 401)
    body = {"login": "renomeada", "confirmacao_pin": PIN}
    assert api.call("PUT", "/users/2", body, key="login").status_code == 200
    assert api.call("PUT", "/users/2", body, key="login").status_code == 200
    # Mesma chave sem o PIN: não é o mesmo pedido.
    _refused(api.call("PUT", "/users/2", {"login": "renomeada"}, key="login"), 409,
             "chave_idempotencia_reutilizada")
    assert api.rows("SELECT count(*) FROM usuarios") == [(2,)]
    assert api.rows("SELECT count(*) FROM auditoria WHERE acao='usuario_criado' "
                    "AND registro_id=2") == [(1,)]
    assert api.rows("SELECT count(*) FROM auditoria WHERE acao='usuario_editado'") == [(1,)]


def test_session_revoked_while_confirming_changes_nothing(api, monkeypatch):
    api.create()
    real = auth_service.verify_pin_guarded

    def revoke_after_check(config, pin, *args):
        result = real(config, pin, *args)
        with connect(api.settings.database_path) as db:
            db.execute("UPDATE sessoes SET revogada_em=1, motivo_revogacao='logout'")
        return result

    monkeypatch.setattr(auth_service, "verify_pin_guarded", revoke_after_check)
    before = api.accounts()
    _refused(api.call("PUT", "/users/2", {"login": "tarde", "confirmacao_pin": PIN}), 401)
    assert api.accounts() == before


def test_concurrent_deactivations_keep_one_active_account_and_audit_actor(api):
    api.create()
    other = api.login("segunda", NEW)
    barrier = threading.Barrier(2)

    def deactivate(target, headers, pin):
        barrier.wait(timeout=5)
        return api.call("DELETE", f"/users/{target}", {"confirmacao_pin": pin},
                        headers=headers).status_code

    with ThreadPoolExecutor(2) as pool:
        results = [pool.submit(deactivate, 2, api.headers, PIN),
                   pool.submit(deactivate, 1, other, NEW)]
        statuses = sorted(r.result() for r in results)
    assert statuses[0] == 200 and statuses[1] in (401, 409)
    assert api.rows("SELECT count(*) FROM usuarios WHERE ativo=1") == [(1,)]
    actor, target = api.rows("SELECT ator, registro_id FROM auditoria "
                             "WHERE acao='usuario_desativado'")[0]
    assert actor.startswith(f"usuario:{3 - target}:")


@pytest.mark.parametrize("action", ["logout", "reset", "disable", "mandatory", "expire"])
def test_name_only_edit_revalidates_the_session_inside_the_transaction(api, monkeypatch, action):
    """Sem PIN de confirmação, vale a revogação da sessão e o estado da conta."""
    api.create()
    victim = api.login("segunda", NEW)
    entered, release = threading.Event(), threading.Event()
    real = idempotency.fingerprint

    def pause(config, method, operation, payload):
        if operation == "/api/v1/users/1":
            entered.set()
            assert release.wait(5)
        return real(config, method, operation, payload)

    monkeypatch.setattr(idempotency, "fingerprint", pause)
    with ThreadPoolExecutor(1) as pool:
        future = pool.submit(api.call, "PUT", "/users/1", {"nome": "Indevido"},
                             key="vitima", headers=victim)
        try:
            assert entered.wait(5)
            if action == "logout":
                assert api.call("POST", "/auth/logout", headers=victim).status_code == 200
            elif action == "reset":
                assert api.call("POST", "/users/2/reset-pin",
                                {"novo_pin": "618432", "confirmacao_pin": PIN}).status_code == 200
            elif action == "disable":
                assert api.call("DELETE", "/users/2",
                                {"confirmacao_pin": PIN}).status_code == 200
            else:
                with connect(api.settings.database_path) as db:
                    if action == "mandatory":
                        db.execute("UPDATE usuarios SET trocar_pin=1 WHERE id=2")
                    else:
                        db.execute("UPDATE sessoes SET expira_absoluta_em=1 "
                                   "WHERE usuario_id=2")
        finally:
            release.set()
        assert future.result().status_code == (403 if action == "mandatory" else 401)
    assert api.accounts()[0][0] == "OPERADORA TESTE"
