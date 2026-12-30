from datetime import date
import secrets
import hashlib
import pytest
from app.database.connection import initialize,connect
from app.services.cadastros import save_catalog,save_employee
from app.services.atestados import save_record
from app.services.cats import save_cat
from app.services.anexos import MAX_FILE,add_attachment_bytes,attachment_data
from app.services.backups import (create_backup,verify_backup,restore_backup,
                                  MAGIC,STREAM_MAGIC,PLAIN_MAGIC,_cipher,_snapshot)

@pytest.fixture
def sample(tmp_path):
    path=tmp_path/"origem"/"dados"/"controle.db"
    target=tmp_path/"destino"/"dados"/"controle.db"
    initialize(path)
    initialize(target)
    u=save_catalog(path,"unidades","Unidade fictícia")
    c=save_catalog(path,"cargos","Cargo fictício")
    f=save_employee(path,"Pessoa fictícia","00000000191",u,c)
    day=date(2025,1,2)
    a=save_record(path,f,day,day,"medico","doenca_comum")
    cat=save_cat(path,a,"inicial","pendente")
    return path,target,a,cat

@pytest.mark.parametrize("password",["","Ab12xy"])
def test_backup_beyond_original_limits(sample,tmp_path,password):
    p,target,a,cat=sample
    expected=[]
    for index in range(14):
        prefix=b"%PDF-1.4\n"+str(index).encode()+b"\n"
        data=prefix+b"x"*(MAX_FILE-len(prefix))
        owner,record=("cat",cat) if index%2 else ("atestado",a)
        key=add_attachment_bytes(p,record,f"fixture-{index}.pdf",data,owner=owner)
        expected.append((owner,record,key,hashlib.sha256(data).digest()))
    assert p.stat().st_size>128*1024*1024
    dest=tmp_path/"grande.sstbackup"
    create_backup(p,dest,password)
    assert dest.stat().st_size>128*1024*1024
    assert verify_backup(target,dest,password)=={"version":14,"attachments":14}
    previous=restore_backup(target,dest,password)
    assert verify_backup(target,previous,password)["attachments"]==0
    for owner,record,key,digest in expected:
        assert hashlib.sha256(attachment_data(target,record,key,owner=owner)[1]).digest()==digest
    assert not list(p.parent.glob(".sst-snapshot-*"))
    assert not list(target.parent.glob(".sst-restore-*"))

def test_legacy_fernet_restore(sample,tmp_path):
    p,target,a,cat=sample
    salt=secrets.token_bytes(16)
    old=tmp_path/"antigo.sstbackup"
    old.write_bytes(MAGIC+salt+_cipher("Ab12xy",salt).encrypt(_snapshot(p)))
    assert verify_backup(target,old,"Ab12xy")["version"]==14
    restore_backup(target,old,"Ab12xy")
    with connect(target) as db:
        assert db.execute("SELECT count(*) FROM atestados").fetchone()[0]==1

@pytest.mark.parametrize("password",["","Ab12xy"])
@pytest.mark.parametrize("damage",["truncate","append","flip"])
def test_damaged_stream_does_not_replace_target(sample,tmp_path,password,damage):
    p,target,a,cat=sample
    save_catalog(target,"unidades","Preservar")
    dest=tmp_path/"danificado.sstbackup"
    create_backup(p,dest,password)
    raw=bytearray(dest.read_bytes())
    assert raw.startswith(STREAM_MAGIC if password else PLAIN_MAGIC)
    if damage=="truncate":
        del raw[-1:]
    elif damage=="append":
        raw.extend(b"x")
    else:
        raw[len(raw)//2]^=1
    dest.write_bytes(raw)
    with pytest.raises(ValueError):
        restore_backup(target,dest,password)
    with connect(target) as db:
        assert db.execute("SELECT nome FROM unidades").fetchone()[0]=="PRESERVAR"
    assert not list(target.parent.glob(".sst-restore-*"))
    assert not (target.parent.parent/"backups").exists()

def test_single_file_limit_kept(sample):
    p,target,a,cat=sample
    with pytest.raises(ValueError,match="10 MiB"):
        add_attachment_bytes(p,a,"grande.pdf",b"%PDF-"+b"x"*MAX_FILE)
