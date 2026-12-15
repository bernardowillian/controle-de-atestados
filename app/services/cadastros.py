"""Regras e operações dos cadastros locais, sem dependência da interface."""
import re
import sqlite3
from app.database.connection import connect, next_record_id
from app.services.text_rules import normalize_name, normalize_text

TABLES = {"unidades", "cargos"}

def clean_name(value):
    value = normalize_name(value)
    if not value:
        raise ValueError("Informe o nome.")
    return value

def normalize_cpf(value):
    value = value.strip()
    if not re.fullmatch(r"[0-9]{11}|[0-9]{3}\.[0-9]{3}\.[0-9]{3}-[0-9]{2}", value):
        raise ValueError("Informe um CPF com 11 dígitos.")
    digits = re.sub(r"[^0-9]", "", value)
    if len(set(digits)) == 1:
        raise ValueError("CPF inválido.")
    for size in (9, 10):
        total = sum(int(digits[i]) * (size + 1 - i) for i in range(size))
        check = (total * 10 % 11) % 10
        if check != int(digits[size]):
            raise ValueError("CPF inválido.")
    return digits

def format_cpf(cpf):
    return f"{cpf[:3]}.{cpf[3:6]}.{cpf[6:9]}-{cpf[9:]}"

def list_catalog(path, table):
    if table not in TABLES:
        raise ValueError("Cadastro inválido.")
    with connect(path) as db:
        return [dict(r) for r in db.execute(f"SELECT * FROM {table} ORDER BY nome COLLATE NOCASE")]

def save_catalog(path, table, name, active=True, item_id=None):
    if table not in TABLES:
        raise ValueError("Cadastro inválido.")
    name = clean_name(name)
    with connect(path) as db:
        db.execute("BEGIN IMMEDIATE")
        rows = db.execute(f"SELECT id, nome, excluido FROM {table}").fetchall()
        if any(r["id"]==item_id and r["excluido"] for r in rows):
            raise ValueError("Cadastro excluído não pode ser editado.")
        if any(r["id"] != item_id and normalize_name(r["nome"]) == name for r in rows):
            raise ValueError("Já existe um cadastro com esse nome.")
        if item_id is None:
            return db.execute(f"INSERT INTO {table}(id,nome,ativo) VALUES (?,?,?)", (next_record_id(db,table),name,int(active))).lastrowid
        if not active:
            fk = "unidade_id" if table == "unidades" else "cargo_id"
            if db.execute(f"SELECT 1 FROM funcionarios WHERE {fk}=? AND ativo=1 LIMIT 1", (item_id,)).fetchone():
                raise ValueError("Transfira ou inative os funcionários ativos vinculados antes de inativar este cadastro.")
        if db.execute(f"UPDATE {table} SET nome=?, ativo=? WHERE id=?", (name, int(active), item_id)).rowcount != 1:
            raise ValueError("Cadastro não encontrado.")
        return item_id

def list_employees(path):
    with connect(path) as db:
        return [dict(r) for r in db.execute("""
            SELECT f.*, u.nome AS unidade, c.nome AS cargo, u.excluido AS unidade_excluida, c.excluido AS cargo_excluido
            FROM funcionarios f JOIN unidades u ON u.id=f.unidade_id
            JOIN cargos c ON c.id=f.cargo_id ORDER BY f.nome COLLATE NOCASE
        """)]

def save_employee(path, name, cpf, unit_id, role_id, registration="", active=True, employee_id=None):
    name = clean_name(name)
    cpf = normalize_cpf(cpf)
    registration = normalize_text(registration) or None
    with connect(path) as db:
        db.execute("BEGIN IMMEDIATE")
        old = None
        if employee_id is not None:
            old = db.execute("SELECT * FROM funcionarios WHERE id=?", (employee_id,)).fetchone()
            if old is None:
                raise ValueError("Funcionário não encontrado.")
        for table, fk, selected in (("unidades", "unidade_id", unit_id), ("cargos", "cargo_id", role_id)):
            row = db.execute(f"SELECT ativo,excluido FROM {table} WHERE id=?", (selected,)).fetchone()
            unchanged = old is not None and old[fk] == selected
            if row is None or (row["excluido"] and not unchanged) or (not row["excluido"] and not row["ativo"] and (active or not unchanged)):
                raise ValueError("Selecione uma unidade e um cargo ativos.")
        duplicate = db.execute("SELECT id FROM funcionarios WHERE cpf=?", (cpf,)).fetchone()
        if duplicate and duplicate["id"] != employee_id:
            raise ValueError("CPF já cadastrado.")
        values = (name, cpf, registration, unit_id, role_id, int(active))
        if employee_id is None:
            return db.execute("""INSERT INTO funcionarios(id,nome,cpf,matricula,unidade_id,cargo_id,ativo)
                                 VALUES (?,?,?,?,?,?,?)""", (next_record_id(db,"funcionarios"),*values)).lastrowid
        db.execute("""UPDATE funcionarios SET nome=?,cpf=?,matricula=?,unidade_id=?,cargo_id=?,ativo=?
                      WHERE id=?""", (*values, employee_id))
        return employee_id


def catalog_status(row):
    return "Excluído" if row.get("excluido") else "Ativo" if row["ativo"] else "Inativo"

def delete_catalog(path,table,item_id):
    if table not in TABLES:
        raise ValueError("Cadastro inválido.")
    fk,historical=("unidade_id","unidade_historica") if table=="unidades" else ("cargo_id","cargo_historico")
    with connect(path) as db:
        db.execute("BEGIN IMMEDIATE")
        row=db.execute(f"SELECT * FROM {table} WHERE id=?",(item_id,)).fetchone()
        if not row or row["excluido"]:
            raise ValueError("Cadastro não encontrado ou já excluído.")
        linked=db.execute(f"SELECT 1 FROM funcionarios WHERE {fk}=? LIMIT 1",(item_id,)).fetchone()
        historical_match=any(normalize_name(r[0])==normalize_name(row["nome"])
                             for r in db.execute(f"SELECT DISTINCT {historical} FROM atestados"))
        if linked or historical_match:
            db.execute(f"UPDATE {table} SET ativo=0,excluido=1 WHERE id=?",(item_id,))
            db.execute("INSERT INTO auditoria(ator,acao,entidade,registro_id) VALUES (audit_actor(),'exclusao_logica',?,?)",(table,item_id))
            return "retained"
        db.execute(f"DELETE FROM {table} WHERE id=?",(item_id,))
        return "deleted"

def employee_dependencies(path,employee_id):
    with connect(path) as db:
        if not db.execute("SELECT 1 FROM funcionarios WHERE id=?",(employee_id,)).fetchone():
            raise ValueError("Funcionário não encontrado.")
        return {
            "atestados":db.execute("SELECT count(*) FROM atestados WHERE funcionario_id=?",(employee_id,)).fetchone()[0],
            "cats":db.execute("SELECT count(*) FROM cats WHERE atestado_id IN (SELECT id FROM atestados WHERE funcionario_id=?)",(employee_id,)).fetchone()[0],
            "anexos":db.execute("""SELECT
                (SELECT count(*) FROM anexos WHERE atestado_id IN (SELECT id FROM atestados WHERE funcionario_id=?))+
                (SELECT count(*) FROM cat_anexos WHERE cat_id IN (SELECT c.id FROM cats c JOIN atestados a ON a.id=c.atestado_id WHERE a.funcionario_id=?))""",(employee_id,employee_id)).fetchone()[0]
        }

def delete_employee(path,employee_id):
    """One atomic transaction. Keep shared catalogs and historical audit events."""
    with connect(path) as db:
        db.execute("BEGIN IMMEDIATE")
        if not db.execute("SELECT 1 FROM funcionarios WHERE id=?",(employee_id,)).fetchone():
            raise ValueError("Funcionário não encontrado.")
        atestados="SELECT id FROM atestados WHERE funcionario_id=?"
        db.execute(f"DELETE FROM cat_anexos WHERE cat_id IN (SELECT id FROM cats WHERE atestado_id IN ({atestados}))",(employee_id,))
        for table in ("cats","anexos","atestado_cids"):
            db.execute(f"DELETE FROM {table} WHERE atestado_id IN ({atestados})",(employee_id,))
        db.execute("DELETE FROM atestados WHERE funcionario_id=?",(employee_id,))
        db.execute("DELETE FROM funcionarios WHERE id=?",(employee_id,))
