"""Apoio aos testes da Entrega 2: aplicação real via TestClient, somente dados fictícios."""
from pathlib import Path
import sys
import uuid

from fastapi.testclient import TestClient

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "scripts"))

from app.backend.config import Settings
from app.backend.main import create_app
from app.backend.user_service import create_first_account
from app.database.connection import connect

PIN = "083619"


class Api:
    """Cliente mínimo: acrescenta sessão e uma Idempotency-Key por chamada."""

    def __init__(self, client, settings, token):
        self.client, self.settings, self.token = client, settings, token

    def call(self, method, path, json=None, *, key=None, token=None, params=None):
        headers = {"Authorization": f"Bearer {token or self.token}"}
        if method != "GET" and key != "":
            headers["Idempotency-Key"] = key or uuid.uuid4().hex
        return self.client.request(method, "/api/v1" + path, json=json, headers=headers,
                                   params=params)

    def get(self, path, **params):
        response = self.call("GET", path, params=params or None)
        assert response.status_code == 200, response.text
        return response.json()

    def create(self, resource, **data):
        response = self.call("POST", f"/{resource}", data)
        assert response.status_code == 201, response.text
        return response.json()["registro"]["id"]

    def item(self, resource, record_id):
        return next(r for r in self.get(f"/{resource}")["itens"] if r["id"] == record_id)

    def query(self, sql, params=()):
        with connect(self.settings.database_path) as db:
            return [tuple(r) for r in db.execute(sql, params)]

    def login(self, username="operadora teste", pin=PIN):
        response = self.client.post("/api/v1/auth/login", json={"username": username, "pin": pin})
        assert response.status_code == 200, response.text
        return response.json()["token"]


def build_settings(directory, **overrides):
    return Settings(database_path=Path(directory) / "dados" / "controle.db",
                    log_level="CRITICAL", **overrides).validated()


def open_api(directory, **overrides):
    """Gerador para fixtures: aplicação inicializada com uma conta autenticada."""
    settings = build_settings(directory, **overrides)
    create_first_account(settings, "Operadora Teste", "operadora teste", PIN)
    with TestClient(create_app(settings)) as client:
        api = Api(client, settings, None)
        api.token = api.login()
        yield api
