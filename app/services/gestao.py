"""Fonte única das regras gerenciais: Visão Geral, detalhes, calendário e relatórios.

Regras (docs/v2/ENTREGA4.md):

- períodos inclusivos; conta a interseção do documento com o período;
- dias consolidados: união dos intervalos de cada funcionário, somada entre funcionários;
- um documento é um documento, qualquer que seja o número de CIDs, CATs ou anexos;
- documento sem afastamento em dias (ex.: comparecimento) nunca gera dias;
- unidade e cargo são os gravados no documento; nome é o do cadastro atual;
- funcionários são identificados pelo id, nunca pelo nome ou CPF.

As funções trabalham sobre um `Base`, lido em uma única transação pelo servidor. Nenhum
CID, observação clínica ou conteúdo de anexo é lido aqui.
"""
from __future__ import annotations

import hashlib
import json
from calendar import monthrange
from collections import defaultdict
from dataclasses import dataclass
from datetime import date, timedelta

from app.services.afastamento import CAT_SITUACAO, MOTIVOS, STATUS_CAT, TIPOS, TIPOS_CAT
from app.services.atestados import AFASTAMENTO_SQL
from app.services.errors import NotFoundError, RuleError
from app.services.relatorio_modelos import (NOT_INFORMED, REPORTS, UNIDENTIFIED, columns,
                                            format_date)
from app.services.text_rules import search_key
from app.services import operational_time

ONE_DAY = timedelta(days=1)
RETURN_DAYS = 7
MAX_PERIOD_DAYS = 3660  # dez anos
MAX_REPORT_ROWS = 20000
MIN_CHART_MONTHS = 12
MAX_CHART_MONTHS = 60
DECLARATION = "comparecimento"

PERIOD_NOTE = "Datas inicial e final inclusivas."
DAYS_NOTE = "Dias corridos distintos por funcionário: sobreposições contam uma única vez."
GROUP_NOTE = ("Os grupos não são aditivos: um funcionário com documentos sobrepostos em "
              "{group}s diferentes conta o mesmo dia em cada grupo. Use o total geral.")


def today_operational() -> date:
    """Data operacional: a do servidor."""
    return operational_time.today()


@dataclass(frozen=True)
class Filtros:
    inicio: date
    fim: date
    unidade: str = ""
    cargo: str = ""
    funcionario_id: int | None = None
    tipo: str = ""
    motivo: str = ""
    cat: str = ""
    anexos: str = ""


def parse_filters(data: dict) -> Filtros:
    try:
        start, end = date.fromisoformat(data["inicio"]), date.fromisoformat(data["fim"])
    except (KeyError, TypeError, ValueError):
        raise RuleError("Informe datas válidas para o período.") from None
    if end < start:
        raise RuleError("A data final não pode ser anterior à inicial.")
    if (end - start).days >= MAX_PERIOD_DAYS:
        raise RuleError("Período muito longo. Consulte no máximo dez anos por vez.")
    if not 1900 <= start.year and end.year <= 9998:
        raise RuleError("Período fora do intervalo suportado.")
    kind, reason = data.get("tipo") or "", data.get("motivo") or ""
    cat, attached = data.get("cat") or "", data.get("anexos") or ""
    if kind and kind not in TIPOS or reason and reason not in MOTIVOS:
        raise RuleError("Tipo ou motivo inválido.")
    if cat and cat not in CAT_SITUACAO or attached not in ("", "com", "sem"):
        raise RuleError("Filtro inválido.")
    return Filtros(start, end, search_key(data.get("unidade") or ""),
                   search_key(data.get("cargo") or ""), data.get("funcionario_id"),
                   kind, reason, cat, attached)


# -- leitura -------------------------------------------------------------------
@dataclass
class Base:
    documentos: list
    cats: list
    funcionarios: dict
    hoje: date
    revisao: int


def load(db, today: date | None = None) -> Base:
    """Uma consulta por tabela; anexos só por existência, sem ler o BLOB."""
    people = {}
    for row in db.execute("""SELECT f.id,f.nome,f.ativo,u.nome AS unidade,c.nome AS cargo
            FROM funcionarios f JOIN unidades u ON u.id=f.unidade_id
            JOIN cargos c ON c.id=f.cargo_id"""):
        people[row["id"]] = dict(row)
    # Homônimos recebem o número do cadastro para não parecerem a mesma pessoa.
    names = defaultdict(int)
    for person in people.values():
        names[search_key(person["nome"])] += 1
    for person in people.values():
        repeated = names[search_key(person["nome"])] > 1
        person["rotulo"] = f'{person["nome"]} (cad. {person["id"]})' if repeated else person["nome"]

    cats_by_document = defaultdict(list)
    cats = [dict(r) for r in db.execute(
        "SELECT id,atestado_id,tipo,status,numero,data_emissao FROM cats ORDER BY id")]
    for cat in cats:
        cats_by_document[cat["atestado_id"]].append(cat)
    attached = {r[0] for r in db.execute("SELECT DISTINCT atestado_id FROM anexos")}

    documents, by_id = [], {}
    for row in db.execute(f"""SELECT a.id,a.funcionario_id,a.unidade_historica,a.cargo_historico,
            a.inicio,a.termino,a.tipo,a.motivo,a.minutos,({AFASTAMENTO_SQL}) AS afastamento
            FROM atestados a ORDER BY a.inicio,a.termino,a.id"""):
        doc = dict(row)
        person = people[doc["funcionario_id"]]
        doc["ini"], doc["fim"] = date.fromisoformat(doc["inicio"]), date.fromisoformat(doc["termino"])
        doc["afastamento"] = bool(doc["afastamento"])
        doc["nome"] = person["rotulo"]
        doc["unidade"] = doc["unidade_historica"].strip() or UNIDENTIFIED
        doc["cargo"] = doc["cargo_historico"].strip() or UNIDENTIFIED
        doc["cats"] = cats_by_document.get(doc["id"], [])
        states = {c["status"] for c in doc["cats"]}
        doc["cat"] = ("pendente" if "pendente" in states else "emitida" if states
                      else "nao_vinculada")
        doc["anexo"] = doc["id"] in attached
        documents.append(doc)
        by_id[doc["id"]] = doc
    for cat in cats:
        cat["doc"] = by_id[cat["atestado_id"]]
    revision = db.execute("SELECT valor FROM revisao WHERE id=1").fetchone()[0]
    return Base(documents, cats, people, today or today_operational(), revision)


def options(db) -> dict:
    """Unidades e cargos para filtrar: cadastro (mesmo inativo) e valores dos documentos."""
    result = {}
    for key, table, column in (("unidades", "unidades", "unidade_historica"),
                               ("cargos", "cargos", "cargo_historico")):
        values = {}
        for (name,) in db.execute(f"SELECT DISTINCT {column} FROM atestados"):
            values[search_key(name)] = name.strip() or UNIDENTIFIED
        for (name,) in db.execute(f"SELECT nome FROM {table}"):
            values.setdefault(search_key(name), name)
        result[key] = sorted(values.values(), key=search_key)
    return result


# -- regras comuns -------------------------------------------------------------
def overlaps(doc, start: date, end: date) -> bool:
    return doc["ini"] <= end and doc["fim"] >= start


def clipped_days(doc, start: date, end: date) -> int:
    """Dias do documento dentro do período; zero sem afastamento."""
    if not doc["afastamento"] or not overlaps(doc, start, end):
        return 0
    return (min(doc["fim"], end) - max(doc["ini"], start)).days + 1


def duration(doc) -> int:
    return (doc["fim"] - doc["ini"]).days + 1 if doc["afastamento"] else 0


def matches_dimensions(doc, f: Filtros) -> bool:
    if f.funcionario_id is not None and doc["funcionario_id"] != f.funcionario_id:
        return False
    if f.unidade and search_key(doc["unidade"]) != f.unidade:
        return False
    return not f.cargo or search_key(doc["cargo"]) == f.cargo


def matches(doc, f: Filtros) -> bool:
    return (matches_dimensions(doc, f) and overlaps(doc, f.inicio, f.fim)
            and (not f.tipo or doc["tipo"] == f.tipo)
            and (not f.motivo or doc["motivo"] == f.motivo)
            and (not f.cat or doc["cat"] == f.cat)
            and (not f.anexos or doc["anexo"] == (f.anexos == "com")))


def merge(intervals) -> list:
    """União de intervalos inclusivos; sobrepostos e consecutivos viram um só."""
    result = []
    for start, end in sorted(intervals):
        if result and (start - result[-1][1]).days <= 1:
            if end > result[-1][1]:
                result[-1][1] = end
        else:
            result.append([start, end])
    return [(a, b) for a, b in result]


def union_days(intervals) -> int:
    return sum((b - a).days + 1 for a, b in merge(intervals))


def consolidated(docs, start: date, end: date) -> dict:
    """funcionario_id -> intervalos consolidados dentro do período."""
    intervals = defaultdict(list)
    for doc in docs:
        if clipped_days(doc, start, end):
            intervals[doc["funcionario_id"]].append((max(doc["ini"], start), min(doc["fim"], end)))
    return {key: merge(value) for key, value in intervals.items()}


def total_days(docs, start: date, end: date) -> int:
    return sum((b - a).days + 1 for value in consolidated(docs, start, end).values()
               for a, b in value)


def chains(docs) -> dict:
    """funcionario_id -> períodos contínuos de afastamento, com os documentos de origem."""
    grouped = defaultdict(list)
    for doc in docs:
        if doc["afastamento"]:
            grouped[doc["funcionario_id"]].append(doc)
    result = {}
    for key, rows in grouped.items():
        items = []
        for doc in sorted(rows, key=lambda d: (d["ini"], d["fim"], d["id"])):
            if items and (doc["ini"] - items[-1]["fim"]).days <= 1:
                items[-1]["fim"] = max(items[-1]["fim"], doc["fim"])
                items[-1]["docs"].append(doc)
            else:
                items.append({"ini": doc["ini"], "fim": doc["fim"], "docs": [doc]})
        result[key] = items
    return result


def current_leaves(base: Base, f: Filtros) -> list:
    """Uma linha por funcionário com afastamento abrangendo hoje."""
    today, result = base.hoje, []
    for key, items in chains(base.documentos).items():
        for chain in items:
            if not chain["ini"] <= today <= chain["fim"]:
                continue
            covering = [d for d in chain["docs"]
                        if d["ini"] <= today <= d["fim"] and matches_dimensions(d, f)]
            if covering:
                main = max(covering, key=lambda d: (d["fim"], d["id"]))
                result.append(_chain_row(base, key, chain, main))
    return sorted(result, key=lambda r: (search_key(r["funcionario"]), r["_fid"]))


def expected_returns(base: Base, f: Filtros) -> list:
    """Retorno previsto: dia seguinte ao fim do período contínuo, de hoje até sete dias.

    A consolidação usa todos os documentos do funcionário; o filtro de unidade e cargo é
    aplicado aos documentos que encerram o período, para não antecipar retornos.
    """
    today, horizon, result = base.hoje, base.hoje + timedelta(days=RETURN_DAYS), []
    for key, items in chains(base.documentos).items():
        for chain in items:
            if chain["fim"] == date.max:
                continue
            back = chain["fim"] + ONE_DAY
            if not today <= back <= horizon:
                continue
            last = [d for d in chain["docs"]
                    if d["fim"] == chain["fim"] and matches_dimensions(d, f)]
            if last:
                result.append(_chain_row(base, key, chain, max(last, key=lambda d: d["id"])))
    return sorted(result, key=lambda r: (r["retorno"], search_key(r["funcionario"]), r["_fid"]))


def _chain_row(base, key, chain, main) -> dict:
    back = chain["fim"] + ONE_DAY if chain["fim"] < date.max else None
    return {"_key": f'{key}-{chain["ini"].isoformat()}', "_fid": key,
            "_registros": [_reference(d) for d in chain["docs"]],
            "funcionario": main["nome"], "unidade": main["unidade"], "cargo": main["cargo"],
            "inicio": chain["ini"].isoformat(), "termino": chain["fim"].isoformat(),
            "retorno": back.isoformat() if back else None,
            "quando": "Hoje" if back == base.hoje else "Próximos 7 dias"}


def _reference(doc) -> dict:
    return {"recurso": "atestados", "id": doc["id"],
            "rotulo": f'#{doc["id"]} — {TIPOS[doc["tipo"]]} — {doc["ini"]:%d/%m/%Y} a '
                      f'{doc["fim"]:%d/%m/%Y}'}


def _cat_reference(cat) -> dict:
    return {"recurso": "cats", "id": cat["id"],
            "rotulo": f'CAT {TIPOS_CAT[cat["tipo"]]} — {STATUS_CAT[cat["status"]]}'}


def pending_cats(base, f):
    return [c for c in base.cats if c["status"] == "pendente" and matches_dimensions(c["doc"], f)]


def issued_cats(base, f):
    """CATs emitidas: incluídas pela data de emissão."""
    start, end = f.inicio.isoformat(), f.fim.isoformat()
    return [c for c in base.cats
            if c["status"] == "emitida" and start <= (c["data_emissao"] or "") <= end
            and matches_dimensions(c["doc"], f)]


def without_attachments(base, f):
    """Pendência atual, de qualquer data."""
    return [d for d in base.documentos if not d["anexo"] and matches_dimensions(d, f)]


def active_employees(base, f):
    """Cadastro atual: unidade e cargo de hoje, não os históricos."""
    return [p for p in base.funcionarios.values()
            if p["ativo"]
            and (f.funcionario_id is None or p["id"] == f.funcionario_id)
            and (not f.unidade or search_key(p["unidade"]) == f.unidade)
            and (not f.cargo or search_key(p["cargo"]) == f.cargo)]


def period_documents(base, f):
    return [d for d in base.documentos
            if matches_dimensions(d, f) and overlaps(d, f.inicio, f.fim)]


# -- Visão Geral ---------------------------------------------------------------
def _meta(base, f) -> dict:
    return {"hoje": base.hoje.isoformat(), "revisao": base.revisao,
            "periodo": {"inicio": f.inicio.isoformat(), "fim": f.fim.isoformat()}}


def overview(base: Base, f: Filtros) -> dict:
    docs = period_documents(base, f)
    certificates = [d for d in docs if d["tipo"] != DECLARATION]
    leave = [d for d in docs if d["afastamento"]]
    current = current_leaves(base, f)
    returns = expected_returns(base, f)
    pending = pending_cats(base, f)
    missing = without_attachments(base, f)
    return {
        **_meta(base, f),
        "indicadores": {
            "funcionarios_ativos": len(active_employees(base, f)),
            "afastados_hoje": len(current),
            "retornos": len(returns),
            "retornos_hoje": sum(r["quando"] == "Hoje" for r in returns),
            "atestados": len(certificates),
            "atestados_iniciados": sum(d["ini"] >= f.inicio for d in certificates),
            "afastados_periodo": len({d["funcionario_id"] for d in leave}),
            "dias": total_days(leave, f.inicio, f.fim),
            "comparecimentos": len(docs) - len(certificates),
            "cats_emitidas": len(issued_cats(base, f)),
            "cats_pendentes": len(pending),
            "sem_anexos": len(missing),
        },
        "afastados": current,
        "retornos": returns,
        "cats_pendentes": _cat_rows(pending),
        "sem_anexos": [_document_row(d, f) for d in _recent_first(missing)][:500],
        "graficos": charts(base, f),
    }


def _recent_first(docs):
    return sorted(docs, key=lambda d: (d["ini"], d["id"]), reverse=True)


def chart_months(start: date, end: date):
    """Meses completos: os do período, ampliados para trás até doze."""
    last = end.year * 12 + end.month - 1
    first = min(start.year * 12 + start.month - 1, last - MIN_CHART_MONTHS + 1)
    cut = last - first + 1 > MAX_CHART_MONTHS
    first = max(first, last - MAX_CHART_MONTHS + 1)
    result = []
    for value in range(first, last + 1):
        year, month = divmod(value, 12)
        result.append((year, month + 1))
    return result, cut


def charts(base: Base, f: Filtros) -> dict:
    months, cut = chart_months(f.inicio, f.fim)
    bounds = {(y, m): (date(y, m, 1), date(y, m, monthrange(y, m)[1])) for y, m in months}
    first, last = bounds[months[0]][0], bounds[months[-1]][1]
    documents = defaultdict(int)
    intervals = defaultdict(lambda: defaultdict(list))
    for doc in base.documentos:
        if not matches_dimensions(doc, f) or not overlaps(doc, first, last):
            continue
        cursor = max(doc["ini"], first)
        stop = min(doc["fim"], last)
        while cursor <= stop:
            key = (cursor.year, cursor.month)
            month_start, month_end = bounds[key]
            if doc["tipo"] != DECLARATION:
                documents[key] += 1
            if doc["afastamento"]:
                intervals[key][doc["funcionario_id"]].append(
                    (max(doc["ini"], month_start), min(doc["fim"], month_end)))
            if month_end >= stop:
                break
            cursor = month_end + ONE_DAY
    evolution = [{"mes": f"{y:04d}-{m:02d}", "documentos": documents[(y, m)],
                  "funcionarios": len(intervals[(y, m)]),
                  "dias": sum(union_days(v) for v in intervals[(y, m)].values())}
                 for y, m in months]

    leave = [d for d in period_documents(base, f) if d["afastamento"]]
    units = _groups(leave, "unidade")
    distribution = [{"unidade": label, "documentos": len(rows),
                     "funcionarios": len({d["funcionario_id"] for d in rows}),
                     "dias": total_days(rows, f.inicio, f.fim)} for label, rows in units]
    distribution.sort(key=lambda r: (-r["dias"], search_key(r["unidade"])))
    return {"evolucao": evolution, "evolucao_cortada": cut, "unidades": distribution,
            "total_dias_periodo": total_days(leave, f.inicio, f.fim)}


def _groups(docs, key):
    groups, labels = defaultdict(list), {}
    for doc in docs:
        normalized = search_key(doc[key])
        labels.setdefault(normalized, doc[key])
        groups[normalized].append(doc)
    return [(labels[k], groups[k]) for k in sorted(groups)]


def calendar_month(base: Base, f: Filtros, year: int, month: int) -> dict:
    """Documentos que tocam o mês. O período analítico não se aplica ao calendário."""
    if not (1900 <= year <= 9998 and 1 <= month <= 12):
        raise RuleError("Mês inválido.")
    start, end = date(year, month, 1), date(year, month, monthrange(year, month)[1])
    rows = [{"id": d["id"], "funcionario_id": d["funcionario_id"], "nome": d["nome"],
             "unidade": d["unidade"], "cargo": d["cargo"], "inicio": d["inicio"],
             "termino": d["termino"], "tipo": d["tipo"], "motivo": d["motivo"],
             "minutos": d["minutos"], "afastamento": d["afastamento"]}
            for d in base.documentos if matches_dimensions(d, f) and overlaps(d, start, end)]
    return {"hoje": base.hoje.isoformat(), "revisao": base.revisao, "ano": year, "mes": month,
            "registros": rows}


# -- detalhamento dos indicadores ------------------------------------------------
def _document_row(doc, f) -> dict:
    return {"_key": str(doc["id"]), "_fid": doc["funcionario_id"], "_registros": [_reference(doc)],
            "funcionario": doc["nome"], "unidade": doc["unidade"], "cargo": doc["cargo"],
            "tipo": TIPOS[doc["tipo"]], "motivo": MOTIVOS[doc["motivo"]],
            "inicio": doc["inicio"], "termino": doc["termino"],
            "duracao": duration(doc) if doc["afastamento"] else None,
            "dias_periodo": clipped_days(doc, f.inicio, f.fim),
            # "—": não se aplica (gera dias); None: comparecimento ou similar sem duração informada.
            "minutos": "—" if doc["afastamento"] else doc["minutos"],
            "cat": CAT_SITUACAO[doc["cat"]],
            "anexos": "Sim" if doc["anexo"] else "Não"}


def _cat_rows(cats) -> list:
    result = []
    for cat in sorted(cats, key=lambda c: (search_key(c["doc"]["nome"]), c["id"])):
        doc = cat["doc"]
        result.append({"_key": str(cat["id"]), "_fid": doc["funcionario_id"],
                       "_registros": [_cat_reference(cat), _reference(doc)],
                       "funcionario": doc["nome"], "unidade": doc["unidade"],
                       "cargo": doc["cargo"], "atestado": f'#{doc["id"]}',
                       "inicio": doc["inicio"], "termino": doc["termino"],
                       "tipo_cat": TIPOS_CAT[cat["tipo"]], "situacao": STATUS_CAT[cat["status"]],
                       "numero": cat["numero"], "emissao": cat["data_emissao"]})
    return result


_NAME3 = [("funcionario", "Funcionário", "text"), ("unidade", "Unidade", "text"),
          ("cargo", "Cargo", "text")]
_DOCUMENT_COLUMNS = _NAME3 + [("tipo", "Tipo", "text"), ("motivo", "Motivo", "text"),
                              ("inicio", "Início", "date"), ("termino", "Término", "date"),
                              ("dias_periodo", "Dias no período", "int")]
_CAT_COLUMNS = _NAME3 + [("atestado", "Atestado", "text"), ("inicio", "Início do atestado", "date"),
                         ("tipo_cat", "Tipo da CAT", "text"), ("situacao", "Situação", "text"),
                         ("numero", "Número", "text"), ("emissao", "Emissão", "date")]
_CHAIN_COLUMNS = _NAME3 + [("inicio", "Início consolidado", "date"),
                           ("termino", "Término previsto", "date"),
                           ("retorno", "Retorno previsto", "date")]

INDICATORS = {
    "funcionarios_ativos": "Funcionários ativos",
    "afastados_hoje": "Funcionários afastados hoje",
    "retornos": "Retornos previstos (hoje e próximos 7 dias)",
    "atestados": "Atestados no período",
    "afastados_periodo": "Funcionários afastados no período",
    "dias": "Dias de afastamento no período",
    "comparecimentos": "Declarações de comparecimento no período",
    "cats_emitidas": "CATs emitidas no período",
    "cats_pendentes": "CATs pendentes (qualquer data)",
    "sem_anexos": "Documentos sem anexos (qualquer data)",
}


def indicator_detail(base: Base, f: Filtros, key: str) -> dict:
    """Mesmas funções e filtros do indicador: o total sempre corresponde ao cartão."""
    if key not in INDICATORS:
        raise NotFoundError("Indicador não encontrado.")
    note = ""
    docs = period_documents(base, f)
    if key == "funcionarios_ativos":
        columns_ = _NAME3
        rows = [{"_key": str(p["id"]), "_fid": p["id"], "_registros": [],
                 "funcionario": p["rotulo"], "unidade": p["unidade"], "cargo": p["cargo"]}
                for p in sorted(active_employees(base, f), key=lambda p: search_key(p["rotulo"]))]
        total, note = len(rows), "Cadastro atual; não é uma informação histórica."
    elif key == "afastados_hoje":
        columns_, rows = _CHAIN_COLUMNS, current_leaves(base, f)
        total, note = len(rows), "Afastamento registrado, não controle de presença."
    elif key == "retornos":
        columns_ = [("quando", "Quando", "text")] + _CHAIN_COLUMNS
        rows = expected_returns(base, f)
        total = len(rows)
        note = "Previsões pelos documentos; não consideram escalas, folgas ou aptidão."
    elif key in ("atestados", "comparecimentos"):
        chosen = [d for d in docs if (d["tipo"] == DECLARATION) == (key == "comparecimentos")]
        rows = [_document_row(d, f) for d in _recent_first(chosen)]
        columns_ = _DOCUMENT_COLUMNS
        if key == "comparecimentos":
            columns_ = _NAME3 + [("inicio", "Data", "date"), ("minutos", "Minutos", "minutes")]
        total = len(rows)
    elif key == "afastados_periodo":
        columns_ = _NAME3 + [("documentos", "Documentos", "int"),
                             ("dias", "Dias consolidados", "int")]
        rows = _employee_rows([d for d in docs if d["afastamento"]], f)
        total = len(rows)
    elif key == "dias":
        columns_ = _NAME3 + [("inicio", "Início no período", "date"),
                             ("termino", "Término no período", "date"), ("dias", "Dias", "int")]
        rows = []
        leave = [d for d in docs if d["afastamento"]]
        by_person = defaultdict(list)
        for doc in leave:
            by_person[doc["funcionario_id"]].append(doc)
        for person, intervals in consolidated(leave, f.inicio, f.fim).items():
            for start, end in intervals:
                origin = [d for d in by_person[person] if overlaps(d, start, end)]
                rows.append({"_key": f"{person}-{start.isoformat()}", "_fid": person,
                             "_registros": [_reference(d) for d in origin],
                             "funcionario": origin[0]["nome"],
                             "unidade": _joined(origin, "unidade"),
                             "cargo": _joined(origin, "cargo"),
                             "inicio": start.isoformat(), "termino": end.isoformat(),
                             "dias": (end - start).days + 1})
        rows.sort(key=lambda r: (search_key(r["funcionario"]), r["inicio"]))
        total, note = sum(r["dias"] for r in rows), DAYS_NOTE
    elif key in ("cats_pendentes", "cats_emitidas"):
        chosen = pending_cats(base, f) if key == "cats_pendentes" else issued_cats(base, f)
        columns_, rows = _CAT_COLUMNS, _cat_rows(chosen)
        total = len(rows)
    else:
        columns_ = _DOCUMENT_COLUMNS[:-1]
        rows = [_document_row(d, f) for d in _recent_first(without_attachments(base, f))]
        total, note = len(rows), "Informação operacional: o anexo não é obrigatório."
    return {**_meta(base, f), "indicador": key, "titulo": INDICATORS[key], "total": total,
            "nota": note, "colunas": [list(c) for c in columns_], "linhas": rows}


# -- relatórios ------------------------------------------------------------------
def _joined(docs, key) -> str:
    values = {}
    for doc in docs:
        values.setdefault(search_key(doc[key]), doc[key])
    return " / ".join(values[k] for k in sorted(values))


def _employee_rows(docs, f) -> list:
    grouped = defaultdict(list)
    for doc in docs:
        grouped[doc["funcionario_id"]].append(doc)
    rows = []
    for key, items in grouped.items():
        leave = [d for d in items if d["afastamento"]]
        rows.append({"_key": str(key), "_fid": key,
                     "_registros": [_reference(d) for d in _recent_first(items)],
                     "funcionario": items[0]["nome"], "unidade": _joined(items, "unidade"),
                     "cargo": _joined(items, "cargo"), "documentos": len(items),
                     "com_afastamento": len(leave), "dias": total_days(leave, f.inicio, f.fim),
                     "comparecimentos": sum(d["tipo"] == DECLARATION for d in items),
                     "cats": sum(len(d["cats"]) for d in items)})
    return sorted(rows, key=lambda r: (search_key(r["funcionario"]), r["_fid"]))


def _group_rows(docs, f, key) -> list:
    rows = []
    for label, items in _groups(docs, key):
        rows.append({"_key": search_key(label) or label, "_registros": [], key: label,
                     "funcionarios": len({d["funcionario_id"] for d in items if d["afastamento"]}),
                     "documentos": len(items), "dias": total_days(items, f.inicio, f.fim),
                     "comparecimentos": sum(d["tipo"] == DECLARATION for d in items),
                     "cats": sum(len(d["cats"]) for d in items)})
    return rows


def _declaration_rows(docs) -> list:
    grouped = defaultdict(list)
    for doc in docs:
        grouped[(doc["funcionario_id"], doc["inicio"], doc["unidade"], doc["cargo"])].append(doc)
    rows = []
    for (person, day, unit, role), items in grouped.items():
        informed = [d["minutos"] for d in items if d["minutos"] is not None]
        rows.append({"_key": f"{person}-{day}-{items[0]['id']}", "_fid": person,
                     "_registros": [_reference(d) for d in items],
                     "funcionario": items[0]["nome"], "unidade": unit, "cargo": role, "data": day,
                     "documentos": len(items), "minutos": sum(informed) if informed else None,
                     "sem_duracao": len(items) - len(informed)})
    rows.sort(key=lambda r: search_key(r["funcionario"]))
    rows.sort(key=lambda r: r["data"], reverse=True)
    return rows


def _minutes_text(docs) -> str:
    informed = [d["minutos"] for d in docs if d["minutos"] is not None]
    return str(sum(informed)) if informed else NOT_INFORMED


def report(base: Base, f: Filtros, kind: str) -> dict:
    model = REPORTS.get(kind)
    if model is None:
        raise NotFoundError("Relatório não encontrado.")
    ignored = [name for name, value in (("tipo", f.tipo), ("cat", f.cat), ("anexos", f.anexos),
                                        ("motivo", f.motivo))
               if value and name not in model["filtros"]]
    if ignored:
        raise RuleError("Há filtro que não se aplica a este relatório.")
    if kind == "historico":
        if f.funcionario_id is None:
            raise RuleError("Selecione o funcionário do histórico.")
        if f.funcionario_id not in base.funcionarios:
            raise NotFoundError("Funcionário não encontrado.")
    notes = [PERIOD_NOTE]
    docs = [d for d in base.documentos if matches(d, f)]
    if kind == "comparecimentos":
        docs = [d for d in docs if d["tipo"] == DECLARATION]
    elif kind == "sem_anexos":
        docs = [d for d in docs if not d["anexo"]]

    if kind == "cats":
        return _cat_report(base, f, model, notes)

    people = {d["funcionario_id"] for d in docs}
    leave = [d for d in docs if d["afastamento"]]
    days = total_days(leave, f.inicio, f.fim)
    cats = [c for d in docs for c in d["cats"]]
    summary = [["Documentos", len(docs)], ["Funcionários distintos", len(people)]]
    absence = [["Funcionários com afastamento", len({d["funcionario_id"] for d in leave})],
               ["Dias consolidados", days]]
    declarations = sum(d["tipo"] == DECLARATION for d in docs)
    cat_summary = [["CATs vinculadas pendentes", sum(c["status"] == "pendente" for c in cats)],
                   ["CATs vinculadas emitidas", sum(c["status"] == "emitida" for c in cats)]]

    if kind in ("detalhado", "historico", "sem_anexos"):
        rows = [_document_row(d, f) for d in _recent_first(docs)]
        summary += absence + [["Comparecimentos", declarations]] + cat_summary
        notes += [DAYS_NOTE, "Os dias por linha podem se sobrepor: não os some."]
        if kind == "historico":
            summary.append(["Minutos informados", _minutes_text(docs)])
        if kind == "sem_anexos":
            notes.append("A ausência de anexo é informação operacional, não irregularidade.")
    elif kind == "funcionario":
        rows = _employee_rows(docs, f)
        summary += absence + [["Comparecimentos", declarations]] + cat_summary
        notes += [DAYS_NOTE, "Unidade e cargo: os dos documentos considerados."]
    elif kind in ("unidade", "cargo"):
        rows = _group_rows(docs, f, kind)
        added = sum(r["dias"] for r in rows)
        summary += absence + [["Comparecimentos", declarations]] + cat_summary
        summary.append(["Dias contados em mais de um grupo", added - days])
        notes += [DAYS_NOTE, GROUP_NOTE.format(group=kind)]
    else:  # comparecimentos
        rows = _declaration_rows(docs)
        summary += [["Minutos informados", _minutes_text(docs)],
                    ["Documentos sem duração informada",
                     sum(d["minutos"] is None for d in docs)]]
        notes.append("Comparecimento não gera dias de afastamento; minutos não são convertidos.")
    if kind not in ("cats", "comparecimentos"):
        notes.append("CATs vinculadas aos documentos considerados, qualquer que seja a emissão.")
    return _finish(base, kind, model, rows, summary, notes)


def _cat_report(base, f, model, notes) -> dict:
    """Emitida entra pela data de emissão; pendente, pelo período do atestado vinculado."""
    if f.cat == "nao_vinculada":
        raise RuleError("O relatório de CATs aceita somente pendentes ou emitidas.")
    start, end = f.inicio.isoformat(), f.fim.isoformat()
    chosen = []
    for cat in base.cats:
        doc = cat["doc"]
        if (not matches_dimensions(doc, f) or f.cat and cat["status"] != f.cat
                or f.tipo and doc["tipo"] != f.tipo or f.motivo and doc["motivo"] != f.motivo):
            continue
        if cat["status"] == "emitida":
            included = start <= (cat["data_emissao"] or "") <= end
        else:
            included = overlaps(doc, f.inicio, f.fim)
        if included:
            chosen.append(cat)
    rows = _cat_rows(chosen)
    for row in rows:
        row["referencia"] = "Emissão" if row["emissao"] else "Atestado"
    summary = [["CATs", len(chosen)],
               ["Pendentes", sum(c["status"] == "pendente" for c in chosen)],
               ["Emitidas", sum(c["status"] == "emitida" for c in chosen)],
               ["Funcionários distintos", len({c["doc"]["funcionario_id"] for c in chosen})]]
    notes += ["CAT emitida entra pela data de emissão; pendente, pelo período do atestado.",
              "O sistema não transmite ao eSocial nem avalia a obrigação de emitir CAT."]
    return _finish(base, "cats", model, rows, summary, notes)


def _finish(base, kind, model, rows, summary, notes) -> dict:
    if len(rows) > MAX_REPORT_ROWS:
        raise RuleError(f"O resultado passa de {MAX_REPORT_ROWS} linhas. Reduza o período ou "
                        "aplique filtros; nada foi cortado.", code="resultado_muito_grande")
    ids = [c[0] for c in columns(kind)]
    result_rows = [{"_key": r["_key"], "_fid": r.get("_fid"), "_registros": r["_registros"],
                    **{key: r.get(key) for key in ids}} for r in rows]
    content = json.dumps([kind, result_rows, summary], ensure_ascii=False, sort_keys=True)
    return {"tipo": kind, "titulo": model["titulo"], "linhas": result_rows, "resumo": summary,
            "notas": notes, "revisao": base.revisao, "hoje": base.hoje.isoformat(),
            "assinatura": hashlib.sha256(content.encode("utf-8")).hexdigest()}


def describe_filters(base: Base, f: Filtros, raw: dict) -> list:
    """Filtros por extenso, para a tela e para os arquivos."""
    person = base.funcionarios.get(f.funcionario_id)
    items = [("Unidade", raw.get("unidade")), ("Cargo", raw.get("cargo")),
             ("Funcionário", person["rotulo"] if person else None),
             ("Tipo de documento", TIPOS.get(f.tipo)), ("Motivo", MOTIVOS.get(f.motivo)),
             ("CAT", CAT_SITUACAO.get(f.cat)),
             ("Anexos", {"com": "Com anexos", "sem": "Sem anexos"}.get(f.anexos))]
    return [f"{label}: {value}" for label, value in items if value] or ["Sem filtros adicionais"]


def period_text(f: Filtros) -> str:
    return f"{format_date(f.inicio.isoformat())} a {format_date(f.fim.isoformat())}"
