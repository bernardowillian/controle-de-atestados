"""Backup opcionalmente criptografado; conta local não é incluída."""
import base64
import hashlib
import hmac
import os
import secrets
import sqlite3
import tempfile
from datetime import datetime
from pathlib import Path
from cryptography.fernet import Fernet, InvalidToken
from app.services.session import actor
from app.services.audit import event
from app.database.connection import connect, migrate_attachments, migrate_medical, migrate_simple_medical, migrate_cat_documents, migrate_deleted_catalogs
from app.services.storage import private_directory

MAGIC = b"SSTBACKUP1\n"
PLAIN_MAGIC = b"SSTBACKUP-PLAIN1\n"
MAX_SIZE = 128 * 1024 * 1024

def _cipher(password,salt):
    key = hashlib.scrypt(password.encode("utf-8"),salt=salt,n=32768,r=8,p=1,
                         maxmem=64*1024*1024,dklen=32)
    return Fernet(base64.urlsafe_b64encode(key))

def _memory():
    db = sqlite3.connect(":memory:")
    db.create_function("audit_actor",0,actor.get)
    db.execute("PRAGMA foreign_keys=ON")
    return db

def _schema(db):
    return sorted(tuple(r) for r in db.execute(
        "SELECT type,name,tbl_name,sql FROM sqlite_master WHERE name NOT LIKE 'sqlite_%'"))

def _snapshot(path):
    db = _memory()
    try:
        with connect(path) as source:
            source.backup(db)
        return db.serialize()
    finally:
        db.close()

def _write(path,payload):
    path = Path(path)
    path.parent.mkdir(parents=True,exist_ok=True)
    fd,tmp = tempfile.mkstemp(prefix=".sst-",dir=path.parent)
    try:
        with os.fdopen(fd,"wb") as stream:
            stream.write(payload)
            stream.flush()
            os.fsync(stream.fileno())
        os.replace(tmp,path)
    finally:
        if os.path.exists(tmp):
            os.unlink(tmp)

def validate_backup_password(password):
    if not isinstance(password,str) or (password and (not 6 <= len(password) <= 256 or not password.strip())):
        raise ValueError("Deixe a senha em branco ou informe de 6 a 256 caracteres.")

def create_backup(path,destination,password="",log=True):
    validate_backup_password(password)
    destination = Path(destination)
    if destination.suffix.lower()!=".sstbackup":
        raise ValueError("Use a extensão .sstbackup.")
    raw = _snapshot(path)
    if password:
        salt = secrets.token_bytes(16)
        payload = MAGIC+salt+_cipher(password,salt).encrypt(raw)
    else:
        # Checksum detects accidental corruption, not deliberate tampering.
        payload = PLAIN_MAGIC+hashlib.sha256(raw).digest()+raw
    if len(payload)>MAX_SIZE:
        raise ValueError("Backup excede o limite suportado de 128 MiB.")
    _write(destination,payload)
    if log:
        event(path,"backup_criado")

def _validated_backup(path,source,password=""):
    validate_backup_password(password)
    source = Path(source)
    if source.stat().st_size>MAX_SIZE:
        raise ValueError("Arquivo excede o limite suportado.")
    with source.open("rb") as stream:
        payload = stream.read(MAX_SIZE+1)
    if len(payload)>MAX_SIZE:
        raise ValueError("Arquivo de backup inválido.")
    if payload.startswith(MAGIC) and len(payload)>len(MAGIC)+16:
        if not password:
            raise ValueError("Este backup está protegido. Informe a senha original.")
        offset = len(MAGIC)
        try:
            raw = _cipher(password,payload[offset:offset+16]).decrypt(payload[offset+16:])
        except InvalidToken:
            raise ValueError("Senha incorreta ou backup corrompido.") from None
    elif payload.startswith(PLAIN_MAGIC) and len(payload)>len(PLAIN_MAGIC)+32:
        if password:
            raise ValueError("Este backup não possui senha. Deixe o campo em branco.")
        offset = len(PLAIN_MAGIC)
        raw = payload[offset+32:]
        if not hmac.compare_digest(payload[offset:offset+32],hashlib.sha256(raw).digest()):
            raise ValueError("Backup corrompido.")
    else:
        raise ValueError("Arquivo de backup inválido.")
    incoming = _memory()
    try:
        incoming.deserialize(raw)
        incoming.execute("PRAGMA trusted_schema=OFF")
        version = incoming.execute("PRAGMA user_version").fetchone()[0]
        if version==3:
            migrate_attachments(incoming)
            version=4
        if version==4:
            migrate_medical(incoming)
            version=5
        if version==5:
            migrate_simple_medical(incoming)
            version=6
        if version==6:
            migrate_cat_documents(incoming)
            version=7
        if version==7:
            migrate_deleted_catalogs(incoming)
        elif version!=8:
            raise ValueError("Versão do backup incompatível.")
        with connect(path) as live:
            if _schema(incoming)!=_schema(live):
                raise ValueError("Estrutura do backup incompatível.")
        if incoming.execute("PRAGMA integrity_check").fetchone()[0]!="ok" or incoming.execute("PRAGMA foreign_key_check").fetchone():
            raise ValueError("O backup contém inconsistências.")
        # Validate attachment content as well as the database structure.
        for data,digest in incoming.execute("SELECT conteudo,sha256 FROM anexos UNION ALL SELECT conteudo,sha256 FROM cat_anexos"):
            if data is None or not digest or not hmac.compare_digest(hashlib.sha256(data).hexdigest(),digest):
                raise ValueError("O backup contém anexo indisponível ou corrompido.")
        return incoming
    except BaseException:
        incoming.close()
        raise

def verify_backup(path,source,password=""):
    """Check an archive without restoring it or creating a replacement backup."""
    incoming = _validated_backup(path,source,password)
    try:
        return {"version":incoming.execute("PRAGMA user_version").fetchone()[0],
                "attachments":incoming.execute("SELECT (SELECT count(*) FROM anexos)+(SELECT count(*) FROM cat_anexos)").fetchone()[0]}
    finally:
        incoming.close()

def restore_backup(path,source,password=""):
    incoming = _validated_backup(path,source,password)
    try:
        # Preserve current state with the same protection as the source backup.
        stamp = datetime.now().strftime("%Y%m%d-%H%M%S")+"-"+secrets.token_hex(4)
        directory = Path(path).parent.parent/"backups"
        private_directory(directory)
        previous = directory/f"pre-restauracao-{stamp}.sstbackup"
        create_backup(path,previous,password,log=False)
        incoming.execute("INSERT INTO auditoria(ator,acao,entidade) VALUES (?,?,?)",
                         (actor.get(),"backup_restaurado","sistema"))
        incoming.commit()
        with connect(path) as live:
            incoming.backup(live)
        return previous
    finally:
        incoming.close()
