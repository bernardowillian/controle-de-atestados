"""Plano e aplicação da importação: somente insere, preservando cadastros e histórico."""
from collections import Counter
from dataclasses import dataclass, field
from app.database.connection import connect, next_record_id
from app.services.employee_sheet import (  # noqa: F401 - reexportados
    DEPARTMENT_UNITS, HEADERS, MAX_ROWS, MAX_SHEET_BYTES, UNKNOWN_ROLE,
    SourceRow, WorkbookRows, _cpf_text, _parse_rows, _text, read_employees)
from app.services.errors import ConflictError
from app.services.rules import normalize_cpf, clean_name, unit_key as _unit_key
from app.services.text_rules import normalize_name, normalize_text

@dataclass(frozen=True)
class PreviewRow:
    row: SourceRow
    status: str
    reason: str
    missing_unit: str = ""
    missing_role: str = ""

@dataclass(frozen=True)
class Resolutions:
    """Decisões explícitas do operador para unidades e cargos inexistentes."""
    create_units: frozenset = field(default_factory=frozenset)
    create_roles: frozenset = field(default_factory=frozenset)
    map_units: dict = field(default_factory=dict)
    map_roles: dict = field(default_factory=dict)

    @classmethod
    def build(cls, create_units=(), create_roles=(), map_units=None, map_roles=None):
        return cls(frozenset(_unit_key(n) for n in create_units),
                   frozenset(normalize_name(n) for n in create_roles),
                   {_unit_key(k): normalize_name(v) for k, v in (map_units or {}).items()},
                   {normalize_name(k): normalize_name(v) for k, v in (map_roles or {}).items()})

def _catalog(db,table):
    key=_unit_key if table=="unidades" else normalize_name
    result={}
    for r in db.execute(f"SELECT id,nome,ativo,excluido FROM {table}"):
        result.setdefault(key(r["nome"]),[]).append(dict(r))
    return result

def _lookup(catalog,key):
    rows=catalog.get(key,[])
    usable=[r for r in rows if r["ativo"] and not r["excluido"]]
    if len(usable)>1:
        names=", ".join(f'"{r["nome"]}"' for r in usable)
        raise ValueError(f"Há cadastros equivalentes ({names}). Nada foi unificado: transfira os "
                         "funcionários e inative ou renomeie um deles.")
    if rows and not usable:
        raise ValueError("Unidade ou cargo inativo/excluído; revise o cadastro.")
    return usable[0] if usable else None

def _identity(raw):
    """CPF e nome da linha; todos os problemas são informados de uma vez, sem repetir o CPF."""
    if raw.error:
        raise ValueError(raw.error)
    problems,cpf,name=[],"",""
    if not raw.name.strip():
        problems.append("Nome não informado.")
    else:
        name=clean_name(raw.name)
    if not raw.cpf.strip():
        problems.append("CPF não informado.")
    else:
        try:
            cpf=normalize_cpf(raw.cpf)
        except ValueError as exc:
            problems.append(str(exc))
    if problems:
        raise ValueError(" ".join(problems))
    return cpf,name

def _plan(db,workbook,default_unit,allow_unknown_role,resolutions=None):
    units,roles=_catalog(db,"unidades"),_catalog(db,"cargos")
    existing={r["cpf"]:dict(r) for r in db.execute("""
        SELECT f.*,u.nome AS unidade,c.nome AS cargo FROM funcionarios f
        JOIN unidades u ON u.id=f.unidade_id JOIN cargos c ON c.id=f.cargo_id
    """)}
    prepared=[]
    for raw in workbook.rows:
        try:
            cpf,name=_identity(raw)
            # A mixed-unit spreadsheet never uses a fallback for a missing unit.
            selected_unit=raw.unit if workbook.has_unit else default_unit
            if not selected_unit.strip():
                reason=("Departamento sem unidade confirmada: "+raw.department+
                        ". Informe a coluna Unidade.") if raw.department else "Informe a unidade."
                raise ValueError(reason)
            unit=clean_name(selected_unit)
            role=normalize_name(raw.role)
            if not role and not allow_unknown_role:
                raise ValueError("Cargo ausente; informe na planilha ou autorize NAO INFORMADO.")
            role=role or UNKNOWN_ROLE
            if resolutions is not None:
                unit=resolutions.map_units.get(_unit_key(unit),unit)
                role=resolutions.map_roles.get(role,role)
            row=SourceRow(raw.line,name,cpf,unit,role,normalize_text(raw.registration))
            long=[label for label,value,limit in (("Nome",name,300),("Unidade",unit,200),
                  ("Cargo",role,200),("Matrícula",row.registration,100)) if len(value)>limit]
            if long:
                raise ValueError("Texto longo demais em: "+", ".join(long)+".")
            prepared.append(PreviewRow(row,"candidate",""))
        except ValueError as exc:
            prepared.append(PreviewRow(raw,"invalid",str(exc)))
    # Conflicting repeated CPFs are excluded entirely, even if they differ only
    # in the indicated unit. Identical repeats are imported just once.
    groups={}
    for item in prepared:
        if item.status=="candidate":
            r=item.row
            groups.setdefault(r.cpf,set()).add((r.name,_unit_key(r.unit),r.role,r.registration))
    seen=set()
    plan=[]
    for item in prepared:
        r=item.row
        if item.status!="candidate":
            plan.append(item)
            continue
        if len(groups[r.cpf])>1:
            plan.append(PreviewRow(r,"conflict","CPF repetido com dados diferentes na planilha."))
            continue
        if r.cpf in seen:
            plan.append(PreviewRow(r,"duplicate","CPF repetido na planilha."))
            continue
        seen.add(r.cpf)
        old=existing.get(r.cpf)
        if old:
            same=(normalize_name(old["nome"])==r.name and
                  _unit_key(old["unidade"])==_unit_key(r.unit) and
                  (r.role==UNKNOWN_ROLE or normalize_name(old["cargo"])==r.role) and
                  (not r.registration or normalize_text(old["matricula"] or "")==r.registration)
                  and bool(old["ativo"]))
            plan.append(PreviewRow(r,"existing" if same else "conflict",
                                   "Cadastro existente preservado." if same else "CPF já existe com dados/situação diferentes; cadastro preservado."))
            continue
        try:
            u=_lookup(units,_unit_key(r.unit))
            c=_lookup(roles,normalize_name(r.role))
            if resolutions is not None:
                missing_unit=r.unit if not u and _unit_key(r.unit) not in resolutions.create_units else ""
                missing_role=r.role if (not c and r.role!=UNKNOWN_ROLE
                                        and normalize_name(r.role) not in resolutions.create_roles) else ""
                if missing_unit or missing_role:
                    reason=" ".join(t for t in (
                        f"Unidade inexistente: {missing_unit}." if missing_unit else "",
                        f"Cargo inexistente: {missing_role}." if missing_role else "") if t)
                    plan.append(PreviewRow(r,"pending",reason,missing_unit,missing_role))
                    continue
            if u or c:
                r=SourceRow(r.line,r.name,r.cpf,u["nome"] if u else r.unit,c["nome"] if c else r.role,r.registration)
            plan.append(PreviewRow(r,"new","Novo funcionário."))
        except ValueError as exc:
            plan.append(PreviewRow(r,"conflict",str(exc)))
    return tuple(plan)

def preview_import(path,workbook,default_unit="",allow_unknown_role=False):
    with connect(path) as db:
        return _plan(db,workbook,default_unit,allow_unknown_role)

def import_counts(plan):
    return dict(Counter(item.status for item in plan))

def apply_import(path,workbook,expected,default_unit="",allow_unknown_role=False):
    """Recheck the exact preview under an exclusive write transaction."""
    with connect(path) as db:
        db.execute("BEGIN IMMEDIATE")
        plan=_plan(db,workbook,default_unit,allow_unknown_role)
        if tuple(expected)!=plan:
            raise ConflictError("Cadastros mudaram desde a prévia. Gere uma nova prévia.",code="previa_desatualizada")
        return apply_plan_in(db,plan)[0]

def apply_plan_in(db,plan):
    """Grava os itens "new" na transação corrente: (funcionários, unidades, cargos)."""
    catalogs={table:_catalog(db,table) for table in ("unidades","cargos")}
    counters={table:next_record_id(db,table) for table in ("unidades","cargos","funcionarios")}
    created={"unidades":0,"cargos":0}
    def get_catalog(table,name):
        key=_unit_key(name) if table=="unidades" else normalize_name(name)
        current=_lookup(catalogs[table],key)
        if current:
            return current["id"]
        ident=counters[table]
        counters[table]+=1
        db.execute(f"INSERT INTO {table}(id,nome,ativo) VALUES (?,?,1)",(ident,name))
        catalogs[table][key]=[{"id":ident,"nome":name,"ativo":1,"excluido":0}]
        created[table]+=1
        return ident
    inserted=0
    for item in plan:
        if item.status!="new":
            continue
        r=item.row
        unit=get_catalog("unidades",r.unit)
        role=get_catalog("cargos",r.role)
        ident=counters["funcionarios"]
        counters["funcionarios"]+=1
        db.execute("""INSERT INTO funcionarios(id,nome,cpf,matricula,unidade_id,cargo_id,ativo)
                      VALUES (?,?,?,?,?,?,1)""",(ident,r.name,r.cpf,r.registration or None,unit,role))
        inserted+=1
    if inserted:
        db.execute("INSERT INTO auditoria(ator,acao,entidade) VALUES (audit_actor(),'importacao_funcionarios','funcionarios')")
    return inserted,created["unidades"],created["cargos"]
