from datetime import date
import zipfile
import pytest
from app.database.connection import initialize,connect
from app.services.cadastros import save_catalog,save_employee
from app.services.medicos import save_doctor,list_doctors,HomonymError
from app.services.cid import format_code,import_catalog,search_cid,catalog_count,save_manual_cid
from app.services.atestados import save_record,list_records
from app.services.backups import create_backup,restore_backup,verify_backup

@pytest.fixture
def sample(tmp_path):
    p=tmp_path/"dados"/"controle.db"
    initialize(p)
    u=save_catalog(p,"unidades","Unidade fictícia")
    c=save_catalog(p,"cargos","Cargo fictício")
    f=save_employee(p,"Pessoa fictícia","00000000191",u,c)
    return p,f

def test_doctor(sample):
    p,f=sample
    key=save_doctor(p,"João Médico")
    row=list_doctors(p)[0]
    assert row["nome"]=="JOAO MEDICO" and row["crm"] is None
    with pytest.raises(HomonymError):
        save_doctor(p,"joao medico")
    second=save_doctor(p,"JOÃO MÉDICO",allow_homonym=True)
    assert second!=key
    assert save_doctor(p,"João Médico",doctor_id=key)==key
    with pytest.raises(ValueError):
        save_doctor(p," ")

def test_archive_and_search(sample,tmp_path):
    p,f=sample
    dest=tmp_path/"CID10CSV.zip"
    # Synthetic codes only: verify the real file structure and count guard without
    # representing the synthetic descriptions as an official clinical dictionary.
    categories="CAT;DESCRICAO\nA00;Categoria fictícia\n"
    subcategories=["SUBCAT;DESCRICAO","A000;Condição fictícia de teste"]
    for letter in "BCDEFGHIJKLMNOP":
        for i in range(1000):
            subcategories.append(f"{letter}{i:03d};Exemplo sintético")
    with zipfile.ZipFile(dest,"w",compression=zipfile.ZIP_DEFLATED) as z:
        z.writestr("CID-10-CATEGORIAS.CSV",categories.encode("latin-1"))
        z.writestr("CID-10-SUBCATEGORIAS.CSV","\n".join(subcategories).encode("latin-1"))
    assert import_catalog(p,dest)==15002
    assert catalog_count(p)==15002
    rows,total=search_cid(p,"a000")
    assert rows[0]=={"codigo":"A00.0","descricao":"CONDICAO FICTICIA DE TESTE","origem":"importado"}
    assert total==1
    assert search_cid(p,"condição teste")[1]==1
    bad=tmp_path/"incompleto.zip"
    with zipfile.ZipFile(bad,"w") as z:
        z.writestr("CID-10-CATEGORIAS.CSV",categories)
    with pytest.raises(ValueError):
        import_catalog(p,bad)
    assert catalog_count(p)==15002
    save_manual_cid(p,"QD85","Descrição manual fictícia")
    import_catalog(p,dest)
    assert search_cid(p,"QD85")[0][0]["origem"]=="manual"

def test_atestado_snapshots_and_backup(sample,tmp_path):
    p,f=sample
    with connect(p) as db:
        db.execute("INSERT INTO cid_catalogo(codigo,descricao) VALUES ('A00.0','EXEMPLO FICTICIO')")
    doc=save_doctor(p,"Médico fictício")
    d=date(2025,1,2)
    a=save_record(p,f,d,d,"medico","doenca_comum",cid_code="a000",doctor_id=doc)
    row=list_records(p)[0]
    assert (row["cid_codigo"],row["cid_descricao"],row["medico_id"],row["medico_nome"])==("A00.0","EXEMPLO FICTICIO",doc,"MEDICO FICTICIO")
    save_doctor(p,"Nome alterado",active=False,doctor_id=doc)
    save_record(p,f,d,d,"medico","doenca_comum",record_id=a,cid_code="A00.0",doctor_id=doc)
    assert list_records(p)[0]["medico_nome"]=="MEDICO FICTICIO"
    with pytest.raises(ValueError):
        save_record(p,f,d,d,"medico","doenca_comum",allow_overlap=True,doctor_id=doc)
    with pytest.raises(ValueError):
        save_record(p,f,d,d,"medico","doenca_comum",allow_overlap=True,cid_code="Z99.9")
    dest=tmp_path/"copia.sstbackup"
    create_backup(p,dest)
    assert verify_backup(p,dest)["version"]==10
    save_record(p,f,d,d,"medico","doenca_comum",record_id=a)
    assert list_records(p)[0]["cid_codigo"] is None
    restore_backup(p,dest)
    assert list_records(p)[0]["cid_codigo"]=="A00.0"
    assert list_doctors(p)[0]["ativo"]==0
    assert catalog_count(p)==1

@pytest.mark.parametrize("value,expected",[("a00","A00"),("a000","A00.0"),("A00.0","A00.0")])
def test_format_code(value,expected):
    assert format_code(value)==expected


def test_manual_multiple_cids(sample,tmp_path):
    p,f=sample
    assert save_manual_cid(p,"a000","Descrição fictícia")=="A00.0"
    assert save_manual_cid(p,"QD85","Exemplo fictício CID-11")=="QD85"
    with pytest.raises(ValueError):
        save_manual_cid(p,"A00.0","Duplicado")
    assert search_cid(p,"descrição")[0][0]["origem"]=="manual"
    d=date(2025,1,2)
    a=save_record(p,f,d,d,"medico","doenca_comum",cid_codes=["A000","QD85","A00.0"])
    assert [r["codigo"] for r in list_records(p)[0]["cids"]]==["A00.0","QD85"]
    assert list_records(p)[0]["dias"]==1
    dest=tmp_path/"multi.sstbackup"
    create_backup(p,dest)
    save_record(p,f,d,d,"medico","doenca_comum",record_id=a,cid_codes=["QD85"])
    assert len(list_records(p)[0]["cids"])==1
    restore_backup(p,dest)
    assert len(list_records(p)[0]["cids"])==2
