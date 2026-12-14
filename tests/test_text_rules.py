from datetime import date
import pytest
from app.database.connection import initialize,connect
from app.services.text_rules import mask_cpf
from app.services.cadastros import save_catalog,save_employee,list_catalog,list_employees
from app.services.atestados import save_record,list_records
from app.services.cats import save_cat,list_cats
from app.services.auth import create_account,authenticate
from app.services.relatorios import report

@pytest.mark.parametrize("raw,expected",[
    ("",""),("0","0"),("0000","000.0"),("0000001","000.000.1"),
    ("0000000019","000.000.001-9"),("00000000191","000.000.001-91"),
    ("000.000.001-91","000.000.001-91")])
def test_mask(raw,expected):
    assert mask_cpf(raw)==expected

def test_storage_normalization(tmp_path):
    p=tmp_path/"dados"/"controle.db"
    initialize(p)
    u=save_catalog(p,"unidades","  São  José ")
    c=save_catalog(p,"cargos","auxiliar de Cozinha")
    f=save_employee(p,"João da Silva","000.000.001-91",u,c,"má-01")
    assert list_catalog(p,"unidades")[0]["nome"]=="SAO JOSE"
    assert list_catalog(p,"cargos")[0]["nome"]=="AUXILIAR DE COZINHA"
    assert list_employees(p)[0]["nome"]=="JOAO DA SILVA"
    assert list_employees(p)[0]["matricula"]=="MA-01"
    assert list_employees(p)[0]["cpf"]=="00000000191"
    with pytest.raises(ValueError):
        save_catalog(p,"unidades","são josé")
    d=date(2025,1,2)
    a=save_record(p,f,d,d,"medico","acidente_tipico",notes="Revisão\nAtestação")
    assert list_records(p)[0]["observacoes"]=="REVISAO\nATESTACAO"
    save_cat(p,a,"inicial","emitida","cat-é01",d)
    assert list_cats(p)[0]["numero"]=="CAT-E01"
    with pytest.raises(ValueError):
        save_cat(p,a,"reabertura","emitida","CAT-E01",d)
    assert report(p,d,d,query="João",unit="São José")["documentos"]==1
    create_account(p,"Cíntia","083619")
    assert authenticate(p,"cintia","083619")=="CINTIA"

def test_legacy_catalog_no_duplicate_or_rewrite(tmp_path):
    p=tmp_path/"dados"/"controle.db"
    initialize(p)
    with connect(p) as db:
        db.execute("INSERT INTO unidades(nome) VALUES ('São José')")
    with pytest.raises(ValueError):
        save_catalog(p,"unidades","SAO JOSE")
    row=list_catalog(p,"unidades")[0]
    assert row["nome"]=="São José"
    save_catalog(p,"unidades",row["nome"],item_id=row["id"])
    assert list_catalog(p,"unidades")[0]["nome"]=="SAO JOSE"
