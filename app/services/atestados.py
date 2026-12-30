"""Registro e regras de afastamento. Funções `*_in` operam na transação do chamador."""
from collections import defaultdict
from datetime import date, timedelta
from app.database.connection import connect
from app.services.afastamento import (MOTIVOS, TIPOS, format_date, infer_period_mode,  # noqa: F401
                                      matching_employees, parse_date, period, status)
from app.services.errors import ConflictError, NotFoundError, RuleError, check_version
from app.services.text_rules import normalize_text, normalize_name
from app.services.cid import manual_code
from app.services.dates import count_days
from app.services import operational_time

AFASTAMENTO_SQL = "COALESCE(afastamento, tipo NOT IN ('comparecimento','acompanhamento')) = 1"

class OverlapError(ConflictError):
    code = "periodo_sobreposto"

    def __init__(self, ids):
        self.ids = ids
        super().__init__("Há afastamento(s) sobreposto(s): " + ", ".join(f"#{i}" for i in ids),
                         details={"ids": list(ids)})

def list_records(path):
    with connect(path) as db:
        return list_records_in(db)

def list_records_in(db, record_id=None):
    where, params = ("", ()) if record_id is None else (" WHERE a.id=?", (record_id,))
    rows = db.execute(f"""
        SELECT a.*, f.nome, f.cpf, COALESCE(m.excluido,0) AS medico_excluido FROM atestados a
        JOIN funcionarios f ON f.id = a.funcionario_id
        LEFT JOIN medicos m ON m.id=a.medico_id{where}
        ORDER BY a.inicio DESC, a.id DESC
    """, params).fetchall()
    codes=defaultdict(list)
    linked_where = "" if record_id is None else " WHERE atestado_id=?"
    for linked in db.execute(f"SELECT * FROM atestado_cids{linked_where} ORDER BY ordem", params):
        codes[linked["atestado_id"]].append({"codigo":linked["codigo"],"descricao":linked["descricao"]})
    # Uma única consulta para todas as linhas. Qualquer CAT pendente prevalece sobre as emitidas.
    cat_where = "" if record_id is None else " WHERE atestado_id=?"
    situations = {r[0]: "pendente" if r[1] else "emitida" for r in db.execute(
        f"SELECT atestado_id,max(status='pendente') FROM cats{cat_where} GROUP BY atestado_id",
        params)}
    result = []
    for row in rows:
        item = dict(row)
        item["cat_situacao"] = situations.get(item["id"], "nao_vinculada")
        item["cids"] = codes[item["id"]]
        if item["afastamento"] is None:
            item["afastamento"] = int(item["tipo"] not in ("comparecimento", "acompanhamento"))
        item["dias"] = count_days(date.fromisoformat(item["inicio"]), date.fromisoformat(item["termino"])) if item["afastamento"] else 0
        item["situacao"] = status(item)
        result.append(item)
    return result

def save_record(path, employee_id, start, end, kind, reason, absence=True,
                minutes=None, notes="", record_id=None, allow_overlap=False, *, cid_code=None, doctor_id=None, cid_codes=None):
    with connect(path) as db:
        db.execute("BEGIN IMMEDIATE")
        return save_record_in(db, employee_id, start, end, kind, reason, absence, minutes, notes,
                              record_id, allow_overlap, cid_code=cid_code, doctor_id=doctor_id,
                              cid_codes=cid_codes)

def save_record_in(db, employee_id, start, end, kind, reason, absence=True, minutes=None,
                   notes="", record_id=None, allow_overlap=False, *, cid_code=None,
                   doctor_id=None, cid_codes=None, version=None):
    """`version=None` mantém o uso local legado, sem controle otimista."""
    if type(start) is not date or type(end) is not date:
        raise RuleError("Datas inválidas.")
    if kind not in TIPOS or reason not in MOTIVOS:
        raise RuleError("Selecione o tipo e o motivo do documento.")
    if type(absence) is not bool:
        raise RuleError("Informe se houve afastamento.")
    if absence:
        if end < start:
            raise RuleError("A data final não pode ser anterior à inicial.")
        if kind == "comparecimento":
            raise RuleError("Declaração de comparecimento deve ser registrada sem afastamento em dias.")
        if end == date.max:
            raise RuleError("Data de retorno fora do intervalo suportado.")
        if minutes is not None:
            raise RuleError("Informe horas apenas para documentos sem afastamento em dias.")
    elif start != end:
        raise RuleError("Documento sem afastamento deve ter uma única data.")
    if minutes is not None and (type(minutes) is not int or not 1 <= minutes <= 1440):
        raise RuleError("Informe a duração em minutos entre 1 e 1440.")
    old = None
    if record_id is not None:
        old = db.execute("SELECT * FROM atestados WHERE id=?", (record_id,)).fetchone()
        if old is None:
            raise NotFoundError("Atestado não encontrado. Ele pode ter sido excluído por outra pessoa.")
        check_version(old, version)
        if old["funcionario_id"] != employee_id:
            raise RuleError("Não é possível trocar o funcionário de um atestado existente.")
    emp = db.execute("""SELECT f.ativo, u.nome AS unidade, c.nome AS cargo
        FROM funcionarios f JOIN unidades u ON u.id=f.unidade_id
        JOIN cargos c ON c.id=f.cargo_id WHERE f.id=?""", (employee_id,)).fetchone()
    if emp is None:
        raise RuleError("Selecione um funcionário.")
    previous={r["codigo"]:r["descricao"] for r in db.execute("SELECT codigo,descricao FROM atestado_cids WHERE atestado_id=?",(record_id,))} if old else {}
    requested=cid_codes if cid_codes is not None else ([cid_code] if cid_code else [])
    linked=[]
    for code in dict.fromkeys(manual_code(x) for x in requested):
        if code in previous:
            description=previous[code]
        else:
            found=db.execute("SELECT descricao FROM cid_catalogo WHERE codigo=?",(code,)).fetchone()
            if not found:
                raise RuleError("Selecione ou cadastre o CID no dicionário.")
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
                raise RuleError("Selecione um médico ativo.")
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
        afastamento=?,minutos=?,cid_codigo=?,cid_descricao=?,medico_id=?,medico_nome=?,medico_crm=?,medico_uf=?,versao=versao+1 WHERE id=?""", (*values, record_id))
    db.execute("DELETE FROM atestado_cids WHERE atestado_id=?",(record_id,))
    db.executemany("INSERT INTO atestado_cids(atestado_id,codigo,descricao,ordem) VALUES (?,?,?,?)",((record_id,code,desc,index) for index,(code,desc) in enumerate(linked)))
    return record_id

def monthly_days(path, today=None):
    """Soma a união dos intervalos por funcionário no mês, inclusive datas futuras registradas."""
    today = today or operational_time.today()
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
        delete_record_in(db,record_id)

def delete_record_in(db,record_id,*,version=None,attachments=None):
    """`attachments`: ids que o operador viu; outro anexo novo impede a exclusão."""
    row=db.execute("SELECT * FROM atestados WHERE id=?",(record_id,)).fetchone()
    if not row:
        raise NotFoundError("Atestado não encontrado. Ele pode ter sido excluído por outra pessoa.")
    check_version(row,version)
    if db.execute("SELECT 1 FROM cats WHERE atestado_id=?",(record_id,)).fetchone():
        raise ConflictError("Este atestado possui CAT vinculada e não pode ser excluído.",
                            code="possui_cat")
    if attachments is not None:
        current={r[0] for r in db.execute("SELECT id FROM anexos WHERE atestado_id=?",(record_id,))}
        if current!=set(attachments):
            raise ConflictError("Os anexos deste atestado mudaram. Confira antes de excluir.",
                                code="anexos_alterados")
    db.execute("DELETE FROM anexos WHERE atestado_id=?",(record_id,))
    db.execute("DELETE FROM atestado_cids WHERE atestado_id=?",(record_id,))
    db.execute("DELETE FROM atestados WHERE id=?",(record_id,))
