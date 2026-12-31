"""Cliente HTTP httpx: configuração, TLS real, sessão em memória e erros."""
from contextlib import contextmanager
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path
import hashlib
import json
import socket
import ssl
import threading
import time
from types import SimpleNamespace

import pytest

from app.backend.config import Settings
from app.backend.dev_certs import generate_dev_certificates
from app.backend.local_server import LocalUvicornServer, free_loopback_port
from app.backend.main import create_app
from app.backend.user_service import create_first_account
from app.client.config import ClientConfig
from app.client.errors import (
    ApiError,
    AuthenticationError,
    ClientConfigError,
    PinChangeRequiredError,
    ServerTimeoutError,
    ServerUnavailableError,
    SessionExpiredError,
    TlsError,
)
from app.client.http import ApiClient
from app.compat import API_CONTRACT, SERVICE
from app.database.connection import connect

PROJECT_ROOT = Path(__file__).resolve().parents[1]


@pytest.fixture(scope="module")
def cert_set(tmp_path_factory):
    return generate_dev_certificates(tmp_path_factory.mktemp("certificados-teste"))


@pytest.fixture
def live_backend(cert_set, tmp_path):
    settings = Settings(
        database_path=tmp_path / "dados" / "controle.db",
        log_level="CRITICAL",
        lockout_max_failures_account_origin=2,
        lockout_max_failures_account=4,
        lockout_max_failures_origin=10,
        lockout_base_seconds=30,
        lockout_max_seconds=120,
    ).validated()
    create_first_account(settings, "Operador teste", "operador teste", "083619")
    server = LocalUvicornServer(
        create_app(settings),
        certfile=cert_set["cert"],
        keyfile=cert_set["key"],
    ).start()
    try:
        yield SimpleNamespace(server=server, settings=settings, certs=cert_set)
    finally:
        server.stop()


def client_config(server_url, ca_bundle, **overrides):
    values = dict(
        server_url=server_url,
        ca_bundle=ca_bundle,
        connect_timeout=2.0,
        read_timeout=5.0,
        write_timeout=5.0,
        pool_timeout=2.0,
    )
    values.update(overrides)
    return ClientConfig(**values).validated()


# O cliente confere a identidade do servidor antes de enviar o PIN.
IDENTITY = {"status": "ok", "servico": SERVICE, "contrato": API_CONTRACT,
            "ambiente": "desenvolvimento"}


class _Handler(BaseHTTPRequestHandler):
    protocol_version = "HTTP/1.1"

    def log_message(self, *_args):
        return

    def _handle(self):
        length = int(self.headers.get("Content-Length") or 0)
        body = self.rfile.read(length) if length else b""
        record = {
            "method": self.command,
            "path": self.path,
            "headers": {key.lower(): value for key, value in self.headers.items()},
            "body": body,
        }
        self.server.requests.append(record)
        mode = getattr(self.server, "mode", "ok")
        status = 200
        if mode == "slow":
            time.sleep(0.35)
        if mode == "error":
            status = 500
            payload = {
                "erro": {
                    "codigo": "erro_interno",
                    "mensagem": "Erro interno do servidor.",
                }
            }
        elif self.path == "/api/v1/health":
            payload = IDENTITY
        elif self.path == "/api/v1/auth/login":
            payload = {
                "token": "token-opaco-de-teste",
                "id_usuario": 1,
                "usuario": "OPERADOR TESTE",
                "nome": "Operador teste",
                "trocar_pin": False,
                "expira_em": "2030-01-01T00:00:00+00:00",
                "expira_inatividade_em": "2030-01-01T00:00:00+00:00",
            }
        elif self.path == "/api/v1/users" and self.command == "GET":
            payload = {"usuarios": []}
        elif self.command in ("POST", "PUT", "DELETE"):
            payload = {"usuario": {"id": 2, "nome": "Teste", "login": "TESTE"}}
        else:
            payload = {"status": "ok"}
        data = json.dumps(payload).encode()
        try:
            self.send_response(status)
            self.send_header("Content-Type", "application/json")
            self.send_header("Content-Length", str(len(data)))
            self.end_headers()
            self.wfile.write(data)
        except OSError:
            pass

    do_GET = do_POST = do_PUT = do_DELETE = _handle


@contextmanager
def local_http(mode="ok"):
    server = ThreadingHTTPServer(("127.0.0.1", 0), _Handler)
    server.mode = mode
    server.requests = []
    server.daemon_threads = True
    thread = threading.Thread(target=server.serve_forever, daemon=True)
    thread.start()
    try:
        yield server, f"http://127.0.0.1:{server.server_address[1]}"
    finally:
        server.shutdown()
        server.server_close()


def test_client_config_requires_https_valid_url_and_safe_tls():
    for url in (
        "http://127.0.0.1:8445",
        "http://localhost:8445",
        "http://10.10.10.6:8445",
        "ftp://localhost:8445",
        "https://usuario:senha@localhost:8445",
        "https://localhost:8445/api",
        "https://localhost:8445/?x=1",
        "https://localhost:8445/#fragmento",
        "https://localhost:porta-invalida",
        "https://[::1",
    ):
        with pytest.raises(ClientConfigError):
            ClientConfig(server_url=url).validated()
    assert ClientConfig(server_url="http://127.0.0.1:8445", allow_http_loopback=True).validated()
    with pytest.raises(ClientConfigError):
        ClientConfig(
            server_url="http://10.0.0.1:8445", allow_http_loopback=True
        ).validated()
    with pytest.raises(ClientConfigError):
        ClientConfig(server_url="https://localhost:8445", ca_bundle="/nao/existe.pem").validated()
    with pytest.raises(ClientConfigError):
        ClientConfig(server_url="https://localhost:8445", read_timeout=0).validated()
    with pytest.raises(ClientConfigError):
        ClientConfig(server_url="https://localhost:8445", worker_threads=5).validated()
    with pytest.raises(ClientConfigError):
        ClientConfig(server_url="https://localhost:8445", health_interval_ms=100).validated()

    verify = ClientConfig(server_url="https://localhost:8445").verify
    assert verify is True  # nunca False; usa armazenamento confiável do sistema

    # Código do cliente/UI v2 não importa banco, não usa verify=False e não persiste token.
    files = list((PROJECT_ROOT / "app" / "client").glob("*.py")) + [
        PROJECT_ROOT / "app" / "views" / name
        for name in ("main_window.py", "login_v2.py", "account_v2.py", "users_v2.py",
                     "catalogs_v2.py", "cid_v2.py", "employee_import_v2.py", "sidebar.py", "ui.py",
                     "dialogs.py", "icons.py")
    ]
    for path in files:
        text = path.read_text(encoding="utf-8")
        compact = "".join(text.split())
        assert "verify=False" not in compact, path
        assert "sqlite3" not in text, path
        assert "app.database" not in text, path
        assert "database_path" not in text, path


def test_client_config_from_env_and_trusted_ca_context(tmp_path, monkeypatch):
    certs = generate_dev_certificates(tmp_path / "certs")
    monkeypatch.setenv("SST_SERVER_URL", "https://localhost:9443")
    monkeypatch.setenv("SST_CA_BUNDLE", str(certs["ca"]))
    monkeypatch.setenv("SST_CONNECT_TIMEOUT", "1.5")
    monkeypatch.setenv("SST_READ_TIMEOUT", "2.5")
    monkeypatch.setenv("SST_ALLOW_HTTP_LOOPBACK", "1")
    monkeypatch.setenv("SST_WORKER_THREADS", "3")
    loaded = ClientConfig.from_env()
    assert loaded.server_url == "https://localhost:9443"
    assert loaded.ca_bundle == certs["ca"]
    assert loaded.connect_timeout == 1.5 and loaded.read_timeout == 2.5
    assert loaded.allow_http_loopback is True and loaded.worker_threads == 3
    context = loaded.verify
    assert isinstance(context, ssl.SSLContext)
    assert context.verify_mode == ssl.CERT_REQUIRED and context.check_hostname is True
    monkeypatch.setenv("SST_CONNECT_TIMEOUT", "-1")
    with pytest.raises(ClientConfigError):
        ClientConfig.from_env()
    monkeypatch.setenv("SST_CONNECT_TIMEOUT", "abc")
    with pytest.raises(ClientConfigError):
        ClientConfig.from_env()
    monkeypatch.setenv("SST_CONNECT_TIMEOUT", "1")
    monkeypatch.setenv("SST_ALLOW_HTTP_LOOPBACK", "talvez")
    with pytest.raises(ClientConfigError):
        ClientConfig.from_env()


def test_https_login_token_only_in_memory_logout_and_expiry(live_backend, tmp_path):
    config = client_config(live_backend.server.base_url, live_backend.certs["ca"])
    with ApiClient(config) as api:
        assert api.health()["status"] == "ok"
        with pytest.raises(AuthenticationError) as info:
            api.login("operador teste", "000000")
        assert info.value.args[0] == "Usuário ou PIN inválidos."
        assert not api.is_authenticated

        result = api.login("operador teste", "083619")
        assert "token" not in result
        assert result["id_usuario"] == 1 and result["usuario"] == "OPERADOR TESTE"
        assert set(result) == {
            "id_usuario",
            "usuario",
            "nome",
            "trocar_pin",
            "expira_em",
            "expira_inatividade_em",
            "preferencias",
        }
        token = api._token
        assert isinstance(token, str) and len(token) >= 43
        assert token not in repr(api)
        assert api.is_authenticated
        assert api.me()["id_usuario"] == 1
        assert len(api.list_users()) == 1
        assert isinstance(api.list_audit(10), list)

        with connect(live_backend.settings.database_path) as db:
            db.execute("PRAGMA wal_checkpoint(FULL)")
            row = db.execute(
                "SELECT token_hash, revogada_em FROM sessoes ORDER BY id DESC LIMIT 1"
            ).fetchone()
            assert row["token_hash"] == hashlib.sha256(token.encode()).hexdigest()
            assert row["revogada_em"] is None
        for path in tmp_path.rglob("*"):
            if path.is_file():
                assert token.encode() not in path.read_bytes()

        assert api.logout() == {"status": "ok"}
        assert not api.is_authenticated
        with pytest.raises(SessionExpiredError):
            api.me()

        # Sessão revogada/expirada no servidor derruba o token do cliente.
        api.login("operador teste", "083619")
        second_token = api._token
        assert second_token != token
        with connect(live_backend.settings.database_path) as db:
            db.execute(
                "UPDATE sessoes SET expira_absoluta_em=1 WHERE token_hash=?",
                (hashlib.sha256(second_token.encode()).hexdigest(),),
            )
        with pytest.raises(SessionExpiredError):
            api.me()
        assert not api.is_authenticated
        with connect(live_backend.settings.database_path) as db:
            assert db.execute(
                "SELECT count(*) FROM sessoes WHERE token_hash=?",
                (hashlib.sha256(second_token.encode()).hexdigest(),),
            ).fetchone()[0] == 0


def test_untrusted_ca_and_hostname_mismatch_are_rejected(live_backend, tmp_path):
    other_certs = generate_dev_certificates(tmp_path / "outra-ca")
    config = client_config(live_backend.server.base_url, other_certs["ca"])
    with ApiClient(config) as api:
        with pytest.raises(TlsError) as info:
            api.health()
        assert "Certificado TLS" in str(info.value)
        assert str(other_certs["ca"]) not in str(info.value)

    # Sem CA explícita, a CA de desenvolvimento não é confiável pelo sistema.
    system_config = client_config(live_backend.server.base_url, None)
    with ApiClient(system_config) as api:
        with pytest.raises(TlsError):
            api.health()

    # Certificado sem SAN para 127.0.0.1 falha na validação de hostname.
    wrong_host = generate_dev_certificates(tmp_path / "host-errado", sans=["localhost"])
    settings = Settings(
        database_path=tmp_path / "host.db", log_level="CRITICAL"
    ).validated()
    create_first_account(settings, "Outro Operador", "outro operador", "083619")
    server = LocalUvicornServer(
        create_app(settings),
        port=free_loopback_port(),
        certfile=wrong_host["cert"],
        keyfile=wrong_host["key"],
    )
    server.start()
    try:
        mismatch = client_config(
            f"https://127.0.0.1:{server.port}", wrong_host["ca"]
        )
        with ApiClient(mismatch) as api:
            with pytest.raises(TlsError):
                api.health()
    finally:
        server.stop()


def test_timeout_unavailable_and_no_automatic_retry():
    with local_http("error") as (server, url):
        config = ClientConfig(
            server_url=url, allow_http_loopback=True, read_timeout=1.0
        ).validated()
        with ApiClient(config) as api:
            with pytest.raises(ApiError) as info:
                api.health()
            assert info.value.status_code == 500
            assert info.value.code == "erro_interno"
        assert len(server.requests) == 1  # sem retry automático

    with local_http("slow") as (_server, url):
        config = ClientConfig(
            server_url=url, allow_http_loopback=True, read_timeout=0.08
        ).validated()
        started = time.monotonic()
        with ApiClient(config) as api:
            with pytest.raises(ServerTimeoutError):
                api.health()
        assert time.monotonic() - started < 1.0

    unused_port = free_loopback_port()
    config = ClientConfig(
        server_url=f"http://127.0.0.1:{unused_port}",
        allow_http_loopback=True,
        connect_timeout=5.0,  # no Windows a recusa de conexão demora ~2 s
    ).validated()
    with ApiClient(config) as api:
        with pytest.raises(ServerUnavailableError):
            api.health()


def test_idempotency_key_and_authorization_headers_are_sent():
    with local_http("ok") as (server, url):
        config = ClientConfig(
            server_url=url, allow_http_loopback=True, read_timeout=1.0
        ).validated()
        with ApiClient(config) as api:
            api.login("operador teste", "083619")
            created = api.create_user(
                "Nova", "nova", "222222", "083619", idempotency_key="chave-criar"
            )
            assert created["id"] == 2
            api.update_user(
                2, nome="Nova", idempotency_key="chave-editar"
            )
            api.deactivate_user(2, "083619", idempotency_key="chave-desativar")
            api.reset_pin(
                2, "333333", "083619", idempotency_key="chave-reset"
            )
        mutations = [
            r for r in server.requests if r["headers"].get("idempotency-key")
        ]
        assert [r["headers"].get("idempotency-key") for r in mutations] == [
            "chave-criar",
            "chave-editar",
            "chave-desativar",
            "chave-reset",
        ]
        assert all(
            r["headers"].get("authorization") == "Bearer token-opaco-de-teste"
            for r in mutations
        )
        create_body = json.loads(mutations[0]["body"])
        assert create_body == {
            "nome": "Nova",
            "login": "nova",
            "pin": "222222",
            "confirmacao_pin": "083619",
        }
        # Cabeçalhos de segurança/JSON não incluem o token em URL.
        assert "token" not in mutations[0]["path"]


def test_reauth_401_keeps_session_429_and_mandatory_pin_change(live_backend):
    config = client_config(live_backend.server.base_url, live_backend.certs["ca"])
    with ApiClient(config) as api:
        api.login("operador teste", "083619")
        created = api.create_user(
            "RH teste", "rh teste", "222222", "083619"
        )
        assert created["id"] == 2
        reset = api.reset_pin(2, "654321", "083619")
        assert reset["trocar_pin"] is True

        with ApiClient(config) as target:
            login = target.login("rh teste", "654321")
            assert login["trocar_pin"] is True
            assert target.is_authenticated
            with pytest.raises(PinChangeRequiredError):
                target.list_users()
            # A sessão permanece para permitir troca obrigatória e logout.
            assert target.is_authenticated
            assert target.me()["trocar_pin"] is True
            assert target.change_pin("654321", "333333") == {
                "status": "ok",
                "trocar_pin": False,
            }
            assert len(target.list_users()) == 2

            with ApiClient(config) as old_pin:
                with pytest.raises(AuthenticationError):
                    old_pin.login("rh teste", "654321")
                assert old_pin.login("rh teste", "333333")["trocar_pin"] is False

            deactivated = api.deactivate_user(2, "083619")
            assert deactivated["ativo"] is False
            with pytest.raises(SessionExpiredError):
                target.list_users()
            assert not target.is_authenticated

        with pytest.raises(ApiError) as info:
            api.reset_pin(2, "777777", "000000")
        assert info.value.status_code == 401
        assert info.value.code == "confirmacao_invalida"
        # 401 de confirmação inválida não é expiração de sessão.
        assert api.is_authenticated
        assert len(api.list_users()) == 2

        with pytest.raises(ApiError) as info:
            api.reset_pin(2, "888888", "000000")
        assert info.value.status_code == 429
        assert info.value.code == "tentativas_excessivas"
        assert info.value.retry_after and info.value.retry_after >= 1
        assert api.is_authenticated
        assert len(api.list_users()) == 2


@pytest.mark.parametrize("operation,status", [("me", 401), ("me", 200), ("logout", 200)])
def test_delayed_response_cannot_replace_new_session(monkeypatch, operation, status):
    from concurrent.futures import ThreadPoolExecutor
    import httpx
    import threading
    from app.client.errors import SessionExpiredError

    started, release = threading.Event(), threading.Event()
    with ApiClient(ClientConfig()) as api, ThreadPoolExecutor(1) as executor:
        def send(method, path, *, headers, **kwargs):
            if path.endswith("/login"):
                return httpx.Response(200, json={"token": kwargs["json"]["username"]})
            if path.endswith("/health"):
                assert "Authorization" not in headers
                return httpx.Response(200, json=IDENTITY)
            assert headers["Authorization"] == "Bearer antiga"
            started.set()
            assert release.wait(5)
            return httpx.Response(status, json={})

        monkeypatch.setattr(api, "_send", send)
        api.login("antiga", "083619")
        pending = executor.submit(getattr(api, operation))
        assert started.wait(2)
        api.login("nova", "291046")
        api.health()
        release.set()
        with pytest.raises(SessionExpiredError) as exc:
            pending.result()
        assert exc.value.stale and api._token == "nova"


def test_queued_operation_cannot_use_future_credentials(monkeypatch):
    import httpx
    from app.client.errors import SessionExpiredError

    with ApiClient(ClientConfig()) as api:
        def send(method, path, **kwargs):
            if path.endswith("/health"):
                return httpx.Response(200, json=IDENTITY)
            assert path.endswith("/login")
            return httpx.Response(200, json={"token": kwargs["json"]["username"]})
        monkeypatch.setattr(api, "_send", send)
        api.login("antes", "083619")
        queued = api.for_current_session(api.list_users)
        api.login("depois", "291046")
        with pytest.raises(SessionExpiredError):
            queued()
        assert api._token == "depois"
