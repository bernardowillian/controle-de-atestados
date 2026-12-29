import sqlite3
from datetime import date
import pytest
from app.database.connection import connect, initialize
from app.services.dashboard import summary

def test_initialize(tmp_path):
    path = tmp_path / "controle.db"
    initialize(path)
    initialize(path)
    with connect(path) as db:
        assert db.execute("PRAGMA user_version").fetchone()[0] == 13
        assert db.execute("PRAGMA foreign_keys").fetchone()[0] == 1
        names = {r[0] for r in db.execute("SELECT name FROM sqlite_master WHERE type='table'")}
        assert {"unidades", "cargos", "funcionarios", "atestados", "cats", "anexos", "medicos", "cid_catalogo"} <= names

def test_empty_dashboard(tmp_path):
    path = tmp_path / "controle.db"
    initialize(path)
    assert summary(path, date(2026, 12, 14)) == {
        "atestados_mes": 0, "afastados": 0, "funcionarios": 0, "cats_mes": 0}

def test_foreign_key(tmp_path):
    path = tmp_path / "controle.db"
    initialize(path)
    with pytest.raises(sqlite3.IntegrityError):
        with connect(path) as db:
            db.execute("INSERT INTO funcionarios(nome,cpf,unidade_id,cargo_id) VALUES ('Teste','00000000000',99,99)")

def test_dashboard_distinct_employee(tmp_path):
    path = tmp_path / "controle.db"
    initialize(path)
    with connect(path) as db:
        db.execute("INSERT INTO unidades(id,nome) VALUES (1,'Unidade fictícia')")
        db.execute("INSERT INTO cargos(id,nome) VALUES (1,'Cargo fictício')")
        db.execute("INSERT INTO funcionarios(id,nome,cpf,unidade_id,cargo_id) VALUES (1,'Pessoa fictícia','00000000000',1,1)")
        for start, end, tipo in [("2026-12-12","2026-12-15","medico"), ("2026-12-14","2026-12-17","medico"), ("2026-12-14","2026-12-14","comparecimento")]:
            db.execute("""INSERT INTO atestados(funcionario_id,unidade_historica,cargo_historico,inicio,termino,tipo,motivo)
                       VALUES (1,'Unidade fictícia','Cargo fictício',?,?,?,'doenca_comum')""", (start,end,tipo))
    result = summary(path, date(2026,12,14))
    assert result["atestados_mes"] == 3
    assert result["afastados"] == 1
