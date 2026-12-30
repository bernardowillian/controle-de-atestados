"""Controle interno de CAT; não transmite comunicações oficiais."""
from datetime import date
from app.database.connection import connect, next_record_id
from app.services.text_rules import normalize_text
from app.services.afastamento import (MOTIVOS, STATUS_CAT, TIPOS_CAT, cat_record_label,  # noqa: F401
                                      format_date, matching_cat_records)
from app.services.errors import ConflictError, NotFoundError, RuleError, check_version
from app.services import operational_time

MOTIVOS_CAT = {"acidente_tipico", "acidente_trajeto", "doenca_ocupacional"}

def list_cats(path):
    with connect(path) as db:
        return list_cats_in(db)

def list_cats_in(db, cat_id=None):
    where, params = ("", ()) if cat_id is None else (" WHERE c.id=?", (cat_id,))
    return [dict(r) for r in db.execute(f"""
        SELECT c.*, a.inicio, a.motivo, a.unidade_historica, a.cargo_historico,
               f.nome, f.cpf
        FROM cats c JOIN atestados a ON a.id=c.atestado_id
        JOIN funcionarios f ON f.id=a.funcionario_id{where}
        ORDER BY c.id DESC
    """, params)]

def save_cat(path, atestado_id, kind, status, number="", issued=None, cat_id=None, *, notes=None):
    with connect(path) as db:
        db.execute("BEGIN IMMEDIATE")
        return save_cat_in(db, atestado_id, kind, status, number, issued, cat_id, notes=notes)

def save_cat_in(db, atestado_id, kind, status, number="", issued=None, cat_id=None, *,
                notes=None, version=None):
    if kind not in TIPOS_CAT or status not in STATUS_CAT:
        raise RuleError("Selecione o tipo e a situação da CAT.")
    number = normalize_text(number)
    if len(number) > 100:
        raise RuleError("Número da CAT muito longo.")
    if status == "emitida":
        if not number or type(issued) is not date:
            raise RuleError("Informe o número e a data de emissão.")
        if issued > operational_time.today():
            raise RuleError("A data de emissão não pode ser futura.")
    elif number or issued is not None:
        raise RuleError("Uma CAT pendente não deve ter número ou data de emissão.")
    old = None
    if cat_id is not None:
        old = db.execute("SELECT * FROM cats WHERE id=?", (cat_id,)).fetchone()
        if not old:
            raise NotFoundError("CAT não encontrada.")
        check_version(old, version)
        if old["atestado_id"] != atestado_id:
            raise RuleError("Não é possível alterar o vínculo de uma CAT existente.")
    if not db.execute("SELECT 1 FROM atestados WHERE id=?", (atestado_id,)).fetchone():
        raise RuleError("Vincule um atestado existente.", code="referencia_invalida")
    if number and any(normalize_text(r["numero"]) == number for r in db.execute(
            "SELECT numero FROM cats WHERE numero IS NOT NULL AND id != ?", (cat_id or 0,))):
        raise ConflictError("Número de CAT já cadastrado.", code="numero_duplicado")
    if status == "pendente" and db.execute("""SELECT 1 FROM cats WHERE atestado_id=? AND tipo=?
        AND status='pendente' AND id != ? LIMIT 1""", (atestado_id, kind, cat_id or 0)).fetchone():
        raise ConflictError("Já existe uma CAT pendente deste tipo para o atestado.",
                            code="cat_pendente_duplicada")
    values = (kind, status, number or None, issued.isoformat() if issued else None)
    if cat_id is None:
        return db.execute("""INSERT INTO cats(id,atestado_id,tipo,status,numero,data_emissao,observacoes)
            VALUES (?,?,?,?,?,?,?)""", (next_record_id(db, "cats"), atestado_id, *values,
                                         normalize_text(notes or "") or None)).lastrowid
    db.execute("UPDATE cats SET tipo=?,status=?,numero=?,data_emissao=?,"
               "observacoes=CASE WHEN ? THEN observacoes ELSE ? END,versao=versao+1 WHERE id=?",
               (*values, notes is None, normalize_text(notes or "") or None, cat_id))
    return cat_id
