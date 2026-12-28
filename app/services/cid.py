"""Local CID-10 dictionary from the official DATASUS V2008 CSV archive."""
import csv
import io
import re
import zipfile
from pathlib import Path
from app.database.connection import connect
from app.services.errors import ConflictError, RuleError
from app.services.text_rules import normalize_text, search_key

SOURCE_URL = "https://www2.datasus.gov.br/cid10/V2008/downloads/CID10CSV.zip"
ALTERNATIVE_URL = "https://www.wandersonepidemiologista.com/en/cid10"
MAX_ARCHIVE = 8 * 1024 * 1024
MAX_CSV = 16 * 1024 * 1024

def format_code(value):
    raw = normalize_text(value)
    if not re.fullmatch(r"[A-Z][0-9]{2}(?:\.?[0-9])?",raw):
        raise ValueError("Informe um código CID-10 válido (ex.: A00 ou A00.0).")
    raw=raw.replace(".","")
    return raw[:3]+("."+raw[3:] if len(raw)==4 else "")

def _parse(raw, key):
    try:
        text = raw.decode("utf-8-sig")
    except UnicodeDecodeError:
        text = raw.decode("latin-1")
    reader = csv.DictReader(io.StringIO(text),delimiter=";")
    if not reader.fieldnames:
        raise ValueError("Tabela CID sem cabeçalho.")
    fields = {search_key(k):k for k in reader.fieldnames}
    if key not in fields or "DESCRICAO" not in fields:
        raise ValueError("Cabeçalho da tabela DATASUS incompatível.")
    result = {}
    for row in reader:
        raw_code=(row.get(fields[key]) or "").strip()
        if not raw_code:
            continue
        code = format_code(raw_code)
        description = normalize_text(row.get(fields["DESCRICAO"]) or "")
        if not description and "DESCRABREV" in fields:
            description=normalize_text(row.get(fields["DESCRABREV"]) or "")
        if not description:
            continue  # Do not fabricate a description absent from the source.
        if len(description)>1000:
            raise ValueError("Descrição CID inválida.")
        result[code]=description
    return result

def read_archive(source):
    source = Path(source)
    if source.stat().st_size>MAX_ARCHIVE:
        raise ValueError("Arquivo CID excede o limite de 8 MiB.")
    result = {}
    try:
        with zipfile.ZipFile(source) as archive:
            for name,key in (("CID-10-CATEGORIAS.CSV","CAT"),("CID-10-SUBCATEGORIAS.CSV","SUBCAT")):
                matches=[i for i in archive.infolist() if Path(i.filename.replace("\\","/")).name.upper()==name]
                if len(matches)!=1 or matches[0].file_size>MAX_CSV:
                    raise ValueError("ZIP deve conter as tabelas oficiais de categorias e subcategorias.")
                with archive.open(matches[0]) as stream:
                    raw=stream.read(MAX_CSV+1)
                if len(raw)>MAX_CSV:
                    raise ValueError("Tabela CID muito grande.")
                result.update(_parse(raw,key))
    except (zipfile.BadZipFile,KeyError,UnicodeError,csv.Error,TypeError) as exc:
        raise ValueError("Arquivo CID10CSV.zip inválido.") from exc
    if len(result)<10000:
        raise ValueError("Tabela CID incompleta. Utilize o ZIP completo do DATASUS.")
    return result

def import_catalog(path,source):
    rows=read_archive(source)
    with connect(path) as db:
        db.execute("BEGIN IMMEDIATE")
        db.executemany("""INSERT INTO cid_catalogo(codigo,descricao,origem) VALUES (?,?,'importado')
            ON CONFLICT(codigo) DO UPDATE SET descricao=excluded.descricao,origem='importado'
            WHERE cid_catalogo.origem='importado'""",rows.items())
        db.execute("INSERT INTO auditoria(ator,acao,entidade) VALUES (audit_actor(),'cid_importado','cid_catalogo')")
    return len(rows)

def manual_code(value):
    """Recognize CID-10 format and basic CID-11 stem syntax; not clinical validation."""
    raw=normalize_text(value)
    try:
        return format_code(raw)
    except ValueError:
        if re.fullmatch(r"[0-9A-Z][A-Z][0-9][0-9A-Z](?:\.[0-9A-Z]{1,2})?",raw):
            return raw
        raise RuleError("Informe o código CID-10 ou CID-11 como consta no documento.") from None

def save_manual_cid(path,code,description):
    with connect(path) as db:
        db.execute("BEGIN IMMEDIATE")
        return save_manual_cid_in(db,code,description)

def save_manual_cid_in(db,code,description):
    code=manual_code(code)
    description=normalize_text(description)
    if not description or len(description)>1000:
        raise RuleError("Informe uma descrição de até 1000 caracteres, conferida na fonte.")
    if db.execute("SELECT 1 FROM cid_catalogo WHERE codigo=?",(code,)).fetchone():
        raise ConflictError("Código já cadastrado. Pesquise e selecione o existente.",code="codigo_duplicado")
    db.execute("INSERT INTO cid_catalogo(codigo,descricao,origem) VALUES (?,?,'manual')",(code,description))
    db.execute("INSERT INTO auditoria(ator,acao,entidade) VALUES (audit_actor(),'cid_manual','cid_catalogo')")
    return code

def catalog_count(path):
    with connect(path) as db:
        return db.execute("SELECT count(*) FROM cid_catalogo").fetchone()[0]

def search_cid(path,query="",limit=200,*,origin=""):
    with connect(path) as db:
        return search_cid_in(db,query,limit,origin=origin)

def search_cid_in(db,query="",limit=200,*,origin=""):
    if origin not in ("","importado","manual"):
        raise RuleError("Origem inválida.")
    q=search_key(query)
    terms=q.split()
    code=q.replace(".","")
    # Catalog descriptions are normalized on import/manual registration.
    # Filter in SQLite, returning only the requested rows.
    if len(terms)>100 or limit<0:
        rows=db.execute("SELECT codigo,descricao,origem FROM cid_catalogo ORDER BY codigo").fetchall()
        matches=[dict(r) for r in rows if (not origin or r["origem"]==origin) and
                 (not q or r["codigo"].replace(".","").startswith(code) or
                  all(t in search_key(r["descricao"]) for t in terms))]
        matches.sort(key=lambda r:(r["codigo"].replace(".","")!=code,
                                   not r["codigo"].replace(".","").startswith(code),r["codigo"]))
        return matches[:limit],len(matches)
    conditions=[]
    params=[]
    if origin:
        conditions.append("origem=?")
        params.append(origin)
    if q:
        conditions.append("(instr(replace(codigo,'.',''),?)=1 OR ("+
                          " AND ".join("instr(descricao,?)>0" for _ in terms)+"))")
        params.extend([code,*terms])
    where=" WHERE "+" AND ".join(conditions) if conditions else ""
    total=db.execute("SELECT count(*) FROM cid_catalogo"+where,params).fetchone()[0]
    rows=db.execute("SELECT codigo,descricao,origem FROM cid_catalogo"+where+
                    " ORDER BY (replace(codigo,'.','')!=?), (instr(replace(codigo,'.',''),?)!=1),codigo LIMIT ?",
                    [*params,code,code,limit]).fetchall()
    return [dict(r) for r in rows],total
