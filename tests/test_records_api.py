"""Entrega 3 na API: atestados, CAT, anexos, concorrência, idempotência e auditoria."""
import base64
import gc
import hashlib
import logging
from concurrent.futures import ThreadPoolExecutor

import pytest

from app.backend import verify_attachments
from app.database.connection import connect
from app.services.anexo_rules import MAX_FILE
from app.services.backups import create_backup, restore_backup
from catalog_support import open_api
from synthetic_data import fake_cpf

PDF = b"%PDF-1.4\nconteudo ficticio\n%%EOF\n"
PNG = b"\x89PNG\r\n\x1a\n" + b"imagem ficticia" * 10


@pytest.fixture
def api(tmp_path):
    # Ciclos de janelas Tk deixados por outros testes são recolhidos na thread principal,
    # nunca em uma thread do servidor (Tcl aborta o processo).
    gc.collect()
    yield from open_api(tmp_path)


def seed(api, number=1):
    unit = api.create("unidades", nome=f"Unidade {number}")
    role = api.create("cargos", nome=f"Cargo {number}")
    person = api.create("funcionarios", nome=f"Pessoa ficticia {number}", cpf=fake_cpf(number),
                        unidade_id=unit, cargo_id=role)
    doctor = api.create("medicos", nome=f"Medico ficticio {number}")
    return person, doctor


def body(person, **changes):
    data = {"funcionario_id": person, "inicio": "2026-09-01", "termino": "2026-09-03",
            "tipo": "medico", "motivo": "doenca_comum", "afastamento": True, "minutos": None,
            "observacoes": "anotacao reservada", "cids": [], "medico_id": None}
    data.update(changes)
    return data


def make(api, person, **changes):
    response = api.call("POST", "/atestados", body(person, **changes))
    assert response.status_code == 201, response.text
    return response.json()["registro"]["id"]


def make_cat(api, atestado, **changes):
    data = {"atestado_id": atestado, "tipo": "inicial", "status": "pendente", "numero": "",
            "data_emissao": None, "observacoes": ""}
    data.update(changes)
    response = api.call("POST", "/cats", data)
    assert response.status_code == 201, response.text
    return response.json()["registro"]["id"]


def upload(api, resource, record, data=PDF, name="laudo.pdf", *, key=None, token=None,
           digest=None, headers=None):
    values = {"Authorization": f"Bearer {token or api.token}",
              "Idempotency-Key": key or hashlib.sha256(name.encode() + data[:64]).hexdigest()[:32],
              "Content-Type": "application/octet-stream",
              "X-Arquivo-Nome": base64.urlsafe_b64encode(name.encode()).decode(),
              "X-Arquivo-SHA256": digest or hashlib.sha256(data).hexdigest()}
    values.update(headers or {})
    return api.client.post(f"/api/v1/{resource}/{record}/anexos", content=data, headers=values)


def code(response):
    return response.json()["erro"]["codigo"]


def actions(api):
    return [r[0] for r in api.query("SELECT acao FROM auditoria ORDER BY id")]


def test_atestado_lifecycle_snapshots_filters_and_audit(api):
    person, doctor = seed(api)
    api.call("POST", "/cid/manual", {"codigo": "QD85", "descricao": "Codigo ficticio"})
    codes = [r["codigo"] for r in api.get("/cid/search", q="QD85")["itens"]]
    assert codes
    record = make(api, person, medico_id=doctor, cids=codes[:1])
    listed = api.get("/atestados")["itens"]
    assert [r["id"] for r in listed] == [record] and "observacoes" not in listed[0]
    assert listed[0]["dias"] == 3 and listed[0]["versao"] == 1
    detail = api.get(f"/atestados/{record}")["registro"]
    assert detail["observacoes"] == "ANOTACAO RESERVADA" and detail["anexos"] == []

    # Renomear a unidade não reescreve o histórico.
    unit = api.get("/unidades")["itens"][0]
    api.call("PUT", f"/unidades/{unit['id']}", {"nome": "Unidade renomeada", "versao": unit["versao"]})
    assert api.get(f"/atestados/{record}")["registro"]["unidade_historica"] == "UNIDADE 1"

    search = lambda **f: [r["id"] for r in
                          api.call("POST", "/atestados/pesquisa", f, key="").json()["itens"]]
    assert search(busca=fake_cpf(1)) == [record] == search(busca="ficticia 1")
    assert search(tipo="medico", motivo="doenca_comum", inicio_de="2026-09-01") == [record]
    assert search(inicio_ate="2026-08-31") == [] == search(tipo="outro")

    stale = body(person, versao=1, observacoes="nova")
    assert api.call("PUT", f"/atestados/{record}", stale).status_code == 200
    second = api.call("PUT", f"/atestados/{record}", stale)
    assert (second.status_code, code(second)) == (409, "conflito_versao")
    assert api.call("DELETE", f"/atestados/{record}", {"versao": 1, "anexos": []}).status_code == 409
    assert api.call("DELETE", f"/atestados/{record}", {"versao": 2, "anexos": []}).status_code == 200
    assert api.get("/atestados")["itens"] == []
    missing = api.call("GET", f"/atestados/{record}")
    assert missing.status_code == 404
    assert api.query("SELECT count(*) FROM atestado_cids") == [(0,)]
    assert "consulta_detalhe" in actions(api)
    assert all("RESERVADA" not in str(row) for row in api.query("SELECT * FROM auditoria"))


@pytest.mark.parametrize("changes", [
    {"funcionario_id": 9999}, {"inicio": "01/09/2026"}, {"termino": "2026-08-31"},
    {"tipo": "x"}, {"motivo": "x"}, {"minutos": 2000, "afastamento": False,
                                      "termino": "2026-09-01"},
    {"medico_id": 999}, {"cids": ["NAOEXISTE"]}, {"afastamento": "sim"},
    {"observacoes": "x" * 10001}, {"campo_extra": 1},
])
def test_atestado_server_validation(api, changes):
    person, _ = seed(api)
    response = api.call("POST", "/atestados", body(person, **changes))
    assert response.status_code in (400, 404, 409), response.text
    assert api.get("/atestados")["itens"] == []


def test_overlap_needs_confirmation_and_idempotency_prevents_duplicates(api):
    person, _ = seed(api)
    first = make(api, person)
    blocked = api.call("POST", "/atestados", body(person, inicio="2026-09-02"), key="k-overlap")
    assert (blocked.status_code, code(blocked)) == (409, "periodo_sobreposto")
    confirmed = body(person, inicio="2026-09-02", permitir_sobreposicao=True)
    one = api.call("POST", "/atestados", confirmed, key="k-confirmado")
    two = api.call("POST", "/atestados", confirmed, key="k-confirmado")
    assert one.status_code == two.status_code == 201 and one.json() == two.json()
    other = api.call("POST", "/atestados", dict(confirmed, observacoes="y"), key="k-confirmado")
    assert other.status_code == 409
    assert len(api.get("/atestados")["itens"]) == 2 and first
    assert api.call("POST", "/atestados", confirmed, key="").status_code == 400


def test_concurrent_identical_creations_apply_once(api):
    person, _ = seed(api)
    with ThreadPoolExecutor(8) as pool:
        results = list(pool.map(
            lambda _: api.call("POST", "/atestados", body(person), key="mesma"), range(8)))
    assert {r.status_code for r in results} == {201}
    assert api.query("SELECT count(*) FROM atestados") == [(1,)]


def test_cat_lifecycle_rules_and_blocks_deletion_of_atestado(api):
    person, _ = seed(api)
    atestado = make(api, person)
    targets = api.get("/cats/atestados-vinculaveis")["itens"]
    assert targets[0]["id"] == atestado and "observacoes" not in targets[0] and "cids" not in targets[0]
    cat = make_cat(api, atestado, observacoes="reservado")
    again = api.call("POST", "/cats", {"atestado_id": atestado, "tipo": "inicial",
                                       "status": "pendente", "numero": "", "data_emissao": None,
                                       "observacoes": ""})
    assert (again.status_code, code(again)) == (409, "cat_pendente_duplicada")
    issued = {"atestado_id": atestado, "tipo": "inicial", "status": "emitida", "numero": "123",
              "data_emissao": "2026-09-02", "observacoes": "reservado", "versao": 1}
    assert api.call("PUT", f"/cats/{cat}", dict(issued, data_emissao="2999-01-01")).status_code == 400
    assert api.call("PUT", f"/cats/{cat}", issued).status_code == 200
    assert code(api.call("PUT", f"/cats/{cat}", issued)) == "conflito_versao"
    listed = api.get("/cats")["itens"]
    assert listed[0]["numero"] == "123" and "observacoes" not in listed[0]
    assert api.get(f"/cats/{cat}")["registro"]["observacoes"] == "RESERVADO"
    assert api.call("DELETE", f"/cats/{cat}", {"versao": 2}).status_code == 405
    blocked = api.call("DELETE", f"/atestados/{atestado}", {"versao": 1, "anexos": []})
    assert (blocked.status_code, code(blocked)) == (409, "possui_cat")


@pytest.mark.parametrize("resource", ["atestados", "cats"])
def test_attachment_roundtrip_removal_and_audit(api, resource):
    person, _ = seed(api)
    atestado = make(api, person)
    record = atestado if resource == "atestados" else make_cat(api, atestado)
    sent = upload(api, resource, record)
    assert sent.status_code == 201, sent.text
    attachment = sent.json()["anexo"]["id"]
    assert upload(api, resource, record).json() == sent.json()  # reenvio não duplica
    duplicate = upload(api, resource, record, key="outra-chave-qualquer")
    assert (duplicate.status_code, code(duplicate)) == (409, "anexo_duplicado")
    listed = api.get(f"/{resource}/{record}/anexos")["itens"]
    assert [a["nome_original"] for a in listed] == ["laudo.pdf"]
    path = f"/{resource}/{record}/anexos/{attachment}"
    content = api.call("GET", path + "/conteudo", params={"finalidade": "visualizar"})
    assert content.status_code == 200 and content.content == PDF
    assert content.headers["X-Arquivo-SHA256"] == hashlib.sha256(PDF).hexdigest()
    assert content.headers["content-disposition"].startswith("attachment")
    assert api.call("GET", path + "/conteudo").content == PDF
    assert api.call("DELETE", path).status_code == 200
    assert api.call("GET", path + "/conteudo").status_code == 404
    names = actions(api)
    for expected in ("anexo_visualizacao", "anexo_download"):
        assert expected in names
    assert all("laudo" not in str(r) for r in api.query("SELECT * FROM auditoria"))


def test_attachment_of_another_record_is_not_reachable(api):
    person, _ = seed(api)
    first = make(api, person)
    second = make(api, person, inicio="2026-10-01", termino="2026-10-01")
    attachment = upload(api, "atestados", first).json()["anexo"]["id"]
    for path in (f"/atestados/{second}/anexos/{attachment}/conteudo",
                 f"/atestados/999/anexos/{attachment}/conteudo"):
        assert api.call("GET", path).status_code == 404
    assert api.call("DELETE", f"/atestados/{second}/anexos/{attachment}").status_code == 404
    assert upload(api, "atestados", 999, name="x.pdf").status_code == 404
    assert api.call("GET", "/atestados/..%2F1").status_code == 404


@pytest.mark.parametrize("name,data,expected", [
    ("virus.exe", b"MZ", "formato_nao_permitido"),
    ("falso.pdf", PNG, "conteudo_incompativel"),
    ("../../fora.pdf", PDF, "nome_arquivo_invalido"),
    ("..\\fora.pdf", PDF, "nome_arquivo_invalido"),
    ("C:laudo.pdf", PDF, "nome_arquivo_invalido"),
    (".oculto.pdf", PDF, "nome_arquivo_invalido"),
    ("CON.pdf", PDF, "nome_arquivo_invalido"),
    ("linha\n.pdf", PDF, "nome_arquivo_invalido"),
    ("vazio.pdf", b"", "arquivo_invalido"),
])
def test_invalid_attachments_are_rejected(api, name, data, expected):
    person, _ = seed(api)
    record = make(api, person)
    response = upload(api, "atestados", record, data, name)
    assert response.status_code in (400, 415), response.text
    assert code(response) == expected
    assert api.query("SELECT count(*) FROM anexos") == [(0,)]


def test_attachment_size_limit_integrity_and_authentication(api):
    person, _ = seed(api)
    record = make(api, person)
    big = b"%PDF-" + b"0" * MAX_FILE
    assert upload(api, "atestados", record, big, "grande.pdf").status_code == 413
    exact = big[:MAX_FILE]
    assert upload(api, "atestados", record, exact, "limite.pdf").status_code == 201
    corrupted = upload(api, "atestados", record, digest="0" * 64, name="trocado.pdf")
    assert corrupted.status_code == 400
    assert upload(api, "atestados", record, token="invalido", name="s.pdf").status_code == 401
    assert api.query("SELECT count(*) FROM anexos") == [(1,)]


def test_storage_failure_leaves_nothing_and_retry_works(api, monkeypatch):
    from app.backend import records_service

    person, _ = seed(api)
    record = make(api, person)
    real = records_service.anexos.add_attachment_in

    def broken(db, *args, **kwargs):
        real(db, *args, **kwargs)
        raise OSError("disco cheio simulado")

    monkeypatch.setattr(records_service.anexos, "add_attachment_in", broken)
    with pytest.raises(OSError):
        response = upload(api, "atestados", record, key="falha-1")
        if response.status_code >= 500:
            raise OSError("500")
    assert api.query("SELECT count(*) FROM anexos") == [(0,)]
    monkeypatch.undo()
    assert upload(api, "atestados", record, key="falha-1").status_code == 201


def test_corruption_is_detected_and_reported_without_names(api, capsys, monkeypatch):
    person, _ = seed(api)
    record = make(api, person)
    attachment = upload(api, "atestados", record).json()["anexo"]["id"]
    with connect(api.settings.database_path) as db:
        db.execute("UPDATE anexos SET conteudo=? WHERE id=?", (b"%PDF alterado", attachment))
        db.commit()
    response = api.call("GET", f"/atestados/{record}/anexos/{attachment}/conteudo")
    assert (response.status_code, code(response)) == (409, "anexo_corrompido")
    monkeypatch.setenv("SST_DATABASE_PATH", str(api.settings.database_path))
    assert verify_attachments.main() == 1
    output = capsys.readouterr().out
    assert str(attachment) in output and "laudo" not in output


def test_deleting_atestado_requires_current_attachments_and_backup_restores(api, tmp_path):
    person, _ = seed(api)
    record = make(api, person)
    backup = tmp_path / "antes.sstbackup"
    attachment = upload(api, "atestados", record).json()["anexo"]["id"]
    create_backup(api.settings.database_path, backup, "Senha-ficticia-1")
    stale = api.call("DELETE", f"/atestados/{record}", {"versao": 1, "anexos": []})
    assert (stale.status_code, code(stale)) == (409, "anexos_alterados")
    gone = api.call("DELETE", f"/atestados/{record}", {"versao": 1, "anexos": [attachment]})
    assert gone.status_code == 200
    assert api.query("SELECT count(*) FROM anexos") == [(0,)]
    restore_backup(api.settings.database_path, backup, "Senha-ficticia-1")
    assert api.query("SELECT sha256 FROM anexos") == [(hashlib.sha256(PDF).hexdigest(),)]


def test_revoked_session_cannot_read_or_write(api):
    person, _ = seed(api)
    record = make(api, person)
    attachment = upload(api, "atestados", record).json()["anexo"]["id"]
    token = api.login()
    assert api.call("POST", "/auth/logout", token=token).status_code == 200
    for method, path, data in (
            ("GET", "/atestados", None), ("GET", f"/atestados/{record}", None),
            ("GET", f"/atestados/{record}/anexos/{attachment}/conteudo", None),
            ("POST", "/atestados", body(person, inicio="2026-11-01", termino="2026-11-01")),
            ("DELETE", f"/atestados/{record}", {"versao": 1, "anexos": [attachment]}),
            ("GET", "/cats", None), ("POST", "/atestados/pesquisa", {})):
        response = api.call(method, path, data, token=token)
        assert response.status_code == 401, (method, path, response.text)
    assert api.query("SELECT count(*) FROM atestados") == [(1,)]


def test_logs_and_urls_carry_no_sensitive_data(api, caplog):
    person, _ = seed(api)
    with caplog.at_level(logging.DEBUG, logger="controle_atestados.backend"):
        record = make(api, person, observacoes="segredo clinico")
        upload(api, "atestados", record, name="nome-sigiloso.pdf")
        api.call("POST", "/atestados/pesquisa", {"busca": fake_cpf(1)}, key="")
        api.call("GET", f"/atestados/{record}")
    text = "\n".join(r.getMessage() for r in caplog.records)
    assert "requisicao" in text
    for secret in (fake_cpf(1), "segredo", "SEGREDO", "sigiloso", "Pessoa", api.token):
        assert secret not in text


def test_concurrent_edits_of_same_version_apply_exactly_once(api):
    person, _ = seed(api)
    record = make(api, person)
    with ThreadPoolExecutor(8) as pool:
        results = list(pool.map(lambda n: api.call(
            "PUT", f"/atestados/{record}", body(person, versao=1, observacoes=f"autor {n}")),
            range(8)))
    assert sorted(r.status_code for r in results) == [200] + [409] * 7
    assert api.query("SELECT versao FROM atestados") == [(2,)]


def test_truncated_upload_stores_nothing(api):
    person, _ = seed(api)
    record = make(api, person)
    response = upload(api, "atestados", record, headers={"Content-Length": str(len(PDF) + 50)})
    assert response.status_code >= 400
    assert api.query("SELECT count(*) FROM anexos") == [(0,)]
