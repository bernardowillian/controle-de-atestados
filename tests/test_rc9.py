from datetime import date
import pytest
from app.database.connection import initialize,connect
from app.services.cadastros import save_catalog,save_employee,list_catalog,list_employees,delete_catalog,delete_employee,employee_dependencies,catalog_status
from app.services.medicos import save_doctor,delete_doctor,list_doctors
from app.services.atestados import save_record,list_records,MOTIVOS
from app.services.cats import save_cat,list_cats,matching_cat_records
from app.services.cid import save_manual_cid,catalog_count
from app.services.anexos import add_attachment_bytes
from app.services.backups import create_backup,restore_backup,verify_backup

@pytest.fixture
def sample(tmp_path):
    p=tmp_path/"dados"/"controle.db"
    initialize(p)
    u=save_catalog(p,"unidades","Unidade fictícia")
    c=save_catalog(p,"cargos","Cargo fictício")
    f=save_employee(p,"Pessoa fictícia","00000000191",u,c)
    return p,u,c,f

def test_all_reasons_can_have_cat(sample):
    p,u,c,f=sample
    d=date(2025,1,2)
    for reason in MOTIVOS:
        a=save_record(p,f,d,d,"medico",reason,allow_overlap=True)
        cat=save_cat(p,a,"inicial","pendente")
        save_record(p,f,d,d,"medico","doenca_comum",record_id=a,allow_overlap=True)
    assert len(list_cats(p))==len(MOTIVOS)
    assert len(matching_cat_records(list_records(p),""))==len(MOTIVOS)
    with pytest.raises(ValueError):
        save_cat(p,99999,"inicial","pendente")

def test_catalog_and_doctor_deletion_preserves_links(sample,tmp_path):
    p,u,c,f=sample
    doctor=save_doctor(p,"Médico fictício")
    d=date(2025,1,2)
    a=save_record(p,f,d,d,"medico","doenca_comum",doctor_id=doctor)
    assert delete_catalog(p,"unidades",u)=="retained"
    assert delete_catalog(p,"cargos",c)=="retained"
    assert delete_doctor(p,doctor)=="retained"
    assert all(catalog_status(list_catalog(p,t)[0])=="Excluído" for t in ("unidades","cargos"))
    assert catalog_status(list_doctors(p)[0])=="Excluído"
    assert list_employees(p)[0]["unidade_excluida"]==1
    assert list_records(p)[0]["medico_excluido"]==1
    assert list_records(p)[0]["unidade_historica"]=="UNIDADE FICTICIA"
    assert list_records(p)[0]["medico_nome"]=="MEDICO FICTICIO"
    # Existing relationships can be edited, but not assigned to new records.
    save_employee(p,"Pessoa editada","00000000191",u,c,employee_id=f)
    save_record(p,f,d,d,"medico","doenca_comum",record_id=a,doctor_id=doctor)
    with pytest.raises(ValueError):
        save_employee(p,"Outra","00000000272",u,c)
    with pytest.raises(ValueError):
        save_record(p,f,d,d,"medico","doenca_comum",allow_overlap=True,doctor_id=doctor)
    with pytest.raises(ValueError):
        save_catalog(p,"unidades","Outra",item_id=u)
    with pytest.raises(ValueError):
        save_doctor(p,"Outra",doctor_id=doctor)
    dest=tmp_path/"copia.sstbackup"
    create_backup(p,dest)
    assert verify_backup(p,dest)["version"]==10
    restore_backup(p,dest)
    assert list_doctors(p)[0]["excluido"]==1

def test_unlinked_catalogs_are_removed_and_ids_not_reused(sample):
    p,_,_,_=sample
    u=save_catalog(p,"unidades","Sem vínculo")
    m=save_doctor(p,"Sem vínculo")
    assert delete_catalog(p,"unidades",u)=="deleted"
    assert delete_doctor(p,m)=="deleted"
    assert save_catalog(p,"unidades","Sem vínculo")>u
    assert save_doctor(p,"Sem vínculo")>m

def test_employee_cascade_keeps_shared_catalogs_and_other_records(sample):
    p,u,c,f=sample
    other=save_employee(p,"Outra pessoa","00000000272",u,c)
    doctor=save_doctor(p,"Médico")
    save_manual_cid(p,"A00","EXEMPLO")
    d=date(2025,1,2)
    a=save_record(p,f,d,d,"medico","doenca_comum",doctor_id=doctor,cid_codes=["A00"])
    b=save_record(p,other,d,d,"medico","doenca_comum",doctor_id=doctor)
    cat=save_cat(p,a,"inicial","emitida","FICTICIA",d)
    other_cat=save_cat(p,b,"inicial","pendente")
    add_attachment_bytes(p,a,"a.pdf",b"%PDF-1.4\nfixture")
    add_attachment_bytes(p,cat,"cat.pdf",b"%PDF-1.4\nfixture",owner="cat")
    assert employee_dependencies(p,f)=={"atestados":1,"cats":1,"anexos":2}
    delete_employee(p,f)
    assert [r["id"] for r in list_employees(p)]==[other]
    assert [r["id"] for r in list_records(p)]==[b]
    assert [r["id"] for r in list_cats(p)]==[other_cat]
    assert catalog_count(p)==1 and len(list_doctors(p))==1
    with connect(p) as db:
        for table in ("anexos","cat_anexos","atestado_cids"):
            assert db.execute(f"SELECT count(*) FROM {table}").fetchone()[0]==0
        assert db.execute("PRAGMA foreign_key_check").fetchone() is None
        assert db.execute("SELECT 1 FROM auditoria WHERE entidade='funcionarios' AND acao='DELETE' AND registro_id=?",(f,)).fetchone()
    assert save_employee(p,"Novo","00000000191",u,c)>other
