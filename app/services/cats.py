"""Controle interno de CAT; não transmite comunicações oficiais."""
from datetime import date
from app.database.connection import connect

TIPOS_CAT = {"inicial":"Inicial", "reabertura":"Reabertura", "obito":"Comunicação de óbito"}
STATUS_CAT = {"pendente":"Pendente", "emitida":"Emitida"}
MOTIVOS_CAT = {"acidente_tipico", "acidente_trajeto", "doenca_ocupacional"}

def list_cats(path):
    with connect(path) as db:
        return [dict(r) for r in db.execute("""
            SELECT c.*, a.inicio, a.motivo, a.unidade_historica, a.cargo_historico,
                   f.nome, f.cpf
            FROM cats c JOIN atestados a ON a.id=c.atestado_id
            JOIN funcionarios f ON f.id=a.funcionario_id
            ORDER BY c.id DESC
        """)]

def save_cat(path, atestado_id, kind, status, number="", issued=None, cat_id=None):
    if kind not in TIPOS_CAT or status not in STATUS_CAT:
        raise ValueError("Selecione o tipo e a situação da CAT.")
    number = number.strip()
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
        if not record or record["motivo"] not in MOTIVOS_CAT:
            raise ValueError("Vincule um atestado com motivo relacionado ao trabalho.")
        if number and db.execute("""SELECT 1 FROM cats WHERE lower(trim(numero))=lower(?)
                                    AND id != ? LIMIT 1""", (number, cat_id or 0)).fetchone():
            raise ValueError("Número de CAT já cadastrado.")
        if status == "pendente" and db.execute("""SELECT 1 FROM cats WHERE atestado_id=? AND tipo=?
            AND status='pendente' AND id != ? LIMIT 1""", (atestado_id, kind, cat_id or 0)).fetchone():
            raise ValueError("Já existe uma CAT pendente deste tipo para o atestado.")
        values = (kind, status, number or None, issued.isoformat() if issued else None)
        if cat_id is None:
            return db.execute("""INSERT INTO cats(atestado_id,tipo,status,numero,data_emissao)
                VALUES (?,?,?,?,?)""", (atestado_id,*values)).lastrowid
        old = db.execute("SELECT atestado_id FROM cats WHERE id=?", (cat_id,)).fetchone()
        if not old or old["atestado_id"] != atestado_id:
            raise ValueError("Não é possível alterar o vínculo de uma CAT existente.")
        db.execute("UPDATE cats SET tipo=?,status=?,numero=?,data_emissao=? WHERE id=?", (*values,cat_id))
        return cat_id
