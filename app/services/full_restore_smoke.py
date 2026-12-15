"""End-to-end recovery of every operational table into a separate database."""
from datetime import date
from pathlib import Path
from app.database.connection import connect, initialize
from app.services.auth import create_account, authenticate
from app.services.cadastros import save_catalog, save_employee, delete_catalog
from app.services.medicos import save_doctor, delete_doctor
from app.services.cid import save_manual_cid
from app.services.atestados import save_record
from app.services.cats import save_cat
from app.services.anexos import add_attachment_bytes, attachment_data
from app.services.backups import create_backup, restore_backup, verify_backup

def rows(path):
    with connect(path) as db:
        tables=[r[0] for r in db.execute(
            "SELECT name FROM sqlite_master WHERE type='table' AND name NOT LIKE 'sqlite_%' ORDER BY name")]
        return {table:[tuple(r) for r in db.execute('SELECT * FROM "'+table+'" ORDER BY rowid')]
                for table in tables}

def run_full_restore(root,password):
    root=Path(root)
    source=root/"origem"/"dados"/"controle.db"
    target=root/"destino"/"dados"/"controle.db"
    initialize(source)
    initialize(target)
    create_account(source,"Operador origem","083619")
    create_account(target,"Operador destino","294831")
    unit=save_catalog(source,"unidades","Unidade fictícia")
    role=save_catalog(source,"cargos","Cargo fictício")
    person=save_employee(source,"Pessoa fictícia","00000000191",unit,role,registration="FICTICIO")
    doctor=save_doctor(source,"Médico fictício")
    with connect(source) as db:
        db.execute("INSERT INTO cid_catalogo(codigo,descricao,origem) VALUES ('A00','EXEMPLO IMPORTADO','importado')")
    save_manual_cid(source,"B00","EXEMPLO MANUAL")
    day=date(2025,1,2)
    record=save_record(source,person,day,date(2025,1,4),"medico","doenca_comum",
                       notes="Observação fictícia",doctor_id=doctor,cid_codes=["A00","B00"])
    cat=save_cat(source,record,"inicial","emitida","CAT-FICTICIA",day,notes="Observação CAT")
    pdf=b"%PDF-1.4\nFICTICIO ATESTADO\n"
    cat_pdf=b"%PDF-1.4\nFICTICIO CAT\n"
    a=add_attachment_bytes(source,record,"atestado.pdf",pdf)
    c=add_attachment_bytes(source,cat,"cat.pdf",cat_pdf,owner="cat")
    assert delete_catalog(source,"unidades",unit)=="retained"
    assert delete_catalog(source,"cargos",role)=="retained"
    assert delete_doctor(source,doctor)=="retained"
    expected=rows(source)
    assert set(expected)=={"unidades","cargos","funcionarios","medicos","cid_catalogo",
                           "atestados","atestado_cids","cats","anexos","cat_anexos","auditoria"}
    assert all(expected.values())
    backup=root/"integral.sstbackup"
    create_backup(source,backup,password)
    assert verify_backup(target,backup,password)=={"version":8,"attachments":2}
    save_catalog(target,"unidades","Base anterior")
    previous=restore_backup(target,backup,password)
    assert previous.is_file()
    assert verify_backup(target,previous,password)["attachments"]==0
    restored=rows(target)
    assert set(restored)==set(expected)
    for table in expected:
        if table=="auditoria":
            assert restored[table][:-1]==expected[table]
        else:
            assert restored[table]==expected[table], table
    with connect(target) as db:
        assert db.execute("PRAGMA integrity_check").fetchone()[0]=="ok"
        assert db.execute("PRAGMA foreign_key_check").fetchone() is None
        assert db.execute("SELECT acao FROM auditoria ORDER BY id DESC LIMIT 1").fetchone()[0]=="backup_restaurado"
    assert attachment_data(target,record,a)[1]==pdf
    assert attachment_data(target,cat,c,owner="cat")[1]==cat_pdf
    assert authenticate(target,"Operador destino","294831")=="OPERADOR DESTINO"
    assert authenticate(target,"Operador origem","083619") is None
