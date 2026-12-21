from datetime import date
import pytest
from app.database.connection import initialize,connect
from app.services.cadastros import save_catalog,save_employee
from app.services.atestados import save_record
from app.services.anexos import add_attachment,list_attachments,attachment_data,save_attachment_copy,remove_attachment
from app.services.backups import create_backup,restore_backup
from app.services.audit import recent

@pytest.fixture
def sample(tmp_path):
    path = tmp_path/"dados"/"controle.db"
    initialize(path)
    u = save_catalog(path,"unidades","Unidade ficticia")
    c = save_catalog(path,"cargos","Cargo ficticio")
    f = save_employee(path,"Pessoa ficticia","00000000191",u,c)
    day = date(2026,12,14)
    a = save_record(path,f,day,day,"medico","doenca_comum")
    b = save_record(path,f,day,day,"comparecimento","outro",False)
    return path,a,b

def test_attachment_copy_and_audit(sample,tmp_path):
    path,a,b = sample
    source = tmp_path/"documento.pdf"
    raw = b"%PDF-1.4\n%fixture only\n"
    source.write_bytes(raw)
    key = add_attachment(path,a,source)
    source.unlink()
    assert list_attachments(path,b)==[]
    assert attachment_data(path,a,key)==("documento.pdf",raw)
    with pytest.raises(ValueError):
        attachment_data(path,b,key)
    destination = tmp_path/"copia.pdf"
    save_attachment_copy(path,a,key,destination)
    assert destination.read_bytes()==raw
    remove_attachment(path,a,key)
    assert list_attachments(path,a)==[]
    actions = [r["acao"] for r in recent(path) if r["entidade"]=="anexos"]
    assert actions[:3]==["DELETE","anexo_copia","INSERT"]

def test_attachment_validation(sample,tmp_path,monkeypatch):
    from app.services import anexos
    path,a,b = sample
    source = tmp_path/"documento.png"
    source.write_bytes(b"not png")
    with pytest.raises(ValueError):
        add_attachment(path,a,source)
    source.write_bytes(b"\x89PNG\r\n\x1a\nfixture")
    key = add_attachment(path,a,source)
    with pytest.raises(ValueError):
        add_attachment(path,a,source)
    with pytest.raises(ValueError):
        save_attachment_copy(path,a,key,tmp_path/"wrong.exe")
    monkeypatch.setattr(anexos,"MAX_FILE",4)
    with pytest.raises(ValueError):
        add_attachment(path,b,source)

@pytest.mark.parametrize("password",["","Ab12xy"])
def test_attachments_backup(sample,tmp_path,password):
    path,a,b = sample
    source = tmp_path/"documento.jpg"
    raw = b"\xff\xd8\xfffixture"
    source.write_bytes(raw)
    key = add_attachment(path,a,source)
    dest = tmp_path/"copia.sstbackup"
    create_backup(path,dest,password)
    remove_attachment(path,a,key)
    restore_backup(path,dest,password)
    assert attachment_data(path,a,key)[1]==raw

def test_legacy_v3_backup(sample,tmp_path):
    from app.services.backups import _snapshot,PLAIN_MAGIC
    import hashlib
    path,a,b = sample
    # Reconstruct the pre-v4 schema, removing v5 and v4 additions.
    with connect(path) as db:
        for table in ("unidades","cargos","medicos"):
            db.execute(f"ALTER TABLE {table} DROP COLUMN excluido")
        db.execute("DROP TABLE cat_anexos")
        db.execute("ALTER TABLE cats DROP COLUMN observacoes")
        db.execute("DROP TABLE atestado_cids")
        for column in ("medico_uf","medico_crm","medico_nome","medico_id","cid_descricao","cid_codigo"):
            db.execute(f"ALTER TABLE atestados DROP COLUMN {column}")
        db.execute("DROP TABLE medicos")
        db.execute("DROP TABLE cid_catalogo")
        for column in ("criado_em","sha256","conteudo"):
            db.execute(f"ALTER TABLE anexos DROP COLUMN {column}")
        db.execute("PRAGMA user_version=3")
    raw = _snapshot(path)
    dest = tmp_path/"legado.sstbackup"
    dest.write_bytes(PLAIN_MAGIC+hashlib.sha256(raw).digest()+raw)
    initialize(path)
    restore_backup(path,dest)
    with connect(path) as db:
        assert db.execute("PRAGMA user_version").fetchone()[0]==10
        assert db.execute("SELECT count(*) FROM atestados").fetchone()[0]==2
