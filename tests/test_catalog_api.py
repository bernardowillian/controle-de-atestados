"""Entrega 2: cadastros pela API, versão individual, idempotência, auditoria e migração."""
from concurrent.futures import ThreadPoolExecutor
from datetime import date
import json
import threading
import zipfile

import pytest

from app.backend import auth_service, catalog_service, idempotency
from app.backend.cli import main as cli_main
from app.backend.errors import ApiError
from app.database.connection import SCHEMA_VERSION, connect, initialize, migrate_v10_to_v11
from app.services.atestados import save_record
from app.services.backups import create_backup, restore_backup
from catalog_support import open_api
from synthetic_data import fake_cpf


@pytest.fixture
def api(tmp_path):
    yield from open_api(tmp_path)


def _base(api):
    unit = api.create("unidades", nome="Unidade alfa")
    role = api.create("cargos", nome="Cargo alfa")
    return unit, role


def _employee(unit, role, number=1, **extra):
    data = {"nome": f"Pessoa ficticia {number}", "cpf": fake_cpf(number), "matricula": "",
            "unidade_id": unit, "cargo_id": role, "ativo": True}
    data.update(extra)
    return data


def _record(api, person, doctor=None):
    day = date(2025, 1, 2)
    return save_record(api.settings.database_path, person, day, day, "medico", "doenca_comum",
                       doctor_id=doctor)


def _state(api):
    return (api.query("SELECT * FROM unidades"), api.query("SELECT * FROM funcionarios"),
            api.query("SELECT count(*) FROM auditoria"), api.query("SELECT valor FROM revisao"),
            api.query("SELECT count(*) FROM idempotencia"))


@pytest.mark.parametrize("resource", ["unidades", "cargos"])
def test_catalog_crud_versioning_and_revision(api, resource):
    before = api.get("/revisao")["revisao"]
    record = api.create(resource, nome="  Nome de  teste ")
    item = api.item(resource, record)
    assert item == {"id": record, "nome": "NOME DE TESTE", "versao": 1, "ativo": True,
                    "excluido": False}
    assert api.get("/revisao")["revisao"] > before

    assert api.call("POST", f"/{resource}", {"nome": "nome de teste"}).json()["erro"]["codigo"] == "nome_duplicado"
    assert api.call("POST", f"/{resource}", {"nome": "   "}).status_code == 400
    assert api.call("POST", f"/{resource}", {}).status_code == 400

    updated = api.call("PUT", f"/{resource}/{record}", {"nome": "Novo", "ativo": False, "versao": 1})
    assert updated.status_code == 200 and updated.json()["registro"]["versao"] == 2

    audit_before = api.query("SELECT count(*) FROM auditoria")
    revision = api.get("/revisao")["revisao"]
    for method, body in (("PUT", {"nome": "Perdido", "ativo": True, "versao": 1}),
                         ("DELETE", {"versao": 1})):
        stale = api.call(method, f"/{resource}/{record}", body)
        assert stale.status_code == 409
        assert stale.json()["erro"]["codigo"] == "conflito_versao"
        assert stale.json()["erro"]["detalhes"] == {"versao_atual": 2}
    assert api.item(resource, record)["nome"] == "NOVO"
    assert api.query("SELECT count(*) FROM auditoria") == audit_before
    assert api.get("/revisao")["revisao"] == revision

    assert api.call("PUT", f"/{resource}/999", {"nome": "X", "ativo": True, "versao": 1}).status_code == 404
    deleted = api.call("DELETE", f"/{resource}/{record}", {"versao": 2})
    assert deleted.json() == {"resultado": "excluido"}
    assert api.get(f"/{resource}")["itens"] == []
    # O identificador excluído não é reutilizado.
    assert api.create(resource, nome="Outro") > record


def test_linked_catalogs_are_protected_and_kept_for_history(api):
    unit, role = _base(api)
    person = api.create("funcionarios", **_employee(unit, role))
    for resource, record in (("unidades", unit), ("cargos", role)):
        response = api.call("PUT", f"/{resource}/{record}", {"nome": "X", "ativo": False, "versao": 1})
        assert response.status_code == 409 and response.json()["erro"]["codigo"] == "registro_em_uso"
    assert api.call("DELETE", f"/unidades/{unit}", {"versao": 1}).json() == {"resultado": "mantido"}
    item = api.item("unidades", unit)
    assert item["excluido"] and not item["ativo"] and item["versao"] == 2
    assert api.item("funcionarios", person)["unidade_excluida"]
    response = api.call("PUT", f"/unidades/{unit}", {"nome": "Y", "ativo": True, "versao": 2})
    assert response.json()["erro"]["codigo"] == "registro_excluido"
    # Funcionário novo não pode apontar para cadastro excluído.
    refused = api.call("POST", "/funcionarios", _employee(unit, role, 2))
    assert refused.status_code == 400 and refused.json()["erro"]["codigo"] == "referencia_invalida"
    # O vínculo já existente continua editável.
    assert api.call("PUT", f"/funcionarios/{person}",
                    dict(_employee(unit, role), versao=1)).status_code == 200


def test_doctors_homonym_history_and_professional_register(api):
    first = api.create("medicos", nome="Doutora Ficticia")
    with connect(api.settings.database_path) as db:
        db.execute("UPDATE medicos SET crm='12345', uf='MG' WHERE id=?", (first,))
    again = api.call("POST", "/medicos", {"nome": "doutora  fictícia"})
    assert again.status_code == 409 and again.json()["erro"]["codigo"] == "medico_homonimo"
    assert [c["id"] for c in again.json()["erro"]["detalhes"]["candidatos"]] == [first]
    second = api.create("medicos", nome="Doutora Ficticia", permitir_homonimo=True)
    assert second != first

    assert api.call("PUT", f"/medicos/{first}",
                    {"nome": "Doutora Ficticia", "ativo": False, "versao": 1}).status_code == 200
    item = api.item("medicos", first)
    assert (item["crm"], item["uf"], item["ativo"], item["versao"]) == ("12345", "MG", False, 2)

    unit, role = _base(api)
    person = api.create("funcionarios", **_employee(unit, role))
    record = _record(api, person, second)
    assert api.call("DELETE", f"/medicos/{second}", {"versao": 1}).json() == {"resultado": "mantido"}
    assert api.query("SELECT medico_id, medico_nome FROM atestados WHERE id=?", (record,)) == [
        (second, "DOUTORA FICTICIA")]
    assert api.call("DELETE", f"/medicos/{second}", {"versao": 2}).status_code == 404
    assert api.call("DELETE", f"/medicos/{first}", {"versao": 2}).json() == {"resultado": "excluido"}


def test_employee_validation_filters_dependencies_and_safe_delete(api):
    unit, role = _base(api)
    other = api.create("unidades", nome="Unidade beta")
    person = api.create("funcionarios", **_employee(unit, role, 1, matricula="m-1"))
    inactive = api.create("funcionarios", **_employee(other, role, 2, ativo=False))

    for change, code in (({"cpf": "00000000000"}, "cpf_invalido"), ({"cpf": "123"}, "cpf_invalido"),
                         ({"cpf": fake_cpf(1)}, "cpf_duplicado"), ({"unidade_id": 999}, "referencia_invalida"),
                         ({"cargo_id": 999}, "referencia_invalida"), ({"nome": "  "}, "requisicao_invalida")):
        response = api.call("POST", "/funcionarios", dict(_employee(unit, role, 3), **change))
        assert response.json()["erro"]["codigo"] == code, change
        assert fake_cpf(1) not in response.text
    for missing in ("nome", "cpf", "unidade_id", "cargo_id"):
        body = _employee(unit, role, 3)
        del body[missing]
        assert api.call("POST", "/funcionarios", body).status_code == 400, missing

    ids = lambda **p: [r["id"] for r in api.get("/funcionarios", **p)["itens"]]
    assert ids() == [person, inactive]
    assert ids(unidade_id=unit) == [person]
    assert ids(cargo_id=role) == [person, inactive]
    assert ids(situacao="inativo") == [inactive]
    # CPF não trafega na URL: o GET recusa e a pesquisa vai no corpo.
    assert api.call("GET", "/funcionarios", params={"busca": fake_cpf(2)}).status_code == 400
    found = api.call("POST", "/funcionarios/pesquisa", {"busca": fake_cpf(2)}, key="")
    assert [r["id"] for r in found.json()["itens"]] == [inactive]
    assert ids(busca="M-1") == [person]
    assert ids(busca="ficticia 2") == [inactive]
    assert ids(busca="inexistente") == []

    assert api.get(f"/funcionarios/{person}/dependencias") == {"atestados": 0, "cats": 0, "anexos": 0}
    assert api.call("GET", "/funcionarios/999/dependencias").status_code == 404
    record = _record(api, person)
    refused = api.call("DELETE", f"/funcionarios/{person}", {"versao": 1})
    assert refused.status_code == 409 and refused.json()["erro"]["codigo"] == "possui_dependencias"
    assert refused.json()["erro"]["detalhes"]["dependencias"]["atestados"] == 1
    assert api.query("SELECT id FROM atestados") == [(record,)]

    # Edição não reescreve o histórico do atestado.
    assert api.call("PUT", f"/funcionarios/{person}",
                    dict(_employee(other, role, 1), ativo=False, versao=1)).status_code == 200
    assert api.query("SELECT unidade_historica FROM atestados") == [("UNIDADE ALFA",)]
    assert api.call("DELETE", f"/funcionarios/{inactive}", {"versao": 1}).json() == {"resultado": "excluido"}
    assert api.query("SELECT id FROM funcionarios") == [(person,)]


def test_cid_search_and_manual_registration(api):
    assert api.get("/cid/search") == {"itens": [], "total": 0, "catalogo": 0}
    response = api.call("POST", "/cid/manual", {"codigo": "a001", "descricao": "Condição fictícia"})
    assert response.status_code == 201 and response.json() == {"codigo": "A00.1"}
    again = api.call("POST", "/cid/manual", {"codigo": "A00.1", "descricao": "Outra"})
    assert again.status_code == 409 and again.json()["erro"]["codigo"] == "codigo_duplicado"
    assert api.call("POST", "/cid/manual", {"codigo": "??", "descricao": "X"}).status_code == 400
    for query in ("A00", "a00.1", "condicao ficticia"):
        assert api.get("/cid/search", q=query)["total"] == 1, query
    assert api.get("/cid/search", origem="importado")["total"] == 0
    assert api.call("GET", "/cid/search", params={"origem": "x"}).status_code == 400
    assert api.query("SELECT count(*) FROM auditoria WHERE acao='cid_manual'") == [(1,)]


def test_cli_imports_official_cid_archive(tmp_path, capsys):
    codes = [f"{letter}{number:02d}" for letter in "ABCDEFGHIJKLMNOPQRSTUVWXYZ" for number in range(100)]
    archive = tmp_path / "CID10CSV.zip"
    with zipfile.ZipFile(archive, "w") as output:
        output.writestr("CID-10-CATEGORIAS.CSV",
                        "CAT;DESCRICAO\n" + "".join(f"{c};Ficticio {c}\n" for c in codes))
        output.writestr("CID-10-SUBCATEGORIAS.CSV",
                        "SUBCAT;DESCRICAO\n" + "".join(f"{c}{n};Sub {c}{n}\n" for c in codes for n in range(3)))
    database = tmp_path / "dados" / "controle.db"
    assert cli_main(["importar-cid", str(archive), "--database", str(database)]) == 0
    with connect(database) as db:
        assert db.execute("SELECT count(*) FROM cid_catalogo").fetchone()[0] == 10400
        assert db.execute("SELECT ator FROM auditoria WHERE acao='cid_importado'").fetchone()[0] == "cli:importar_cid"
    assert cli_main(["importar-cid", str(tmp_path / "ausente.zip"), "--database", str(database)]) == 1


ROUTES = [
    *[(method, f"/{resource}{suffix}") for resource in ("unidades", "cargos", "medicos", "funcionarios")
      for method, suffix in (("GET", ""), ("POST", ""), ("PUT", "/1"), ("DELETE", "/1"))],
    ("GET", "/funcionarios/1/dependencias"), ("GET", "/cid/search"), ("POST", "/cid/manual"),
    ("POST", "/funcionarios/import/previa"), ("POST", "/funcionarios/import"), ("GET", "/revisao"),
]


def _body(method, path):
    if method == "GET":
        return None
    if method == "DELETE":
        return {"versao": 1}
    body = {"nome": "Ficticio"}
    if "funcionarios" in path and "import" not in path:
        body = _employee(1, 1)
    if "cid" in path:
        body = {"codigo": "A00", "descricao": "X"}
    if "import" in path:
        body = {"linhas": [{"linha": 2}], "tem_unidade": True}
        if path.endswith("import"):
            body["assinatura"] = "0" * 64
    if method == "PUT":
        body["versao"] = 1
    return body


@pytest.mark.parametrize("state,expected", [("sem_token", 401), ("revogada", 401), ("trocar_pin", 403)])
def test_every_endpoint_requires_a_usable_session(api, state, expected):
    if state == "revogada":
        assert api.call("POST", "/auth/logout").status_code == 200
    elif state == "trocar_pin":
        with connect(api.settings.database_path) as db:
            db.execute("UPDATE usuarios SET trocar_pin=1")
    for method, path in ROUTES:
        if state == "sem_token":
            response = api.client.request(method, "/api/v1" + path, json=_body(method, path),
                                          headers={"Idempotency-Key": "x"})
        else:
            response = api.call(method, path, _body(method, path))
        assert response.status_code == expected, (method, path, response.text)
    assert api.query("SELECT count(*) FROM unidades") == [(0,)]


def test_audit_identifies_authenticated_user_without_personal_data(api):
    unit, role = _base(api)
    person = api.create("funcionarios", **_employee(unit, role))
    api.call("PUT", f"/funcionarios/{person}", dict(_employee(unit, role), versao=1))
    api.call("DELETE", f"/funcionarios/{person}", {"versao": 2})
    api.create("medicos", nome="Medica")
    api.call("DELETE", f"/cargos/{role}", {"versao": 1})
    rows = api.query("SELECT ator,acao,entidade FROM auditoria WHERE entidade IN "
                     "('unidades','cargos','funcionarios','medicos') ORDER BY id")
    assert {actor for actor, _, _ in rows} == {"usuario:1:OPERADORA TESTE"}
    assert [(a, e) for _, a, e in rows] == [
        ("INSERT", "unidades"), ("INSERT", "cargos"), ("INSERT", "funcionarios"),
        ("UPDATE", "funcionarios"), ("DELETE", "funcionarios"), ("INSERT", "medicos"), ("DELETE", "cargos")]
    # Um ator enviado pelo cliente é recusado.
    assert api.call("POST", "/unidades", {"nome": "Z", "ator": "outro"}).status_code == 400
    stored = json.dumps(api.query("SELECT * FROM auditoria") + api.query(
        "SELECT operacao,resposta_json,requisicao_hmac FROM idempotencia"))
    assert fake_cpf(1) not in stored and "PESSOA" not in stored


def test_technical_logs_carry_no_personal_data_or_tokens(api, caplog):
    import logging
    unit, role = _base(api)
    with caplog.at_level(logging.DEBUG, logger="controle_atestados.backend"):
        person = api.create("funcionarios", **_employee(unit, role))
        api.call("POST", "/funcionarios/pesquisa", {"busca": fake_cpf(1)}, key="")
        api.call("POST", "/funcionarios", _employee(unit, role))  # CPF duplicado
        api.call("PUT", f"/funcionarios/{person}", dict(_employee(unit, role), versao=9))
        api.call("POST", "/funcionarios/import/previa", {"linhas": [
            {"linha": 2, "nome": "Pessoa sigilosa", "cpf": fake_cpf(2)}], "tem_unidade": True})
    text = "\n".join(record.getMessage() for record in caplog.records)
    assert "requisicao" in text
    for secret in (fake_cpf(1), fake_cpf(2), "Pessoa", "PESSOA", "sigilosa", api.token):
        assert secret not in text


def test_idempotency_replay_reuse_and_scope(api):
    first = api.call("POST", "/unidades", {"nome": "Unica"}, key="chave-1")
    assert first.status_code == 201
    again = api.call("POST", "/unidades", {"nome": "Unica"}, key="chave-1")
    assert (again.status_code, again.json()) == (201, first.json())
    assert api.query("SELECT count(*) FROM unidades") == [(1,)]
    assert api.query("SELECT count(*) FROM auditoria WHERE entidade='unidades'") == [(1,)]
    reused = api.call("POST", "/unidades", {"nome": "Diferente"}, key="chave-1")
    assert reused.status_code == 409 and reused.json()["erro"]["codigo"] == "chave_idempotencia_reutilizada"
    # Mesma chave em outra operação é independente.
    assert api.call("POST", "/cargos", {"nome": "Unica"}, key="chave-1").status_code == 201
    assert api.call("POST", "/unidades", {"nome": "Sem chave"}, key="").status_code == 400

    record = first.json()["registro"]["id"]
    body = {"nome": "Editada", "ativo": True, "versao": 1}
    edited = api.call("PUT", f"/unidades/{record}", body, key="edicao")
    assert api.call("PUT", f"/unidades/{record}", {"nome": "Terceira", "ativo": True, "versao": 2}).status_code == 200
    # Replay da operação já confirmada não vira conflito de versão nem regrava.
    replay = api.call("PUT", f"/unidades/{record}", body, key="edicao")
    assert (replay.status_code, replay.json()) == (200, edited.json())
    assert api.item("unidades", record)["nome"] == "TERCEIRA"

    removed = api.call("DELETE", f"/unidades/{record}", {"versao": 3}, key="exclusao")
    assert api.call("DELETE", f"/unidades/{record}", {"versao": 3}, key="exclusao").json() == removed.json()

    # Outra conta com a mesma chave não recebe o replay.
    from app.backend.user_service import create_user
    session = auth_service.get_session(api.settings, api.token)
    create_user(api.settings, "Outra", "outra", "222222", session, "083619")
    other = api.login("outra", "222222")
    response = api.call("POST", "/unidades", {"nome": "Unica"}, key="chave-1", token=other)
    assert response.status_code == 201 and response.json() != first.json()

    # Replay exige sessão ainda válida.
    assert api.call("POST", "/auth/logout").status_code == 200
    assert api.call("POST", "/cargos", {"nome": "Unica"}, key="chave-1").status_code == 401


def test_failure_after_write_rolls_back_everything_and_retry_succeeds(api, monkeypatch):
    before = _state(api)
    real = idempotency.store

    def broken(*args, **kwargs):
        raise ApiError(503, "idempotencia_cheia", "Serviço temporariamente ocupado.")

    monkeypatch.setattr(idempotency, "store", broken)
    assert api.call("POST", "/unidades", {"nome": "X"}, key="k").status_code == 503
    assert _state(api) == before
    monkeypatch.setattr(idempotency, "store", real)
    assert api.call("POST", "/unidades", {"nome": "X"}, key="k").status_code == 201


def _parallel(*operations):
    barrier = threading.Barrier(len(operations))

    def run(operation):
        barrier.wait(timeout=10)
        return operation()

    with ThreadPoolExecutor(len(operations)) as pool:
        return list(pool.map(run, operations))


def test_concurrent_edits_of_same_version_have_one_winner(api):
    unit, role = _base(api)
    person = api.create("funcionarios", **_employee(unit, role))
    results = _parallel(*[
        lambda name=name: api.call("PUT", f"/funcionarios/{person}",
                                   dict(_employee(unit, role, nome=name), versao=1))
        for name in ("Primeira", "Segunda", "Terceira", "Quarta")])
    assert sorted(r.status_code for r in results) == [200, 409, 409, 409]
    assert api.item("funcionarios", person)["versao"] == 2
    assert api.query("SELECT count(*) FROM auditoria WHERE entidade='funcionarios' AND acao='UPDATE'") == [(1,)]


def test_concurrent_retries_and_duplicate_cpf_never_duplicate(api):
    unit, role = _base(api)
    body = _employee(unit, role)
    same = _parallel(*[lambda: api.call("POST", "/funcionarios", body, key="mesma")] * 4)
    assert [r.status_code for r in same] == [201] * 4
    assert len({r.text for r in same}) == 1
    other = _employee(unit, role, 2)
    different = _parallel(*[lambda: api.call("POST", "/funcionarios", other)] * 4)
    assert sorted(r.status_code for r in different) == [201, 409, 409, 409]
    assert api.query("SELECT count(*) FROM funcionarios") == [(2,)]


@pytest.mark.parametrize("change", [
    "UPDATE sessoes SET revogada_em=1", "UPDATE usuarios SET ativo=0",
    "UPDATE usuarios SET trocar_pin=1", "UPDATE sessoes SET expira_absoluta_em=1",
])
def test_session_revoked_while_mutation_waits_for_lock(api, change):
    session = auth_service.get_session(api.settings, api.token)
    before = api.query("SELECT count(*) FROM auditoria WHERE entidade='unidades'")
    with ThreadPoolExecutor(1) as pool:
        with connect(api.settings.database_path) as db:
            db.execute("BEGIN IMMEDIATE")
            future = pool.submit(catalog_service.save_catalog, api.settings, session, "unidades",
                                 {"nome": "Tardia", "ativo": True}, "tardia")
            assert not future.done()
            db.execute(change)
        with pytest.raises(ApiError) as denied:
            future.result(timeout=20)
    assert denied.value.status_code in (401, 403)
    assert api.query("SELECT count(*) FROM unidades") == [(0,)]
    assert api.query("SELECT count(*) FROM auditoria WHERE entidade='unidades'") == before


def test_revision_polling_does_not_keep_session_alive(api):
    with connect(api.settings.database_path) as db:
        db.execute("UPDATE sessoes SET ultimo_acesso_em=ultimo_acesso_em-600, "
                   "expira_inatividade_em=expira_inatividade_em-600")
    before = api.query("SELECT ultimo_acesso_em, expira_inatividade_em FROM sessoes")
    auth_service._TOUCH_CACHE.clear()
    api.get("/revisao")
    assert api.query("SELECT ultimo_acesso_em, expira_inatividade_em FROM sessoes") == before
    api.get("/unidades")
    assert api.query("SELECT ultimo_acesso_em, expira_inatividade_em FROM sessoes") != before


def test_request_body_and_batch_limits(api):
    huge = api.client.post("/api/v1/unidades", content=b"x" * (2 * 1024 * 1024 + 1),
                           headers={"Authorization": f"Bearer {api.token}"})
    assert huge.status_code == 413 and huge.json()["erro"]["codigo"] == "requisicao_muito_grande"

    def chunks():
        for _ in range(40):
            yield b"x" * 65536

    assert api.client.post("/api/v1/unidades", content=chunks()).status_code == 413
    rows = [{"linha": i + 1} for i in range(5001)]
    response = api.call("POST", "/funcionarios/import/previa", {"linhas": rows, "tem_unidade": True})
    assert response.status_code == 400
    assert api.call("PUT", f"/unidades/{2**70}", {"nome": "x", "ativo": True, "versao": 1}).status_code == 400


def _downgrade_to_v10(path):
    with connect(path) as db:
        for name, in db.execute("SELECT name FROM sqlite_master WHERE type='trigger' AND name LIKE 'revisao_%'").fetchall():
            db.execute(f"DROP TRIGGER {name}")
        db.execute("DROP TABLE revisao")
        for table in ("unidades", "cargos", "medicos", "funcionarios"):
            db.execute(f"ALTER TABLE {table} DROP COLUMN versao")
        db.execute("PRAGMA user_version=10")


def test_migration_v10_to_v11_preserves_data_and_restores_v10_backup(api, tmp_path):
    unit, role = _base(api)
    api.create("funcionarios", **_employee(unit, role))
    api.create("medicos", nome="Medico")
    path = api.settings.database_path
    tables = ("unidades", "cargos", "medicos", "funcionarios", "auditoria", "usuarios", "sessoes")
    _downgrade_to_v10(path)
    before = {t: api.query(f"SELECT * FROM {t}") for t in tables}
    old_backup = tmp_path / "v10.sstbackup"
    create_backup(path, old_backup, "Ab12xy", log=False)

    with ThreadPoolExecutor(4) as pool:
        list(pool.map(initialize, [path] * 4))
    with connect(path) as db:
        assert db.execute("PRAGMA user_version").fetchone()[0] == SCHEMA_VERSION == 13
        assert db.execute("PRAGMA integrity_check").fetchone()[0] == "ok"
        assert db.execute("PRAGMA foreign_key_check").fetchone() is None
        assert migrate_v10_to_v11(db) is False
    for table in tables:
        rows = api.query(f"SELECT * FROM {table}")
        if table in ("unidades", "cargos", "medicos", "funcionarios"):
            assert [r[:-1] for r in rows] == before[table] and {r[-1] for r in rows} == {1}
        else:
            assert rows == before[table]

    restore_backup(path, old_backup, "Ab12xy")
    assert api.query("SELECT DISTINCT versao FROM funcionarios") == [(1,)]
    assert api.query("SELECT count(*) FROM revisao") == [(1,)]
