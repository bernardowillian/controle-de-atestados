"""Cadastros pela API: leituras em snapshot autorizado, mutações em transação única."""
from __future__ import annotations

import base64
import binascii
import hashlib

from app.backend.errors import ApiError
from app.backend.auth_service import Authenticated, authorized_read, run_session_mutation
from app.services import cadastros, cid, medicos
from app.services.errors import NotFoundError, RuleError
from app.services.rules import format_cpf
from app.services.text_rules import search_key

KINDS = ("unidades", "cargos", "medicos")


def _revision(db) -> int:
    return db.execute("SELECT valor FROM revisao WHERE id=1").fetchone()[0]


def revision(config, session: Authenticated) -> int:
    with authorized_read(config, session) as db:
        return _revision(db)


def _catalog_item(row) -> dict:
    item = {key: row[key] for key in ("id", "nome", "versao")}
    item["ativo"] = bool(row["ativo"])
    item["excluido"] = bool(row["excluido"])
    return item


def list_catalog(config, session, kind: str) -> dict:
    order = "nome,id" if kind == "medicos" else "nome COLLATE NOCASE"
    with authorized_read(config, session) as db:
        rows = db.execute(f"SELECT * FROM {kind} ORDER BY {order}").fetchall()
        items = []
        for row in rows:
            item = _catalog_item(row)
            if kind == "medicos":
                # Registro profissional histórico: somente leitura.
                item.update({key: row[key] for key in ("crm", "uf", "especialidade")})
            items.append(item)
        return {"itens": items, "revisao": _revision(db)}


def list_employees(config, session, *, unit_id=None, role_id=None, status=None, query="") -> dict:
    with authorized_read(config, session) as db:
        rows = cadastros.list_employees_in(db)
        revision_value = _revision(db)
    needle = search_key(query or "")
    items = []
    for row in rows:
        if unit_id is not None and row["unidade_id"] != unit_id:
            continue
        if role_id is not None and row["cargo_id"] != role_id:
            continue
        if status is not None and bool(row["ativo"]) != (status == "ativo"):
            continue
        if needle and needle not in search_key(" ".join((
                row["nome"], row["cpf"], format_cpf(row["cpf"]), row["matricula"] or "",
                row["unidade"], row["cargo"]))):
            continue
        item = dict(row)
        for key in ("ativo", "unidade_excluida", "cargo_excluido"):
            item[key] = bool(item[key])
        items.append(item)
    return {"itens": items, "revisao": revision_value}


def dependencies(config, session, employee_id: int) -> dict:
    with authorized_read(config, session) as db:
        return cadastros.employee_dependencies_in(db, employee_id)


def _record(db, table: str, record_id: int) -> dict:
    # Somente identificador e versão: a resposta é persistida para replay.
    row = db.execute(f"SELECT versao FROM {table} WHERE id=?", (record_id,)).fetchone()
    if row is None:
        raise NotFoundError("Registro não encontrado.")
    return {"registro": {"id": record_id, "versao": row["versao"]}}


def _mutate(config, session, method, operation, payload, key, apply):
    return run_session_mutation(
        config, session, method=method, operation=operation, payload=payload,
        idempotency_key=key, apply=apply)


def save_catalog(config, session, kind, data: dict, key, record_id=None):
    method = "POST" if record_id is None else "PUT"
    status = 201 if record_id is None else 200
    operation = f"/api/v1/{kind}" + ("" if record_id is None else f"/{record_id}")

    def apply(db):
        if kind == "medicos":
            saved = medicos.save_doctor_in(
                db, data["nome"], data["ativo"], record_id,
                allow_homonym=data["permitir_homonimo"], version=data.get("versao"))
        else:
            saved = cadastros.save_catalog_in(
                db, kind, data["nome"], data["ativo"], record_id, version=data.get("versao"))
        return status, _record(db, kind, saved)

    return _mutate(config, session, method, operation, data, key, apply)


def delete_catalog(config, session, kind, record_id, version, key):
    def apply(db):
        if kind == "medicos":
            outcome = medicos.delete_doctor_in(db, record_id, version=version)
        else:
            outcome = cadastros.delete_catalog_in(db, kind, record_id, version=version)
        return 200, {"resultado": "mantido" if outcome == "retained" else "excluido"}

    return _mutate(config, session, "DELETE", f"/api/v1/{kind}/{record_id}",
                   {"versao": version}, key, apply)


def save_employee(config, session, data: dict, key, record_id=None):
    method = "POST" if record_id is None else "PUT"
    status = 201 if record_id is None else 200
    operation = "/api/v1/funcionarios" + ("" if record_id is None else f"/{record_id}")

    def apply(db):
        saved = cadastros.save_employee_in(
            db, data["nome"], data["cpf"], data["unidade_id"], data["cargo_id"],
            data["matricula"], data["ativo"], record_id, version=data.get("versao"))
        return status, _record(db, "funcionarios", saved)

    return _mutate(config, session, method, operation, data, key, apply)


def delete_employee(config, session, record_id, version, key):
    def apply(db):
        cadastros.delete_employee_without_history_in(db, record_id, version=version)
        return 200, {"resultado": "excluido"}

    return _mutate(config, session, "DELETE", f"/api/v1/funcionarios/{record_id}",
                   {"versao": version}, key, apply)


def search_cid(config, session, query: str, origin: str, limit: int) -> dict:
    with authorized_read(config, session) as db:
        items, total = cid.search_cid_in(db, query, limit, origin=origin)
        count = db.execute("SELECT count(*) FROM cid_catalogo").fetchone()[0]
    return {"itens": items, "total": total, "catalogo": count}


def add_manual_cid(config, session, data: dict, key):
    def apply(db):
        return 201, {"codigo": cid.save_manual_cid_in(db, data["codigo"], data["descricao"])}

    return _mutate(config, session, "POST", "/api/v1/cid/manual", data, key, apply)


# -- catálogo CID ----------------------------------------------------------
def cid_status(config, session) -> dict:
    with authorized_read(config, session) as db:
        status = cid.catalog_status_in(db)
        status["revisao"] = _revision(db)
    status["importacao_habilitada"] = bool(config.cid_import_enabled)
    return status


def _cid_analysis(config, data: dict) -> dict:
    if not config.cid_import_enabled:
        raise ApiError(403, "importacao_desabilitada",
                       "A importação do CID está desativada neste servidor. Solicite à "
                       "administração técnica.")
    try:
        raw = base64.b64decode(data["conteudo"].encode("ascii"), validate=True)
    except (UnicodeError, binascii.Error, ValueError):
        raise RuleError("Arquivo CID inválido.") from None
    return cid.analyze_archive(raw)


def preview_cid_import(config, session, data: dict) -> dict:
    analysis = _cid_analysis(config, data)
    with authorized_read(config, session) as db:
        plan = cid.plan_import_in(db, analysis)
    return {**cid.summary(analysis, plan), "registros": cid.preview_records(analysis, plan)}


def apply_cid_import(config, session, data: dict, key):
    analysis = _cid_analysis(config, data)
    # A chave de idempotência cobre o arquivo pelo hash, não pelos bytes.
    payload = {"sha256": analysis["sha256"], "arquivo": data["arquivo"], "fonte": data["fonte"],
               "versao": data["versao"], "assinatura": data["assinatura"]}

    def apply(db):
        plan = cid.plan_import_in(db, analysis)
        if plan["assinatura"] != data["assinatura"]:
            raise ApiError(409, "previa_desatualizada",
                           "O catálogo ou o arquivo mudou. Gere a prévia novamente.")
        return 200, cid.apply_import_in(db, analysis, plan, filename=data["arquivo"],
                                        source=data["fonte"], version=data["versao"])

    return _mutate(config, session, "POST", "/api/v1/cid/import", payload, key, apply)
