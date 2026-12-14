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
    create_account(path,"teste","senha ficticia 123")
    assert authenticate(path,"TESTE","senha ficticia 123")=="teste"
    assert authenticate(path,"teste","incorreta") is None
    change_password(path,"teste","senha ficticia 123","nova senha ficticia")
    assert authenticate(path,"teste","nova senha ficticia")=="teste"
    with connect(account_path(path)) as db:
        row=db.execute("SELECT salt,hash FROM conta").fetchone()
        assert len(row["salt"])==16 and len(row["hash"])==32

def test_lockout(path):
    create_account(path,"teste","senha ficticia 123")
    for _ in range(5):
        assert authenticate(path,"teste","incorreta",now=1000) is None
    with pytest.raises(ValueError):
        authenticate(path,"teste","senha ficticia 123",now=1001)
    assert authenticate(path,"teste","senha ficticia 123",now=1301)=="teste"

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
    create_account(path,"teste","senha ficticia 123")
    save_catalog(path,"unidades","Unidade original")
    backup=tmp_path/"copia.sstbackup"
    create_backup(path,backup,"senha backup ficticia")
    assert b"Unidade original" not in backup.read_bytes()
    save_catalog(path,"unidades","Unidade posterior")
    with pytest.raises(ValueError):
        restore_backup(path,backup,"senha backup errada")
    assert len(list_catalog(path,"unidades"))==2
    previous=restore_backup(path,backup,"senha backup ficticia")
    assert previous.exists()
    assert len(list_catalog(path,"unidades"))==1
    assert authenticate(path,"teste","senha ficticia 123")=="teste"
    assert recent(path)[0]["acao"]=="backup_restaurado"

def test_tampered_backup(path,tmp_path):
    dest=tmp_path/"copia.sstbackup"
    create_backup(path,dest,"senha backup ficticia")
    raw=bytearray(dest.read_bytes())
    raw[-8]^=1
    dest.write_bytes(raw)
    with pytest.raises(ValueError):
        restore_backup(path,dest,"senha backup ficticia")
