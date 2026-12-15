from datetime import date
import pytest
from app.database.connection import initialize
from app.services.cadastros import save_catalog, save_employee
from app.services.atestados import save_record
from app.services.cats import save_cat, list_cats
from app.services.relatorios import report, export_excel, export_pdf

@pytest.fixture
def sample(tmp_path):
    p = tmp_path/"teste.db"
    initialize(p)
    u = save_catalog(p,"unidades","Unidade teste")
    c = save_catalog(p,"cargos","Cargo teste")
    f = save_employee(p,"=Pessoa fictícia","00000000191",u,c)
    a = save_record(p,f,date(2026,12,29),date(2027,1,3),"medico","acidente_tipico")
    b = save_record(p,f,date(2027,1,2),date(2027,1,5),"medico","doenca_comum",allow_overlap=True)
    return p,a,b

def test_cat_validation_and_edit(sample):
    p,a,b = sample
    assert save_cat(p,b,"inicial","pendente")
    with pytest.raises(ValueError):
        save_cat(p,a,"inicial","emitida")
    k = save_cat(p,a,"inicial","pendente")
    with pytest.raises(ValueError):
        save_cat(p,a,"inicial","pendente")
    save_cat(p,a,"inicial","emitida","CAT-TESTE",date(2025,1,1),k)
    assert list_cats(p)[0]["status"]=="emitida"
    with pytest.raises(ValueError):
        save_cat(p,a,"reabertura","emitida","cat-teste",date(2025,1,1))

def test_report_overlap_and_filters(sample):
    p,a,b = sample
    save_cat(p,a,"inicial","pendente")
    d = report(p,date(2027,1,1),date(2027,1,31))
    assert (d["documentos"],d["funcionarios"],d["dias"],d["cats_pendentes"])==(2,1,5,1)
    assert sum(r["dias_periodo"] for r in d["rows"])==7
    assert report(p,date(2027,1,1),date(2027,1,31),cat_status="pendente")["dias"]==3
    assert report(p,date(2027,1,1),date(2027,1,31),unit="Outra")["documentos"]==0

def test_invalid_period(sample):
    with pytest.raises(ValueError):
        report(sample[0],date(2027,2,1),date(2027,1,1))

def test_excel_export(sample,tmp_path):
    from openpyxl import load_workbook
    d = report(sample[0],date(2027,1,1),date(2027,1,31))
    destination = tmp_path/"relatorio.xlsx"
    export_excel(d,destination)
    wb = load_workbook(destination)
    assert wb["Atestados"]["A2"].data_type=="s"
    assert wb["Atestados"]["A2"].value=="=PESSOA FICTICIA"
    assert "CPF" not in [c.value for c in wb["Atestados"][1]]
    wb.close()
    export_excel(d,destination,True)
    wb = load_workbook(destination)
    assert wb["Atestados"]["B2"].value=="000.000.001-91"
    wb.close()

def test_pdf_export(sample,tmp_path):
    d = report(sample[0],date(2027,1,1),date(2027,1,31))
    destination = tmp_path/"relatorio.pdf"
    export_pdf(d,destination,True)
    assert destination.read_bytes().startswith(b"%PDF-")
    empty = report(sample[0],date(2020,1,1),date(2020,1,2))
    export_pdf(empty,destination)
    assert destination.read_bytes().startswith(b"%PDF-")


def test_live_cat_search(sample):
    from app.services.atestados import list_records
    from app.services.cats import matching_cat_records, cat_record_label
    p,a,b = sample
    records = list_records(p)
    for query in ("", "pessoa FICTICIA", "000.000.001-91", "00000000191", "unidade TESTE"):
        assert {r["id"] for r in matching_cat_records(records,query)} == {a,b}
    for query in (f"#{a}", "acidente de trabalho tipico"):
        assert [r["id"] for r in matching_cat_records(records,query)] == [a]
    assert a in {r["id"] for r in matching_cat_records(records,str(a))}
    assert [r["id"] for r in matching_cat_records(records,"doença comum")] == [b]
    assert matching_cat_records(records,"inexistente") == []
    assert cat_record_label(matching_cat_records(records,f"#{a}")[0]).startswith(f"#{a} |")
