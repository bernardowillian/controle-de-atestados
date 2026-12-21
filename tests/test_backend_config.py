"""Configuração explícita do backend, loopback e origem de rede."""
from argparse import Namespace

import pytest
from fastapi import Depends, FastAPI
from fastapi.testclient import TestClient

from app.backend.config import Settings
from app.backend.dependencies import get_origin, get_settings
from app.backend.server import build_settings


def server_args(**overrides):
    values = dict(host=None, port=None, database=None, certfile=None, keyfile=None)
    values.update(overrides)
    return Namespace(**values)

ENV_NAMES = [
    "SST_DATABASE_PATH",
    "SST_HOST",
    "SST_PORT",
    "SST_SESSION_ABSOLUTE_SECONDS",
    "SST_SESSION_INACTIVITY_SECONDS",
    "SST_LOCKOUT_ACCOUNT_ORIGIN_LIMIT",
    "SST_LOCKOUT_ACCOUNT_LIMIT",
    "SST_LOCKOUT_ORIGIN_LIMIT",
    "SST_LOCKOUT_BASE_SECONDS",
    "SST_LOCKOUT_MAX_SECONDS",
    "SST_LOCKOUT_RETENTION_SECONDS",
    "SST_LOCKOUT_MAX_RECORDS",
    "SST_TRUST_PROXY_HEADERS",
    "SST_TLS_CERTFILE",
    "SST_TLS_KEYFILE",
    "SST_LOG_LEVEL",
]


@pytest.fixture
def clean_env(monkeypatch):
    for name in ENV_NAMES:
        monkeypatch.delenv(name, raising=False)
    return monkeypatch


def test_defaults_are_development_loopback_and_configurable_by_environment(
    clean_env, tmp_path
):
    settings = Settings.from_env()
    assert settings.database_path.as_posix() == "data/v2-dev/controle.db"
    assert settings.host == "127.0.0.1" and settings.port == 8002
    assert settings.session_absolute_seconds == 28800
    assert settings.session_inactivity_seconds == 1800
    assert settings.lockout_max_failures_account_origin == 5
    assert settings.lockout_max_failures_account == 10
    assert settings.lockout_max_failures_origin == 20
    assert settings.trust_proxy_headers is False
    assert settings.tls_certfile is None and settings.tls_keyfile is None

    cert = tmp_path / "server.pem"
    key = tmp_path / "server.key"
    clean_env.setenv("SST_DATABASE_PATH", str(tmp_path / "prod.db"))
    clean_env.setenv("SST_HOST", "localhost")
    clean_env.setenv("SST_PORT", "9002")
    clean_env.setenv("SST_SESSION_ABSOLUTE_SECONDS", "3600")
    clean_env.setenv("SST_SESSION_INACTIVITY_SECONDS", "600")
    clean_env.setenv("SST_LOCKOUT_ACCOUNT_ORIGIN_LIMIT", "4")
    clean_env.setenv("SST_LOCKOUT_ACCOUNT_LIMIT", "8")
    clean_env.setenv("SST_LOCKOUT_ORIGIN_LIMIT", "16")
    clean_env.setenv("SST_LOCKOUT_BASE_SECONDS", "15")
    clean_env.setenv("SST_LOCKOUT_MAX_SECONDS", "300")
    clean_env.setenv("SST_TRUST_PROXY_HEADERS", "1")
    clean_env.setenv("SST_TLS_CERTFILE", str(cert))
    clean_env.setenv("SST_TLS_KEYFILE", str(key))
    clean_env.setenv("SST_LOG_LEVEL", "debug")
    loaded = Settings.from_env()
    assert loaded.database_path == tmp_path / "prod.db"
    assert loaded.host == "localhost" and loaded.port == 9002
    assert loaded.session_absolute_seconds == 3600
    assert loaded.session_inactivity_seconds == 600
    assert loaded.lockout_max_failures_account_origin == 4
    assert loaded.lockout_max_failures_account == 8
    assert loaded.lockout_max_failures_origin == 16
    assert loaded.lockout_base_seconds == 15 and loaded.lockout_max_seconds == 300
    assert loaded.trust_proxy_headers is True
    assert loaded.tls_certfile == cert and loaded.tls_keyfile == key
    assert loaded.log_level == "DEBUG"


@pytest.mark.parametrize(
    "env",
    [
        {"SST_PORT": "nao-numero"},
        {"SST_PORT": "0"},
        {"SST_PORT": "70000"},
        {"SST_TRUST_PROXY_HEADERS": "talvez"},
        {"SST_SESSION_ABSOLUTE_SECONDS": "59"},
        {"SST_SESSION_ABSOLUTE_SECONDS": "100", "SST_SESSION_INACTIVITY_SECONDS": "200"},
        {"SST_LOCKOUT_BASE_SECONDS": "100", "SST_LOCKOUT_MAX_SECONDS": "50"},
        {"SST_LOCKOUT_MAX_RECORDS": "0"},
        {"SST_TLS_CERTFILE": "/tmp/apenas-cert.pem"},
        {"SST_TLS_KEYFILE": "/tmp/apenas-chave.key"},
    ],
)
def test_invalid_settings_are_rejected(clean_env, env):
    for name, value in env.items():
        clean_env.setenv(name, value)
    with pytest.raises(ValueError):
        Settings.from_env()


def test_server_accepts_only_loopback_and_validates_tls_files(clean_env, tmp_path):
    clean_env.setenv("SST_DATABASE_PATH", str(tmp_path / "db.sqlite"))
    assert build_settings(server_args()).host == "127.0.0.1"
    assert build_settings(server_args(host="localhost", port=8002)).host == "localhost"
    with pytest.raises(SystemExit):
        build_settings(server_args(host="0.0.0.0"))
    with pytest.raises(SystemExit):
        build_settings(server_args(host="10.1.10.6"))
    with pytest.raises(SystemExit):
        build_settings(
            server_args(certfile=str(tmp_path / "inexistente.pem"), keyfile=str(tmp_path / "inexistente.key"))
        )
    cert = tmp_path / "server.pem"
    key = tmp_path / "server.key"
    cert.write_text("certificado fictício")
    key.write_text("chave fictícia")
    built = build_settings(server_args(certfile=str(cert), keyfile=str(key)))
    assert built.tls_certfile == cert and built.tls_keyfile == key


def test_proxy_header_is_ignored_unless_explicitly_enabled(tmp_path):
    settings = Settings(database_path=tmp_path / "db.sqlite").validated()
    app = FastAPI()

    @app.get("/origem")
    def origem(origin: str = Depends(get_origin)):
        return {"origin": origin}

    headers = {"X-Forwarded-For": "203.0.113.10, 10.0.0.1"}
    with TestClient(app, client=("192.0.2.5", 50000)) as external:
        app.dependency_overrides[get_settings] = lambda: settings
        direct = external.get("/origem", headers=headers)
        assert direct.status_code == 200
        assert direct.json()["origin"] == "192.0.2.5"
        # Par não confiável não pode forjar origem mesmo com recurso ligado.
        untrusted = Settings(
            database_path=tmp_path / "db.sqlite", trust_proxy_headers=True
        ).validated()
        app.dependency_overrides[get_settings] = lambda: untrusted
        assert external.get("/origem", headers=headers).json()["origin"] == "192.0.2.5"

    trusted = Settings(
        database_path=tmp_path / "db.sqlite",
        trust_proxy_headers=True,
        trusted_proxies=("127.0.0.1", "::1", "localhost"),
    ).validated()
    app.dependency_overrides[get_settings] = lambda: trusted
    with TestClient(app, client=("127.0.0.1", 50000)) as proxy:
        via_proxy = proxy.get("/origem", headers=headers)
        # Sem confiança explícita no segundo salto, ele é o cliente.
        assert via_proxy.json()["origin"] == "10.0.0.1"
        from dataclasses import replace
        chain = replace(trusted, trusted_proxies=("127.0.0.1", "10.0.0.1")).validated()
        app.dependency_overrides[get_settings] = lambda: chain
        via_proxy = proxy.get("/origem", headers=headers)
        assert via_proxy.json()["origin"] == "203.0.113.10"
        forged = proxy.get(
            "/origem",
            headers={"X-Forwarded-For": "198.51.100.7, 203.0.113.10"},
        )
        assert forged.json()["origin"] == "203.0.113.10"
        invalid = proxy.get("/origem", headers={"X-Forwarded-For": "invalido"})
        assert invalid.json()["origin"] == "127.0.0.1"
        for value in ["1.2.3.4," * 16 + "203.0.113.10", "1.2.3.4, bad", "::1%fake"]:
            assert proxy.get("/origem", headers={"X-Forwarded-For": value}).json()["origin"] == "127.0.0.1"
        repeated = [("X-Forwarded-For", ip) for ip in ("1.2.3.4", "203.0.113.10")]
        assert proxy.get("/origem", headers=repeated).json()["origin"] == "127.0.0.1"
