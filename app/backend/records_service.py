"""Atestados, CAT e anexos pela API.

Toda mutação roda em uma única transação (`run_session_mutation`): sessão
revalidada, regra, versão, auditoria, revisão e idempotência. Leituras
sensíveis (detalhe, visualização e download) são auditadas na mesma transação
em que o conteúdo é lido; listagens não são auditadas.
"""
from __future__ import annotations

import hashlib
from contextlib import contextmanager
from datetime import date

from app.backend import audit
from app.backend.auth_service import (Authenticated, authorized_read, check_session_in_tx, now_ts,
                                      run_session_mutation)
from app.database.connection import connect
from app.services import anexos, atestados, cats
from app.services.afastamento import MOTIVOS, STATUS_CAT, TIPOS, TIPOS_CAT
from app.services.errors import ConflictError, NotFoundError, RuleError
from app.services.rules import format_cpf
from app.services.session import actor
from app.services.text_rules import search_key

# recurso -> (dono do anexo, tabela do registro, tabela do anexo)
OWNERS = {"atestados": ("atestado", "atestados", "anexos"), "cats": ("cat", "cats", "cat_anexos")}


def _revision(db) -> int:
    return db.execute("SELECT valor FROM revisao WHERE id=1").fetchone()[0]


def _public(row: dict, *, detail=False) -> dict:
    item = dict(row)
    for key in ("afastamento", "medico_excluido"):
        if key in item:
            item[key] = bool(item[key])
    if not detail:
        # Texto clínico livre só sai na consulta individual, que é auditada.
        item.pop("observacoes", None)
    return item


@contextmanager
def _audited_read(config, session: Authenticated):
    """Autorização, leitura e registro da consulta em uma única transação."""
    error = None
    with connect(config.database_path) as db:
        db.execute("BEGIN IMMEDIATE")
        user, error = check_session_in_tx(db, config, session, now_ts(None))
        if error is None:
            label = audit.actor_label(user["user_id"], user["login"])
            context = actor.set(label)
            try:
                yield db, label
            finally:
                actor.reset(context)
        else:
            yield None, None
    if error is not None:
        raise error


# -- leitura -------------------------------------------------------------
def list_atestados(config, session, filters: dict | None = None) -> dict:
    with authorized_read(config, session) as db:
        rows = atestados.list_records_in(db)
        revision = _revision(db)
    if filters:
        rows = [r for r in rows if _matches_atestado(r, filters)]
    return {"itens": [_public(r) for r in rows], "revisao": revision}


def _matches_atestado(r, f) -> bool:
    for key, column in (("funcionario_id", "funcionario_id"), ("tipo", "tipo"), ("motivo", "motivo"),
                        ("cat", "cat_situacao")):
        if f.get(key) not in (None, "") and r[column] != f[key]:
            return False
    for key, column in (("unidade", "unidade_historica"), ("cargo", "cargo_historico"),
                        ("situacao", "situacao")):
        if f.get(key) and search_key(r[column]) != search_key(f[key]):
            return False
    if f.get("inicio_de") and r["inicio"] < f["inicio_de"]:
        return False
    if f.get("inicio_ate") and r["inicio"] > f["inicio_ate"]:
        return False
    query = search_key(f.get("busca") or "")
    if not query:
        return True
    haystack = " ".join((
        r["nome"], r["cpf"], format_cpf(r["cpf"]), r["unidade_historica"], r["cargo_historico"],
        TIPOS[r["tipo"]], MOTIVOS[r["motivo"]], r["situacao"], r["medico_nome"] or "",
        " ".join(f'{c["codigo"]} {c["descricao"]}' for c in r["cids"])))
    return query in search_key(haystack)


def list_cats(config, session, filters: dict | None = None) -> dict:
    with authorized_read(config, session) as db:
        rows = cats.list_cats_in(db)
        revision = _revision(db)
    if filters:
        rows = [r for r in rows if _matches_cat(r, filters)]
    return {"itens": [_public(r) for r in rows], "revisao": revision}


def _matches_cat(r, f) -> bool:
    for key, column in (("atestado_id", "atestado_id"), ("tipo", "tipo"), ("status", "status")):
        if f.get(key) not in (None, "") and r[column] != f[key]:
            return False
    for key, column in (("unidade", "unidade_historica"), ("cargo", "cargo_historico")):
        if f.get(key) and search_key(r[column]) != search_key(f[key]):
            return False
    query = search_key(f.get("busca") or "")
    if not query:
        return True
    haystack = " ".join((
        r["nome"], r["cpf"], format_cpf(r["cpf"]), r["unidade_historica"], r["cargo_historico"],
        MOTIVOS[r["motivo"]], TIPOS_CAT[r["tipo"]], STATUS_CAT[r["status"]], r["numero"] or ""))
    return query in search_key(haystack)


def cat_targets(config, session) -> dict:
    """Atestados para a escolha na CAT: identificação e período, sem texto clínico nem CID."""
    keys = ("id", "nome", "cpf", "inicio", "termino", "tipo", "motivo", "afastamento", "dias",
            "minutos", "cat_situacao", "unidade_historica", "cargo_historico")
    with authorized_read(config, session) as db:
        rows = atestados.list_records_in(db)
        revision = _revision(db)
    return {"itens": [_public({key: r[key] for key in keys}) for r in rows],
            "revisao": revision}


def detail(config, session, resource: str, record_id: int) -> dict:
    owner, table, _ = OWNERS[resource]
    with _audited_read(config, session) as (db, label):
        if db is None:
            return {}
        lister = atestados.list_records_in if resource == "atestados" else cats.list_cats_in
        rows = lister(db, record_id)
        if not rows:
            raise NotFoundError("Registro não encontrado. Ele pode ter sido excluído.")
        item = _public(rows[0], detail=True)
        item["anexos"] = anexos.list_attachments_in(db, record_id, owner=owner)
        audit.record(db, label, "consulta_detalhe", table, record_id)
        if resource == "atestados":
            item["cats"] = _linked_cats(db, label, record_id)
        else:
            item["atestado"] = _origin(db, label, item["atestado_id"])
    return {"registro": item}


def _linked_cats(db, label, atestado_id: int) -> list[dict]:
    """Observações complementares vêm da própria CAT: não há segunda cópia no atestado."""
    rows = [dict(r) for r in db.execute(
        "SELECT id,tipo,status,numero,data_emissao,observacoes,versao FROM cats "
        "WHERE atestado_id=? ORDER BY id", (atestado_id,))]
    for row in rows:
        audit.record(db, label, "consulta_detalhe", "cats", row["id"])
    return rows


def _origin(db, label, atestado_id: int) -> dict:
    """Observação e documentos do atestado, lidos na origem a cada consulta."""
    row = db.execute("SELECT observacoes FROM atestados WHERE id=?", (atestado_id,)).fetchone()
    audit.record(db, label, "consulta_detalhe", "atestados", atestado_id)
    return {"id": atestado_id, "observacoes": row["observacoes"],
            "anexos": anexos.list_attachments_in(db, atestado_id)}


def list_attachments(config, session, resource: str, record_id: int) -> dict:
    owner = OWNERS[resource][0]
    with authorized_read(config, session) as db:
        anexos.require_record_in(db, record_id, owner)
        return {"itens": anexos.list_attachments_in(db, record_id, owner=owner)}


def download(config, session, resource: str, record_id: int, attachment_id: int, purpose: str):
    owner, _, attachment_table = OWNERS[resource]
    with _audited_read(config, session) as (db, label):
        if db is None:
            return b""
        _name, data = anexos.attachment_data_in(db, record_id, attachment_id, owner=owner)
        action = "anexo_visualizacao" if purpose == "visualizar" else "anexo_download"
        audit.record(db, label, action, attachment_table, attachment_id)
    return data


# -- mutações -------------------------------------------------------------
def _mutate(config, session, method, operation, payload, key, apply):
    return run_session_mutation(config, session, method=method, operation=operation,
                                payload=payload, idempotency_key=key, apply=apply)


def _reference(db, table: str, record_id: int) -> dict:
    # Somente identificador e versão: a resposta é persistida para replay.
    row = db.execute(f"SELECT versao FROM {table} WHERE id=?", (record_id,)).fetchone()
    return {"registro": {"id": record_id, "versao": row["versao"]}}


def _date(value: str) -> date:
    try:
        return date.fromisoformat(value)
    except ValueError:
        raise RuleError("Data inválida.") from None


def save_atestado(config, session, data: dict, key, record_id=None):
    method = "POST" if record_id is None else "PUT"
    status = 201 if record_id is None else 200
    operation = "/api/v1/atestados" + ("" if record_id is None else f"/{record_id}")

    def apply(db):
        saved = atestados.save_record_in(
            db, data["funcionario_id"], _date(data["inicio"]), _date(data["termino"]),
            data["tipo"], data["motivo"], data["afastamento"], data["minutos"],
            data["observacoes"], record_id, data["permitir_sobreposicao"],
            cid_codes=data["cids"], doctor_id=data["medico_id"], version=data.get("versao"))
        return status, _reference(db, "atestados", saved)

    return _mutate(config, session, method, operation, data, key, apply)


def delete_atestado(config, session, record_id, data: dict, key):
    def apply(db):
        atestados.delete_record_in(db, record_id, version=data["versao"],
                                   attachments=data["anexos"])
        return 200, {"resultado": "excluido"}

    return _mutate(config, session, "DELETE", f"/api/v1/atestados/{record_id}", data, key, apply)


def save_cat(config, session, data: dict, key, record_id=None):
    method = "POST" if record_id is None else "PUT"
    status = 201 if record_id is None else 200
    operation = "/api/v1/cats" + ("" if record_id is None else f"/{record_id}")

    def apply(db):
        issued = _date(data["data_emissao"]) if data["data_emissao"] else None
        saved = cats.save_cat_in(
            db, data["atestado_id"], data["tipo"], data["status"], data["numero"], issued,
            record_id, notes=data["observacoes"], version=data.get("versao"))
        return status, _reference(db, "cats", saved)

    return _mutate(config, session, method, operation, data, key, apply)


def add_attachment(config, session, resource, record_id, name, data: bytes, key):
    owner = OWNERS[resource][0]
    payload = {"nome": name, "tamanho": len(data), "sha256": hashlib.sha256(data).hexdigest()}

    def apply(db):
        if resource == "cats" and db.execute(
                "SELECT 1 FROM anexos a JOIN cats c ON c.atestado_id=a.atestado_id "
                "WHERE c.id=? AND a.sha256=?", (record_id, payload["sha256"])).fetchone():
            raise ConflictError("Este arquivo já está disponível na CAT pelo atestado de origem.",
                                code="anexo_compartilhado")
        saved = anexos.add_attachment_in(db, record_id, name, data, owner=owner)
        return 201, {"anexo": {"id": saved}}

    return _mutate(config, session, "POST", f"/api/v1/{resource}/{record_id}/anexos",
                   payload, key, apply)


def remove_attachment(config, session, resource, record_id, attachment_id, key):
    owner = OWNERS[resource][0]

    def apply(db):
        anexos.remove_attachment_in(db, record_id, attachment_id, owner=owner)
        return 200, {"resultado": "excluido"}

    return _mutate(config, session, "DELETE",
                   f"/api/v1/{resource}/{record_id}/anexos/{attachment_id}", {}, key, apply)
