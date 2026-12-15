"""Controle interno de CAT; não transmite comunicações oficiais."""
from datetime import date
import re
import unicodedata
from app.database.connection import connect, next_record_id
from app.services.text_rules import normalize_text
from app.services.atestados import format_date, MOTIVOS
from app.services.cadastros import format_cpf

TIPOS_CAT = {"inicial":"Inicial", "reabertura":"Reabertura", "obito":"Comunicação de óbito"}
STATUS_CAT = {"pendente":"Pendente", "emitida":"Emitida"}
MOTIVOS_CAT = {"acidente_tipico", "acidente_trajeto", "doenca_ocupacional"}

def cat_record_label(record):
    return f'#{record["id"]} | {record["nome"]} | {format_date(record["inicio"])} | {MOTIVOS[record["motivo"]]}'

def matching_cat_records(records, query):
    def normalized(value):
        return "".join(c for c in unicodedata.normalize("NFKD",value.casefold())
                       if not unicodedata.combining(c))
    q = " ".join(normalized(query).split())
    eligible = list(records)
    if not q:
        return eligible
    if re.fullmatch(r"#[0-9]+",q):
        return [r for r in eligible if str(r["id"])==q[1:]]
    if re.fullmatch(r"[0-9.\-\s]+",q):
        digits = re.sub(r"[^0-9]","",q)
        if not digits:
            return []
        return [r for r in eligible if digits in r["cpf"] or q == str(r["id"])]
    return [r for r in eligible if q in normalized(
        cat_record_label(r)+" "+r["cpf"]+" "+format_cpf(r["cpf"])+" "+
        r["unidade_historica"]+" "+r["cargo_historico"])]

def list_cats(path):
    with connect(path) as db:
        return [dict(r) for r in db.execute("""
            SELECT c.*, a.inicio, a.motivo, a.unidade_historica, a.cargo_historico,
                   f.nome, f.cpf
            FROM cats c JOIN atestados a ON a.id=c.atestado_id
            JOIN funcionarios f ON f.id=a.funcionario_id
            ORDER BY c.id DESC
        """)]

def save_cat(path, atestado_id, kind, status, number="", issued=None, cat_id=None, *, notes=None):
    if kind not in TIPOS_CAT or status not in STATUS_CAT:
        raise ValueError("Selecione o tipo e a situação da CAT.")
    number = normalize_text(number)
    if len(number) > 100:
        raise ValueError("Número da CAT muito longo.")
    if status == "emitida":
        if not number or type(issued) is not date:
            raise ValueError("Informe o número e a data de emissão.")
        if issued > date.today():
            raise ValueError("A data de emissão não pode ser futura.")
    elif number or issued is not None:
        raise ValueError("Uma CAT pendente não deve ter número ou data de emissão.")
    with connect(path) as db:
        db.execute("BEGIN IMMEDIATE")
        record = db.execute("SELECT motivo FROM atestados WHERE id=?", (atestado_id,)).fetchone()
        if not record:
            raise ValueError("Vincule um atestado existente.")
        if number and any(normalize_text(r["numero"]) == number for r in db.execute(
                "SELECT numero FROM cats WHERE numero IS NOT NULL AND id != ?",(cat_id or 0,))):
            raise ValueError("Número de CAT já cadastrado.")
        if status == "pendente" and db.execute("""SELECT 1 FROM cats WHERE atestado_id=? AND tipo=?
            AND status='pendente' AND id != ? LIMIT 1""", (atestado_id, kind, cat_id or 0)).fetchone():
            raise ValueError("Já existe uma CAT pendente deste tipo para o atestado.")
        values = (kind, status, number or None, issued.isoformat() if issued else None)
        if cat_id is None:
            return db.execute("""INSERT INTO cats(id,atestado_id,tipo,status,numero,data_emissao,observacoes)
                VALUES (?,?,?,?,?,?,?)""", (next_record_id(db,"cats"),atestado_id,*values,normalize_text(notes or "") or None)).lastrowid
        old = db.execute("SELECT atestado_id FROM cats WHERE id=?", (cat_id,)).fetchone()
        if not old or old["atestado_id"] != atestado_id:
            raise ValueError("Não é possível alterar o vínculo de uma CAT existente.")
        db.execute("UPDATE cats SET tipo=?,status=?,numero=?,data_emissao=?,observacoes=CASE WHEN ? THEN observacoes ELSE ? END WHERE id=?", (*values,notes is None,normalize_text(notes or "") or None,cat_id))
        return cat_id
