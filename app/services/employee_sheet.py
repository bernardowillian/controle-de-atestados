"""Leitura local de planilhas XLS/XLSX. Puro: não acessa banco de dados.

No cliente v2 a planilha é interpretada aqui e somente as linhas normalizadas
são enviadas ao servidor, que revalida tudo.
"""
from dataclasses import dataclass
from pathlib import Path
from app.services.text_rules import normalize_name

UNKNOWN_ROLE = "NAO INFORMADO"
MAX_SHEET_BYTES = 25 * 1024 * 1024
MAX_ROWS = 50000
MAX_IMPORT_ROWS = 5000  # Limite por lote aceito pela API.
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
    error: str = ""

@dataclass(frozen=True)
class WorkbookRows:
    rows: tuple
    has_unit: bool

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
        problems=[]
        def read(key,label,convert=_text):
            try:
                return convert(get(key))
            except (ValueError,OverflowError) as exc:
                problems.append(f"{label}: {str(exc) or 'valor inválido'}")
                return ""
        department=read("department","Departamento")
        unit=(read("unit","Unidade") if "unit" in header else
              DEPARTMENT_UNITS.get(normalize_name(department),""))
        row=SourceRow(line,read("name","Nome"),read("cpf","CPF",_cpf_text),unit,
                      read("role","Cargo"),read("registration","Matrícula"),department,
                      " ".join(problems))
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
