import pytest
from datetime import date
from openpyxl import Workbook
from app.database.connection import initialize,connect
from app.services.cadastros import save_catalog,save_employee,list_employees
from app.services.atestados import save_record
from app.services.anexos import add_attachment_bytes,attachment_data
from app.services.employee_import import (read_employees,preview_import,apply_import,
    WorkbookRows,SourceRow,import_counts,_parse_rows)

@pytest.fixture
def existing(tmp_path):
    path=tmp_path/"dados"/"controle.db"
    initialize(path)
    unit=save_catalog(path,"unidades","UNIDADE A")
    role=save_catalog(path,"cargos","CARGO A")
    person=save_employee(path,"Pessoa anterior","00000000191",unit,role)
    day=date(2025,1,2)
    record=save_record(path,person,day,day,"medico","doenca_comum")
    data=b"%PDF-1.4\nfixture"
    attach=add_attachment_bytes(path,record,"fixture.pdf",data)
    return path,person,record,attach,data

def test_import_preserves_existing_and_history(existing,tmp_path):
    path,person,record,attach,data=existing
    book=Workbook()
    book.active.append(["Cód Emp","Nome","CPF"])
    book.active.append(["999","Pessoa anterior","00000000191"])
    book.active.append(["999","Pessoa nova",272])
    book.active.append(["999","Pessoa nova",272])
    book.active.append(["999","Invalido","00000000000"])
    src=tmp_path/"ficticio.xlsx"
    book.save(src)
    book.close()
    rows=read_employees(src)
    assert not rows.has_unit and rows.rows[1].cpf=="00000000272"
    preview=preview_import(path,rows,"UNIDADE B",True)
    assert import_counts(preview)=={"conflict":1,"new":1,"duplicate":1,"invalid":1}
    assert apply_import(path,rows,preview,"UNIDADE B",True)==1
    result={r["cpf"]:r for r in list_employees(path)}
    assert result["00000000191"]["id"]==person
    assert result["00000000191"]["unidade"]=="UNIDADE A"
    assert result["00000000272"]["unidade"]=="UNIDADE B"
    assert result["00000000272"]["cargo"]=="NAO INFORMADO"
    assert result["00000000272"]["matricula"] is None
    assert attachment_data(path,record,attach)[1]==data
    with connect(path) as db:
        assert db.execute("SELECT funcionario_id FROM atestados WHERE id=?",(record,)).fetchone()[0]==person
        assert db.execute("PRAGMA foreign_key_check").fetchone() is None
    second=preview_import(path,rows,"UNIDADE B",True)
    assert apply_import(path,rows,second,"UNIDADE B",True)==0

def test_mixed_units_require_explicit_per_row(existing):
    path,*_=existing
    rows=_parse_rows([["Nome","CPF","Unidade","Cargo"],
                     ["Nova","00000000272","MATRIZ / COZINHA","Cargo"],
                     ["Outra","00000000353","","Cargo"]])
    plan=preview_import(path,rows,"IGNORADA",True)
    assert import_counts(plan)=={"new":1,"invalid":1}
    assert apply_import(path,rows,plan,"IGNORADA",True)==1

def test_missing_role_requires_consent_and_conflicting_cpf(existing):
    path,*_=existing
    rows=WorkbookRows((SourceRow(2,"Nova","00000000272"),),False)
    assert import_counts(preview_import(path,rows,"U",False))=={"invalid":1}
    rows=WorkbookRows((SourceRow(2,"Nova","00000000272","A","C"),
                       SourceRow(3,"Nova","00000000272","B","C")),True)
    plan=preview_import(path,rows)
    assert import_counts(plan)=={"conflict":2}
    assert apply_import(path,rows,plan)==0

def test_stale_preview_not_applied(existing):
    path,*_=existing
    rows=WorkbookRows((SourceRow(2,"Nova","00000000272"),),False)
    plan=preview_import(path,rows,"U",True)
    u=save_catalog(path,"unidades","U")
    c=save_catalog(path,"cargos","C")
    save_employee(path,"Outra","00000000272",u,c)
    with pytest.raises(ValueError,match="prévia"):
        apply_import(path,rows,plan,"U",True)


def test_legacy_xls_layout(tmp_path,existing):
    import xlwt
    path,*_=existing
    book=xlwt.Workbook()
    sheet=book.add_sheet("Exportacao")
    for i,row in enumerate([["Cód Emp","Nome","CPF"],["999","Pessoa nova","00000000272"]]):
        for j,value in enumerate(row):
            sheet.write(i,j,value)
    file=tmp_path/"ficticio.xls"
    book.save(str(file))
    rows=read_employees(file)
    assert len(rows.rows)==1 and not rows.has_unit
    plan=preview_import(path,rows,"UNIDADE B",True)
    assert import_counts(plan)=={"new":1}
    assert apply_import(path,rows,plan,"UNIDADE B",True)==1


def test_payroll_headers_and_department_mapping(existing):
    path,*_=existing
    rows=_parse_rows([["Cód Emp","Nome","Descrição cargo","Descrição Dpto","CPF"],
                      ["999","Pessoa nova","COZINHEIRO","COZINHA MATRIZ PATOS","00000000272"],
                      ["999","Outra pessoa","AUXILIAR","DEPARTAMENTO NÃO MAPEADO","00000000353"]])
    assert rows.has_unit
    plan=preview_import(path,rows)
    assert import_counts(plan)=={"new":1,"invalid":1}
    assert plan[0].row.unit=="MATRIZ / COZINHA"
    assert plan[0].row.role=="COZINHEIRO"
    assert "Departamento sem unidade confirmada" in plan[1].reason
    assert apply_import(path,rows,plan)==1

def test_explicit_unit_overrides_department(existing):
    path,*_=existing
    rows=_parse_rows([["Nome","CPF","Descrição cargo","Descrição Dpto","Unidade"],
                     ["Nova","00000000272","AUXILIAR","DEPARTAMENTO NÃO MAPEADO","UNIDADE B"]])
    plan=preview_import(path,rows)
    assert plan[0].row.unit=="UNIDADE B"
    assert plan[0].status=="new"
    rows=_parse_rows([["Nome","CPF","Descrição cargo"],["Nova","00000000272","AUXILIAR"]])
    assert not rows.has_unit
    assert preview_import(path,rows,"UNIDADE B")[0].row.role=="AUXILIAR"

def test_duplicate_role_alias_rejected():
    with pytest.raises(ValueError,match="equivalentes"):
        _parse_rows([["Nome","CPF","Cargo","Descrição cargo"],["Nova","00000000272","A","B"]])
