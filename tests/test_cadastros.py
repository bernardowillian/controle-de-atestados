import pytest
from app.database.connection import initialize, connect
from app.services.cadastros import (normalize_cpf, format_cpf, save_catalog, list_catalog,
                                    save_employee, list_employees)

@pytest.fixture
def path(tmp_path):
    p = tmp_path / "teste.db"
    initialize(p)
    return p

def test_cpf():
    # Número sintético para teste de algoritmo, não associado a uma pessoa no sistema.
    assert normalize_cpf("000.000.001-91") == "00000000191"
    assert format_cpf("00000000191") == "000.000.001-91"

@pytest.mark.parametrize("cpf", ["00000000000", "00000000190", "abc", "123", "x00000000191"])
def test_invalid_cpf(cpf):
    with pytest.raises(ValueError):
        normalize_cpf(cpf)

def test_catalog(path):
    uid = save_catalog(path, "unidades", " Unidade teste ")
    with pytest.raises(ValueError):
        save_catalog(path, "unidades", "unidade TESTE")
    save_catalog(path, "unidades", "Unidade renomeada", False, uid)
    assert list_catalog(path, "unidades") == [{"id": uid, "nome": "UNIDADE RENOMEADA", "ativo": 0, "excluido": 0, "versao": 2}]

def test_employee_and_history(path):
    u = save_catalog(path, "unidades", "Unidade fictícia")
    c = save_catalog(path, "cargos", "Cargo fictício")
    f = save_employee(path, "Pessoa fictícia", "00000000191", u, c)
    assert list_employees(path)[0]["id"] == f
    with pytest.raises(ValueError):
        save_employee(path, "Duplicado", "000.000.001-91", u, c)
    with pytest.raises(ValueError):
        save_catalog(path, "unidades", "Unidade fictícia", False, u)
    with connect(path) as db:
        db.execute("""INSERT INTO atestados(funcionario_id,unidade_historica,cargo_historico,inicio,termino,tipo,motivo)
                   VALUES (?, 'Unidade fictícia', 'Cargo fictício','2026-12-01','2026-12-01','medico','doenca_comum')""", (f,))
    new_u = save_catalog(path, "unidades", "Outra unidade")
    save_employee(path, "Pessoa fictícia", "00000000191", new_u, c, "TESTE", True, f)
    save_catalog(path, "unidades", "Unidade antiga", False, u)
    with connect(path) as db:
        assert db.execute("SELECT unidade_historica FROM atestados").fetchone()[0] == "Unidade fictícia"
    save_employee(path, "Pessoa fictícia", "00000000191", new_u, c, "TESTE", False, f)
    assert list_employees(path)[0]["ativo"] == 0
    with pytest.raises(ValueError):
        save_employee(path, "Pessoa fictícia", "00000000191", u, c, active=True, employee_id=f)
