"""Regras puras de atestados e CAT, usáveis pelo cliente sem importar a camada de banco."""
import re
import unicodedata
from datetime import date, datetime

from app.services.dates import count_days, end_date, expected_return
from app.services.errors import RuleError
from app.services.rules import format_cpf
from app.services import operational_time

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
TIPOS_CAT = {"inicial": "Inicial", "reabertura": "Reabertura", "obito": "Comunicação de óbito"}
STATUS_CAT = {"pendente": "Pendente", "emitida": "Emitida"}
# Situação da CAT vista pelo atestado: derivada das CATs vinculadas, nunca gravada.
CAT_SITUACAO = {"nao_vinculada": "Não vinculada", "pendente": "Pendente", "emitida": "Emitida"}


def parse_date(value):
    value = value.strip()
    if not re.fullmatch(r"\d{2}/\d{2}/\d{4}", value):
        raise RuleError("Informe a data no formato DD/MM/AAAA.")
    try:
        return datetime.strptime(value, "%d/%m/%Y").date()
    except ValueError:
        raise RuleError("Data inválida.") from None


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
            raise RuleError("Informe uma quantidade inteira positiva de dias.")
        days = int(value)
        if days < 1:
            raise RuleError("Informe uma quantidade inteira e positiva de dias.")
        try:
            end = end_date(start, days)
        except OverflowError:
            raise RuleError("Período fora do intervalo de datas suportado.") from None
    elif mode == "termino":
        end = parse_date(value)
        if end < start:
            raise RuleError("A data final não pode ser anterior à inicial.")
        days = count_days(start, end)
    else:
        raise RuleError("Modo de cálculo inválido.")
    try:
        ret = expected_return(end)
    except OverflowError:
        raise RuleError("Data de retorno fora do intervalo suportado.") from None
    return start, end, days, ret


def status(row, today=None):
    if not row["afastamento"]:
        return "Sem afastamento"
    today = today or operational_time.today()
    if today < date.fromisoformat(row["inicio"]):
        return "Programado"
    if today <= date.fromisoformat(row["termino"]):
        return "Em afastamento"
    return "Finalizado"


def cat_record_label(record):
    return (f'#{record["id"]} | {record["nome"]} | {format_date(record["inicio"])} | '
            f'{MOTIVOS[record["motivo"]]}')


def matching_cat_records(records, query):
    def normalized(value):
        return "".join(c for c in unicodedata.normalize("NFKD", value.casefold())
                       if not unicodedata.combining(c))
    q = " ".join(normalized(query).split())
    eligible = list(records)
    if not q:
        return eligible
    if re.fullmatch(r"#[0-9]+", q):
        return [r for r in eligible if str(r["id"]) == q[1:]]
    if re.fullmatch(r"[0-9.\-\s]+", q):
        digits = re.sub(r"[^0-9]", "", q)
        if not digits:
            return []
        return [r for r in eligible if digits in r["cpf"] or q == str(r["id"])]
    return [r for r in eligible if q in normalized(
        cat_record_label(r) + " " + r["cpf"] + " " + format_cpf(r["cpf"]) + " " +
        r["unidade_historica"] + " " + r["cargo_historico"])]
