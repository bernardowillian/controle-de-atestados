"""Regras e operações dos cadastros, sem dependência da interface.

As funções `*_in` operam dentro de uma transação já aberta (com BEGIN
IMMEDIATE) para que o backend componha autorização, gravação, auditoria e
idempotência atomicamente. As demais abrem a própria transação (uso local).
"""
from app.database.connection import connect, next_record_id
from app.services.errors import ConflictError, NotFoundError, RuleError, check_version
from app.services.rules import catalog_status, clean_name, format_cpf, normalize_cpf, unit_key
from app.services.text_rules import normalize_name, normalize_text

TABLES = {"unidades", "cargos"}
def list_catalog(path, table):
    if table not in TABLES:
        raise ValueError("Cadastro inválido.")
    with connect(path) as db:
        return [dict(r) for r in db.execute(f"SELECT * FROM {table} ORDER BY nome COLLATE NOCASE")]

def save_catalog(path, table, name, active=True, item_id=None):
    if table not in TABLES:
        raise ValueError("Cadastro inválido.")
    with connect(path) as db:
        db.execute("BEGIN IMMEDIATE")
        return save_catalog_in(db, table, name, active, item_id)

def save_catalog_in(db, table, name, active=True, item_id=None, *, version=None):
    if table not in TABLES:
        raise ValueError("Cadastro inválido.")
    name = clean_name(name)
    rows = db.execute(f"SELECT id, nome, excluido, versao FROM {table}").fetchall()
    current = next((r for r in rows if r["id"] == item_id), None)
    if item_id is not None:
        if current is None:
            raise NotFoundError("Cadastro não encontrado.")
        if current["excluido"]:
            raise ConflictError("Cadastro excluído não pode ser editado.", code="registro_excluido")
        check_version(current, version)
    others = [r for r in rows if r["id"] != item_id]
    if any(normalize_name(r["nome"]) == name for r in others):
        raise ConflictError("Já existe um cadastro com esse nome.", code="nome_duplicado")
    # Unidades equivalentes já gravadas continuam editáveis (para inativar ou renomear);
    # só é recusado criar uma nova equivalência.
    if table == "unidades" and (current is None or unit_key(current["nome"]) != unit_key(name)):
        same = next((r for r in others if unit_key(r["nome"]) == unit_key(name)), None)
        if same is not None:
            raise ConflictError(f'Já existe uma unidade equivalente: "{same["nome"]}".', code="nome_duplicado")
    if item_id is None:
        return db.execute(f"INSERT INTO {table}(id,nome,ativo) VALUES (?,?,?)", (next_record_id(db,table),name,int(active))).lastrowid
    if not active:
        fk = "unidade_id" if table == "unidades" else "cargo_id"
        if db.execute(f"SELECT 1 FROM funcionarios WHERE {fk}=? AND ativo=1 LIMIT 1", (item_id,)).fetchone():
            raise ConflictError("Transfira ou inative os funcionários ativos vinculados antes de inativar este cadastro.",
                                code="registro_em_uso")
    db.execute(f"UPDATE {table} SET nome=?, ativo=?, versao=versao+1 WHERE id=?", (name, int(active), item_id))
    return item_id

def list_employees(path):
    with connect(path) as db:
        return list_employees_in(db)

def list_employees_in(db):
    return [dict(r) for r in db.execute("""
        SELECT f.*, u.nome AS unidade, c.nome AS cargo, u.excluido AS unidade_excluida, c.excluido AS cargo_excluido
        FROM funcionarios f JOIN unidades u ON u.id=f.unidade_id
        JOIN cargos c ON c.id=f.cargo_id ORDER BY f.nome COLLATE NOCASE
    """)]

def save_employee(path, name, cpf, unit_id, role_id, registration="", active=True, employee_id=None):
    with connect(path) as db:
        db.execute("BEGIN IMMEDIATE")
        return save_employee_in(db, name, cpf, unit_id, role_id, registration, active, employee_id)

def save_employee_in(db, name, cpf, unit_id, role_id, registration="", active=True, employee_id=None, *, version=None):
    name = clean_name(name)
    cpf = normalize_cpf(cpf)
    registration = normalize_text(registration) or None
    old = None
    if employee_id is not None:
        old = db.execute("SELECT * FROM funcionarios WHERE id=?", (employee_id,)).fetchone()
        if old is None:
            raise NotFoundError("Funcionário não encontrado.")
        check_version(old, version)
    for table, fk, selected in (("unidades", "unidade_id", unit_id), ("cargos", "cargo_id", role_id)):
        row = db.execute(f"SELECT ativo,excluido FROM {table} WHERE id=?", (selected,)).fetchone()
        unchanged = old is not None and old[fk] == selected
        if row is None or (row["excluido"] and not unchanged) or (not row["excluido"] and not row["ativo"] and (active or not unchanged)):
            raise RuleError("Selecione uma unidade e um cargo ativos.", code="referencia_invalida")
    duplicate = db.execute("SELECT id FROM funcionarios WHERE cpf=?", (cpf,)).fetchone()
    if duplicate and duplicate["id"] != employee_id:
        raise ConflictError("CPF já cadastrado.", code="cpf_duplicado")
    values = (name, cpf, registration, unit_id, role_id, int(active))
    if employee_id is None:
        return db.execute("""INSERT INTO funcionarios(id,nome,cpf,matricula,unidade_id,cargo_id,ativo)
                             VALUES (?,?,?,?,?,?,?)""", (next_record_id(db,"funcionarios"),*values)).lastrowid
    db.execute("""UPDATE funcionarios SET nome=?,cpf=?,matricula=?,unidade_id=?,cargo_id=?,ativo=?,versao=versao+1
                  WHERE id=?""", (*values, employee_id))
    return employee_id


def delete_catalog(path,table,item_id):
    if table not in TABLES:
        raise ValueError("Cadastro inválido.")
    with connect(path) as db:
        db.execute("BEGIN IMMEDIATE")
        return delete_catalog_in(db,table,item_id)

def delete_catalog_in(db,table,item_id,*,version=None):
    if table not in TABLES:
        raise ValueError("Cadastro inválido.")
    fk,historical=("unidade_id","unidade_historica") if table=="unidades" else ("cargo_id","cargo_historico")
    row=db.execute(f"SELECT * FROM {table} WHERE id=?",(item_id,)).fetchone()
    if not row or row["excluido"]:
        raise NotFoundError("Cadastro não encontrado ou já excluído.")
    check_version(row,version)
    linked=db.execute(f"SELECT 1 FROM funcionarios WHERE {fk}=? LIMIT 1",(item_id,)).fetchone()
    key=unit_key if table=="unidades" else normalize_name
    historical_match=any(key(r[0] or "")==key(row["nome"])
                         for r in db.execute(f"SELECT DISTINCT {historical} FROM atestados"))
    if linked or historical_match:
        db.execute(f"UPDATE {table} SET ativo=0,excluido=1,versao=versao+1 WHERE id=?",(item_id,))
        db.execute("INSERT INTO auditoria(ator,acao,entidade,registro_id) VALUES (audit_actor(),'exclusao_logica',?,?)",(table,item_id))
        return "retained"
    db.execute(f"DELETE FROM {table} WHERE id=?",(item_id,))
    return "deleted"

def employee_dependencies(path,employee_id):
    with connect(path) as db:
        return employee_dependencies_in(db,employee_id)

def employee_dependencies_in(db,employee_id):
    if not db.execute("SELECT 1 FROM funcionarios WHERE id=?",(employee_id,)).fetchone():
        raise NotFoundError("Funcionário não encontrado.")
    return {
        "atestados":db.execute("SELECT count(*) FROM atestados WHERE funcionario_id=?",(employee_id,)).fetchone()[0],
        "cats":db.execute("SELECT count(*) FROM cats WHERE atestado_id IN (SELECT id FROM atestados WHERE funcionario_id=?)",(employee_id,)).fetchone()[0],
        "anexos":db.execute("""SELECT
            (SELECT count(*) FROM anexos WHERE atestado_id IN (SELECT id FROM atestados WHERE funcionario_id=?))+
            (SELECT count(*) FROM cat_anexos WHERE cat_id IN (SELECT c.id FROM cats c JOIN atestados a ON a.id=c.atestado_id WHERE a.funcionario_id=?))""",(employee_id,employee_id)).fetchone()[0]
    }

def delete_employee_without_history_in(db,employee_id,*,version=None):
    """Regra da v2: nunca excluir em cascata; com vínculos, o caminho é inativar."""
    row=db.execute("SELECT versao FROM funcionarios WHERE id=?",(employee_id,)).fetchone()
    if not row:
        raise NotFoundError("Funcionário não encontrado.")
    check_version(row,version)
    dependencies=employee_dependencies_in(db,employee_id)
    if any(dependencies.values()):
        raise ConflictError("Funcionário possui histórico e não pode ser excluído. Inative o cadastro.",
                            code="possui_dependencias",details={"dependencias":dependencies})
    db.execute("DELETE FROM funcionarios WHERE id=?",(employee_id,))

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
