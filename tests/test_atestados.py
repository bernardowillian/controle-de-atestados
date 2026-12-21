from datetime import date
import sqlite3
import pytest
from app.database.connection import initialize, connect, SCHEMA
from app.services.cadastros import save_catalog, save_employee
from app.services.atestados import period, parse_date, save_record, list_records, monthly_days, OverlapError, status
from app.services.dashboard import summary

@pytest.fixture
def fixture(tmp_path):
    p = tmp_path / "teste.db"
    initialize(p)
    u = save_catalog(p, "unidades", "Unidade fictícia")
    c = save_catalog(p, "cargos", "Cargo fictício")
    f = save_employee(p, "Pessoa fictícia", "00000000191", u, c)
    return p, u, c, f

def test_period():
    assert period("30/12/2026", "5", "dias") == (date(2026,12,30), date(2027,1,3), 5, date(2027,1,4))
    assert period("28/02/2028", "29/02/2028", "termino")[2] == 2
    assert period("14/12/2026", "", "dias", False)[2:] == (0, None)

@pytest.mark.parametrize("value", ["31/02/2026","2026-12-14","1/12/2026",""])
def test_bad_dates(value):
    with pytest.raises(ValueError):
        parse_date(value)

def test_bad_period():
    for value, mode in [("0","dias"),("-1","dias"),("1.5","dias"),("01/12/2026","termino")]:
        with pytest.raises(ValueError):
            period("14/12/2026", value, mode)

def test_overlap_and_month(fixture):
    p,u,c,f = fixture
    a = save_record(p,f,date(2026,11,29),date(2026,12,3),"medico","doenca_comum")
    with pytest.raises(OverlapError):
        save_record(p,f,date(2026,12,3),date(2026,12,5),"medico","doenca_comum")
    b = save_record(p,f,date(2026,12,3),date(2026,12,5),"medico","doenca_comum",allow_overlap=True)
    assert a != b
    assert monthly_days(p,date(2026,12,4)) == 5
    assert summary(p,date(2026,12,3))["afastados"] == 1
    assert list_records(p)[0]["dias"] == 3

def test_no_absence(fixture):
    p,u,c,f = fixture
    d = date(2026,12,14)
    save_record(p,f,d,d,"comparecimento","outro",False,120)
    row = list_records(p)[0]
    assert row["dias"] == 0 and row["minutos"] == 120
    assert status(row,d) == "Sem afastamento"
    assert summary(p,d)["afastados"] == 0 and monthly_days(p,d) == 0
    with pytest.raises(ValueError):
        save_record(p,f,d,d,"comparecimento","outro",True)

def test_edit_preserves_snapshot(fixture):
    p,u,c,f = fixture
    d = date(2026,12,14)
    a = save_record(p,f,d,d,"medico","doenca_comum")
    nu = save_catalog(p,"unidades","Nova unidade")
    save_employee(p,"Pessoa fictícia","00000000191",nu,c,employee_id=f)
    save_record(p,f,d,date(2026,12,15),"medico","doenca_comum",record_id=a)
    row = list_records(p)[0]
    assert row["unidade_historica"] == "UNIDADE FICTICIA"
    assert row["dias"] == 2
    assert status(row,date(2026,12,13)) == "Programado"
    assert status(row,d) == "Em afastamento"
    assert status(row,date(2026,12,16)) == "Finalizado"

def test_migration(tmp_path):
    p = tmp_path / "legado.db"
    with sqlite3.connect(p) as db:
        db.executescript(SCHEMA + "\nPRAGMA user_version=1;")
        db.execute("INSERT INTO unidades(id,nome) VALUES (1,'Teste')")
        db.execute("INSERT INTO cargos(id,nome) VALUES (1,'Teste')")
        db.execute("INSERT INTO funcionarios(id,nome,cpf,unidade_id,cargo_id) VALUES (1,'Teste','00000000000',1,1)")
        db.execute("""INSERT INTO atestados(funcionario_id,unidade_historica,cargo_historico,inicio,termino,tipo,motivo)
                   VALUES (1,'Teste','Teste','2026-12-14','2026-12-14','comparecimento','outro')""")
    initialize(p)
    initialize(p)
    assert list_records(p)[0]["afastamento"] == 0
    with connect(p) as db:
        assert db.execute("PRAGMA user_version").fetchone()[0] == 10


def test_next_year_long_period(fixture):
    from app.services.atestados import infer_period_mode
    p, u, c, f = fixture
    mode = infer_period_mode("30/03/2027", "dias")
    assert mode == "termino"
    start, end, days, ret = period("14/12/2026", "30/03/2027", mode)
    assert (days, ret) == (107, date(2027, 3, 31))
    assert period("14/12/2026", "107", "dias") == (start, end, days, ret)
    save_record(p, f, start, end, "medico", "doenca_comum")
    assert list_records(p)[0]["dias"] == 107
    assert [monthly_days(p, date(y,m,1)) for y,m in ((2026,12),(2027,1),(2027,2),(2027,3))] == [18,31,28,30]

def test_employee_search():
    from app.services.atestados import matching_employees
    people = [
        {"id": 1, "nome": "João Exemplo", "cpf": "00000000191"},
        {"id": 2, "nome": "Maria Exemplo", "cpf": "00000000272"},
    ]
    assert matching_employees(people, "joao") == [people[0]]
    assert matching_employees(people, "000.000.002-72") == [people[1]]
    assert matching_employees(people, "Exemplo") == people
    assert matching_employees(people, "inexistente") == []
    assert matching_employees(people, "") == people
