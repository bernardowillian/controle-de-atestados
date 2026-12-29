"""Local CID-10 dictionary from the official DATASUS V2008 CSV archive."""
import csv
import hashlib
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

TABLES = (("CID-10-CATEGORIAS.CSV", "CAT"), ("CID-10-SUBCATEGORIAS.CSV", "SUBCAT"))
MIN_CODES = 10000
SAMPLE = 100


def analyze_archive(data: bytes) -> dict:
    """Lê o ZIP sem interromper na primeira linha ruim, para a prévia informar todas."""
    if len(data) > MAX_ARCHIVE:
        raise RuleError("Arquivo CID excede o limite de 8 MiB.")
    rows, origins, invalid, duplicates = {}, {}, [], []
    total = 0
    try:
        with zipfile.ZipFile(io.BytesIO(data)) as archive:
            for name, key in TABLES:
                matches = [i for i in archive.infolist()
                           if Path(i.filename.replace("\\", "/")).name.upper() == name]
                if len(matches) != 1 or matches[0].file_size > MAX_CSV:
                    raise RuleError("ZIP deve conter as tabelas CID-10-CATEGORIAS.CSV e "
                                    "CID-10-SUBCATEGORIAS.CSV.")
                with archive.open(matches[0]) as stream:
                    raw = stream.read(MAX_CSV + 1)
                if len(raw) > MAX_CSV:
                    raise RuleError("Tabela CID muito grande.")
                try:
                    text = raw.decode("utf-8-sig")
                    encoding = "UTF-8"
                except UnicodeDecodeError:
                    text = raw.decode("latin-1")
                    encoding = "ISO-8859-1"
                reader = csv.DictReader(io.StringIO(text), delimiter=";")
                fields = {search_key(k): k for k in reader.fieldnames or ()}
                if key not in fields or "DESCRICAO" not in fields:
                    raise RuleError("Cabeçalho da tabela DATASUS incompatível em " + name + ".")
                for line, row in enumerate(reader, start=2):
                    total += 1
                    raw_code = (row.get(fields[key]) or "").strip()
                    description = normalize_text(row.get(fields["DESCRICAO"]) or "")
                    if not description and "DESCRABREV" in fields:
                        description = normalize_text(row.get(fields["DESCRABREV"]) or "")
                    reason = ""
                    try:
                        code = format_code(raw_code)
                    except ValueError:
                        reason = "código inválido"
                    else:
                        if not description:
                            reason = "sem descrição"
                        elif len(description) > 1000:
                            reason = "descrição muito longa"
                        elif code in rows:
                            duplicates.append({"codigo": code, "arquivo": name, "linha": line,
                                               "descricao": description})
                            continue
                    if reason:
                        invalid.append({"arquivo": name, "linha": line, "motivo": reason,
                                        "codigo": raw_code[:40], "descricao": description[:1000]})
                    else:
                        rows[code] = description
                        origins[code] = (name, line)
    except (zipfile.BadZipFile, KeyError, csv.Error, TypeError, NotImplementedError,
            RuntimeError) as exc:
        if isinstance(exc, RuleError):
            raise
        raise RuleError("Arquivo CID10CSV.zip inválido.") from exc
    if len(rows) < MIN_CODES:
        raise RuleError("Tabela CID incompleta. Utilize o ZIP completo do DATASUS.")
    return {"linhas": total, "validos": rows, "origens": origins, "invalidos": invalid,
            "duplicados": duplicates,
            "codificacao": encoding, "sha256": hashlib.sha256(data).hexdigest()}


def plan_import_in(db, analysis: dict) -> dict:
    """Compara o arquivo com o catálogo atual, sem gravar. A assinatura cobre os dois."""
    current = {r["codigo"]: (r["descricao"], r["origem"]) for r in
               db.execute("SELECT codigo,descricao,origem FROM cid_catalogo ORDER BY codigo")}
    new, changed, manual, same = [], [], [], []
    for code, description in analysis["validos"].items():
        found = current.get(code)
        if found is None:
            new.append(code)
        elif found[1] == "manual":
            manual.append({"codigo": code, "atual": found[0], "arquivo": description})
        elif found[0] != description:
            changed.append({"codigo": code, "atual": found[0], "arquivo": description})
        else:
            same.append(code)
    digest = hashlib.sha256(analysis["sha256"].encode())
    for code, (description, origin) in current.items():
        digest.update(f"{code}\x1f{description}\x1f{origin}\x1e".encode())
    absent = [code for code, (_, origin) in current.items()
              if origin == "importado" and code not in analysis["validos"]]
    return {"new": new, "changed": changed, "manual": manual, "same": same, "absent": absent,
            "current": current, "assinatura": digest.hexdigest()}


def preview_records(analysis: dict, plan: dict) -> list:
    """Todos os registros classificados, em linhas compactas e ordenadas por código.

    [situação, código, descrição no arquivo, descrição no catálogo, tabela, linha, detalhe]
    """
    current, origins = plan["current"], analysis["origens"]
    situations = dict.fromkeys(plan["new"], "novo")
    situations.update(dict.fromkeys(plan["same"], "existente"))
    situations.update((item["codigo"], "divergente") for item in plan["changed"])
    situations.update((item["codigo"], "manual") for item in plan["manual"])
    records = [[situations[code], code, description, current.get(code, ("",))[0],
                *origins[code], ""] for code, description in analysis["validos"].items()]
    for item in analysis["duplicados"]:
        code = item["codigo"]
        table, line = origins[code]
        detail = f"Vale a linha {'sub.' if 'SUBCATEGORIAS' in table else 'cat.'} {line}"
        if item["descricao"] != analysis["validos"][code]:
            detail += ", com outra descrição"
        records.append(["duplicado", code, item["descricao"], current.get(code, ("",))[0],
                        item["arquivo"], item["linha"], detail])
    records += [["ausente", code, "", current[code][0], "", 0, ""] for code in plan["absent"]]
    records.sort(key=lambda r: (r[1], r[0] == "duplicado", r[5]))
    records += [["invalido", item["codigo"], item["descricao"], "", item["arquivo"],
                 item["linha"], item["motivo"]] for item in analysis["invalidos"]]
    return records


def summary(analysis: dict, plan: dict) -> dict:
    return {
        "linhas": analysis["linhas"], "validos": len(analysis["validos"]),
        "invalidos": len(analysis["invalidos"]), "duplicados": len(analysis["duplicados"]),
        "novos": len(plan["new"]), "existentes": len(plan["same"]) + len(plan["changed"]) + len(plan["manual"]),
        "divergentes": len(plan["changed"]), "conflitos_manuais": len(plan["manual"]),
        "ausentes_no_arquivo": len(plan["absent"]), "codificacao": analysis["codificacao"],
        "exemplos_invalidos": analysis["invalidos"][:SAMPLE],
        "exemplos_divergentes": plan["changed"][:SAMPLE],
        "exemplos_manuais": plan["manual"][:SAMPLE],
        "assinatura": plan["assinatura"],
    }


def apply_import_in(db, analysis: dict, plan: dict, *, filename: str, source: str = "",
                    version: str = "") -> dict:
    """Códigos manuais, ausentes do arquivo e descrições já vinculadas a atestados ficam intactos."""
    valid = analysis["validos"]
    db.executemany("INSERT INTO cid_catalogo(codigo,descricao,origem) VALUES (?,?,'importado')",
                   ((code, valid[code]) for code in plan["new"]))
    db.executemany("UPDATE cid_catalogo SET descricao=? WHERE codigo=? AND origem='importado'",
                   ((item["arquivo"], item["codigo"]) for item in plan["changed"]))
    db.execute("""INSERT INTO cid_importacoes(ator,arquivo,sha256,fonte,versao,total,novos,atualizados)
        VALUES (audit_actor(),?,?,?,?,?,?,?)""", (filename, analysis["sha256"], source.strip(),
                                                  version.strip(), len(valid), len(plan["new"]),
                                                  len(plan["changed"])))
    db.execute("INSERT INTO auditoria(ator,acao,entidade) VALUES (audit_actor(),'cid_importado','cid_catalogo')")
    return {"total": len(valid), "novos": len(plan["new"]), "atualizados": len(plan["changed"]),
            "manuais_preservados": len(plan["manual"]), "invalidos": len(analysis["invalidos"]),
            "duplicados": len(analysis["duplicados"])}


def catalog_status_in(db) -> dict:
    counts = dict(db.execute("SELECT origem,count(*) FROM cid_catalogo GROUP BY origem").fetchall())
    last = db.execute("""SELECT criado_em,arquivo,sha256,fonte,versao,total,novos,atualizados
        FROM cid_importacoes ORDER BY id DESC LIMIT 1""").fetchone()
    return {"importados": counts.get("importado", 0), "manuais": counts.get("manual", 0),
            "ultima_importacao": dict(last) if last else None}


def import_catalog(path,source):
    """Carga pela administração técnica (linha de comando)."""
    rows=read_archive(source)
    with connect(path) as db:
        db.execute("BEGIN IMMEDIATE")
        analysis = {"validos": rows, "invalidos": [], "duplicados": [],
                    "sha256": hashlib.sha256(Path(source).read_bytes()).hexdigest()}
        apply_import_in(db, analysis, plan_import_in(db, analysis), filename=Path(source).name)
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
