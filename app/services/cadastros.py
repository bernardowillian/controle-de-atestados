"""Regras e operações dos cadastros locais, sem dependência da interface."""
import re
import sqlite3
from app.database.connection import connect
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
        rows = db.execute(f"SELECT id, nome FROM {table}").fetchall()
        if any(r["id"] != item_id and normalize_name(r["nome"]) == name for r in rows):
            raise ValueError("Já existe um cadastro com esse nome.")
        if item_id is None:
            return db.execute(f"INSERT INTO {table}(nome, ativo) VALUES (?,?)", (name, int(active))).lastrowid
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
            SELECT f.*, u.nome AS unidade, c.nome AS cargo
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
            row = db.execute(f"SELECT ativo FROM {table} WHERE id=?", (selected,)).fetchone()
            if row is None or (not row["ativo"] and (active or old is None or old[fk] != selected)):
                raise ValueError("Selecione uma unidade e um cargo ativos.")
        duplicate = db.execute("SELECT id FROM funcionarios WHERE cpf=?", (cpf,)).fetchone()
        if duplicate and duplicate["id"] != employee_id:
            raise ValueError("CPF já cadastrado.")
        values = (name, cpf, registration, unit_id, role_id, int(active))
        if employee_id is None:
            return db.execute("""INSERT INTO funcionarios(nome,cpf,matricula,unidade_id,cargo_id,ativo)
                                 VALUES (?,?,?,?,?,?)""", values).lastrowid
        db.execute("""UPDATE funcionarios SET nome=?,cpf=?,matricula=?,unidade_id=?,cargo_id=?,ativo=?
                      WHERE id=?""", (*values, employee_id))
        return employee_id
