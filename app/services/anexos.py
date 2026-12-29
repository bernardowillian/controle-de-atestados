"""Documentos locais armazenados no SQLite, junto ao registro e ao backup."""
import hashlib
import hmac
import os
import sqlite3
import tempfile
import uuid
from pathlib import Path
from app.database.connection import connect, next_record_id
from app.services.audit import event
from app.services.anexo_rules import EXTENSIONS, MAX_FILE, check_file, signature_matches as _signature
from app.services.errors import ConflictError, NotFoundError, RuleError

def _target(owner):
    if owner == "atestado":
        return "anexos","atestado_id","atestados"
    if owner == "cat":
        return "cat_anexos","cat_id","cats"
    raise ValueError("Tipo de registro inválido.")

def list_attachments(path, record_id, *, owner="atestado"):
    with connect(path) as db:
        return list_attachments_in(db,record_id,owner=owner)

def require_record_in(db, record_id, owner):
    _,_,parent = _target(owner)
    if not db.execute(f"SELECT 1 FROM {parent} WHERE id=?",(record_id,)).fetchone():
        raise NotFoundError("Registro não encontrado. Salve-o antes de anexar documentos.")

def list_attachments_in(db, record_id, *, owner="atestado"):
    table,column,_ = _target(owner)
    return [dict(r) for r in db.execute(f"""SELECT id,nome_original,length(conteudo) AS tamanho,
        criado_em,sha256 FROM {table} WHERE {column}=? ORDER BY id""",(record_id,))]

def add_attachment(path, record_id, source, *, owner="atestado"):
    source = Path(source)
    if source.suffix.lower() not in EXTENSIONS:
        raise ValueError("Selecione um PDF, JPG, JPEG ou PNG.")
    with source.open("rb") as stream:
        data = stream.read(MAX_FILE+1)
    return add_attachment_bytes(path,record_id,source.name,data,owner=owner)

def add_attachment_bytes(path,record_id,name,data,*,owner="atestado"):
    check_file(name,data)
    with connect(path) as db:
        db.execute("BEGIN IMMEDIATE")
        return add_attachment_in(db,record_id,name,data,owner=owner)

def add_attachment_in(db,record_id,name,data,*,owner="atestado"):
    table,column,_ = _target(owner)
    check_file(name,data)
    digest=hashlib.sha256(data).hexdigest()
    require_record_in(db,record_id,owner)
    if db.execute(f"SELECT 1 FROM {table} WHERE {column}=? AND sha256=?",(record_id,digest)).fetchone():
        raise ConflictError("Este arquivo já está anexado ao registro.",code="anexo_duplicado")
    return db.execute(f"""INSERT INTO {table}(id,{column},caminho_relativo,nome_original,conteudo,sha256,criado_em)
        VALUES (?,?,?,?,?,?,CURRENT_TIMESTAMP)""",(next_record_id(db,table),record_id,"interno/"+uuid.uuid4().hex,name,data,digest)).lastrowid

def attachment_data(path, record_id, attachment_id, *, owner="atestado"):
    with connect(path) as db:
        return attachment_data_in(db,record_id,attachment_id,owner=owner)

def attachment_data_in(db, record_id, attachment_id, *, owner="atestado"):
    table,column,_ = _target(owner)
    row = db.execute(f"SELECT nome_original,conteudo,sha256 FROM {table} WHERE id=? AND {column}=?",
                     (attachment_id,record_id)).fetchone()
    if not row:
        raise NotFoundError("Anexo não encontrado.")
    data = row["conteudo"]
    if data is None or not row["sha256"]:
        raise RuleError("O conteúdo deste anexo antigo não está disponível.",code="anexo_indisponivel",status=409)
    if not hmac.compare_digest(hashlib.sha256(data).hexdigest(),row["sha256"]):
        raise RuleError("O anexo está corrompido.",code="anexo_corrompido",status=409)
    if not _signature(data,Path(row["nome_original"]).suffix.lower()):
        raise RuleError("Formato de anexo inválido.",code="anexo_corrompido",status=409)
    return row["nome_original"],data

def verify_attachments_in(db):
    """Conferência de integridade: (tabela, id, problema). Nunca lê nomes para o relatório."""
    problems=[]
    for table,column,parent in (_target("atestado"),_target("cat")):
        for row in db.execute(f"SELECT id,{column} AS dono,sha256 FROM {table} ORDER BY id").fetchall():
            data=db.execute(f"SELECT conteudo FROM {table} WHERE id=?",(row["id"],)).fetchone()[0]
            if not db.execute(f"SELECT 1 FROM {parent} WHERE id=?",(row["dono"],)).fetchone():
                problems.append((table,row["id"],"sem_registro"))
            elif data is None or not row["sha256"]:
                problems.append((table,row["id"],"sem_conteudo"))
            elif hashlib.sha256(data).hexdigest()!=row["sha256"]:
                problems.append((table,row["id"],"hash_divergente"))
    return problems

def save_attachment_copy(path, record_id, attachment_id, destination, *, owner="atestado"):
    table,_,_ = _target(owner)
    name,data = attachment_data(path,record_id,attachment_id,owner=owner)
    destination = Path(destination)
    if destination.suffix.lower()!=Path(name).suffix.lower():
        raise ValueError("Mantenha a extensão original do arquivo.")
    if destination.resolve() in (Path(path).resolve(),(Path(path).parent/"seguranca.db").resolve()):
        raise ValueError("Não é possível substituir um arquivo interno.")
    fd,tmp = tempfile.mkstemp(prefix=".sst-",dir=destination.parent)
    try:
        with os.fdopen(fd,"wb") as stream:
            stream.write(data)
            stream.flush()
            os.fsync(stream.fileno())
        os.replace(tmp,destination)
    finally:
        if os.path.exists(tmp):
            os.unlink(tmp)
    event(path,"anexo_copia",table,attachment_id)

def remove_attachment(path, record_id, attachment_id, *, owner="atestado"):
    with connect(path) as db:
        remove_attachment_in(db,record_id,attachment_id,owner=owner)

def remove_attachment_in(db, record_id, attachment_id, *, owner="atestado"):
    table,column,_ = _target(owner)
    if db.execute(f"DELETE FROM {table} WHERE id=? AND {column}=?",(attachment_id,record_id)).rowcount!=1:
        raise NotFoundError("Anexo não encontrado. Ele pode ter sido removido por outra pessoa.")
