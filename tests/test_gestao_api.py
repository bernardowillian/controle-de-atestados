"""Entrega 4 na API: endpoints gerenciais, exportações, autorização e auditoria."""
import gc
import hashlib
import io
import logging
from datetime import date, datetime

import pytest
from openpyxl import load_workbook

from app.backend.routes import catalogs as catalog_routes
from app.database.connection import connect
from app.services import gestao
from catalog_support import open_api
from synthetic_data import fake_cpf
from test_records_api import code, make, make_cat, upload

TODAY = date(2026, 12, 29)
PERIOD = {"inicio": "2026-12-01", "fim": "2026-12-31"}


@pytest.fixture
def api(tmp_path, monkeypatch):
    gc.collect()
    monkeypatch.setattr(gestao, "today_operational", lambda: TODAY)
    # A rota de revisão importa a função por nome: o relógio precisa ser fixado ali também.
    monkeypatch.setattr(catalog_routes, "today_operational", lambda: TODAY)
    yield from open_api(tmp_path)


def person(api, number, name=None, unit="Unidade Norte", role="Auxiliar"):
    units = {r["nome"]: r["id"] for r in api.get("/unidades")["itens"]}
    roles = {r["nome"]: r["id"] for r in api.get("/cargos")["itens"]}
    unit_id = units.get(unit.upper()) or api.create("unidades", nome=unit)
    role_id = roles.get(role.upper()) or api.create("cargos", nome=role)
    return api.create("funcionarios", nome=name or f"Pessoa ficticia {number}",
                      cpf=fake_cpf(number), unidade_id=unit_id, cargo_id=role_id)


def post(api, path, **data):
    response = api.call("POST", path, data, key="")
    assert response.status_code == 200, response.text
    return response.json()


def seed(api):
    first, second = person(api, 1), person(api, 2, "=1+1 formula", "Unidade Sul")
    doc = make(api, first, inicio="2026-12-28", termino="2027-01-06")
    make(api, second, inicio="2026-12-10", termino="2026-12-12")
    make(api, second, inicio="2026-12-11", termino="2026-12-11", tipo="comparecimento",
         afastamento=False, minutos=45)
    cat = make_cat(api, doc)
    assert upload(api, "atestados", doc).status_code == 201
    return first, second, doc, cat


def export(api, report, fmt="xlsx", **extra):
    data = {**PERIOD, "relatorio": report["tipo"], "formato": fmt,
            "assinatura": report["assinatura"], **extra}
    return api.call("POST", "/relatorios/exportar", data, key="")


def sheet_rows(content, name="Dados"):
    book = load_workbook(io.BytesIO(content))
    return [[cell.value for cell in row] for row in book[name].iter_rows()], book


def audit_actions(api):
    return [r[0] for r in api.query("SELECT acao FROM auditoria ORDER BY id")]


def test_overview_calendar_detail_and_options(api):
    first, second, doc, cat = seed(api)
    result = post(api, "/visao-geral", **PERIOD)
    values = result["indicadores"]
    assert values == {
        "funcionarios_ativos": 2, "afastados_hoje": 1, "retornos": 0, "retornos_hoje": 0,
        "atestados": 2, "atestados_iniciados": 2, "afastados_periodo": 2, "dias": 7,
        "comparecimentos": 1, "cats_emitidas": 0, "cats_pendentes": 1, "sem_anexos": 2}
    assert result["hoje"] == "2026-12-29" and result["revisao"] > 0
    assert result["afastados"][0]["retorno"] == "2027-01-07"
    for key in gestao.INDICATORS:
        detail = post(api, "/visao-geral/detalhes", indicador=key, **PERIOD)
        assert detail["total"] == values[key], key
    assert post(api, "/visao-geral", unidade="UNIDADE SUL", **PERIOD)["indicadores"]["dias"] == 3
    one = post(api, "/visao-geral", funcionario_id=first, **PERIOD)["indicadores"]
    assert one["dias"] == 4 and one["funcionarios_ativos"] == 1
    month = post(api, "/visao-geral/calendario", ano=2027, mes=1)
    assert [r["id"] for r in month["registros"]] == [doc]
    options = api.get("/gestao/opcoes")
    assert options == {"unidades": ["UNIDADE NORTE", "UNIDADE SUL"], "cargos": ["AUXILIAR"]}
    text = str(result) + str(month)
    assert "ANOTACAO" not in text and fake_cpf(1) not in text and "cpf" not in text.lower()
    assert {"consulta_visao_geral", "consulta_calendario", "consulta_indicador"} <= set(
        audit_actions(api))


def test_historical_values_survive_registry_changes(api):
    first = seed(api)[0]
    employee = api.item("funcionarios", first)
    new_unit = api.create("unidades", nome="Unidade Nova")
    changed = api.call("PUT", f"/funcionarios/{first}", {
        "nome": employee["nome"], "cpf": fake_cpf(1), "unidade_id": new_unit,
        "cargo_id": employee["cargo_id"], "ativo": False, "versao": employee["versao"]})
    assert changed.status_code == 200, changed.text
    assert "UNIDADE NORTE" in api.get("/gestao/opcoes")["unidades"]
    old = post(api, "/visao-geral", unidade="UNIDADE NORTE", **PERIOD)["indicadores"]
    assert old["atestados"] == 1 and old["funcionarios_ativos"] == 0
    moved = post(api, "/visao-geral", unidade="UNIDADE NOVA", **PERIOD)["indicadores"]
    assert moved["atestados"] == 0
    history = post(api, "/relatorios", relatorio="historico", funcionario_id=first, **PERIOD)
    assert history["linhas"][0]["unidade"] == "UNIDADE NORTE"


@pytest.mark.parametrize("kind", ["detalhado", "funcionario", "unidade", "cargo", "cats",
                                  "historico", "comparecimentos", "sem_anexos"])
def test_every_report_generates_and_exports_both_formats(api, kind):
    first = seed(api)[0]
    extra = {"funcionario_id": first} if kind == "historico" else {}
    report = post(api, "/relatorios", relatorio=kind, **PERIOD, **extra)
    assert report["linhas"] and report["assinatura"] and report["periodo_texto"]
    content = export(api, report, **extra)
    assert content.status_code == 200, content.text
    assert content.headers["X-Arquivo-SHA256"] == hashlib.sha256(content.content).hexdigest()
    rows, _ = sheet_rows(content.content)
    assert len(rows) == len(report["linhas"]) + 1
    pdf = export(api, report, "pdf", **extra)
    assert pdf.status_code == 200 and pdf.content.startswith(b"%PDF")
    assert {f"relatorio_{kind}"} <= {r[0] for r in api.query(
        "SELECT entidade FROM auditoria WHERE acao LIKE 'exportacao%'")}


def test_excel_types_privacy_columns_and_formula_protection(api):
    seed(api)
    report = post(api, "/relatorios", relatorio="detalhado", **PERIOD)
    rows, book = sheet_rows(export(api, report).content)
    header = rows[0]
    assert "CPF" not in header
    sheet = book["Dados"]
    assert sheet.freeze_panes == "B2" and sheet.auto_filter.ref
    by_name = {title: index for index, title in enumerate(header)}
    start = sheet.cell(2, by_name["Início"] + 1)
    assert isinstance(start.value, datetime) and start.number_format == "DD/MM/YYYY"
    formula = next(c for c in sheet["A"] if c.value == "=1+1 FORMULA")
    assert formula.data_type == "s" and formula.quotePrefix
    everything = str(rows) + str(sheet_rows(export(api, report).content, "Resumo")[0])
    assert "ANOTACAO" not in everything and fake_cpf(1) not in everything
    assert "Controle de Atestados" in everything and "01/12/2026 a 31/12/2026" in everything

    custom = export(api, report, colunas=["termino", "funcionario"])
    assert sheet_rows(custom.content)[0][0] == ["Término", "Funcionário"]
    with_cpf = export(api, report, incluir_cpf=True, colunas=["funcionario"])
    table = sheet_rows(with_cpf.content)[0]
    assert table[0] == ["Funcionário", "CPF"]
    formatted = {f"{c[:3]}.{c[3:6]}.{c[6:9]}-{c[9:]}" for c in (fake_cpf(1), fake_cpf(2))}
    assert {r[1] for r in table[1:]} <= formatted | {fake_cpf(1), fake_cpf(2)}
    assert "exportacao_xlsx_com_cpf" in audit_actions(api)
    assert export(api, report, colunas=["cpf"]).status_code == 400
    assert export(api, report, colunas=[]).status_code == 400


def test_export_refuses_stale_report_and_keeps_unrelated_changes(api):
    first = seed(api)[0]
    report = post(api, "/relatorios", relatorio="detalhado", **PERIOD)
    make(api, first, inicio="2020-01-01", termino="2020-01-02")  # fora do período
    assert export(api, report).status_code == 200
    make(api, first, inicio="2026-12-02", termino="2026-12-02")
    stale = export(api, report)
    assert stale.status_code == 409 and code(stale) == "relatorio_desatualizado"


def test_management_requires_a_valid_session(api):
    seed(api)
    report = post(api, "/relatorios", relatorio="detalhado", **PERIOD)
    calls = [("GET", "/gestao/opcoes", None), ("POST", "/visao-geral", PERIOD),
             ("POST", "/visao-geral/calendario", {"ano": 2026, "mes": 12}),
             ("POST", "/visao-geral/detalhes", {**PERIOD, "indicador": "dias"}),
             ("POST", "/relatorios", {**PERIOD, "relatorio": "detalhado"}),
             ("POST", "/relatorios/exportar", {**PERIOD, "relatorio": "detalhado",
                                               "formato": "pdf",
                                               "assinatura": report["assinatura"]})]
    for method, path, body in calls:
        assert api.client.request(method, "/api/v1" + path, json=body).status_code == 401
        assert api.call(method, path, body, token="x" * 43).status_code == 401
    token = api.login()
    assert api.call("POST", "/auth/logout", token=token).status_code in (200, 204)
    for method, path, body in calls:
        assert api.call(method, path, body, token=token).status_code == 401, path


def test_expired_session_cannot_query_or_export(api):
    seed(api)
    report = post(api, "/relatorios", relatorio="detalhado", **PERIOD)
    with connect(api.settings.database_path) as db:
        db.execute("UPDATE sessoes SET expira_absoluta_em=ultimo_acesso_em-1")
    exports = audit_actions(api).count("exportacao_pdf")
    assert export(api, report, "pdf").status_code == 401
    assert api.call("POST", "/visao-geral", PERIOD, key="").status_code == 401
    assert audit_actions(api).count("exportacao_pdf") == exports


def test_automatic_refresh_does_not_renew_inactivity(api):
    seed(api)

    def deadline():
        return api.query("SELECT ultimo_acesso_em,expira_inatividade_em FROM sessoes "
                         "ORDER BY id DESC LIMIT 1")[0]

    with connect(api.settings.database_path) as db:
        db.execute("UPDATE sessoes SET ultimo_acesso_em=ultimo_acesso_em-600,"
                   "expira_inatividade_em=expira_inatividade_em-600")
    before = deadline()
    headers = {"Authorization": f"Bearer {api.token}", "X-Consulta-Automatica": "1"}
    assert api.client.post("/api/v1/visao-geral", json=PERIOD, headers=headers).status_code == 200
    assert deadline() == before
    post(api, "/visao-geral", **PERIOD)  # ação da pessoa renova
    assert deadline() > before


@pytest.mark.parametrize("change", [
    {"inicio": "2026-13-01"}, {"inicio": "2026-12-31", "fim": "2026-12-01"},
    {"inicio": "1' OR '1'='1"}, {"funcionario_id": "1; DROP TABLE atestados"},
    {"tipo": "x"}, {"cat": "x"}, {"anexos": "x"}, {"relatorio": "salarios"}, {"extra": 1},
])
def test_malformed_filters_are_rejected(api, change):
    seed(api)
    data = {**PERIOD, "relatorio": "detalhado", **change}
    assert api.call("POST", "/relatorios", data, key="").status_code == 400


def test_injection_in_text_filters_is_only_text(api):
    seed(api)
    text = "x' OR 1=1; DROP TABLE atestados; --"
    assert post(api, "/visao-geral", unidade=text, **PERIOD)["indicadores"]["atestados"] == 0
    assert api.query("SELECT COUNT(*) FROM atestados")[0][0] == 3


def test_filters_never_go_in_the_url_and_logs_stay_clean(api, caplog):
    seed(api)
    caplog.set_level(logging.DEBUG)
    report = post(api, "/relatorios", relatorio="detalhado", **PERIOD)
    export(api, report, incluir_cpf=True)
    logged = caplog.text
    assert fake_cpf(1) not in logged and "FICTICIA" not in logged and api.token not in logged
    assert api.client.get("/api/v1/relatorios", headers={
        "Authorization": f"Bearer {api.token}"}).status_code == 405
    audit = str(api.query("SELECT * FROM auditoria"))
    assert fake_cpf(1) not in audit and "PESSOA" not in audit


def test_revision_reports_the_operational_day(api):
    seed(api)
    assert api.get("/revisao")["hoje"] == "2026-12-29"
