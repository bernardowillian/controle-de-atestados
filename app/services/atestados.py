"""Registro local e regras de afastamento. Sem dependência da interface."""
import re
import unicodedata
from collections import defaultdict
from datetime import date, datetime, timedelta
from app.database.connection import connect
from app.services.text_rules import normalize_text, normalize_name
from app.services.cid import manual_code
from app.services.dates import count_days, end_date, expected_return

TIPOS = {
    "medico": "Atestado médico", "odontologico": "Atestado odontológico",
    "acompanhamento": "Atestado de acompanhamento",
    "comparecimento": "Declaração de comparecimento", "outro": "Outro",
}
MOTIVOS = {
    "doenca_comum": "Doença comum", "acidente_tipico": "Acidente de trabalho típico",
    "acidente_trajeto": "Acidente de trajeto", "doenca_ocupacional": "Doença ocupacional",
    "outro": "Outro / não se aplica",
}
AFASTAMENTO_SQL = "COALESCE(afastamento, tipo NOT IN ('comparecimento','acompanhamento')) = 1"

class OverlapError(ValueError):
    def __init__(self, ids):
        self.ids = ids
        super().__init__("Há afastamento(s) sobreposto(s): " + ", ".join(f"#{i}" for i in ids))

def parse_date(value):
    value = value.strip()
    if not re.fullmatch(r"\d{2}/\d{2}/\d{4}", value):
        raise ValueError("Informe a data no formato DD/MM/AAAA.")
    try:
        return datetime.strptime(value, "%d/%m/%Y").date()
    except ValueError:
        raise ValueError("Data inválida.") from None

def format_date(value):
    return date.fromisoformat(value).strftime("%d/%m/%Y")

def infer_period_mode(value, mode):
    """A slash signals a date when the user is typing in days mode."""
    return "termino" if mode == "dias" and "/" in value else mode

def matching_employees(employees, query):
    def normalized(value):
        return "".join(c for c in unicodedata.normalize("NFKD", value.casefold())
                       if not unicodedata.combining(c))
    q = " ".join(normalized(query).split())
    if not q:
        return list(employees)
    if re.fullmatch(r"[0-9.\-\s]+", q):
        digits = re.sub(r"[^0-9]", "", q)
        return [e for e in employees if digits and digits in e["cpf"]]
    return [e for e in employees if q in normalized(e["nome"])]

def period(start, value, mode, absence=True):
    start = parse_date(start)
    if not absence:
        return start, start, 0, None
    if mode == "dias":
        value = value.strip()
        if not re.fullmatch(r"[0-9]{1,5}", value):
            raise ValueError("Informe uma quantidade inteira positiva de dias.")
        days = int(value)
        try:
            end = end_date(start, days)
        except OverflowError:
            raise ValueError("Período fora do intervalo de datas suportado.") from None
    elif mode == "termino":
        end = parse_date(value)
        days = count_days(start, end)
    else:
        raise ValueError("Modo de cálculo inválido.")
    try:
        ret = expected_return(end)
    except OverflowError:
        raise ValueError("Data de retorno fora do intervalo suportado.") from None
    return start, end, days, ret

def status(row, today=None):
    if not row["afastamento"]:
        return "Sem afastamento"
    today = today or date.today()
    if today < date.fromisoformat(row["inicio"]):
        return "Programado"
    if today <= date.fromisoformat(row["termino"]):
        return "Em afastamento"
    return "Finalizado"

def list_records(path):
    with connect(path) as db:
        rows = db.execute("""
            SELECT a.*, f.nome, f.cpf FROM atestados a
            JOIN funcionarios f ON f.id = a.funcionario_id
            ORDER BY a.inicio DESC, a.id DESC
        """)
        codes=defaultdict(list)
        for linked in db.execute("SELECT * FROM atestado_cids ORDER BY ordem"):
            codes[linked["atestado_id"]].append({"codigo":linked["codigo"],"descricao":linked["descricao"]})
        result = []
        for row in rows:
            item = dict(row)
            item["cids"] = codes[item["id"]]
            if item["afastamento"] is None:
                item["afastamento"] = int(item["tipo"] not in ("comparecimento", "acompanhamento"))
            item["dias"] = count_days(date.fromisoformat(item["inicio"]), date.fromisoformat(item["termino"])) if item["afastamento"] else 0
            item["situacao"] = status(item)
            result.append(item)
        return result

def save_record(path, employee_id, start, end, kind, reason, absence=True,
                minutes=None, notes="", record_id=None, allow_overlap=False, *, cid_code=None, doctor_id=None, cid_codes=None):
    if type(start) is not date or type(end) is not date:
        raise ValueError("Datas inválidas.")
    if kind not in TIPOS or reason not in MOTIVOS:
        raise ValueError("Selecione o tipo e o motivo do documento.")
    if type(absence) is not bool:
        raise ValueError("Informe se houve afastamento.")
    if absence:
        count_days(start, end)
        if kind == "comparecimento":
            raise ValueError("Declaração de comparecimento deve ser registrada sem afastamento em dias.")
        if end == date.max:
            raise ValueError("Data de retorno fora do intervalo suportado.")
        if minutes is not None:
            raise ValueError("Informe horas apenas para documentos sem afastamento em dias.")
    elif start != end:
        raise ValueError("Documento sem afastamento deve ter uma única data.")
    if minutes is not None and (type(minutes) is not int or not 1 <= minutes <= 1440):
        raise ValueError("Informe a duração em minutos entre 1 e 1440.")
    with connect(path) as db:
        db.execute("BEGIN IMMEDIATE")
        old = None
        if record_id is not None:
            old = db.execute("SELECT * FROM atestados WHERE id=?", (record_id,)).fetchone()
            if old is None:
                raise ValueError("Atestado não encontrado.")
            if old["funcionario_id"] != employee_id:
                raise ValueError("Não é possível trocar o funcionário de um atestado existente.")
            if reason not in ("acidente_tipico", "acidente_trajeto", "doenca_ocupacional") and db.execute(
                    "SELECT 1 FROM cats WHERE atestado_id=? LIMIT 1", (record_id,)).fetchone():
                raise ValueError("Este atestado possui CAT vinculada. Não é possível mudar para motivo não ocupacional.")
        emp = db.execute("""SELECT f.ativo, u.nome AS unidade, c.nome AS cargo
            FROM funcionarios f JOIN unidades u ON u.id=f.unidade_id
            JOIN cargos c ON c.id=f.cargo_id WHERE f.id=?""", (employee_id,)).fetchone()
        if emp is None:
            raise ValueError("Selecione um funcionário.")
        previous={r["codigo"]:r["descricao"] for r in db.execute("SELECT codigo,descricao FROM atestado_cids WHERE atestado_id=?",(record_id,))} if old else {}
        requested=cid_codes if cid_codes is not None else ([cid_code] if cid_code else [])
        linked=[]
        for code in dict.fromkeys(manual_code(x) for x in requested):
            if code in previous:
                description=previous[code]
            else:
                found=db.execute("SELECT descricao FROM cid_catalogo WHERE codigo=?",(code,)).fetchone()
                if not found:
                    raise ValueError("Selecione ou cadastre o CID no dicionário.")
                description=found["descricao"]
            linked.append((code,description))
        cid=linked[0] if linked else (None,None)
        doctor = (None,None,None,None)
        if doctor_id is not None:
            if old is not None and old["medico_id"] == doctor_id:
                doctor = (doctor_id,old["medico_nome"],old["medico_crm"],old["medico_uf"])
            else:
                found = db.execute("SELECT * FROM medicos WHERE id=? AND ativo=1",(doctor_id,)).fetchone()
                if not found:
                    raise ValueError("Selecione um médico ativo.")
                doctor = (doctor_id,found["nome"],found["crm"],found["uf"])
        # Inativos podem ter documentos históricos lançados; não alteramos o vínculo.
        if absence and not allow_overlap:
            conflicts = db.execute(f"""SELECT id FROM atestados
                WHERE funcionario_id=? AND {AFASTAMENTO_SQL}
                AND inicio <= ? AND termino >= ? AND id != ?
                ORDER BY id""", (employee_id, end.isoformat(), start.isoformat(), record_id or 0)).fetchall()
            if conflicts:
                raise OverlapError([r["id"] for r in conflicts])
        values = (start.isoformat(), end.isoformat(), kind, reason, normalize_text(notes) or None, int(absence), minutes, *cid, *doctor)
        if old is None:
            # Do not reuse an ID that still appears in the audit trail.
            record_id = db.execute("""SELECT max(
                (SELECT COALESCE(max(id),0) FROM atestados),
                (SELECT COALESCE(max(registro_id),0) FROM auditoria WHERE entidade='atestados')
            )+1""").fetchone()[0]
            record_id = db.execute("""INSERT INTO atestados(id,funcionario_id,unidade_historica,cargo_historico,
                inicio,termino,tipo,motivo,observacoes,afastamento,minutos,
                cid_codigo,cid_descricao,medico_id,medico_nome,medico_crm,medico_uf)
                VALUES (?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?)""", (record_id,employee_id, normalize_name(emp["unidade"]), normalize_name(emp["cargo"]), *values)).lastrowid
        else:
            db.execute("""UPDATE atestados SET inicio=?,termino=?,tipo=?,motivo=?,observacoes=?,
            afastamento=?,minutos=?,cid_codigo=?,cid_descricao=?,medico_id=?,medico_nome=?,medico_crm=?,medico_uf=? WHERE id=?""", (*values, record_id))
        db.execute("DELETE FROM atestado_cids WHERE atestado_id=?",(record_id,))
        db.executemany("INSERT INTO atestado_cids(atestado_id,codigo,descricao,ordem) VALUES (?,?,?,?)",((record_id,code,desc,index) for index,(code,desc) in enumerate(linked)))
        return record_id

def monthly_days(path, today=None):
    """Soma a união dos intervalos por funcionário no mês, inclusive datas futuras registradas."""
    today = today or date.today()
    first = today.replace(day=1)
    last = (date(today.year + 1, 1, 1) if today.month == 12 else
            date(today.year, today.month + 1, 1)) - timedelta(days=1)
    grouped = defaultdict(list)
    with connect(path) as db:
        for r in db.execute(f"""SELECT funcionario_id,inicio,termino FROM atestados
            WHERE {AFASTAMENTO_SQL} AND inicio <= ? AND termino >= ?
            ORDER BY funcionario_id,inicio,termino""", (last.isoformat(), first.isoformat())):
            grouped[r["funcionario_id"]].append((max(first, date.fromisoformat(r["inicio"])),
                                                 min(last, date.fromisoformat(r["termino"]))))
    total = 0
    for intervals in grouped.values():
        start, end = intervals[0]
        for a, b in intervals[1:]:
            if a <= end:
                end = max(end, b)
            else:
                total += count_days(start, end)
                start, end = a, b
        total += count_days(start, end)
    return total


def delete_record(path,record_id):
    """Delete one atestado and its own dependents atomically; never delete a CAT."""
    with connect(path) as db:
        db.execute("BEGIN IMMEDIATE")
        if not db.execute("SELECT 1 FROM atestados WHERE id=?",(record_id,)).fetchone():
            raise ValueError("Atestado não encontrado.")
        if db.execute("SELECT 1 FROM cats WHERE atestado_id=?",(record_id,)).fetchone():
            raise ValueError("Este atestado possui CAT vinculada e não pode ser excluído.")
        db.execute("DELETE FROM anexos WHERE atestado_id=?",(record_id,))
        db.execute("DELETE FROM atestado_cids WHERE atestado_id=?",(record_id,))
        db.execute("DELETE FROM atestados WHERE id=?",(record_id,))
