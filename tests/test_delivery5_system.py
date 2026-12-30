"""Entrega 5: preferências, sistema, saúde, armazenamento e recuperação administrativa."""
from pathlib import Path
import subprocess
import sqlite3
import sys

from fastapi.testclient import TestClient
import pytest

from app import __version__
from app.backend import cli, recovery
from app.backend.errors import ApiError
from app.backend.main import create_app
from app.database import connection
from catalog_support import PIN, build_settings, open_api


@pytest.fixture
def api(tmp_path):
    yield from open_api(tmp_path)


@pytest.fixture(autouse=True)
def _no_strict_leak():
    yield
    connection._EXISTING_ONLY.clear()


def _login(api, username="operadora teste", pin=PIN):
    return api.client.post("/api/v1/auth/login", json={"username": username, "pin": pin})


def _second(api):
    response = api.call("POST", "/users", {"nome": "Outra Pessoa", "login": "outra pessoa",
                                           "pin": "135790", "confirmacao_pin": PIN})
    assert response.status_code == 201
    return response.json()["usuario"]["id"]


def test_preferences_are_individual_persistent_and_follow_the_account(api):
    default = {"menu_recolhido": False, "tela_inicial": "visao_geral"}
    assert api.get("/preferencias") == default
    chosen = {"menu_recolhido": True, "tela_inicial": "atestados"}
    assert api.call("PUT", "/preferencias", chosen).json() == chosen
    assert api.call("PUT", "/preferencias", chosen).json() == chosen
    assert _login(api).json()["preferencias"] == chosen
    second = _second(api)
    assert _login(api, "outra pessoa", "135790").json()["preferencias"] == default
    # O vínculo é pelo identificador: mudar o login não perde as preferências.
    renamed = api.call("PUT", "/users/1", {"login": "renomeada", "confirmacao_pin": PIN})
    assert renamed.status_code == 200, renamed.text
    assert _login(api, "renomeada").json()["preferencias"] == chosen
    assert second == 2
    for bad in ({"menu_recolhido": True, "tela_inicial": "inexistente"},
                {"menu_recolhido": "sim", "tela_inicial": "backup"}, {}, {**chosen, "pin": "1"}):
        assert api.call("PUT", "/preferencias", bad).status_code == 400, bad
    # Valor gravado que deixou de existir cai no padrão, sem impedir o acesso.
    with connection.connect(api.settings.database_path) as db:
        db.execute("UPDATE preferencias SET tela_inicial='modulo_removido' WHERE usuario_id=1")
    assert _login(api, "renomeada").json()["preferencias"]["tela_inicial"] == "visao_geral"
    assert api.client.get("/api/v1/preferencias").status_code == 401


def test_system_information_exposes_only_public_facts(api):
    assert api.get("/sistema") == {"versao": __version__, "versao_api": "v1",
                                   "ambiente": "desenvolvimento", "fuso": "America/Sao_Paulo"}
    assert api.client.get("/api/v1/sistema").status_code == 401


def test_cid_import_is_refused_by_the_server_when_disabled(api):
    body = {"arquivo": "CID10CSV.zip", "conteudo": "UEs=", "fonte": "", "versao": ""}
    response = api.call("POST", "/cid/import/previa", body)
    assert response.status_code == 403
    assert response.json()["erro"]["codigo"] == "importacao_desabilitada"
    assert api.get("/cid/status")["importacao_habilitada"] is False
    assert api.call("GET", "/cid/search").status_code == 200


def _ready(api):
    return api.client.get("/api/v1/health/ready")


def test_readiness_reports_database_and_storage_without_writing(tmp_path):
    marker = tmp_path / "marcador"
    marker.write_text("ok", encoding="utf-8")
    for api in open_api(tmp_path, storage_marker=marker):
        database = api.settings.database_path
        before = database.stat().st_mtime_ns, database.read_bytes()
        assert _ready(api).status_code == 200
        assert api.client.get("/api/v1/health").status_code == 200
        assert (database.stat().st_mtime_ns, database.read_bytes()) == before
        marker.unlink()
        response = _ready(api)
        assert response.status_code == 503
        assert response.json()["status"] == "indisponivel"
        assert str(tmp_path) not in response.text
        assert api.client.get("/api/v1/health").status_code == 200


def test_production_never_creates_the_database_implicitly(tmp_path):
    settings = build_settings(tmp_path, require_existing_database=True)
    with pytest.raises(RuntimeError, match="provisionamento"):
        with TestClient(create_app(settings)):
            pass
    assert not settings.database_path.exists() and not settings.database_path.parent.exists()
    with pytest.raises(RuntimeError, match="marcador"):
        with TestClient(create_app(build_settings(tmp_path, storage_marker=tmp_path / "nao"))):
            pass


def test_provisioning_is_explicit_and_loss_of_storage_does_not_recreate(tmp_path, monkeypatch):
    database = tmp_path / "disco" / "dados" / "controle.db"
    marker = tmp_path / "disco" / "marcador"
    monkeypatch.setenv("SST_REQUIRE_EXISTING_DATABASE", "1")
    arguments = ["provisionar", "--database", str(database), "--marcador", str(marker)]
    assert cli.main(arguments) == 0 and database.is_file() and marker.is_file()
    assert cli.main(arguments) == 1
    settings = build_settings(tmp_path, require_existing_database=True)
    settings = settings.__class__(database_path=database, require_existing_database=True,
                                  storage_marker=marker, log_level="CRITICAL")
    with TestClient(create_app(settings)) as client:
        assert client.get("/api/v1/health/ready").status_code == 200
        database.rename(tmp_path / "desmontado.db")
        assert client.get("/api/v1/health/ready").status_code == 503
        response = client.post("/api/v1/auth/login",
                               json={"username": "alguem", "pin": "000000"})
        assert response.status_code == 503
        assert not database.exists()


def test_recovery_sets_provisional_pin_revokes_and_audits(api):
    _second(api)
    for _ in range(12):
        _login(api, "operadora teste", "999999")
    assert _login(api).status_code == 429
    other = _login(api, "outra pessoa", "135790").json()["token"]

    result = recovery.recover_access(api.settings, "OPERADORA TESTE", "246810")
    assert result["trocar_pin"] is True and result["sessoes_revogadas"] >= 1
    assert api.call("GET", "/auth/me").status_code == 401
    assert api.call("GET", "/auth/me", token=other).status_code == 200
    assert _login(api).status_code == 401
    new = _login(api, "operadora teste", "246810")
    assert new.status_code == 200 and new.json()["trocar_pin"] is True
    events = api.query("SELECT ator, acao, entidade, registro_id FROM auditoria "
                       "WHERE ator='cli:recuperacao'")
    assert ("cli:recuperacao", "recuperacao_de_acesso", "usuarios", 1) in events
    dump = str(api.query("SELECT * FROM auditoria"))
    assert "246810" not in dump


def test_recovery_refuses_unknown_inactive_or_invalid(api):
    with pytest.raises(ApiError, match="não encontrada"):
        recovery.recover_access(api.settings, "ninguem aqui", "246810")
    second = _second(api)
    with connection.connect(api.settings.database_path) as db:
        db.execute("UPDATE usuarios SET ativo=0 WHERE id=?", (second,))
    with pytest.raises(ApiError, match="desativada"):
        recovery.recover_access(api.settings, "outra pessoa", "246810")
    for pin in ("12345", "abcdef", ""):
        with pytest.raises(ApiError):
            recovery.recover_access(api.settings, "operadora teste", pin)
    assert _login(api).status_code == 200


def test_recovery_is_atomic(api, monkeypatch):
    def fail(*_args, **_kwargs):
        raise sqlite3.OperationalError("falha simulada")

    monkeypatch.setattr(recovery.audit, "record", fail)
    with pytest.raises(sqlite3.OperationalError):
        recovery.recover_access(api.settings, "operadora teste", "246810")
    monkeypatch.undo()
    assert api.call("GET", "/auth/me").status_code == 200
    assert _login(api).status_code == 200


@pytest.mark.parametrize("answers,pins,expected", [
    (["operadora teste"], ["246810", "246810"], 0),
    (["outro login"], ["246810", "246810"], 1),
    (["operadora teste"], ["246810", "246811"], 1),
    (["operadora teste"], ["12ab", "12ab"], 1),
    ([KeyboardInterrupt], [], 1),
])
def test_recovery_command_confirms_and_reads_pin_hidden(api, monkeypatch, capsys, answers, pins,
                                                        expected):
    replies, secrets = list(answers), list(pins)

    def ask(_prompt=""):
        reply = replies.pop(0)
        if reply is KeyboardInterrupt:
            raise KeyboardInterrupt
        return reply

    monkeypatch.setattr("builtins.input", ask)
    monkeypatch.setattr(cli.getpass, "getpass", lambda _prompt="": secrets.pop(0))
    monkeypatch.setattr(sys.stdin, "isatty", lambda: True, raising=False)
    arguments = ["recuperar-acesso", "--login", "operadora teste",
                 "--database", str(api.settings.database_path)]
    assert cli.main(arguments) == expected
    output = capsys.readouterr().out
    assert "246810" not in output
    assert _login(api, pin="246810").status_code == (200 if expected == 0 else 401)


def test_recovery_command_requires_a_terminal(api, monkeypatch):
    monkeypatch.setattr(sys.stdin, "isatty", lambda: False, raising=False)
    assert cli.main(["recuperar-acesso", "--login", "operadora teste",
                     "--database", str(api.settings.database_path)]) == 1
    assert api.call("GET", "/auth/me").status_code == 200
    routes = [getattr(r, "path", "") for r in api.client.app.routes]
    assert not any("recuper" in r for r in routes)


def test_another_process_cannot_remove_the_wal_while_the_database_is_open(tmp_path):
    """Verificar permissões não pode descartar os bloqueios do SQLite (corrupção)."""
    path = tmp_path / "dados" / "controle.db"
    connection.initialize(path)
    other = ("import sqlite3,sys; d=sqlite3.connect(sys.argv[1]); "
             "d.execute('SELECT count(*) FROM unidades').fetchone(); d.close()")
    with connection.connect(path) as db:
        db.execute("INSERT INTO unidades(nome) VALUES('A')")
        db.commit()
        with connection.connect(path) as second:  # o que qualquer outra requisição faz
            second.execute("SELECT 1")
        subprocess.run([sys.executable, "-c", other, str(path)], check=True)
        assert Path(f"{path}-wal").exists()

