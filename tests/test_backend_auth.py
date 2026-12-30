"""Autenticação, PIN, lockout, sessões, auditoria e API REST da Entrega 1."""
from concurrent.futures import ThreadPoolExecutor
import hashlib
import logging

import pytest
from fastapi.testclient import TestClient

from app.backend import auth_service, cli
from app.backend.config import Settings
from app.backend.errors import ApiError
from app.backend.main import create_app
from app.backend.security import generate_token, hash_token
from app.backend.user_service import create_first_account, create_user
from app.database.connection import connect


def settings_for(directory, **overrides):
    values = dict(database_path=directory / "dados" / "controle.db")
    values.update(overrides)
    return Settings(**values).validated()


@pytest.fixture
def settings(tmp_path):
    return settings_for(tmp_path, log_level="CRITICAL")


@pytest.fixture
def seeded(settings):
    user = create_first_account(settings, "Cíntia Teste", "cintia", "083619")
    return settings, user


def _retry_after(exc: ApiError) -> int:
    return int(exc.headers["Retry-After"])


def test_scrypt_parameters_salt_and_pin_contract(seeded):
    settings, user = seeded
    assert user["login"] == "CINTIA"
    assert user["ativo"] is True and user["trocar_pin"] is False
    with connect(settings.database_path) as db:
        row = db.execute("SELECT * FROM usuarios WHERE id=?", (user["id"],)).fetchone()
        assert isinstance(row["pin_salt"], bytes) and len(row["pin_salt"]) == 16
        assert isinstance(row["pin_hash"], bytes) and len(row["pin_hash"]) == 32
        expected = hashlib.scrypt(
            b"083619",
            salt=row["pin_salt"],
            n=32768,
            r=8,
            p=1,
            maxmem=64 * 1024 * 1024,
            dklen=32,
        )
        assert row["pin_hash"] == expected
    # PIN nunca aparece em texto claro no arquivo do banco.
    with connect(settings.database_path) as db:
        db.execute("PRAGMA wal_checkpoint(FULL)")
    for path in settings.database_path.parent.glob("controle.db*"):
        assert b"083619" not in path.read_bytes()

    # Salt individual: mesma senha em outra conta gera hash diferente.
    auth = auth_service.login(settings, "cintia", "083619", origin="teste")
    create_user(
        settings,
        "Outra Pessoa",
        "outra",
        "083619",
        auth_service.get_session(settings, auth.token),
        "083619",
        origin="teste",
    )
    with connect(settings.database_path) as db:
        rows = db.execute(
            "SELECT pin_salt, pin_hash FROM usuarios ORDER BY id"
        ).fetchall()
        assert rows[0]["pin_salt"] != rows[1]["pin_salt"]
        assert rows[0]["pin_hash"] != rows[1]["pin_hash"]


@pytest.mark.parametrize(
    "pin", ["", "12345", "1234567", "12345a", "１２３４５６", " 12345", "123 456"]
)
def test_pin_must_be_exactly_six_ascii_digits(settings, pin):
    from app.backend.account_rules import validate_new_pin

    with pytest.raises(ApiError) as info:
        validate_new_pin(pin)
    assert info.value.status_code == 400
    assert info.value.code == "requisicao_invalida"
    if pin:
        assert pin not in info.value.message


def test_first_account_cli_is_local_safe_and_refuses_second(
    tmp_path, monkeypatch, capsys
):
    path = tmp_path / "cli.db"
    pins = iter(["083619", "083619"])
    monkeypatch.setattr(cli.getpass, "getpass", lambda _prompt: next(pins))
    code = cli.main(
        [
            "criar-primeira-conta",
            "--database",
            str(path),
            "--nome",
            "Operadora CLI",
            "--login",
            "operadora cli",
        ]
    )
    output = capsys.readouterr().out
    assert code == 0
    assert "083619" not in output
    assert "OPERADORA CLI" in output

    # PIN por argumento não é aceito.
    with pytest.raises(SystemExit) as exc:
        cli.main(
            [
                "criar-primeira-conta",
                "--database",
                str(path),
                "--pin",
                "083619",
            ]
        )
    assert exc.value.code == 2

    # Segunda execução não sobrescreve a conta.
    pins = iter(["083619", "083619"])
    assert cli.main(["criar-primeira-conta", "--database", str(path), "--nome", "Outra Pessoa", "--login", "outrapessoa"]) == 1
    assert "já foi definida" in capsys.readouterr().out
    settings = Settings(database_path=path)
    assert auth_service.login(settings, "operadora cli", "083619", origin="cli").user["id"] == 1
    with connect(path) as db:
        assert db.execute("SELECT count(*) FROM usuarios").fetchone()[0] == 1


def test_first_account_cli_mismatched_confirmation_creates_nothing(tmp_path, monkeypatch, capsys):
    path = tmp_path / "cli2.db"
    pins = iter(["083619", "999999"])
    monkeypatch.setattr(cli.getpass, "getpass", lambda _prompt: next(pins))
    assert cli.main(["criar-primeira-conta", "--database", str(path), "--nome", "Teste", "--login", "teste"]) == 1
    assert "não coincidem" in capsys.readouterr().out
    assert not path.exists()


def test_first_account_concurrent_only_one_is_created(tmp_path):
    settings = settings_for(tmp_path)
    attempts = [
        ("Pessoa Um", "pessoa1", "111111"),
        ("Pessoa Dois", "pessoa2", "222222"),
        ("Pessoa Três", "pessoa3", "333333"),
        ("Pessoa Quatro", "pessoa4", "444444"),
    ]

    def attempt(data):
        try:
            return create_first_account(settings, *data)
        except ApiError as exc:
            return exc

    with ThreadPoolExecutor(max_workers=4) as executor:
        results = list(executor.map(attempt, attempts))
    users = [item for item in results if isinstance(item, dict)]
    errors = [item for item in results if isinstance(item, ApiError)]
    assert len(users) == 1
    assert len(errors) == 3
    assert all(error.status_code == 409 for error in errors)
    assert all(error.code == "primeira_conta_ja_definida" for error in errors)
    with connect(settings.database_path) as db:
        assert db.execute("SELECT count(*) FROM usuarios").fetchone()[0] == 1


def test_login_success_generic_failures_and_token_hash(seeded):
    settings, _ = seeded
    wrong_pin = pytest.raises(
        ApiError, auth_service.login, settings, "cintia", "000000", origin="origem-a"
    ).value
    wrong_user = pytest.raises(
        ApiError, auth_service.login, settings, "ninguem", "000000", origin="origem-a"
    ).value
    assert (wrong_pin.status_code, wrong_pin.code, wrong_pin.message) == (
        401,
        "credenciais_invalidas",
        "Usuário ou PIN inválidos.",
    )
    assert (wrong_user.status_code, wrong_user.code, wrong_user.message) == (
        wrong_pin.status_code,
        wrong_pin.code,
        wrong_pin.message,
    )

    # Conta inativa produz a mesma resposta genérica.
    with connect(settings.database_path) as db:
        db.execute("UPDATE usuarios SET ativo=0 WHERE id=1")
    inactive = pytest.raises(
        ApiError, auth_service.login, settings, "cintia", "083619", origin="origem-b"
    ).value
    assert (inactive.status_code, inactive.code, inactive.message) == (
        wrong_pin.status_code,
        wrong_pin.code,
        wrong_pin.message,
    )
    with connect(settings.database_path) as db:
        db.execute("UPDATE usuarios SET ativo=1 WHERE id=1")

    result = auth_service.login(settings, " CINTIA ", "083619", origin="origem-c")
    assert result.user["id"] == 1 and result.user["login"] == "CINTIA"
    token = result.token
    assert len(token) >= 43 and generate_token() != token
    assert token != hash_token(token)
    with connect(settings.database_path) as db:
        row = db.execute("SELECT * FROM sessoes ORDER BY id DESC LIMIT 1").fetchone()
        assert row["token_hash"] == hashlib.sha256(token.encode()).hexdigest()
        assert len(row["token_hash"]) == 64
        assert row["usuario_id"] == 1
        assert row["criada_em"] == row["ultimo_acesso_em"]
        assert row["expira_absoluta_em"] > row["criada_em"]
        assert row["expira_inatividade_em"] < row["expira_absoluta_em"]
        events = db.execute(
            "SELECT ator, acao FROM auditoria ORDER BY id"
        ).fetchall()
        actions = [event["acao"] for event in events]
        assert "login" in actions and "login_falhou" in actions
        assert any(
            event["ator"] == "usuario:1:CINTIA" and event["acao"] == "login"
            for event in events
        )
        assert any(event["ator"] == "tentativa:NINGUEM" for event in events)
        audit_text = " ".join(str(tuple(event)) for event in events)
        assert "083619" not in audit_text and token not in audit_text

    settings_file = settings.database_path.parent
    for file_path in settings_file.glob("controle.db*"):
        assert token.encode() not in file_path.read_bytes()


def test_lockout_account_origin_exponential_persistence_and_reset(tmp_path):
    settings = settings_for(
        tmp_path,
        lockout_max_failures_account_origin=2,
        lockout_max_failures_account=5,
        lockout_max_failures_origin=5,
        lockout_base_seconds=10,
        lockout_max_seconds=25,
    )
    create_first_account(settings, "Pessoa", "pessoa", "083619")

    first = pytest.raises(
        ApiError, auth_service.login, settings, "pessoa", "000000", origin="A", now=1000
    ).value
    assert first.status_code == 401
    second = pytest.raises(
        ApiError, auth_service.login, settings, "pessoa", "000001", origin="A", now=1000
    ).value
    assert second.status_code == 429
    assert _retry_after(second) == 10
    # Persistente mesmo com nova instância de Settings e PIN correto.
    new_settings = settings_for(
        tmp_path,
        lockout_max_failures_account_origin=2,
        lockout_max_failures_account=5,
        lockout_max_failures_origin=5,
        lockout_base_seconds=10,
        lockout_max_seconds=25,
    )
    blocked = pytest.raises(
        ApiError, auth_service.login, new_settings, "pessoa", "083619", origin="A", now=1005
    ).value
    assert blocked.status_code == 429 and _retry_after(blocked) == 5

    # Outra origem não é afetada pelo bloqueio conta+origem.
    success = auth_service.login(settings, "pessoa", "083619", origin="B", now=1005)
    assert success.user["login"] == "PESSOA"

    # Exponencial: após expirar, novas falhas dobram a espera até o máximo.
    over1 = pytest.raises(
        ApiError, auth_service.login, settings, "pessoa", "000000", origin="A", now=1010
    ).value
    assert over1.status_code == 429
    assert _retry_after(over1) == 20
    over2 = pytest.raises(
        ApiError, auth_service.login, settings, "pessoa", "000000", origin="A", now=1030
    ).value
    assert over2.status_code == 429
    assert _retry_after(over2) == 25  # 40 limitado a 25
    allowed = auth_service.login(settings, "pessoa", "083619", origin="A", now=1055)
    assert allowed.user["login"] == "PESSOA"
    with connect(settings.database_path) as db:
        actions = [row[0] for row in db.execute("SELECT acao FROM auditoria")]
        assert actions.count("login_bloqueado") >= 4


def test_lockout_account_global_and_origin_global(tmp_path):
    dir_a = tmp_path / "conta"
    dir_a.mkdir()
    settings = settings_for(
        dir_a,
        lockout_max_failures_account_origin=10,
        lockout_max_failures_account=3,
        lockout_max_failures_origin=10,
        lockout_base_seconds=10,
    )
    create_first_account(settings, "Pessoa", "pessoa", "083619")
    for index, origin in enumerate(("O1", "O2")):
        error = pytest.raises(
            ApiError,
            auth_service.login,
            settings,
            "pessoa",
            "000000",
            origin=origin,
            now=100 + index,
        ).value
        assert error.status_code == 401
    third = pytest.raises(
        ApiError, auth_service.login, settings, "pessoa", "000000", origin="O3", now=102
    ).value
    assert third.status_code == 429 and _retry_after(third) == 10
    # Conta global bloqueia inclusive PIN correto de outra origem conhecida.
    fourth = pytest.raises(
        ApiError, auth_service.login, settings, "pessoa", "083619", origin="O4", now=105
    ).value
    assert fourth.status_code == 429 and _retry_after(fourth) == 7
    assert auth_service.login(
        settings, "pessoa", "083619", origin="O4", now=112
    ).user["login"] == "PESSOA"

    dir_b = tmp_path / "origem"
    dir_b.mkdir()
    origin_settings = settings_for(
        dir_b,
        lockout_max_failures_account_origin=10,
        lockout_max_failures_account=10,
        lockout_max_failures_origin=2,
        lockout_base_seconds=10,
    )
    create_first_account(origin_settings, "Pessoa", "pessoa", "083619")
    assert pytest.raises(
        ApiError,
        auth_service.login,
        origin_settings,
        "desconhecido1",
        "000000",
        origin="X",
        now=500,
    ).value.status_code == 401
    blocked_origin = pytest.raises(
        ApiError,
        auth_service.login,
        origin_settings,
        "desconhecido2",
        "000000",
        origin="X",
        now=500,
    ).value
    assert blocked_origin.status_code == 429 and _retry_after(blocked_origin) == 10
    # Origem global bloqueia mesmo conta válida com PIN correto.
    assert pytest.raises(
        ApiError,
        auth_service.login,
        origin_settings,
        "pessoa",
        "083619",
        origin="X",
        now=501,
    ).value.status_code == 429


def test_sessions_absolute_inactivity_logout_and_revocation(seeded):
    settings, _ = seeded
    settings = Settings(
        database_path=settings.database_path,
        session_absolute_seconds=100,
        session_inactivity_seconds=30,
    ).validated()

    # Inatividade estrita: sem acesso, expira aos 30s.
    short = auth_service.login(settings, "cintia", "083619", origin="t", now=1000)
    assert auth_service.get_session(settings, short.token, now=1000).session_id == short.session_id
    with pytest.raises(ApiError) as info:
        auth_service.get_session(settings, short.token, now=1030)
    assert info.value.status_code == 401 and info.value.code == "sessao_invalida"
    with connect(settings.database_path) as db:
        assert db.execute("SELECT count(*) FROM sessoes WHERE id=?", (short.session_id,)).fetchone()[0] == 0

    # Expiração absoluta prevalece mesmo com acessos contínuos.
    long = auth_service.login(settings, "cintia", "083619", origin="t", now=2000)
    for timestamp in (2029, 2058, 2087, 2099):
        assert auth_service.get_session(settings, long.token, now=timestamp)
    with pytest.raises(ApiError) as info:
        auth_service.get_session(settings, long.token, now=2100)
    assert info.value.status_code == 401

    # Logout revoga somente a sessão informada e registra auditoria.
    one = auth_service.login(settings, "cintia", "083619", origin="t", now=3000)
    two = auth_service.login(settings, "cintia", "083619", origin="t", now=3000)
    auth_one = auth_service.get_session(settings, one.token, now=3000)
    auth_service.logout(settings, auth_one, now=3001)
    with pytest.raises(ApiError):
        auth_service.get_session(settings, one.token, now=3001)
    with pytest.raises(ApiError):
        auth_service.logout(settings, auth_one, now=3002)
    assert auth_service.get_session(settings, two.token, now=3002).session_id == two.session_id
    with connect(settings.database_path) as db:
        row = db.execute("SELECT revogada_em, motivo_revogacao FROM sessoes WHERE id=?", (one.session_id,)).fetchone()
        assert tuple(row) == (3001.0, "logout")

    # Troca do próprio PIN revoga as demais sessões e mantém a atual.
    three = auth_service.login(settings, "cintia", "083619", origin="t", now=4000)
    four = auth_service.login(settings, "cintia", "083619", origin="t", now=4000)
    current = auth_service.get_session(settings, three.token, now=4000)
    assert pytest.raises(ApiError, auth_service.change_own_pin, settings, current, "000000", "927405", "t", 4005).value.status_code == 401
    updated = auth_service.change_own_pin(settings, current, "083619", "927405", "t", 4010)
    assert updated["trocar_pin"] is False
    with pytest.raises(ApiError):
        auth_service.login(settings, "cintia", "083619", origin="t", now=4011)
    assert auth_service.get_session(settings, three.token, now=4020).session_id == three.session_id
    with pytest.raises(ApiError):
        auth_service.get_session(settings, four.token, now=4012)
    with connect(settings.database_path) as db:
        row = db.execute("SELECT revogada_em, motivo_revogacao FROM sessoes WHERE id=?", (four.session_id,)).fetchone()
        assert tuple(row) == (4010.0, "pin_alterado")
        actions = [r[0] for r in db.execute("SELECT acao FROM auditoria")]
        assert "pin_alterado" in actions and "sessoes_revogadas" in actions and "logout" in actions


def test_api_http_error_standard_logs_and_audit_without_secrets(tmp_path, caplog):
    settings = settings_for(tmp_path, lockout_max_failures_account_origin=10)
    create_first_account(settings, "Cíntia Teste", "cintia", "083619")
    application = create_app(settings)
    caplog.set_level(logging.INFO)
    with TestClient(application) as client:
        health = client.get("/api/v1/")
        assert health.status_code == 200
        assert health.headers["Cache-Control"] == "no-store"
        assert health.headers["X-Request-ID"]
        assert health.json()["status"] == "ok"
        assert client.get("/api/v1/health").json()["servico"] == "controle-de-atestados"

        unauthorized = client.get("/api/v1/users")
        assert unauthorized.status_code == 401
        assert unauthorized.json() == {
            "erro": {
                "codigo": "sessao_invalida",
                "mensagem": "Sessão inválida ou expirada.",
            }
        }
        assert unauthorized.headers["WWW-Authenticate"] == "Bearer"

        bad_login = client.post(
            "/api/v1/auth/login", json={"username": "cintia", "pin": "000000"}
        )
        missing_login = client.post(
            "/api/v1/auth/login", json={"username": "naoexiste", "pin": "000000"}
        )
        assert bad_login.status_code == missing_login.status_code == 401
        assert bad_login.json() == missing_login.json()
        assert "000000" not in bad_login.text

        # Validação rejeita sem ecoar entrada, SQL, caminhos ou PIN.
        malformed = client.post(
            "/api/v1/auth/login",
            json={
                "username": "x' OR 1=1 -- /etc/passwd",
                "pin": "083619",
                "extra": "SELECT * FROM usuarios",
            },
        )
        assert malformed.status_code == 400
        assert malformed.json()["erro"]["codigo"] == "requisicao_invalida"
        for fragment in ("SELECT", "/etc/passwd", "083619", "extra"):
            assert fragment not in malformed.text
        broken_json = client.post(
            "/api/v1/auth/login",
            content="{invalido 083619",
            headers={"Content-Type": "application/json"},
        )
        assert broken_json.status_code == 400
        assert "083619" not in broken_json.text

        not_found = client.get("/api/v1/caminho-interno-inexistente")
        assert not_found.status_code == 404
        assert "/api/v1" not in not_found.text
        method = client.put("/api/v1/health")
        assert method.status_code == 405
        assert method.json()["erro"]["codigo"] == "metodo_nao_permitido"

        # Nenhum endpoint permite alterar/inserir/excluir auditoria pela API.
        for verb in ("POST", "PUT", "DELETE", "PATCH"):
            response = client.request(verb, "/api/v1/auditoria", json={"acao": "falsa"})
            assert response.status_code in (401, 405)
            assert response.status_code != 2

        login = client.post(
            "/api/v1/auth/login", json={"username": "cintia", "pin": "083619"}
        )
        assert login.status_code == 200
        body = login.json()
        token = body.pop("token")
        assert set(body) == {
            "id_usuario",
            "usuario",
            "nome",
            "trocar_pin",
            "expira_em",
            "expira_inatividade_em",
            "preferencias",
        }
        assert body["id_usuario"] == 1 and body["usuario"] == "CINTIA"
        assert body["trocar_pin"] is False
        headers = {"Authorization": f"Bearer {token}"}
        me = client.get("/api/v1/auth/me", headers=headers)
        assert me.status_code == 200
        assert me.json()["id_usuario"] == 1
        assert me.json()["sessao"]["id"] >= 1

        # Rotas de mutação de auditoria continuam indisponíveis mesmo autenticado.
        for verb in ("POST", "PUT", "DELETE", "PATCH"):
            response = client.request(verb, "/api/v1/auditoria", headers=headers, json={})
            assert response.status_code == 405

        invalid_scheme = client.get(
            "/api/v1/auth/me", headers={"Authorization": "Basic cintia:083619"}
        )
        assert invalid_scheme.status_code == 401
        tampered = client.get(
            "/api/v1/auth/me", headers={"Authorization": f"Bearer {token}x"}
        )
        assert tampered.status_code == 401

        events = client.get("/api/v1/auditoria?limit=100", headers=headers)
        assert events.status_code == 200
        event_list = events.json()["eventos"]
        assert any(e["acao"] == "login" and e["ator"] == "usuario:1:CINTIA" for e in event_list)
        serialized = events.text
        assert token not in serialized and "083619" not in serialized
        assert "senha" not in serialized.lower() and "pin_hash" not in serialized
        assert all(
            set(e) == {"id", "criado_em", "ator", "acao", "entidade", "registro_id"}
            for e in event_list
        )

        logout = client.post("/api/v1/auth/logout", headers=headers)
        assert logout.status_code == 200 and logout.json() == {"status": "ok"}
        assert client.get("/api/v1/auth/me", headers=headers).status_code == 401

    logs = caplog.text
    assert "083619" not in logs
    assert token not in logs
    assert "Authorization" not in logs

    with connect(settings.database_path) as db:
        db.execute("PRAGMA wal_checkpoint(FULL)")
    for file_path in settings.database_path.parent.glob("controle.db*"):
        raw = file_path.read_bytes()
        assert token.encode() not in raw
        assert "083619".encode() not in raw


def test_authenticated_dependency_propagates_actor_to_sql_triggers(tmp_path):
    """Triggers SQLite de outros domínios recebem o ator da sessão autenticada."""
    from fastapi import Depends

    from app.backend.dependencies import authenticated, get_settings

    settings = settings_for(tmp_path, log_level="CRITICAL")
    create_first_account(settings, "Pessoa Teste", "pessoa", "083619")
    application = create_app(settings)

    @application.get("/_teste_ator")
    def _teste_ator(session=Depends(authenticated), current=Depends(get_settings)):
        assert session.user["login"] == "PESSOA"
        with connect(current.database_path) as db:
            db.execute("INSERT INTO unidades(nome,ativo) VALUES ('Unidade ator',1)")
        return {"ok": True}

    with TestClient(application) as client:
        token = client.post(
            "/api/v1/auth/login", json={"username": "pessoa", "pin": "083619"}
        ).json()["token"]
        assert client.get(
            "/_teste_ator", headers={"Authorization": f"Bearer {token}"}
        ).status_code == 200
    with connect(settings.database_path) as db:
        row = db.execute(
            "SELECT ator, acao, entidade FROM auditoria ORDER BY id DESC LIMIT 1"
        ).fetchone()
        assert tuple(row) == ("usuario:1:PESSOA", "INSERT", "unidades")
