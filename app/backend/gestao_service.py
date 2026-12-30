"""Visão Geral, relatórios e exportações: autorização, snapshot de leitura e auditoria.

A leitura acontece em um snapshot WAL, sem bloquear gravações; os cálculos e a montagem de
arquivos ficam fora da transação. Antes de entregar o resultado, a sessão é revalidada e a
consulta é auditada em uma transação curta: sessão revogada no meio da operação não recebe
nada. A auditoria guarda quem, o quê e quando, nunca o conteúdo.
"""
from __future__ import annotations

import threading
from datetime import datetime

from app.backend import audit
from app.backend.auth_service import Authenticated, authorized_read, check_session_in_tx, now_ts
from app.backend.errors import ApiError
from app.database.connection import connect
from app.services import exportacao, gestao
from app.services.errors import ConflictError
from app.services import operational_time

# A montagem de arquivos é a parte pesada: limitada para não sufocar os salvamentos.
_EXPORTS = threading.BoundedSemaphore(2)
EXPORT_WAIT_SECONDS = 30


def _snapshot(config, session: Authenticated) -> gestao.Base:
    with authorized_read(config, session) as db:
        return gestao.load(db)


def _audit(config, session: Authenticated, action: str, entity: str, record_id=None,
           cpf=False) -> None:
    error = None
    with connect(config.database_path) as db:
        db.execute("BEGIN IMMEDIATE")
        user, error = check_session_in_tx(db, config, session, now_ts(None))
        if error is None:
            label = audit.actor_label(user["user_id"], user["login"])
            audit.record(db, label, action + ("_com_cpf" if cpf else ""), entity, record_id)
    if error is not None:
        raise error


def options(config, session) -> dict:
    with authorized_read(config, session) as db:
        return gestao.options(db)


def overview(config, session, data: dict) -> dict:
    filters = gestao.parse_filters(data)
    result = gestao.overview(_snapshot(config, session), filters)
    _audit(config, session, "consulta_visao_geral", "visao_geral", filters.funcionario_id)
    return result


def calendar(config, session, data: dict) -> dict:
    filters = gestao.parse_filters({**data, "inicio": "2000-01-01", "fim": "2000-01-01"})
    result = gestao.calendar_month(_snapshot(config, session), filters, data["ano"], data["mes"])
    _audit(config, session, "consulta_calendario", "visao_geral", filters.funcionario_id)
    return result


def detail(config, session, data: dict) -> dict:
    filters = gestao.parse_filters(data)
    result = gestao.indicator_detail(_snapshot(config, session), filters, data["indicador"])
    _audit(config, session, "consulta_indicador", "indicador_" + data["indicador"],
           filters.funcionario_id)
    return result


def report(config, session, data: dict) -> dict:
    filters = gestao.parse_filters(data)
    base = _snapshot(config, session)
    result = gestao.report(base, filters, data["relatorio"])
    result["filtros_texto"] = gestao.describe_filters(base, filters, data)
    result["periodo_texto"] = gestao.period_text(filters)
    result["gerado_em"] = _now_text()
    _audit(config, session, "consulta_relatorio", "relatorio_" + data["relatorio"],
           filters.funcionario_id)
    return result


def _now_text() -> str:
    return operational_time.now().strftime("%d/%m/%Y %H:%M")


def export(config, session, data: dict) -> tuple[bytes, str]:
    filters = gestao.parse_filters(data)
    kind, file_format = data["relatorio"], data["formato"]
    if not _EXPORTS.acquire(timeout=EXPORT_WAIT_SECONDS):
        raise ApiError(503, "servidor_ocupado",
                       "Há outras exportações em andamento. Tente novamente em instantes.")
    try:
        base = _snapshot(config, session)
        result = gestao.report(base, filters, kind)
        if result["assinatura"] != data["assinatura"]:
            raise ConflictError("Os dados mudaram desde a geração do relatório. Gere o relatório "
                                "novamente antes de exportar.", code="relatorio_desatualizado")
        cpfs = None
        if data["incluir_cpf"]:
            with authorized_read(config, session) as db:
                cpfs = {r["id"]: r["cpf"] for r in db.execute("SELECT id,cpf FROM funcionarios")}
        meta = {"periodo": gestao.period_text(filters), "gerado_em": _now_text(),
                "filtros": gestao.describe_filters(base, filters, data),
                "usuario": session.user["nome"]}
        build = exportacao.excel if file_format == "xlsx" else exportacao.pdf
        content = build(result, meta, data["colunas"], cpfs)
    finally:
        _EXPORTS.release()
    # "Gerado", não "salvo": o servidor não sabe o que a estação fez com o arquivo.
    _audit(config, session, f"exportacao_{file_format}", "relatorio_" + kind,
           filters.funcionario_id, cpf=cpfs is not None)
    return content, f"relatorio_{kind}_{filters.inicio:%Y%m%d}_{filters.fim:%Y%m%d}.{file_format}"
