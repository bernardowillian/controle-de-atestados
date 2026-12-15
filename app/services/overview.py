"""Small, read-only queries for the operational dashboard."""
from collections import defaultdict
from calendar import Calendar, monthrange
from datetime import date, timedelta
from app.database.connection import connect
from app.services.atestados import AFASTAMENTO_SQL, monthly_days
from app.services.dashboard import summary

def month_bounds(year, month):
    return date(year,month,1),date(year,month,monthrange(year,month)[1])

def calendar_records(path,year,month):
    first,last=month_bounds(year,month)
    with connect(path) as db:
        return [dict(r) for r in db.execute(f"""
            SELECT a.id,a.funcionario_id,f.nome,a.unidade_historica,a.cargo_historico,
                   a.inicio,a.termino,a.tipo,a.motivo,a.minutos,
                   ({AFASTAMENTO_SQL}) AS afastamento
            FROM atestados a JOIN funcionarios f ON f.id=a.funcionario_id
            WHERE a.inicio<=? AND a.termino>=?
            ORDER BY a.inicio,a.termino,a.id
        """,(last.isoformat(),first.isoformat()))]

def calendar_weeks(year,month,records):
    """Split at week/month boundaries; assign noncolliding horizontal lanes."""
    weeks=[]
    for days in Calendar(firstweekday=0).monthdayscalendar(year,month):
        valid=[d for d in days if d]
        first=date(year,month,valid[0])
        last=date(year,month,valid[-1])
        segments=[]
        for row in records:
            start=max(first,date.fromisoformat(row["inicio"]))
            end=min(last,date.fromisoformat(row["termino"]))
            if start<=end:
                segments.append((start,end,row))
        segments.sort(key=lambda s:(s[0],s[1],s[2]["id"]))
        lane_ends=[]
        bars=[]
        for start,end,row in segments:
            lane=next((i for i,previous in enumerate(lane_ends) if previous<start),len(lane_ends))
            if lane==len(lane_ends):
                lane_ends.append(end)
            else:
                lane_ends[lane]=end
            bars.append({"first":start.weekday(),"last":end.weekday(),"lane":lane,"record":row,
                         "before":row["inicio"]<start.isoformat(),"after":row["termino"]>end.isoformat()})
        weeks.append({"days":days,"bars":bars,"lanes":len(lane_ends)})
    return weeks

def upcoming_returns(path,today=None):
    """Expected returns after the union of continuous recorded leave periods.
    Overlapping and adjacent certificates do not create a premature return.
    """
    today=today or date.today()
    horizon=today+timedelta(days=7)
    minimum=(today-timedelta(days=1)).isoformat()
    grouped=defaultdict(list)
    with connect(path) as db:
        for row in db.execute(f"""
            SELECT a.funcionario_id,f.nome,a.inicio,a.termino,a.unidade_historica
            FROM atestados a JOIN funcionarios f ON f.id=a.funcionario_id
            WHERE {AFASTAMENTO_SQL} AND a.termino>=?
            ORDER BY a.funcionario_id,a.inicio,a.termino
        """,(minimum,)):
            grouped[row["funcionario_id"]].append(dict(row))
    results=[]
    for key,rows in grouped.items():
        end=None
        last_row=None
        def add():
            if end is not None and end<date.max:
                ret=end+timedelta(days=1)
                if today<=ret<=horizon:
                    results.append({"funcionario_id":key,"nome":last_row["nome"],
                                    "unidade":last_row["unidade_historica"],"retorno":ret.isoformat()})
        for row in rows:
            start=date.fromisoformat(row["inicio"])
            finish=date.fromisoformat(row["termino"])
            if end is None or (start-end).days>1:
                add()
                end,last_row=finish,row
            elif finish>=end:
                end,last_row=finish,row
        add()
    return sorted(results,key=lambda r:(r["retorno"],r["nome"],r["funcionario_id"]))

def overview(path,today=None):
    today=today or date.today()
    result=summary(path,today)
    result["dias_mes"]=monthly_days(path,today)
    result["retornos"]=upcoming_returns(path,today)
    with connect(path) as db:
        result["cats_pendentes"]=db.execute("SELECT count(*) FROM cats WHERE status='pendente'").fetchone()[0]
        result["sem_anexo"]=db.execute("""SELECT count(*) FROM atestados a
            WHERE NOT EXISTS (SELECT 1 FROM anexos x WHERE x.atestado_id=a.id)""").fetchone()[0]
    return result
