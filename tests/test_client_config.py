"""Configuração distribuível, separação de ambientes e compatibilidade (Entrega 6)."""
import json
import sys
from pathlib import Path

import pytest

from app import paths
from app.backend.config import Settings
from app.backend.dev_certs import generate_dev_certificates
from app.backend.local_server import LocalUvicornServer
from app.backend.main import create_app
from app.backend.user_service import create_first_account
from app.client.config import ClientConfig
from app.client.errors import (ClientConfigError, EnvironmentMismatchError,
                               IncompatibleServerError, TlsError)
from app.client.http import ApiClient
from app.compat import API_CONTRACT, SERVICE


@pytest.fixture(scope="module")
def certs(tmp_path_factory):
    return generate_dev_certificates(tmp_path_factory.mktemp("ca"))


def write(folder, **changes):
    data = {"formato": 1, "ambiente": "homologacao",
            "servidor_url": "https://127.0.0.1:8445", "certificado_ca": "ca.pem", **changes}
    folder.mkdir(parents=True, exist_ok=True)
    path = folder / "cliente.json"
    path.write_text(json.dumps({k: v for k, v in data.items() if v is not None}),
                    encoding="utf-8")
    return path


@pytest.fixture
def folder(tmp_path, certs):
    target = tmp_path / "Configuração técnica"
    target.mkdir()
    (target / "ca.pem").write_bytes(certs["ca"].read_bytes())
    return target


def test_file_resolves_ca_beside_itself_and_accepts_bom(folder):
    path = write(folder)
    path.write_bytes(b"\xef\xbb\xbf" + path.read_bytes())
    config = ClientConfig.from_file(path)
    assert config.ambiente == "homologacao" and config.ca_bundle == folder / "ca.pem"
    assert config.verify is not True  # só a CA informada é confiável


@pytest.mark.parametrize("changes,message", [
    ({"formato": 2}, "incompatível"),
    ({"pin": "083619"}, "não reconhecidos"),
    ({"ambiente": "teste"}, "incompleta"),
    ({"servidor_url": None}, "incompleta"),
    ({"servidor_url": "http://servidor"}, "HTTPS é obrigatório"),
    ({"certificado_ca": "nao-existe.pem"}, "não encontrado"),
])
def test_invalid_files_are_refused(folder, changes, message):
    with pytest.raises(ClientConfigError, match=message):
        ClientConfig.from_file(write(folder, **changes))


def test_missing_corrupt_and_private_key(folder, certs):
    with pytest.raises(ClientConfigError, match="não encontrada"):
        ClientConfig.from_file(folder / "cliente.json")
    path = write(folder)
    path.write_text("{", encoding="utf-8")
    with pytest.raises(ClientConfigError, match="inválida"):
        ClientConfig.from_file(path)
    (folder / "ca.pem").write_bytes(certs["ca"].read_bytes() + certs["ca_key"].read_bytes())
    with pytest.raises(ClientConfigError, match="chave privada"):
        ClientConfig.from_file(write(folder))
    (folder / "ca.pem").write_text("nao e certificado", encoding="utf-8")
    with pytest.raises(ClientConfigError, match="inválido"):
        ClientConfig.from_file(write(folder))


@pytest.fixture
def installed(monkeypatch, tmp_path, certs):
    """Simula o executável instalado com o carimbo de homologação."""
    program, bundle = tmp_path / "Programas", tmp_path / "pacote"
    bundle.mkdir()
    (bundle / "build-info.json").write_text('{"ambiente": "homologacao"}', encoding="utf-8")
    monkeypatch.setattr(sys, "frozen", True, raising=False)
    monkeypatch.setattr(sys, "_MEIPASS", str(bundle), raising=False)
    monkeypatch.setattr(sys, "executable", str(program / "GauchaControle.exe"))
    monkeypatch.setenv("LOCALAPPDATA", str(tmp_path / "perfil"))
    monkeypatch.setenv("SST_SERVER_URL", "https://ignorado.invalid")
    (program / "config").mkdir(parents=True)
    (program / "config" / "ca.pem").write_bytes(certs["ca"].read_bytes())
    return program / "config"


def test_installed_client_ignores_environment_variables_and_prefers_override(installed, certs):
    write(installed)
    assert ClientConfig.load().server_url == "https://127.0.0.1:8445"
    override = paths.client_root("homologacao")
    write(override, servidor_url="https://localhost:9000")
    (override / "ca.pem").write_bytes(certs["ca"].read_bytes())
    assert ClientConfig.load().server_url == "https://localhost:9000"
    assert paths.data_dir() == override  # nunca a pasta Producao da versão 1


@pytest.mark.parametrize("changes,message", [
    ({"ambiente": "producao"}, "instalação é de homologacao"),
    ({"certificado_ca": None}, "certificado público da CA"),
])
def test_installed_client_requires_its_environment_and_ca(installed, changes, message):
    write(installed, **changes)
    with pytest.raises(ClientConfigError, match=message):
        ClientConfig.load()


def serve(tmp_path, certs, environment):
    settings = Settings(database_path=tmp_path / environment / "dados" / "controle.db",
                        environment=environment, log_level="CRITICAL").validated()
    create_first_account(settings, "Operador teste", "operador teste", "083619")
    return LocalUvicornServer(create_app(settings), certfile=certs["cert"],
                              keyfile=certs["key"])


def client(server, certs, environment):
    return ApiClient(ClientConfig(server_url=server.base_url, ca_bundle=certs["ca"],
                                  ambiente=environment))


@pytest.mark.parametrize("expected,actual", [
    ("homologacao", "producao"), ("producao", "homologacao"),
    (None, "producao"), ("homologacao", "desenvolvimento"),
])
def test_other_environment_never_receives_credentials(tmp_path, certs, expected, actual):
    with serve(tmp_path, certs, actual) as server, client(server, certs, expected) as api:
        sent = []
        api._client.event_hooks["request"].append(lambda request: sent.append(request.url.path))
        with pytest.raises(EnvironmentMismatchError):
            api.login("operador teste", "083619")
        assert sent == ["/api/v1/health"] and not api.is_authenticated


def test_matching_environment_logs_in_and_foreign_ca_is_refused(tmp_path, certs):
    other = generate_dev_certificates(tmp_path / "outra-ca")
    with serve(tmp_path, certs, "homologacao") as server:
        with client(server, certs, "homologacao") as api:
            api.login("operador teste", "083619")
            assert api.is_authenticated
        with client(server, other, "homologacao") as api, pytest.raises(TlsError):
            api.health()


@pytest.mark.parametrize("answer,message", [
    ({"servico": "outro"}, "não é o servidor"),
    ({"servico": SERVICE}, "desatualizado"),
    ({"servico": SERVICE, "contrato": API_CONTRACT + 1}, "antiga"),
])
def test_incompatible_server_is_explained(monkeypatch, answer, message):
    with ApiClient(ClientConfig()) as api:
        monkeypatch.setattr(api, "_request", lambda *a, **k: answer)
        with pytest.raises(IncompatibleServerError, match=message):
            api.health()


def test_health_exposes_only_identification(tmp_path, certs):
    with serve(tmp_path, certs, "homologacao") as server, \
            client(server, certs, "homologacao") as api:
        assert set(api.health()) == {"status", "servico", "versao_api", "contrato", "ambiente"}
