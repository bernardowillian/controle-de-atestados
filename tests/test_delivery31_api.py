"""Entrega 3.1 na API: CID oficial, situação da CAT, observações e documentos compartilhados."""
import gc
import hashlib
from concurrent.futures import ThreadPoolExecutor

import pytest

from app.database.connection import connect
from app.services import cid
from app.services.backups import create_backup, restore_backup, verify_backup
from catalog_support import open_api
from cid_support import cid_request, cid_zip
from synthetic_data import fake_cpf
from test_records_api import PDF, PNG, actions, body, code, make, make_cat, seed, upload

PASSWORD = "Senha-ficticia-1"


@pytest.fixture
def api(tmp_path):
    gc.collect()
    yield from open_api(tmp_path, cid_import_enabled=True)


@pytest.fixture(scope="module")
def archive():
    return cid_zip()


def preview(api, data, **changes):
    return api.call("POST", "/cid/import/previa", cid_request(data, **changes), key="")


def confirm(api, data, signature, *, key=None, **changes):
    return api.call("POST", "/cid/import",
                    dict(cid_request(data, **changes), assinatura=signature), key=key)


def load(api, data):
    shown = preview(api, data)
    assert shown.status_code == 200, shown.text
    done = confirm(api, data, shown.json()["assinatura"])
    assert done.status_code == 200, done.text
    return shown.json(), done.json()


def catalog(api):
    return dict(api.query("SELECT codigo,descricao FROM cid_catalogo"))


# -- CID-10 ---------------------------------------------------------------
def test_cid_preview_changes_nothing_and_import_reports_and_audits(api, archive):
    empty = api.get("/cid/status")
    assert empty["importados"] == 0 and empty["ultima_importacao"] is None
    assert empty["importacao_habilitada"] is True
    shown = preview(api, archive).json()
    assert shown["linhas"] == 11001 and shown["validos"] == 11001 == shown["novos"]
    assert shown["existentes"] == shown["divergentes"] == shown["conflitos_manuais"] == 0
    assert shown["invalidos"] == 0 and shown["codificacao"] == "ISO-8859-1"
    assert catalog(api) == {} and "cid_importado" not in actions(api)

    done = confirm(api, archive, shown["assinatura"]).json()
    assert done["novos"] == done["total"] == 11001 and done["atualizados"] == 0
    status = api.get("/cid/status")
    assert status["importados"] == 11001 and status["manuais"] == 0
    last = status["ultima_importacao"]
    assert last["arquivo"] == "CID10CSV.zip" and last["fonte"] == "Fonte fictícia"
    assert last["versao"] == "teste-1" and last["sha256"] == hashlib.sha256(archive).hexdigest()
    assert "cid_importado" in actions(api)
    # Acentos: a regra do sistema grava sem acentos e a pesquisa aceita com ou sem eles.
    for query in ("condicao nao clinica", "condição não clínica"):
        assert api.get("/cid/search", q=query)["total"] > 1000
    assert catalog(api)["A00.1"] == "CONDICAO FICTICIA A001 NAO CLINICA"


def test_cid_utf8_invalid_lines_and_duplicates_are_reported(api):
    data = cid_zip(extra_lines=["ZZ;Código inválido", "L001;", "A001;Repetido no arquivo",
                                "L002;" + "x" * 1001], encoding="utf-8")
    shown = preview(api, data).json()
    assert shown["codificacao"] == "UTF-8"
    assert shown["invalidos"] == 3 and shown["duplicados"] == 1
    assert {r["motivo"] for r in shown["exemplos_invalidos"]} == {
        "código inválido", "sem descrição", "descrição muito longa"}
    assert all(r["linha"] > 1 for r in shown["exemplos_invalidos"])


@pytest.mark.parametrize("data", [
    b"nao sou um zip",
    cid_zip(names=("outra.csv", "CID-10-SUBCATEGORIAS.CSV")),
], ids=["corrompido", "tabela-ausente"])
def test_cid_invalid_files_are_refused_without_changes(api, data):
    for response in (preview(api, data), confirm(api, data, "0" * 64)):
        assert response.status_code == 400, response.text
    assert catalog(api) == {}
    bad = api.call("POST", "/cid/import/previa",
                   dict(cid_request(b"x"), conteudo="%%%não é base64"), key="")
    assert bad.status_code == 400


def test_cid_incomplete_table_is_refused(api, monkeypatch):
    monkeypatch.setattr(cid, "MIN_CODES", 20000)
    response = preview(api, cid_zip())
    assert response.status_code == 400 and "incompleta" in response.json()["erro"]["mensagem"]


def test_cid_reimport_update_manual_conflict_and_linked_history(api, archive):
    load(api, archive)
    api.call("POST", "/cid/manual", {"codigo": "L000", "descricao": "Lançado à mão"})
    person, _ = seed(api)
    record = make(api, person, cids=["A00.1", "L00.0"])
    before = catalog(api)

    again, result = load(api, archive)
    assert again["novos"] == 0 and again["existentes"] == 11001
    assert result["novos"] == result["atualizados"] == 0 and catalog(api) == before

    newer = cid_zip({"A001": "Descrição revisada fictícia", "L000": "Conflita com o manual",
                     "L001": "Código novo fictício"})
    shown, result = load(api, newer)
    assert (shown["novos"], shown["divergentes"], shown["conflitos_manuais"]) == (1, 1, 1)
    assert shown["exemplos_divergentes"][0]["codigo"] == "A00.1"
    assert shown["exemplos_manuais"][0]["atual"] == "LANCADO A MAO"
    assert (result["novos"], result["atualizados"], result["manuais_preservados"]) == (1, 1, 1)
    now = catalog(api)
    assert now["L00.0"] == "LANCADO A MAO"
    assert now["A00.1"] == "DESCRICAO REVISADA FICTICIA"
    origins = dict(api.query("SELECT codigo,origem FROM cid_catalogo WHERE codigo LIKE 'L%'"))
    assert origins == {"L00.0": "manual", "L00.1": "importado"}
    # A descrição já vinculada ao atestado é histórica e não muda.
    linked = {c["codigo"]: c["descricao"]
              for c in api.get(f"/atestados/{record}")["registro"]["cids"]}
    assert linked["A00.1"] == "CONDICAO FICTICIA A001 NAO CLINICA"
    assert linked["L00.0"] == "LANCADO A MAO"
    # Um arquivo sem o código não apaga nada.
    shown, _ = load(api, archive)
    assert shown["ausentes_no_arquivo"] == 1 and "L00.1" in catalog(api)


def test_cid_stale_preview_and_idempotent_confirmation(api, archive):
    signature = preview(api, archive).json()["assinatura"]
    api.call("POST", "/cid/manual", {"codigo": "L009", "descricao": "Entrou depois da prévia"})
    stale = confirm(api, archive, signature)
    assert (stale.status_code, code(stale)) == (409, "previa_desatualizada")
    signature = preview(api, archive).json()["assinatura"]
    assert confirm(api, archive, signature, key="").status_code == 400
    first = confirm(api, archive, signature, key="cid-unico")
    second = confirm(api, archive, signature, key="cid-unico")
    assert first.status_code == second.status_code == 200 and first.json() == second.json()
    assert api.query("SELECT count(*) FROM cid_importacoes") == [(1,)]


def test_cid_concurrent_confirmations_apply_once(api, archive):
    signature = preview(api, archive).json()["assinatura"]
    with ThreadPoolExecutor(4) as pool:
        results = list(pool.map(lambda _: confirm(api, archive, signature), range(4)))
    assert sorted(r.status_code for r in results) == [200, 409, 409, 409]
    assert api.query("SELECT count(*) FROM cid_importacoes") == [(1,)]


def test_cid_failure_rolls_back_the_whole_catalog(api, archive):
    signature = preview(api, archive).json()["assinatura"]
    with connect(api.settings.database_path) as db:
        db.execute("CREATE TRIGGER falha_ficticia BEFORE INSERT ON cid_importacoes "
                   "BEGIN SELECT RAISE(ABORT,'falha ficticia'); END")
    failed = confirm(api, archive, signature)
    assert failed.status_code >= 400
    assert catalog(api) == {} and "cid_importado" not in actions(api)


def test_cid_import_needs_session_and_administrative_switch(tmp_path, archive):
    gc.collect()
    for blocked in open_api(tmp_path):
        assert blocked.get("/cid/status")["importacao_habilitada"] is False
        for response in (preview(blocked, archive), confirm(blocked, archive, "0" * 64)):
            assert (response.status_code, code(response)) == (403, "importacao_desabilitada")
        assert catalog(blocked) == {}
        assert blocked.client.get("/api/v1/cid/status").status_code == 401
        anonymous = blocked.client.post("/api/v1/cid/import/previa", json=cid_request(b"x"))
        assert anonymous.status_code == 401


# -- situação da CAT ------------------------------------------------------
def test_cid_preview_returns_every_record_classified_and_consistent(api, archive):
    load(api, archive)
    data = cid_zip({"A000": "Outra descrição"}, ["ZZ;Inválido", "A001;Repetido"])
    shown = preview(api, data).json()
    kinds = [r[0] for r in shown["registros"]]
    assert kinds.count("existente") + kinds.count("divergente") == shown["validos"] == 11001
    assert kinds.count("divergente") == shown["divergentes"] == 1
    assert kinds.count("duplicado") == shown["duplicados"] == 1
    assert kinds.count("invalido") == shown["invalidos"] == 1
    changed = next(r for r in shown["registros"] if r[0] == "divergente")
    assert changed[1:4] == ["A00.0", "OUTRA DESCRICAO", "CONDICAO FICTICIA A000 NAO CLINICA"]
    assert changed[4] == "CID-10-SUBCATEGORIAS.CSV" and changed[5] == 2
    assert catalog(api)["A00.0"] == "CONDICAO FICTICIA A000 NAO CLINICA"
    assert api.query("SELECT count(*) FROM cid_importacoes") == [(1,)]


def test_cat_situation_column_filter_and_revision(api):
    person, _ = seed(api)
    none, pending, issued, mixed = (make(api, person, inicio=f"2026-0{m}-01",
                                         termino=f"2026-0{m}-02") for m in (1, 2, 3, 4))
    make_cat(api, pending)
    emitted = {"status": "emitida", "numero": "1", "data_emissao": "2026-09-02"}
    make_cat(api, issued, **emitted)
    make_cat(api, mixed, **dict(emitted, numero="2"))
    revision = api.get("/atestados")["revisao"]
    second = make_cat(api, mixed, tipo="reabertura")
    listed = api.get("/atestados")
    assert listed["revisao"] > revision
    assert {r["id"]: r["cat_situacao"] for r in listed["itens"]} == {
        none: "nao_vinculada", pending: "pendente", issued: "emitida", mixed: "pendente"}
    search = lambda value: sorted(r["id"] for r in api.call(
        "POST", "/atestados/pesquisa", {"cat": value}, key="").json()["itens"])
    assert search("nao_vinculada") == [none] and search("emitida") == [issued]
    assert search("pendente") == sorted([pending, mixed]) and len(search("")) == 4
    assert api.call("POST", "/atestados/pesquisa", {"cat": "x"}, key="").status_code == 400
    api.call("PUT", f"/cats/{second}", {"atestado_id": mixed, "tipo": "reabertura",
                                        "status": "emitida", "numero": "3",
                                        "data_emissao": "2026-09-03", "observacoes": "",
                                        "versao": 1})
    assert search("emitida") == sorted([issued, mixed])
    targets = api.get("/cats/atestados-vinculaveis")["itens"]
    assert {r["cat_situacao"] for r in targets} == {"nao_vinculada", "pendente", "emitida"}
    assert all("observacoes" not in r and "cids" not in r for r in targets)


def test_situation_list_does_not_query_per_row(api, monkeypatch):
    person, _ = seed(api)
    for month in range(1, 9):
        make_cat(api, make(api, person, inicio=f"2026-0{month}-01", termino=f"2026-0{month}-02"))
    statements = []
    from app.services import atestados

    original = atestados.list_records_in

    def traced(db, *args):
        db.set_trace_callback(statements.append)
        try:
            return original(db, *args)
        finally:
            db.set_trace_callback(None)

    monkeypatch.setattr(atestados, "list_records_in", traced)
    assert len(api.get("/atestados")["itens"]) == 8
    assert sum("FROM cats" in s for s in statements) == 1
    assert not any("anexos" in s for s in statements)


# -- observações e documentos compartilhados -----------------------------
def test_observations_have_one_source_each(api):
    person, _ = seed(api)
    atestado = make(api, person, observacoes="origem")
    cat = make_cat(api, atestado, observacoes="complementar")
    record = api.get(f"/atestados/{atestado}")["registro"]
    assert record["observacoes"] == "ORIGEM"
    assert [c["observacoes"] for c in record["cats"]] == ["COMPLEMENTAR"]
    detail = api.get(f"/cats/{cat}")["registro"]
    assert detail["observacoes"] == "COMPLEMENTAR"
    assert detail["atestado"]["observacoes"] == "ORIGEM"
    update = {"atestado_id": atestado, "tipo": "inicial", "status": "pendente", "numero": "",
              "data_emissao": None, "observacoes": "revisada", "versao": 1}
    assert api.call("PUT", f"/cats/{cat}", update).status_code == 200
    again = api.get(f"/atestados/{atestado}")["registro"]
    assert again["observacoes"] == "ORIGEM" and again["versao"] == 1
    assert again["cats"][0]["observacoes"] == "REVISADA" and again["cats"][0]["versao"] == 2
    assert api.query("SELECT observacoes FROM atestados") == [("ORIGEM",)]
    assert code(api.call("PUT", f"/cats/{cat}", update)) == "conflito_versao"
    # Alterar o atestado não toca na CAT.
    api.call("PUT", f"/atestados/{atestado}", body(person, versao=1, observacoes="origem 2"))
    assert api.get(f"/cats/{cat}")["registro"]["observacoes"] == "REVISADA"
    assert api.get(f"/cats/{cat}")["registro"]["atestado"]["observacoes"] == "ORIGEM 2"
    assert all("REVISADA" not in str(r) for r in api.query("SELECT * FROM auditoria"))


def test_atestado_documents_reach_the_cat_without_a_second_copy(api):
    person, _ = seed(api)
    atestado = make(api, person)
    original = upload(api, "atestados", atestado).json()["anexo"]["id"]
    cat = make_cat(api, atestado)
    shared = api.get(f"/cats/{cat}")["registro"]["atestado"]["anexos"]
    assert [a["id"] for a in shared] == [original]
    assert api.query("SELECT count(*) FROM cat_anexos") == [(0,)]
    same = upload(api, "cats", cat, key="mesmo-binario")
    assert (same.status_code, code(same)) == (409, "anexo_compartilhado")
    # Documento acrescentado ao atestado depois da CAT aparece nela.
    upload(api, "atestados", atestado, PNG, "foto.png")
    detail = api.get(f"/cats/{cat}")["registro"]
    assert len(detail["atestado"]["anexos"]) == 2 and detail["anexos"] == []
    own = upload(api, "cats", cat, PDF + b"cat", "cat.pdf").json()["anexo"]["id"]
    assert api.call("DELETE", f"/cats/{cat}/anexos/{own}").status_code == 200
    assert api.query("SELECT count(*) FROM anexos") == [(2,)]
    # Pela rota da CAT não há como excluir o documento do atestado.
    assert api.call("DELETE", f"/cats/{cat}/anexos/{original}").status_code == 404
    content = api.call("GET", f"/atestados/{atestado}/anexos/{original}/conteudo")
    assert content.content == PDF


def test_historical_snapshots_survive_later_cadastro_changes(api):
    person, doctor = seed(api)
    atestado = make(api, person, medico_id=doctor)
    make_cat(api, atestado)
    before = api.get(f"/atestados/{atestado}")["registro"]
    unit = api.get("/unidades")["itens"][0]
    role = api.get("/cargos")["itens"][0]
    medic = api.get("/medicos")["itens"][0]
    employee = api.get("/funcionarios")["itens"][0]
    other_unit = api.create("unidades", nome="Unidade nova")
    api.call("PUT", f"/unidades/{unit['id']}", {"nome": "Antiga renomeada",
                                                "versao": unit["versao"]})
    api.call("PUT", f"/cargos/{role['id']}", {"nome": "Cargo renomeado", "versao": role["versao"]})
    changed = api.call("PUT", f"/medicos/{medic['id']}", {
        "nome": "Outro nome ficticio", "versao": medic["versao"]})
    assert changed.status_code == 200, changed.text
    moved = api.call("PUT", f"/funcionarios/{person}", {
        "nome": employee["nome"], "cpf": employee["cpf"], "unidade_id": other_unit,
        "cargo_id": employee["cargo_id"], "matricula": "", "ativo": True,
        "versao": employee["versao"]})
    assert moved.status_code == 200, moved.text
    after = api.get(f"/atestados/{atestado}")["registro"]
    for field in ("unidade_historica", "cargo_historico", "medico_nome"):
        assert after[field] == before[field], field
    listed = api.get("/cats")["itens"][0]
    assert (listed["unidade_historica"], listed["cargo_historico"]) == ("UNIDADE 1", "CARGO 1")


# -- backup e restauração -------------------------------------------------
def test_full_backup_restores_records_shared_documents_and_cid(api, archive, tmp_path):
    load(api, archive)
    person, doctor = seed(api)
    atestado = make(api, person, medico_id=doctor, cids=["A00.1"], observacoes="origem")
    upload(api, "atestados", atestado)
    upload(api, "atestados", atestado, PNG, "foto.png")
    cat = make_cat(api, atestado, observacoes="complementar")
    upload(api, "cats", cat, PDF + b"cat", "cat.pdf")
    tables = ("funcionarios", "atestados", "atestado_cids", "cats", "anexos", "cat_anexos",
              "cid_catalogo", "cid_importacoes", "auditoria")

    def snapshot():
        state = {t: api.query(f"SELECT count(*) FROM {t}")[0][0] for t in tables}
        files = api.query("SELECT 'a',id,atestado_id,length(conteudo),sha256,conteudo FROM anexos UNION ALL "
                          "SELECT 'c',id,cat_id,length(conteudo),sha256,conteudo FROM cat_anexos")
        for row in files:
            assert hashlib.sha256(row[5]).hexdigest() == row[4] and len(row[5]) == row[3]
        links = api.query("SELECT c.id,c.atestado_id,c.observacoes,a.observacoes FROM cats c "
                          "JOIN atestados a ON a.id=c.atestado_id")
        return state, sorted(files), links

    before = snapshot()
    backup = tmp_path / "completo.sstbackup"
    create_backup(api.settings.database_path, backup, PASSWORD)
    assert verify_backup(api.settings.database_path, backup, PASSWORD) == {
        "version": 14, "attachments": 3}
    with connect(api.settings.database_path) as db:
        db.execute("DELETE FROM cat_anexos")
        db.execute("DELETE FROM anexos")
        db.execute("DELETE FROM cats")
    restore_backup(api.settings.database_path, backup, PASSWORD)
    state, files, links = snapshot()
    # A restauração registra a si mesma na auditoria; o restante é idêntico.
    assert state.pop("auditoria") >= before[0].pop("auditoria")
    assert (state, files, links) == before
    assert api.query("PRAGMA integrity_check") == [("ok",)]
    assert api.query("PRAGMA foreign_key_check") == []
    assert fake_cpf(1) == api.query("SELECT cpf FROM funcionarios")[0][0]
