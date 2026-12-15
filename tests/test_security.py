import sqlite3
from datetime import date
import pytest
from app.database.connection import initialize, connect
from app.services.auth import create_account, authenticate, change_password, account_path
from app.services.audit import recent
from app.services.session import actor
from app.services.cadastros import save_catalog, list_catalog
from app.services.backups import create_backup, restore_backup

@pytest.fixture
def path(tmp_path):
    p=tmp_path/"dados"/"controle.db"
    initialize(p)
    return p

def test_authentication(path):
    with pytest.raises(ValueError):
        create_account(path,"teste","curta")
    create_account(path,"teste","083619")
    assert authenticate(path,"TESTE","083619")=="TESTE"
    assert authenticate(path,"teste","incorreta") is None
    change_password(path,"teste","083619","927405")
    assert authenticate(path,"teste","927405")=="TESTE"
    with connect(account_path(path)) as db:
        row=db.execute("SELECT salt,hash FROM conta").fetchone()
        assert len(row["salt"])==16 and len(row["hash"])==32

def test_no_lockout(path):
    create_account(path,"teste","083619")
    for _ in range(10):
        assert authenticate(path,"teste","incorreta") is None
    assert authenticate(path,"teste","083619")=="TESTE"

def test_legacy_lockout_cleared(path):
    create_account(path,"teste","083619")
    with connect(account_path(path)) as db:
        db.execute("UPDATE conta SET falhas=5,bloqueado_ate=9999999999 WHERE id=1")
    assert authenticate(path,"teste","083619")=="TESTE"
    with connect(account_path(path)) as db:
        row=db.execute("SELECT falhas,bloqueado_ate FROM conta").fetchone()
        assert tuple(row)==(0,0)


def test_audit(path):
    token=actor.set("operador teste")
    try:
        key=save_catalog(path,"unidades","Teste")
        save_catalog(path,"unidades","Teste editado",True,key)
    finally:
        actor.reset(token)
    rows=recent(path)
    assert [(r["ator"],r["acao"],r["registro_id"]) for r in rows[:2]]==[
        ("operador teste","UPDATE",key),("operador teste","INSERT",key)]

def test_backup_restore(path,tmp_path):
    create_account(path,"teste","083619")
    save_catalog(path,"unidades","Unidade original")
    backup=tmp_path/"copia.sstbackup"
    create_backup(path,backup,"senha backup ficticia")
    assert b"UNIDADE ORIGINAL" not in backup.read_bytes()
    save_catalog(path,"unidades","Unidade posterior")
    with pytest.raises(ValueError):
        restore_backup(path,backup,"senha backup errada")
    assert len(list_catalog(path,"unidades"))==2
    previous=restore_backup(path,backup,"senha backup ficticia")
    assert previous.exists()
    assert len(list_catalog(path,"unidades"))==1
    assert authenticate(path,"teste","083619")=="TESTE"
    assert recent(path)[0]["acao"]=="backup_restaurado"

def test_tampered_backup(path,tmp_path):
    dest=tmp_path/"copia.sstbackup"
    create_backup(path,dest,"senha backup ficticia")
    raw=bytearray(dest.read_bytes())
    raw[-8]^=1
    dest.write_bytes(raw)
    with pytest.raises(ValueError):
        restore_backup(path,dest,"senha backup ficticia")


@pytest.mark.parametrize("pin", ["12345","1234567","12345a","１２３４５６","123 45","senha ficticia"])
def test_pin_invalid(pin):
    from app.services.auth import validate_pin
    with pytest.raises(ValueError):
        validate_pin(pin)

def test_backup_rejects_short_password(path,tmp_path):
    with pytest.raises(ValueError):
        create_backup(path,tmp_path/"copia.sstbackup","12345")

def test_six_character_backup(path,tmp_path):
    dest=tmp_path/"copia.sstbackup"
    save_catalog(path,"unidades","Unidade ficticia")
    create_backup(path,dest,"Ab12xy")
    assert b"UNIDADE FICTICIA" not in dest.read_bytes()
    with pytest.raises(ValueError):
        restore_backup(path,dest)
    with pytest.raises(ValueError):
        restore_backup(path,dest,"Ab12xz")
    previous=restore_backup(path,dest,"Ab12xy")
    from app.services.backups import STREAM_MAGIC
    assert previous.read_bytes().startswith(STREAM_MAGIC)

def test_unprotected_backup(path,tmp_path):
    from app.services.backups import PLAIN_MAGIC
    dest=tmp_path/"copia.sstbackup"
    save_catalog(path,"unidades","Unidade original")
    create_backup(path,dest)
    assert dest.read_bytes().startswith(PLAIN_MAGIC)
    assert b"UNIDADE ORIGINAL" in dest.read_bytes()
    save_catalog(path,"unidades","Unidade posterior")
    with pytest.raises(ValueError):
        restore_backup(path,dest,"Ab12xy")
    previous=restore_backup(path,dest)
    assert len(list_catalog(path,"unidades"))==1
    assert previous.read_bytes().startswith(PLAIN_MAGIC)
    restore_backup(path,previous)
    assert len(list_catalog(path,"unidades"))==2

def test_unprotected_backup_corruption(path,tmp_path):
    dest=tmp_path/"copia.sstbackup"
    create_backup(path,dest)
    payload=bytearray(dest.read_bytes())
    payload[-1]^=1
    dest.write_bytes(payload)
    with pytest.raises(ValueError,match="corrompido"):
        restore_backup(path,dest)

def test_existing_password_remains_valid(path):
    from app.services.auth import _initialize, _hash
    import secrets
    _initialize(path)
    salt = secrets.token_bytes(16)
    with connect(account_path(path)) as db:
        db.execute("INSERT INTO conta(id,usuario,salt,hash) VALUES (1,?,?,?)",
                   ("teste",salt,_hash("senha antiga ficticia",salt)))
    assert authenticate(path,"teste","senha antiga ficticia")=="teste"
    change_password(path,"teste","senha antiga ficticia","083619")
    assert authenticate(path,"teste","083619")=="teste"
