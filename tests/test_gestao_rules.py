"""Entrega 4: regras de agregação (períodos, sobreposições, históricos), somente dados fictícios."""
from datetime import date

import pytest

from app.services import gestao
from app.services.errors import NotFoundError, RuleError

TODAY = date(2026, 12, 29)


def base(docs=(), cats=(), people=None, today=TODAY):
    """Monta um `Base` como o `load` faria, sem banco."""
    people = people or {}
    documents, linked = [], []
    for number, spec in enumerate(docs, 1):
        person = spec.get("pessoa", 1)
        people.setdefault(person, {"id": person, "nome": f"Pessoa {person}", "ativo": 1,
                                   "unidade": "UNIDADE ATUAL", "cargo": "CARGO ATUAL"})
        start, end = date.fromisoformat(spec["inicio"]), date.fromisoformat(spec["termino"])
        documents.append({
            "id": number, "funcionario_id": person, "inicio": spec["inicio"],
            "termino": spec["termino"], "ini": start, "fim": end,
            "tipo": spec.get("tipo", "medico"), "motivo": spec.get("motivo", "doenca_comum"),
            "minutos": spec.get("minutos"), "afastamento": spec.get("tipo") != "comparecimento",
            "unidade": spec.get("unidade", "NORTE"), "cargo": spec.get("cargo", "AUXILIAR"),
            "cats": [], "cat": "nao_vinculada", "anexo": spec.get("anexo", False)})
    for number, spec in enumerate(cats, 1):
        doc = documents[spec.get("doc", 1) - 1]
        cat = {"id": number, "atestado_id": doc["id"], "tipo": "inicial",
               "status": spec.get("status", "pendente"), "numero": spec.get("numero", ""),
               "data_emissao": spec.get("emissao"), "doc": doc}
        doc["cats"].append(cat)
        doc["cat"] = "pendente" if any(c["status"] == "pendente" for c in doc["cats"]) else "emitida"
        linked.append(cat)
    for person in people.values():
        person.setdefault("rotulo", person["nome"])
    for doc in documents:
        doc["nome"] = people[doc["funcionario_id"]]["rotulo"]
    return gestao.Base(documents, linked, people, today, 7)


def filters(start="2026-12-01", end="2026-12-31", **extra):
    return gestao.parse_filters({"inicio": start, "fim": end, **extra})


def spec(start, end, **extra):
    return {"inicio": start, "termino": end, **extra}


def indicators(data, f=None):
    return gestao.overview(data, f or filters())["indicadores"]


@pytest.mark.parametrize("intervals,expected", [
    ([("2026-12-10", "2026-12-10")], 1),
    ([("2026-12-10", "2026-12-12")], 3),
    ([("2026-12-01", "2026-12-05"), ("2026-12-04", "2026-12-08")], 8),   # parcial
    ([("2026-12-01", "2026-12-10"), ("2026-12-03", "2026-12-04")], 10),  # total
    ([("2026-12-01", "2026-12-03"), ("2026-12-01", "2026-12-03")], 3),   # idênticos
    ([("2026-12-01", "2026-12-03"), ("2026-12-03", "2026-12-05"),
      ("2026-12-05", "2026-12-07")], 7),                                  # encadeados
    ([("2026-12-01", "2026-12-03"), ("2026-12-04", "2026-12-06")], 6),   # consecutivos
    ([("2026-12-01", "2026-12-02"), ("2026-12-05", "2026-12-06")], 4),   # separados
])
def test_overlaps_count_each_day_once(intervals, expected):
    data = base([spec(a, b) for a, b in intervals])
    result = indicators(data)
    assert result["dias"] == expected
    assert result["atestados"] == len(intervals) and result["afastados_periodo"] == 1


@pytest.mark.parametrize("start,end,expected", [
    ("2026-12-28", "2027-01-06", 10),
    ("2026-12-01", "2026-12-31", 4),
    ("2027-01-01", "2027-01-31", 6),
    ("2026-12-31", "2027-01-01", 2),
    ("2026-12-28", "2026-12-28", 1),
    ("2027-01-06", "2027-01-06", 1),
    ("2027-01-07", "2027-01-31", 0),
])
def test_period_is_inclusive_across_month_and_year(start, end, expected):
    data = base([spec("2026-12-28", "2027-01-06")])
    result = indicators(data, filters(start, end))
    assert result["dias"] == expected
    assert result["atestados"] == (1 if expected else 0)


def test_leap_year_and_long_interval():
    data = base([spec("2028-02-27", "2028-03-01"), spec("1990-01-01", "2029-12-31", pessoa=2)])
    assert indicators(data, filters("2028-02-01", "2028-02-29"))["dias"] == 3 + 29
    assert indicators(data, filters("2028-02-29", "2028-02-29"))["dias"] == 2


def test_multiple_employees_and_homonyms_are_identified_by_id():
    people = {key: {"id": key, "nome": "MARIA FICTICIA", "ativo": 1, "unidade": "NORTE",
                    "cargo": "AUXILIAR", "rotulo": f"MARIA FICTICIA (cad. {key})"}
              for key in (1, 2)}
    data = base([spec("2026-12-01", "2026-12-02"), spec("2026-12-01", "2026-12-02", pessoa=2)],
                people=people)
    result = indicators(data)
    assert result["afastados_periodo"] == 2 and result["dias"] == 4
    rows = gestao.report(data, filters(), "funcionario")["linhas"]
    assert [r["funcionario"] for r in rows] == ["MARIA FICTICIA (cad. 1)",
                                                "MARIA FICTICIA (cad. 2)"]


def test_declarations_give_minutes_and_never_days():
    data = base([spec("2026-12-10", "2026-12-10", tipo="comparecimento", minutos=90),
                 spec("2026-12-10", "2026-12-10", tipo="comparecimento", minutos=0),
                 spec("2026-12-11", "2026-12-11", tipo="comparecimento")])
    result = indicators(data)
    assert (result["comparecimentos"], result["atestados"], result["dias"],
            result["afastados_periodo"]) == (3, 0, 0, 0)
    report = gestao.report(data, filters(), "comparecimentos")
    by_day = {r["data"]: r for r in report["linhas"]}
    assert by_day["2026-12-10"]["minutos"] == 90 and by_day["2026-12-10"]["documentos"] == 2
    assert by_day["2026-12-11"]["minutos"] is None   # não informado não é zero
    assert ["Documentos sem duração informada", 1] in report["resumo"]
    assert gestao.current_leaves(base([spec("2026-12-29", "2026-12-29", tipo="comparecimento")]),
                                 filters()) == []


def test_linked_cat_is_not_a_second_leave():
    data = base([spec("2026-12-01", "2026-12-03")],
                cats=[{}, {"status": "emitida", "emissao": "2026-12-02"}])
    result = indicators(data)
    assert (result["atestados"], result["dias"]) == (1, 3)
    assert (result["cats_pendentes"], result["cats_emitidas"]) == (1, 1)
    assert len(gestao.report(data, filters(), "detalhado")["linhas"]) == 1


def test_historical_unit_and_role_are_kept_and_groups_are_not_additive():
    data = base([spec("2026-12-01", "2026-12-05", unidade="NORTE", cargo="AUXILIAR"),
                 spec("2026-12-04", "2026-12-08", unidade="SUL", cargo="LIDER")])
    assert indicators(data)["dias"] == 8
    assert indicators(data, filters(unidade="norte"))["dias"] == 5
    assert indicators(data, filters(unidade="unidade atual"))["atestados"] == 0
    report = gestao.report(data, filters(), "unidade")
    assert {r["unidade"]: r["dias"] for r in report["linhas"]} == {"NORTE": 5, "SUL": 5}
    summary = dict(report["resumo"])
    assert summary["Dias consolidados"] == 8
    assert summary["Dias contados em mais de um grupo"] == 2
    assert any("não são aditivos" in note for note in report["notas"])
    roles = gestao.report(data, filters(), "cargo")["linhas"]
    assert {r["cargo"] for r in roles} == {"AUXILIAR", "LIDER"}
    person = gestao.report(data, filters(), "funcionario")["linhas"][0]
    assert person["unidade"] == "NORTE / SUL" and person["dias"] == 8


def test_unidentified_group_and_inactive_employee():
    people = {1: {"id": 1, "nome": "Pessoa Inativa", "ativo": 0, "unidade": "NORTE",
                  "cargo": "AUXILIAR"}}
    data = base([spec("2026-12-01", "2026-12-02", unidade=gestao.UNIDENTIFIED)], people=people)
    result = indicators(data)
    assert result["funcionarios_ativos"] == 0 and result["afastados_periodo"] == 1
    assert gestao.report(data, filters(), "unidade")["linhas"][0]["unidade"] == "Não identificada"
    assert gestao.report(data, filters(funcionario_id=1), "historico")["linhas"]


def test_current_leaves_and_returns_consolidate_before_predicting():
    data = base([spec("2026-12-27", "2026-12-29"), spec("2026-12-30", "2027-01-02"),
                 spec("2026-12-28", "2026-12-28", pessoa=2),      # retorna hoje
                 spec("2026-12-29", "2027-01-04", pessoa=3),      # retorna em 7 dias
                 spec("2026-12-29", "2027-01-05", pessoa=4),      # retorna em 8 dias
                 spec("2026-12-29", "2026-12-29", pessoa=5, tipo="comparecimento")])
    current = gestao.current_leaves(data, filters())
    assert [r["_fid"] for r in current] == [1, 3, 4]
    assert current[0]["inicio"] == "2026-12-27" and current[0]["retorno"] == "2027-01-03"
    assert len(current[0]["_registros"]) == 2
    returns = gestao.expected_returns(data, filters())
    assert [(r["_fid"], r["retorno"], r["quando"]) for r in returns] == [
        (2, "2026-12-29", "Hoje"), (1, "2027-01-03", "Próximos 7 dias"),
        (3, "2027-01-05", "Próximos 7 dias")]


@pytest.mark.parametrize("today,current,returning", [
    (date(2026, 12, 31), 1, 1), (date(2027, 1, 1), 0, 1), (date(2027, 1, 2), 0, 0),
    (date(2026, 11, 30), 0, 0), (date(2026, 12, 1), 1, 0),
])
def test_operational_date_changes_the_current_situation(today, current, returning):
    data = base([spec("2026-12-01", "2026-12-31")], today=today)
    result = indicators(data)
    assert (result["afastados_hoje"], result["retornos"]) == (current, returning)
    assert result["dias"] == 31  # a informação do período não muda com o dia


def test_pendencies_ignore_the_period_and_emitted_uses_emission_date():
    data = base([spec("2025-01-01", "2025-01-03"), spec("2026-12-01", "2026-12-01", anexo=True)],
                cats=[{"doc": 1}, {"doc": 1, "status": "emitida", "emissao": "2026-12-20"}])
    result = indicators(data)
    assert (result["cats_pendentes"], result["sem_anexos"], result["cats_emitidas"]) == (1, 1, 1)
    report = gestao.report(data, filters(), "cats")
    assert [r["referencia"] for r in report["linhas"]] == ["Emissão"]  # atestado fora do período
    old = gestao.report(data, filters("2025-01-01", "2025-01-31"), "cats")
    assert [r["referencia"] for r in old["linhas"]] == ["Atestado"]
    pending = gestao.report(data, filters("2025-01-01", "2026-12-31", cat="pendente"), "cats")
    assert [r["situacao"] for r in pending["linhas"]] == ["Pendente"]
    with pytest.raises(RuleError):
        gestao.report(data, filters(cat="nao_vinculada"), "cats")


def test_every_indicator_matches_its_detail():
    data = base([spec("2026-12-01", "2026-12-05"), spec("2026-12-04", "2026-12-08", unidade="SUL"),
                 spec("2026-12-20", "2027-01-03", pessoa=2),
                 spec("2026-12-28", "2026-12-28", pessoa=3),
                 spec("2026-12-02", "2026-12-02", pessoa=3, tipo="comparecimento", minutos=60,
                      anexo=True)],
                cats=[{"doc": 1}, {"doc": 3, "status": "emitida", "emissao": "2026-12-21"}])
    for f in (filters(), filters(unidade="sul"), filters(funcionario_id=3),
              filters("2027-01-01", "2027-01-31")):
        values = indicators(data, f)
        for key in gestao.INDICATORS:
            detail = gestao.indicator_detail(data, f, key)
            assert detail["total"] == values[key], key
            if key != "dias":
                assert len(detail["linhas"]) == values[key], key
    with pytest.raises(NotFoundError):
        gestao.indicator_detail(data, filters(), "salarios")


def test_charts_separate_documents_people_and_days():
    data = base([spec("2026-11-29", "2026-12-02"), spec("2026-12-01", "2026-12-02"),
                 spec("2026-12-05", "2026-12-05", pessoa=2, tipo="comparecimento"),
                 spec("2026-12-10", "2026-12-10", pessoa=2, unidade="SUL")])
    graphs = gestao.overview(data, filters())["graficos"]
    assert len(graphs["evolucao"]) == 12 and not graphs["evolucao_cortada"]
    assert graphs["evolucao"][-2:] == [
        {"mes": "2026-11", "documentos": 1, "funcionarios": 1, "dias": 2},
        {"mes": "2026-12", "documentos": 3, "funcionarios": 2, "dias": 3}]
    assert [(r["unidade"], r["dias"]) for r in graphs["unidades"]] == [("NORTE", 2), ("SUL", 1)]
    long = gestao.overview(data, filters("2018-01-01", "2026-12-31"))["graficos"]
    assert len(long["evolucao"]) == 60 and long["evolucao_cortada"]
    empty = gestao.overview(base(), filters())
    assert empty["graficos"]["unidades"] == [] and empty["indicadores"]["dias"] == 0


def test_calendar_month_is_independent_of_the_analytic_period():
    data = base([spec("2026-10-30", "2026-11-02"), spec("2026-12-10", "2026-12-10")])
    month = gestao.calendar_month(data, filters(), 2026, 11)
    assert [r["inicio"] for r in month["registros"]] == ["2026-10-30"]
    assert set(month["registros"][0]) == {
        "id", "funcionario_id", "nome", "unidade", "cargo", "inicio", "termino", "tipo", "motivo",
        "minutos", "afastamento"}
    with pytest.raises(RuleError):
        gestao.calendar_month(data, filters(), 2026, 13)


def test_report_filters_and_validation():
    data = base([spec("2026-12-01", "2026-12-02", anexo=True),
                 spec("2026-12-03", "2026-12-03", pessoa=2, tipo="odontologico")], cats=[{}])
    assert len(gestao.report(data, filters(anexos="sem"), "detalhado")["linhas"]) == 1
    assert len(gestao.report(data, filters(cat="pendente"), "detalhado")["linhas"]) == 1
    assert len(gestao.report(data, filters(tipo="odontologico"), "funcionario")["linhas"]) == 1
    assert gestao.report(data, filters(), "sem_anexos")["linhas"][0]["tipo"] == "Atestado odontológico"
    for kind, f in (("sem_anexos", filters(anexos="com")), ("historico", filters()),
                    ("comparecimentos", filters(tipo="medico"))):
        with pytest.raises(RuleError):
            gestao.report(data, f, kind)
    for start, end in (("2026-12-02", "2026-12-01"), ("x", "2026-12-01"),
                       ("2000-01-01", "2026-12-01")):
        with pytest.raises(RuleError):
            filters(start, end)


def test_signature_changes_only_with_the_report_content():
    rows = [spec("2026-12-01", "2026-12-02")]
    first = gestao.report(base(rows), filters(), "detalhado")["assinatura"]
    assert gestao.report(base(rows), filters(), "detalhado")["assinatura"] == first
    changed = base(rows + [spec("2026-12-09", "2026-12-09")])
    assert gestao.report(changed, filters(), "detalhado")["assinatura"] != first
    outside = base(rows + [spec("2020-01-01", "2020-01-01")])
    assert gestao.report(outside, filters(), "detalhado")["assinatura"] == first


def test_oversized_report_is_refused_instead_of_cut(monkeypatch):
    monkeypatch.setattr(gestao, "MAX_REPORT_ROWS", 1)
    data = base([spec("2026-12-01", "2026-12-01"), spec("2026-12-03", "2026-12-03")])
    with pytest.raises(RuleError) as error:
        gestao.report(data, filters(), "detalhado")
    assert error.value.code == "resultado_muito_grande"
