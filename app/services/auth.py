"""Conta local única, separada dos dados restauráveis."""
import hashlib
import hmac
import secrets
import time
from pathlib import Path
from app.database.connection import connect

def account_path(path):
    return Path(path).parent / "seguranca.db"

def _hash(password,salt):
    return hashlib.scrypt(password.encode("utf-8"),salt=salt,n=32768,r=8,p=1,
                          maxmem=64*1024*1024,dklen=32)

def validate_password(password):
    if not 12 <= len(password) <= 256 or not password.strip():
        raise ValueError("Use uma senha de 12 a 256 caracteres.")

def validate_pin(password):
    if len(password) != 6 or not password.isascii() or not password.isdecimal():
        raise ValueError("Informe uma senha de exatamente 6 dígitos numéricos.")

def _initialize(path):
    with connect(account_path(path)) as db:
        db.execute("""CREATE TABLE IF NOT EXISTS conta (
            id INTEGER PRIMARY KEY CHECK(id=1), usuario TEXT NOT NULL,
            salt BLOB NOT NULL, hash BLOB NOT NULL,
            falhas INTEGER NOT NULL DEFAULT 0, bloqueado_ate REAL NOT NULL DEFAULT 0
        )""")

def account_exists(path):
    _initialize(path)
    with connect(account_path(path)) as db:
        return db.execute("SELECT 1 FROM conta WHERE id=1").fetchone() is not None

def create_account(path,username,password):
    username = username.strip()
    if not 3 <= len(username) <= 80 or not username.isprintable():
        raise ValueError("Informe um usuário de 3 a 80 caracteres.")
    validate_pin(password)
    _initialize(path)
    salt = secrets.token_bytes(16)
    digest = _hash(password,salt)
    with connect(account_path(path)) as db:
        db.execute("BEGIN IMMEDIATE")
        if db.execute("SELECT 1 FROM conta").fetchone():
            raise ValueError("A conta local já existe.")
        db.execute("INSERT INTO conta(id,usuario,salt,hash) VALUES (1,?,?,?)",(username,salt,digest))

def authenticate(path,username,password,now=None):
    _initialize(path)
    now = time.time() if now is None else now
    with connect(account_path(path)) as db:
        db.execute("BEGIN IMMEDIATE")
        row = db.execute("SELECT * FROM conta WHERE id=1").fetchone()
        if not row:
            return None
        if row["bloqueado_ate"] > now:
            raise ValueError("Acesso temporariamente bloqueado. Aguarde alguns minutos.")
        valid = (len(password)<=256 and hmac.compare_digest(_hash(password,row["salt"]),row["hash"]))
        valid = valid and username.strip().casefold()==row["usuario"].casefold()
        if valid:
            db.execute("UPDATE conta SET falhas=0,bloqueado_ate=0 WHERE id=1")
            return row["usuario"]
        failures = (0 if row["bloqueado_ate"] else row["falhas"])+1
        db.execute("UPDATE conta SET falhas=?,bloqueado_ate=? WHERE id=1",
                   (failures,now+300 if failures>=5 else 0))
    return None

def change_password(path,username,old,new):
    validate_pin(new)
    if not authenticate(path,username,old):
        raise ValueError("Senha atual incorreta.")
    salt = secrets.token_bytes(16)
    with connect(account_path(path)) as db:
        db.execute("UPDATE conta SET salt=?,hash=?,falhas=0,bloqueado_ate=0 WHERE id=1",
                   (salt,_hash(new,salt)))
