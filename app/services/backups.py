"""Backup autenticado e criptografado; conta local não é incluída."""
import base64
import hashlib
import os
import secrets
import sqlite3
import tempfile
from datetime import datetime
from pathlib import Path
from cryptography.fernet import Fernet, InvalidToken
from app.services.auth import validate_password
from app.services.session import actor
from app.services.audit import event
from app.database.connection import connect

MAGIC = b"SSTBACKUP1\n"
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

def create_backup(path,destination,password,log=True):
    validate_password(password)
    destination = Path(destination)
    if destination.suffix.lower()!=".sstbackup":
        raise ValueError("Use a extensão .sstbackup.")
    raw = _snapshot(path)
    salt = secrets.token_bytes(16)
    payload = MAGIC+salt+_cipher(password,salt).encrypt(raw)
    if len(payload)>MAX_SIZE:
        raise ValueError("Backup excede o limite suportado de 128 MiB.")
    _write(destination,payload)
    if log:
        event(path,"backup_criado")

def restore_backup(path,source,password):
    validate_password(password)
    source = Path(source)
    if source.stat().st_size>MAX_SIZE:
        raise ValueError("Arquivo excede o limite suportado.")
    with source.open("rb") as stream:
        payload = stream.read(MAX_SIZE+1)
    if len(payload)>MAX_SIZE or not payload.startswith(MAGIC) or len(payload)<=len(MAGIC)+16:
        raise ValueError("Arquivo de backup inválido.")
    offset = len(MAGIC)
    try:
        raw = _cipher(password,payload[offset:offset+16]).decrypt(payload[offset+16:])
    except InvalidToken:
        raise ValueError("Senha incorreta ou backup corrompido.") from None
    incoming = _memory()
    try:
        incoming.deserialize(raw)
        incoming.execute("PRAGMA trusted_schema=OFF")
        if incoming.execute("PRAGMA user_version").fetchone()[0]!=3:
            raise ValueError("Versão do backup incompatível.")
        with connect(path) as live:
            if _schema(incoming)!=_schema(live):
                raise ValueError("Estrutura do backup incompatível.")
        if incoming.execute("PRAGMA integrity_check").fetchone()[0]!="ok" or incoming.execute("PRAGMA foreign_key_check").fetchone():
            raise ValueError("O backup contém inconsistências.")
        # Preserve current state in an encrypted file before replacing anything.
        stamp = datetime.now().strftime("%Y%m%d-%H%M%S")+"-"+secrets.token_hex(4)
        previous = Path(path).parent.parent/"backups"/f"pre-restauracao-{stamp}.sstbackup"
        create_backup(path,previous,password,log=False)
        incoming.execute("INSERT INTO auditoria(ator,acao,entidade) VALUES (?,?,?)",
                         (actor.get(),"backup_restaurado","sistema"))
        incoming.commit()
        with connect(path) as live:
            incoming.backup(live)
        return previous
    finally:
        incoming.close()
