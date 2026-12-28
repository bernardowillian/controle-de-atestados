"""Entrega 2: importação XLS/XLSX com prévia, pendências e confirmação atômica."""
import pytest

from app.database.connection import connect
from app.services import employee_import
from app.services.employee_sheet import read_employees
from catalog_support import open_api
from synthetic_data import HEADER, ROLES, UNITS, fake_cpf, rows, write_sheet


@pytest.fixture
def api(tmp_path):
    yield from open_api(tmp_path)


def _payload(workbook, **options):
    data = {
        "linhas": [{"linha": r.line, "nome": r.name, "cpf": r.cpf, "unidade": r.unit, "cargo": r.role,
                    "matricula": r.registration, "departamento": r.department, "erro_leitura": r.error}
                   for r in workbook.rows],
        "tem_unidade": workbook.has_unit,
    }
    data.update(options)
    return data


def _preview(api, data):
    response = api.call("POST", "/funcionarios/import/previa", data)
    assert response.status_code == 200, response.text
    return response.json()


def _apply(api, data, preview, key=None):
    return api.call("POST", "/funcionarios/import", dict(data, assinatura=preview["assinatura"]), key=key)


def _snapshot(api):
    return [api.query(f"SELECT * FROM {t}") for t in
            ("unidades", "cargos", "funcionarios", "auditoria", "idempotencia", "revisao")]


def _catalogs(api):
    for name in UNITS:
        api.create("unidades", nome=name)
    for name in ROLES:
        api.create("cargos", nome=name)


def _sheet(tmp_path, data, header=HEADER, suffix=".xlsx"):
    return read_employees(write_sheet(tmp_path / f"amostra{suffix}", data, header))


@pytest.mark.parametrize("suffix", [".xlsx", ".xls"])
def test_import_350_rows_end_to_end(api, tmp_path, suffix):
    workbook = _sheet(tmp_path, rows(350), suffix=suffix)
    data = _payload(workbook)
    before = _snapshot(api)
    preview = _preview(api, data)
    assert preview["contagem"]["pendentes"] == 350 and preview["contagem"]["novos"] == 0
    assert preview["pendencias"] == {"unidades": sorted(UNITS), "cargos": sorted(ROLES)}
    assert _snapshot(api) == before  # prévia e cancelamento não gravam nada

    data.update(criar_unidades=list(UNITS), criar_cargos=list(ROLES))
    preview = _preview(api, data)
    assert preview["contagem"]["novos"] == 350 and _snapshot(api) == before
    assert fake_cpf(1) not in str(preview)
    response = _apply(api, data, preview, key="lote")
    assert response.status_code == 200, response.text
    result = response.json()
    assert (result["inseridos"], result["unidades_criadas"], result["cargos_criados"]) == (350, 4, 5)
    assert result["nao_importadas"] == []
    assert api.query("SELECT count(*), min(versao), max(versao) FROM funcionarios") == [(350, 1, 1)]
    assert api.query("SELECT ator FROM auditoria WHERE acao='importacao_funcionarios'") == [
        ("usuario:1:OPERADORA TESTE",)]

    after = _snapshot(api)
    again = _apply(api, data, preview, key="lote")  # resposta perdida: mesmo resultado
    assert again.json() == result and _snapshot(api) == after
    stale = _apply(api, data, preview, key="outra-intencao")
    assert stale.status_code == 409 and stale.json()["erro"]["codigo"] == "previa_desatualizada"
    assert _snapshot(api) == after
    assert _preview(api, data)["contagem"]["existentes"] == 350


def test_preview_classifies_every_row_and_keeps_existing(api, tmp_path):
    _catalogs(api)
    unit = api.get("/unidades")["itens"][0]
    role = api.get("/cargos")["itens"][0]
    api.create("funcionarios", nome="Pessoa antiga", cpf=fake_cpf(1), unidade_id=unit["id"],
               cargo_id=role["id"])
    api.create("funcionarios", nome="Segunda antiga", cpf=fake_cpf(10), unidade_id=unit["id"],
               cargo_id=role["id"])
    a, c = UNITS[0], ROLES[0]
    workbook = _sheet(tmp_path, [
        ("Pessoa antiga", fake_cpf(1), unit["nome"], role["nome"], ""),
        ("Nome divergente", fake_cpf(10), a, c, ""),
        ("Nova", fake_cpf(2), a, c, ""),
        ("Nova", fake_cpf(2), a, c, ""),
        ("Conflito um", fake_cpf(3), a, c, ""),
        ("Conflito dois", fake_cpf(3), a, c, ""),
        ("Cpf ruim", "00000000000", a, c, ""),
        ("", fake_cpf(4), a, c, ""),
        ("Sem unidade", fake_cpf(5), "", c, ""),
        ("Sem cargo", fake_cpf(6), a, "", ""),
        ("Unidade errada", fake_cpf(7), "UNIDADE ALFFA", c, ""),
        ("Cargo errado", fake_cpf(8), a, "CARGO INEXISTENTE", ""),
    ])
    data = _payload(workbook)
    preview = _preview(api, data)
    status = [r["situacao"] for r in preview["linhas"]]
    assert status == ["existing", "conflict", "new", "duplicate", "conflict", "conflict", "invalid",
                      "invalid", "invalid", "invalid", "pending", "pending"]
    assert preview["pendencias"] == {"unidades": ["UNIDADE ALFFA"], "cargos": ["CARGO INEXISTENTE"]}
    assert all(r["motivo"] for r in preview["linhas"])

    response = _apply(api, data, preview)
    assert response.json()["inseridos"] == 1 and len(response.json()["nao_importadas"]) == 11
    names = [r[0] for r in api.query("SELECT nome FROM funcionarios ORDER BY id")]
    assert names == ["PESSOA ANTIGA", "SEGUNDA ANTIGA", "NOVA"]
    assert api.query("SELECT count(*) FROM unidades WHERE nome='UNIDADE ALFFA'") == [(0,)]

    # Resolução explícita: mapear a grafia errada e autorizar cargo novo e ausente.
    data.update(mapear_unidades={"UNIDADE ALFFA": a}, criar_cargos=["CARGO INEXISTENTE"],
                permitir_cargo_ausente=True)
    preview = _preview(api, data)
    assert preview["contagem"]["novos"] == 3 and preview["contagem"]["pendentes"] == 0
    result = _apply(api, data, preview).json()
    assert result["inseridos"] == 3 and result["unidades_criadas"] == 0
    assert result["cargos_criados"] == 2  # o autorizado e NAO INFORMADO


def test_department_header_and_file_without_unit_column(api, tmp_path):
    workbook = _sheet(tmp_path, [("Pessoa", fake_cpf(1), "Cozinha Matriz Patos", "Cargo"),
                                 ("Outra", fake_cpf(2), "Departamento desconhecido", "Cargo")],
                      ("Nome", "CPF", "Descrição Dpto", "Descrição cargo"))
    preview = _preview(api, _payload(workbook))
    assert [r["situacao"] for r in preview["linhas"]] == ["pending", "invalid"]
    assert preview["pendencias"]["unidades"] == ["MATRIZ / COZINHA"]

    workbook = _sheet(tmp_path, [("Pessoa", fake_cpf(1), "Cargo")], ("Nome", "CPF", "Cargo"))
    data = _payload(workbook)
    assert _preview(api, data)["contagem"]["invalidos"] == 1
    data.update(unidade_padrao="Unidade nova", criar_unidades=["Unidade nova"], criar_cargos=["Cargo"])
    assert _preview(api, data)["contagem"]["novos"] == 1


@pytest.mark.parametrize("header,data", [
    (("Nome", "Unidade"), [("A", "B")]),
    (("CPF", "Unidade"), [("1", "B")]),
    (("Nome", "CPF", "Cargo", "Descrição cargo"), [("A", "1", "B", "C")]),
    (("Nome", "CPF"), []),
])
def test_invalid_headers_are_rejected_locally(tmp_path, header, data):
    with pytest.raises(ValueError):
        _sheet(tmp_path, data, header)


def test_unreadable_and_unknown_files(tmp_path):
    (tmp_path / "a.xls").write_bytes(b"nao e planilha")
    (tmp_path / "a.csv").write_bytes(b"Nome,CPF")
    for name in ("a.xls", "a.csv"):
        with pytest.raises(ValueError):
            read_employees(tmp_path / name)


@pytest.mark.parametrize("change", ["cpf", "unit_renamed", "unit_inactive", "catalog_created"])
def test_concurrent_change_between_preview_and_confirmation(api, tmp_path, change):
    _catalogs(api)
    workbook = _sheet(tmp_path, rows(8) + [("Nova", fake_cpf(99), "UNIDADE NOVA", ROLES[0], "")])
    data = _payload(workbook, criar_unidades=["UNIDADE NOVA"])
    preview = _preview(api, data)
    units = {r["nome"]: r for r in api.get("/unidades")["itens"]}
    if change == "cpf":
        api.create("funcionarios", nome="Concorrente", cpf=fake_cpf(3), unidade_id=units[UNITS[0]]["id"],
                   cargo_id=api.get("/cargos")["itens"][0]["id"])
    elif change == "catalog_created":
        # Outra pessoa criou a unidade pendente: a prévia continua compatível.
        api.create("unidades", nome="UNIDADE NOVA")
    else:
        unit = units[UNITS[1]]
        body = {"nome": "OUTRO NOME" if change == "unit_renamed" else unit["nome"],
                "ativo": change == "unit_renamed", "versao": unit["versao"]}
        assert api.call("PUT", f"/unidades/{unit['id']}", body).status_code == 200
    before = _snapshot(api)
    response = _apply(api, data, preview)
    if change == "catalog_created":
        assert response.status_code == 200 and response.json()["unidades_criadas"] == 0
        assert api.query("SELECT count(*) FROM unidades WHERE nome='UNIDADE NOVA'") == [(1,)]
    else:
        assert response.status_code == 409 and response.json()["erro"]["codigo"] == "previa_desatualizada"
        assert _snapshot(api) == before


def test_failure_in_the_middle_of_the_batch_writes_nothing(api, tmp_path):
    workbook = _sheet(tmp_path, rows(30))
    data = _payload(workbook, criar_unidades=list(UNITS), criar_cargos=list(ROLES))
    preview = _preview(api, data)
    with connect(api.settings.database_path) as db:
        db.execute("""CREATE TRIGGER falha_ficticia BEFORE INSERT ON funcionarios
                      WHEN NEW.nome='PESSOA FICTICIA 0020' BEGIN SELECT RAISE(ABORT,'falha'); END""")
    before = _snapshot(api)
    response = _apply(api, data, preview, key="lote")
    assert response.status_code == 503 and "falha" not in response.text
    assert _snapshot(api) == before
    with connect(api.settings.database_path) as db:
        db.execute("DROP TRIGGER falha_ficticia")
    assert _apply(api, data, preview, key="lote").json()["inseridos"] == 30


def test_local_legacy_import_still_creates_catalogs(tmp_path):
    from app.database.connection import initialize
    path = tmp_path / "dados" / "controle.db"
    initialize(path)
    workbook = _sheet(tmp_path, rows(5))
    plan = employee_import.preview_import(path, workbook)
    assert employee_import.apply_import(path, workbook, plan) == 5


def test_equivalent_unit_spellings_never_duplicate(api, tmp_path):
    first = api.create("unidades", nome="MATRIZ / COZINHA")
    role = api.create("cargos", nome="Cargo")
    for name in ("MATRIZ/COZINHA", "matriz /cozinha", "MATRIZ /  COZINHA"):
        response = api.call("POST", "/unidades", {"nome": name, "ativo": True})
        assert response.status_code == 409 and response.json()["erro"]["codigo"] == "nome_duplicado"
    workbook = _sheet(tmp_path, [("Pessoa", fake_cpf(1), "Matriz/Cozinha", "Cargo", "")])
    data = _payload(workbook)
    preview = _preview(api, data)
    assert preview["contagem"]["novos"] == 1 and role
    assert _apply(api, data, preview).json()["unidades_criadas"] == 0
    assert api.query("SELECT unidade_id FROM funcionarios") == [(first,)]


def test_equivalent_spellings_in_one_batch_create_a_single_unit(api, tmp_path):
    workbook = _sheet(tmp_path, [("Um", fake_cpf(1), "A / B", "Cargo", ""),
                                 ("Dois", fake_cpf(2), "A/B", "Cargo", "")])
    data = _payload(workbook, criar_cargos=["Cargo"])
    assert len(_preview(api, data)["pendencias"]["unidades"]) == 1
    data["criar_unidades"] = ["A/B"]
    preview = _preview(api, data)
    assert _apply(api, data, preview).json()["unidades_criadas"] == 1


def test_preexisting_equivalent_units_are_preserved_and_resolvable(api, tmp_path):
    first = api.create("unidades", nome="A / B")
    api.create("cargos", nome="Cargo")
    with connect(api.settings.database_path) as db:  # base anterior à regra
        db.execute("INSERT INTO unidades(id,nome,ativo) VALUES (90,'A/B',1)")
    workbook = _sheet(tmp_path, [("Pessoa", fake_cpf(1), "A/B", "Cargo", "")])
    row = _preview(api, _payload(workbook))["linhas"][0]
    assert row["situacao"] == "conflito" or row["situacao"] == "conflict"
    assert '"A / B"' in row["motivo"] and "Nada foi unificado" in row["motivo"]
    assert api.query("SELECT count(*) FROM unidades") == [(2,)]
    # Editar um dos registros continua possível; inativá-lo resolve a ambiguidade.
    response = api.call("PUT", "/unidades/90", {"nome": "A/B", "ativo": False, "versao": 1})
    assert response.status_code == 200, response.text
    assert _preview(api, _payload(workbook))["linhas"][0]["situacao"] == "new"
    assert api.query("SELECT id FROM unidades WHERE ativo=1") == [(first,)]


def test_invalid_rows_name_every_problem_without_echoing_cpf(api, tmp_path):
    workbook = _sheet(tmp_path, [("", "", "U", "C", ""), ("Pessoa", "12345678900", "U", "C", ""),
                                 ("Outra", 1.5, "U", "C", "")])
    reasons = [r["motivo"] for r in _preview(api, _payload(workbook))["linhas"]]
    assert reasons[0] == "Nome não informado. CPF não informado."
    assert reasons[1] == "CPF inválido: confira os dígitos."
    assert reasons[2] == "CPF: Número não inteiro em campo de cadastro."
    assert "12345678900" not in " ".join(reasons)
