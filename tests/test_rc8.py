from datetime import date
import pytest
from app.database.connection import initialize,connect
from app.services.cadastros import save_catalog,save_employee
from app.services.atestados import save_record,list_records,delete_record
from app.services.cats import save_cat
from app.services.anexos import add_attachment_bytes,list_attachments
from app.services.cid import save_manual_cid,search_cid
from app.services.auth import create_account,authenticate,change_username,account_path
from app.services.audit import recent

@pytest.fixture
def sample(tmp_path):
    p=tmp_path/"dados"/"controle.db"
    initialize(p)
    u=save_catalog(p,"unidades","Unidade fictícia")
    c=save_catalog(p,"cargos","Cargo fictício")
    f=save_employee(p,"Pessoa fictícia","00000000191",u,c)
    return p,f

def test_delete_record_and_own_documents(sample):
    p,f=sample
    day=date(2025,1,2)
    save_manual_cid(p,"A00","EXEMPLO FICTICIO")
    a=save_record(p,f,day,day,"medico","doenca_comum",cid_codes=["A00"])
    add_attachment_bytes(p,a,"teste.pdf",b"%PDF-1.4\nfixture")
    delete_record(p,a)
    assert not list_records(p)
    assert not list_attachments(p,a)
    with connect(p) as db:
        assert db.execute("SELECT count(*) FROM atestado_cids").fetchone()[0]==0
        assert db.execute("PRAGMA foreign_key_check").fetchone() is None
    assert search_cid(p,"A00")[1]==1
    assert any(r["entidade"]=="atestados" and r["acao"]=="DELETE" and r["registro_id"]==a for r in recent(p))
    b=save_record(p,f,day,day,"medico","doenca_comum")
    assert b>a
    with pytest.raises(ValueError,match="não encontrado"):
        delete_record(p,a)

def test_block_deleting_atestado_with_cat(sample):
    p,f=sample
    day=date(2025,1,2)
    a=save_record(p,f,day,day,"medico","acidente_tipico")
    cat=save_cat(p,a,"inicial","pendente")
    add_attachment_bytes(p,a,"atestado.pdf",b"%PDF-1.4\nfixture")
    add_attachment_bytes(p,cat,"cat.pdf",b"%PDF-1.4\nfixture",owner="cat")
    with pytest.raises(ValueError,match="CAT vinculada"):
        delete_record(p,a)
    assert len(list_records(p))==1
    assert len(list_attachments(p,a))==1
    assert len(list_attachments(p,cat,owner="cat"))==1

def test_rename_account_keeps_password(sample):
    p,_=sample
    create_account(p,"Usuário antigo","083619")
    with connect(account_path(p)) as db:
        before=tuple(db.execute("SELECT salt,hash FROM conta").fetchone())
    with pytest.raises(ValueError):
        change_username(p,"Usuario antigo","999999","Novo usuário")
    assert authenticate(p,"Usuario antigo","083619")=="USUARIO ANTIGO"
    assert change_username(p,"Usuario antigo","083619","Novo usuário")=="NOVO USUARIO"
    assert authenticate(p,"Usuario antigo","083619") is None
    assert authenticate(p,"novo usuário","083619")=="NOVO USUARIO"
    with connect(account_path(p)) as db:
        assert tuple(db.execute("SELECT salt,hash FROM conta").fetchone())==before

def test_cid_origin_before_limit(sample):
    p,_=sample
    with connect(p) as db:
        db.execute("INSERT INTO cid_catalogo(codigo,descricao) VALUES ('A00','EXEMPLO')")
    save_manual_cid(p,"B00","EXEMPLO")
    rows,total=search_cid(p,"exemplo",limit=1,origin="manual")
    assert total==1 and rows[0]["codigo"]=="B00"
