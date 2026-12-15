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

MAX_FILE = 10 * 1024 * 1024
MAX_TOTAL = 60 * 1024 * 1024
EXTENSIONS = {".pdf", ".jpg", ".jpeg", ".png"}

def _signature(data, suffix):
    if suffix == ".pdf":
        return data.startswith(b"%PDF-")
    if suffix in (".jpg", ".jpeg"):
        return data.startswith(b"\xff\xd8\xff")
    if suffix == ".png":
        return data.startswith(b"\x89PNG\r\n\x1a\n")
    return False

def _target(owner):
    if owner == "atestado":
        return "anexos","atestado_id","atestados"
    if owner == "cat":
        return "cat_anexos","cat_id","cats"
    raise ValueError("Tipo de registro inválido.")

def list_attachments(path, record_id, *, owner="atestado"):
    table,column,_ = _target(owner)
    with connect(path) as db:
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
    table,column,parent = _target(owner)
    suffix = Path(name).suffix.lower()
    if suffix not in EXTENSIONS:
        raise ValueError("Selecione um PDF, JPG, JPEG ou PNG.")
    if not name or len(name)>255 or not name.isprintable() or "/" in name or "\\" in name:
        raise ValueError("Nome de arquivo inválido ou muito longo.")
    if not data or len(data)>MAX_FILE:
        raise ValueError("O arquivo deve ter até 10 MiB e não pode estar vazio.")
    if not _signature(data,suffix):
        raise ValueError("O conteúdo não corresponde ao tipo de arquivo informado.")
    digest=hashlib.sha256(data).hexdigest()
    with connect(path) as db:
        db.execute("BEGIN IMMEDIATE")
        if not db.execute(f"SELECT 1 FROM {parent} WHERE id=?",(record_id,)).fetchone():
            raise ValueError("Salve o registro antes de anexar documentos.")
        if db.execute(f"SELECT 1 FROM {table} WHERE {column}=? AND sha256=?",(record_id,digest)).fetchone():
            raise ValueError("Este arquivo já está anexado ao registro.")
        total=db.execute("""SELECT (SELECT COALESCE(SUM(length(conteudo)),0) FROM anexos)
            +(SELECT COALESCE(SUM(length(conteudo)),0) FROM cat_anexos)""").fetchone()[0]
        if total+len(data)>MAX_TOTAL:
            raise ValueError("Limite de 60 MiB de anexos desta versão atingido.")
        return db.execute(f"""INSERT INTO {table}(id,{column},caminho_relativo,nome_original,conteudo,sha256,criado_em)
            VALUES (?,?,?,?,?,?,CURRENT_TIMESTAMP)""",(next_record_id(db,table),record_id,"interno/"+uuid.uuid4().hex,name,data,digest)).lastrowid

def attachment_data(path, record_id, attachment_id, *, owner="atestado"):
    table,column,_ = _target(owner)
    with connect(path) as db:
        row = db.execute(f"SELECT nome_original,conteudo,sha256 FROM {table} WHERE id=? AND {column}=?",
                         (attachment_id,record_id)).fetchone()
        if not row:
            raise ValueError("Anexo não encontrado.")
        data = row["conteudo"]
        if data is None or not row["sha256"]:
            raise ValueError("O conteúdo deste anexo antigo não está disponível.")
        if not hmac.compare_digest(hashlib.sha256(data).hexdigest(),row["sha256"]):
            raise ValueError("O anexo está corrompido.")
        if not _signature(data,Path(row["nome_original"]).suffix.lower()):
            raise ValueError("Formato de anexo inválido.")
        return row["nome_original"],data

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
    table,column,_ = _target(owner)
    with connect(path) as db:
        if db.execute(f"DELETE FROM {table} WHERE id=? AND {column}=?",(attachment_id,record_id)).rowcount!=1:
            raise ValueError("Anexo não encontrado.")
