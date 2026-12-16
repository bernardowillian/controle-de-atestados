"""Local spreadsheet import: insert only, preserve existing employees/history."""
from collections import Counter
from dataclasses import dataclass
from pathlib import Path
import re
from app.database.connection import connect, next_record_id
from app.services.cadastros import normalize_cpf, clean_name
from app.services.text_rules import normalize_name, normalize_text

UNKNOWN_ROLE = "NAO INFORMADO"
MAX_SHEET_BYTES = 25 * 1024 * 1024
MAX_ROWS = 50000
HEADERS = {
    "NOME": "name", "CPF": "cpf", "UNIDADE": "unit",
    "CARGO": "role", "DESCRICAO CARGO": "role",
    "DESCRICAO DPTO": "department", "MATRICULA": "registration",
}

# Explicit mapping to the operational unit names, not inferred from job title.
# Other departments need an explicit Unidade column, filled by the operator.
DEPARTMENT_UNITS = {
    "COZINHA MATRIZ PATOS": "MATRIZ / COZINHA",
    "ADMINISTRACAO": "MATRIZ / ADMINISTRATIVO",
    "ACOUGUE": "MATRIZ / ACOUGUE",
    "OFICINA": "MATRIZ / OFICINA",
    "AGROCERES": "AGROCERES",
    "SUINCO": "SUINCO",
    "FASA": "FASA",
}

@dataclass(frozen=True)
class SourceRow:
    line: int
    name: str
    cpf: str
    unit: str = ""
    role: str = ""
    registration: str = ""
    department: str = ""

@dataclass(frozen=True)
class WorkbookRows:
    rows: tuple
    has_unit: bool

@dataclass(frozen=True)
class PreviewRow:
    row: SourceRow
    status: str
    reason: str

def _text(value):
    if value is None:
        return ""
    if isinstance(value, bool):
        raise ValueError("Valor lógico inválido.")
    if isinstance(value, (int, float)):
        if value != int(value):
            raise ValueError("Número não inteiro em campo de cadastro.")
        return str(int(value))
    return str(value).strip()

def _cpf_text(value):
    # Excel sometimes stores CPF as an integer and drops leading zeroes.
    if isinstance(value,(int,float)) and not isinstance(value,bool):
        raw=_text(value)
        if raw.isascii() and raw.isdigit() and len(raw)<=11:
            return raw.zfill(11)
    return _text(value)

def _parse_rows(values):
    iterator=iter(values)
    header=None
    for line,raw in enumerate(iterator,1):
        if line>20:
            break
        if any(v is not None and str(v).strip() for v in raw):
            names=[normalize_name(str(v or "")) for v in raw]
            if "NOME" in names and "CPF" in names:
                recognized=[(HEADERS[k],i) for i,k in enumerate(names) if k in HEADERS]
                if len({key for key,_ in recognized})!=len(recognized):
                    raise ValueError("Cabeçalhos repetidos ou equivalentes na planilha.")
                header=dict(recognized)
                first=line
                break
    if header is None:
        raise ValueError("A planilha deve ter as colunas Nome e CPF.")
    rows=[]
    for line,raw in enumerate(iterator,first+1):
        if line>MAX_ROWS+first:
            raise ValueError("Planilha muito extensa. Divida a importação em partes.")
        if not any(v is not None and str(v).strip() for v in raw):
            continue
        def get(key):
            col=header.get(key)
            return raw[col] if col is not None and col<len(raw) else None
        try:
            department=_text(get("department"))
            unit=(_text(get("unit")) if "unit" in header else
                  DEPARTMENT_UNITS.get(normalize_name(department),""))
            row=SourceRow(line,_text(get("name")),_cpf_text(get("cpf")),
                          unit,_text(get("role")),_text(get("registration")),department)
        except (ValueError,OverflowError):
            row=SourceRow(line,"","","","","")
        rows.append(row)
    if not rows:
        raise ValueError("Nenhum funcionário encontrado na planilha.")
    return WorkbookRows(tuple(rows),"unit" in header or "department" in header)

def read_employees(source):
    source=Path(source)
    if source.stat().st_size>MAX_SHEET_BYTES:
        raise ValueError("Planilha maior que 25 MiB. Divida em arquivos menores.")
    suffix=source.suffix.lower()
    if suffix==".xls":
        import xlrd
        try:
            book=xlrd.open_workbook(str(source),on_demand=True)
            try:
                if book.nsheets!=1:
                    raise ValueError("Use uma planilha com apenas uma aba.")
                sheet=book.sheet_by_index(0)
                if sheet.nrows>MAX_ROWS+20 or sheet.ncols>256:
                    raise ValueError("Planilha muito extensa.")
                return _parse_rows(sheet.row_values(i) for i in range(sheet.nrows))
            finally:
                book.release_resources()
        except xlrd.biffh.XLRDError as exc:
            raise ValueError("Não foi possível ler o arquivo XLS.") from exc
    if suffix==".xlsx":
        from openpyxl import load_workbook
        book=load_workbook(source,read_only=True,data_only=True,keep_links=False)
        try:
            if len(book.worksheets)!=1:
                raise ValueError("Use uma planilha com apenas uma aba.")
            sheet=book.worksheets[0]
            if (sheet.max_row or 0)>MAX_ROWS+20 or (sheet.max_column or 0)>256:
                raise ValueError("Planilha muito extensa.")
            return _parse_rows(sheet.iter_rows(values_only=True))
        finally:
            book.close()
    raise ValueError("Selecione um arquivo XLS ou XLSX.")

def _unit_key(name):
    return re.sub(r"\s*/\s*","/",normalize_name(name))

def _catalog(db,table):
    key=_unit_key if table=="unidades" else normalize_name
    result={}
    for r in db.execute(f"SELECT id,nome,ativo,excluido FROM {table}"):
        result.setdefault(key(r["nome"]),[]).append(dict(r))
    return result

def _lookup(catalog,key):
    rows=catalog.get(key,[])
    if len(rows)>1:
        raise ValueError("Cadastro de unidade/cargo ambíguo; revise os nomes existentes.")
    if rows and (not rows[0]["ativo"] or rows[0]["excluido"]):
        raise ValueError("Unidade ou cargo inativo/excluído; revise o cadastro.")
    return rows[0] if rows else None

def _plan(db,workbook,default_unit,allow_unknown_role):
    units,roles=_catalog(db,"unidades"),_catalog(db,"cargos")
    existing={r["cpf"]:dict(r) for r in db.execute("""
        SELECT f.*,u.nome AS unidade,c.nome AS cargo FROM funcionarios f
        JOIN unidades u ON u.id=f.unidade_id JOIN cargos c ON c.id=f.cargo_id
    """)}
    prepared=[]
    for raw in workbook.rows:
        try:
            cpf=normalize_cpf(raw.cpf)
            name=clean_name(raw.name)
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
            row=SourceRow(raw.line,name,cpf,unit,role,normalize_text(raw.registration))
            if len(name)>300 or len(unit)>200 or len(role)>200 or len(row.registration)>100:
                raise ValueError("Campo de cadastro muito longo.")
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
            raise ValueError("Cadastros mudaram desde a prévia. Gere uma nova prévia.")
        catalogs={table:_catalog(db,table) for table in ("unidades","cargos")}
        counters={table:next_record_id(db,table) for table in ("unidades","cargos","funcionarios")}
        def get_catalog(table,name):
            key=_unit_key(name) if table=="unidades" else normalize_name(name)
            current=_lookup(catalogs[table],key)
            if current:
                return current["id"]
            ident=counters[table]
            counters[table]+=1
            db.execute(f"INSERT INTO {table}(id,nome,ativo) VALUES (?,?,1)",(ident,name))
            catalogs[table][key]=[{"id":ident,"nome":name,"ativo":1,"excluido":0}]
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
        return inserted
