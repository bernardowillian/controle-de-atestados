"""Complete disk-backed backups; no aggregate cap for current archives."""
import base64
import hashlib
import hmac
import os
import secrets
import tempfile
import time
from contextlib import contextmanager
from datetime import datetime
from pathlib import Path
from cryptography.fernet import Fernet, InvalidToken
from cryptography.hazmat.primitives.ciphers import Cipher, algorithms, modes
from app.services.session import actor
from app.services.audit import event
from app.database.connection import (connect, SCHEMA_VERSION, migrate_attachments, migrate_medical,
                                     migrate_simple_medical, migrate_cat_documents,
                                     migrate_deleted_catalogs, migrate_v2_auth,
                                     migrate_v9_to_v10, migrate_v10_to_v11,
                                     migrate_v11_to_v12, migrate_v12_to_v13,
                                     migrate_v13_to_v14)
from app.services.storage import private_directory

MAGIC = b"SSTBACKUP1\n"  # Legacy Fernet archives, bounded by their original format.
STREAM_MAGIC = b"SSTBACKUP2\n"
PLAIN_MAGIC = b"SSTBACKUP-PLAIN1\n"
LEGACY_MAX_SIZE = 128 * 1024 * 1024
CHUNK_SIZE = 1024 * 1024

def _derive(password,salt,length):
    return hashlib.scrypt(password.encode("utf-8"),salt=salt,n=32768,r=8,p=1,
                          maxmem=64*1024*1024,dklen=length)

def _cipher(password,salt):
    return Fernet(base64.urlsafe_b64encode(_derive(password,salt,32)))

def _stream_keys(password,salt):
    keys = _derive(password,salt,64)
    return keys[:32],keys[32:]

def _schema(db):
    return sorted(tuple(r) for r in db.execute(
        "SELECT type,name,tbl_name,sql FROM sqlite_master WHERE name NOT LIKE 'sqlite_%'"))

def _snapshot_to(path,destination):
    # SQLite's online backup copies consistent pages into a private disk file.
    with connect(path) as source, connect(destination) as snapshot:
        source.backup(snapshot,pages=256)

def _snapshot(path):
    """Only used to construct small legacy regression fixtures."""
    with tempfile.TemporaryDirectory(prefix=".sst-fixture-",dir=Path(path).parent) as folder:
        target=Path(folder)/"snapshot.db"
        _snapshot_to(path,target)
        return target.read_bytes()

def _chunks(stream):
    while True:
        data=stream.read(CHUNK_SIZE)
        if not data:
            break
        yield data

def _write_archive(raw, destination, password):
    destination=Path(destination)
    destination.parent.mkdir(parents=True,exist_ok=True)
    fd,tmp=tempfile.mkstemp(prefix=".sst-",dir=destination.parent)
    try:
        with os.fdopen(fd,"w+b") as out, Path(raw).open("rb") as source:
            if password:
                # Encrypt-then-MAC: distinct scrypt-derived keys, fresh salt and
                # counter, authenticated header and complete ciphertext.
                salt=secrets.token_bytes(16)
                nonce=secrets.token_bytes(16)
                encryption_key,mac_key=_stream_keys(password,salt)
                header=STREAM_MAGIC+salt+nonce
                mac=hmac.new(mac_key,header,hashlib.sha256)
                encryptor=Cipher(algorithms.AES(encryption_key),modes.CTR(nonce)).encryptor()
                out.write(header)
                for chunk in _chunks(source):
                    ciphertext=encryptor.update(chunk)
                    mac.update(ciphertext)
                    out.write(ciphertext)
                tail=encryptor.finalize()
                mac.update(tail)
                out.write(tail)
                out.write(mac.digest())
            else:
                digest=hashlib.sha256()
                out.write(PLAIN_MAGIC+b"\0"*32)
                for chunk in _chunks(source):
                    digest.update(chunk)
                    out.write(chunk)
                out.seek(len(PLAIN_MAGIC))
                out.write(digest.digest())
            out.flush()
            os.fsync(out.fileno())
        os.replace(tmp,destination)
    finally:
        if os.path.exists(tmp):
            os.unlink(tmp)

def validate_backup_password(password):
    if not isinstance(password,str) or (password and (not 6 <= len(password) <= 256 or not password.strip())):
        raise ValueError("Deixe a senha em branco ou informe de 6 a 256 caracteres.")

def _contains_auth_material(db):
    return any(db.execute(f"SELECT 1 FROM {table} LIMIT 1").fetchone()
               for table in ("usuarios", "sessoes", "tentativas_login", "idempotencia"))


def create_backup(path,destination,password="",log=True):
    validate_backup_password(password)
    destination=Path(destination)
    if destination.suffix.lower()!=".sstbackup":
        raise ValueError("Use a extensão .sstbackup.")
    # Snapshot is temporary and private, in the operational data directory.
    with tempfile.TemporaryDirectory(prefix=".sst-snapshot-",dir=Path(path).parent) as folder:
        raw=Path(folder)/"snapshot.db"
        _snapshot_to(path,raw)
        with connect(raw) as snapshot:
            sensitive = _contains_auth_material(snapshot)
        if not password and sensitive:
            raise ValueError(
                "Backups da versão 2.0 com contas, sessões ou tentativas de login "
                "exigem senha de 6 a 256 caracteres."
            )
        _write_archive(raw,destination,password)
    if log:
        event(path,"backup_criado")

def _exact(stream,size):
    result=stream.read(size)
    if len(result)!=size:
        raise ValueError("Backup corrompido ou incompleto.")
    return result

def _extract(source,destination,password):
    # The temporary plaintext is never passed to SQLite until its complete
    # checksum/MAC has been verified. It remains inside a private directory.
    with Path(source).open("rb") as stream, Path(destination).open("wb") as out:
        header=stream.readline(32)
        if header==STREAM_MAGIC:
            if not password:
                raise ValueError("Este backup está protegido. Informe a senha original.")
            salt=_exact(stream,16)
            nonce=_exact(stream,16)
            encryption_key,mac_key=_stream_keys(password,salt)
            mac=hmac.new(mac_key,header+salt+nonce,hashlib.sha256)
            decryptor=Cipher(algorithms.AES(encryption_key),modes.CTR(nonce)).decryptor()
            remaining=os.fstat(stream.fileno()).st_size-stream.tell()-32
            if remaining<=0:
                raise ValueError("Backup corrompido ou incompleto.")
            while remaining:
                ciphertext=_exact(stream,min(CHUNK_SIZE,remaining))
                remaining-=len(ciphertext)
                mac.update(ciphertext)
                out.write(decryptor.update(ciphertext))
            tag=_exact(stream,32)
            if stream.read(1) or not hmac.compare_digest(mac.digest(),tag):
                raise ValueError("Senha incorreta ou backup corrompido.")
            out.write(decryptor.finalize())
        elif header==PLAIN_MAGIC:
            if password:
                raise ValueError("Este backup não possui senha. Deixe o campo em branco.")
            expected=_exact(stream,32)
            digest=hashlib.sha256()
            for chunk in _chunks(stream):
                digest.update(chunk)
                out.write(chunk)
            if not hmac.compare_digest(expected,digest.digest()):
                raise ValueError("Backup corrompido.")
        elif header==MAGIC:
            if not password:
                raise ValueError("Este backup está protegido. Informe a senha original.")
            # Legacy Fernet requires the whole token in RAM. It could never
            # have been created by a previous release above this limit.
            if os.fstat(stream.fileno()).st_size>LEGACY_MAX_SIZE:
                raise ValueError("Backup antigo excede o tamanho do formato legado.")
            salt=_exact(stream,16)
            payload=stream.read(LEGACY_MAX_SIZE+1)
            if len(header)+16+len(payload)>LEGACY_MAX_SIZE:
                raise ValueError("Backup antigo excede o tamanho do formato legado.")
            try:
                out.write(_cipher(password,salt).decrypt(payload))
            except InvalidToken:
                raise ValueError("Senha incorreta ou backup corrompido.") from None
        else:
            raise ValueError("Arquivo de backup inválido.")

@contextmanager
def _validated_backup(path,source,password=""):
    validate_backup_password(password)
    with tempfile.TemporaryDirectory(prefix=".sst-restore-",dir=Path(path).parent) as folder:
        raw=Path(folder)/"incoming.db"
        _extract(source,raw,password)
        with connect(raw) as incoming:
            incoming.execute("PRAGMA trusted_schema=OFF")
            version = incoming.execute("PRAGMA user_version").fetchone()[0]
            if version==3:
                migrate_attachments(incoming)
                version=incoming.execute("PRAGMA user_version").fetchone()[0]
            if version==4:
                migrate_medical(incoming)
                version=incoming.execute("PRAGMA user_version").fetchone()[0]
            if version==5:
                migrate_simple_medical(incoming)
                version=incoming.execute("PRAGMA user_version").fetchone()[0]
            if version==6:
                migrate_cat_documents(incoming)
                version=incoming.execute("PRAGMA user_version").fetchone()[0]
            if version==7:
                migrate_deleted_catalogs(incoming)
                version=incoming.execute("PRAGMA user_version").fetchone()[0]
            if version==8:
                migrate_v2_auth(incoming)
                version=incoming.execute("PRAGMA user_version").fetchone()[0]
            if version==9:
                migrate_v9_to_v10(incoming)
                version=incoming.execute("PRAGMA user_version").fetchone()[0]
            if version==10:
                migrate_v10_to_v11(incoming)
                version=incoming.execute("PRAGMA user_version").fetchone()[0]
            if version==11:
                migrate_v11_to_v12(incoming)
                version=incoming.execute("PRAGMA user_version").fetchone()[0]
            if version==12:
                migrate_v12_to_v13(incoming)
                version=incoming.execute("PRAGMA user_version").fetchone()[0]
            if version==13:
                migrate_v13_to_v14(incoming)
                version=incoming.execute("PRAGMA user_version").fetchone()[0]
            if version!=SCHEMA_VERSION:
                raise ValueError("Versão do backup incompatível.")
            with connect(path) as live:
                if _schema(incoming)!=_schema(live):
                    raise ValueError("Estrutura do backup incompatível.")
                if (live.execute("SELECT 1 FROM usuarios LIMIT 1").fetchone()
                        and not incoming.execute("SELECT 1 FROM usuarios WHERE ativo=1 LIMIT 1").fetchone()):
                    raise ValueError("Backup incompatível com destino v2 com contas.")
            if incoming.execute("PRAGMA integrity_check").fetchone()[0]!="ok" or incoming.execute("PRAGMA foreign_key_check").fetchone():
                raise ValueError("O backup contém inconsistências.")
            # Validate attachment content as well as the database structure.
            for data,digest in incoming.execute("SELECT conteudo,sha256 FROM anexos UNION ALL SELECT conteudo,sha256 FROM cat_anexos"):
                if data is None or not digest or not hmac.compare_digest(hashlib.sha256(data).hexdigest(),digest):
                    raise ValueError("O backup contém anexo indisponível ou corrompido.")
            if not password and _contains_auth_material(incoming):
                raise ValueError("Backup com autenticação exige criptografia.")
            yield incoming

def verify_backup(path,source,password=""):
    """Check an archive without restoring it or creating a replacement backup."""
    with _validated_backup(path,source,password) as incoming:
        return {"version":incoming.execute("PRAGMA user_version").fetchone()[0],
                "attachments":incoming.execute("SELECT (SELECT count(*) FROM anexos)+(SELECT count(*) FROM cat_anexos)").fetchone()[0]}

def restore_backup(path,source,password=""):
    with _validated_backup(path,source,password) as incoming:
        # Validate all data before creating the recovery copy or touching live data.
        stamp=datetime.now().strftime("%Y%m%d-%H%M%S")+"-"+secrets.token_hex(4)
        directory=Path(path).parent.parent/"backups"
        private_directory(directory)
        previous=directory/f"pre-restauracao-{stamp}.sstbackup"
        create_backup(path,previous,password,log=False)
        incoming.execute("INSERT INTO auditoria(ator,acao,entidade) VALUES (?,?,?)",
                         (actor.get(),"backup_restaurado","sistema"))
        # Sanitizar antes de publicar a imagem, inclusive em caso de falha.
        incoming.execute(
            """UPDATE sessoes SET revogada_em=?, motivo_revogacao='backup_restaurado'
               WHERE revogada_em IS NULL""", (time.time(),)
        )
        incoming.execute("DELETE FROM idempotencia")
        incoming.commit()
        with connect(path) as live:
            incoming.backup(live,pages=256)
        return previous
