from datetime import date
from app.database.connection import initialize
from app.services.cadastros import save_catalog,save_employee
from app.services.atestados import save_record
from app.services.cats import save_cat
from app.services.anexos import add_attachment_bytes
from app.services.overview import calendar_records,calendar_weeks,upcoming_returns,overview

def sample(tmp_path):
    p=tmp_path/"dados"/"controle.db"
    initialize(p)
    u=save_catalog(p,"unidades","Unidade fictícia")
    c=save_catalog(p,"cargos","Cargo fictício")
    f=save_employee(p,"Pessoa fictícia","00000000191",u,c)
    return p,f

def test_calendar_overlaps_and_boundaries(tmp_path):
    p,f=sample(tmp_path)
    a=save_record(p,f,date(2026,11,28),date(2026,12,9),"medico","doenca_comum")
    b=save_record(p,f,date(2026,12,2),date(2026,12,3),"medico","acidente_tipico",allow_overlap=True)
    c=save_record(p,f,date(2026,12,31),date(2027,1,3),"medico","doenca_comum")
    d=save_record(p,f,date(2026,12,5),date(2026,12,5),"comparecimento","outro",absence=False,minutes=60)
    save_record(p,f,date(2027,2,1),date(2027,2,1),"medico","doenca_comum")
    rows=calendar_records(p,2026,12)
    assert {r["id"] for r in rows}=={a,b,c,d}
    assert all("cpf" not in r and "observacoes" not in r for r in rows)
    weeks=calendar_weeks(2026,12,rows)
    first={bar["record"]["id"]:bar for bar in weeks[0]["bars"]}
    assert first[a]["first"]==1 and first[a]["last"]==6
    assert first[a]["before"] and first[a]["after"]
    assert first[a]["lane"]!=first[b]["lane"]
    assert not first[d]["record"]["afastamento"]
    second=next(bar for bar in weeks[1]["bars"] if bar["record"]["id"]==a)
    assert second["first"]==0 and second["last"]==2 and not second["after"]
    last=next(bar for bar in weeks[-1]["bars"] if bar["record"]["id"]==c)
    assert last["after"]
    jan=calendar_weeks(2027,1,calendar_records(p,2027,1))
    assert jan[0]["bars"][0]["before"] and jan[0]["bars"][0]["last"]==6

def test_returns_and_dashboard(tmp_path):
    p,f=sample(tmp_path)
    today=date(2026,12,15)
    a=save_record(p,f,date(2026,12,11),date(2026,12,14),"medico","doenca_comum")
    b=save_record(p,f,today,date(2026,12,16),"medico","doenca_comum")
    c=save_record(p,f,date(2026,12,16),date(2026,12,18),"medico","doenca_comum",allow_overlap=True)
    save_record(p,f,date(2026,12,19),date(2026,12,19),"comparecimento","outro",absence=False)
    save_cat(p,a,"inicial","pendente")
    add_attachment_bytes(p,a,"teste.pdf",b"%PDF-1.4\nfixture")
    result=overview(p,today)
    assert result["atestados_mes"]==4 and result["afastados"]==1
    assert result["dias_mes"]==8
    assert result["cats_pendentes"]==1 and result["sem_anexo"]==3
    assert [r["retorno"] for r in result["retornos"]]==["2026-12-19"]
    assert upcoming_returns(p,date(2026,12,20))==[]
