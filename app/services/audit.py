"""Metadados de auditoria local: não armazena CPF, senha ou conteúdo clínico."""
from app.database.connection import connect

def event(path,action,entity="sistema",record_id=None):
    with connect(path) as db:
        db.execute("INSERT INTO auditoria(ator,acao,entidade,registro_id) VALUES (audit_actor(),?,?,?)",
                   (action,entity,record_id))

def recent(path,limit=300):
    with connect(path) as db:
        return [dict(r) for r in db.execute("SELECT * FROM auditoria ORDER BY id DESC LIMIT ?",(limit,))]
