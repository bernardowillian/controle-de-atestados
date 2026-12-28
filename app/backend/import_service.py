"""Importação de funcionários: prévia sem escrita e confirmação atômica do lote."""
from __future__ import annotations

import hashlib
import json

from app.backend.auth_service import Authenticated, authorized_read, run_session_mutation
from app.services import employee_import as importer
from app.services.employee_sheet import SourceRow, WorkbookRows
from app.services.errors import ConflictError
from app.services.rules import unit_key


def _plan(db, data: dict):
    workbook = WorkbookRows(
        tuple(SourceRow(r["linha"], r["nome"], r["cpf"], r["unidade"], r["cargo"],
                        r["matricula"], r["departamento"], r["erro_leitura"]) for r in data["linhas"]),
        data["tem_unidade"])
    resolutions = importer.Resolutions.build(
        data["criar_unidades"], data["criar_cargos"],
        data["mapear_unidades"], data["mapear_cargos"])
    return importer._plan(db, workbook, data["unidade_padrao"],
                          data["permitir_cargo_ausente"], resolutions)


def _signature(plan) -> str:
    canonical = json.dumps(
        [(p.row.line, p.status, p.reason, p.row.name, p.row.cpf, p.row.unit, p.row.role,
          p.row.registration, p.missing_unit, p.missing_role) for p in plan],
        ensure_ascii=False, separators=(",", ":"))
    return hashlib.sha256(canonical.encode("utf-8")).hexdigest()


def _summary(plan) -> dict:
    counts = importer.import_counts(plan)
    return {name: counts.get(status, 0) for name, status in (
        ("novos", "new"), ("existentes", "existing"), ("repetidos", "duplicate"),
        ("conflitos", "conflict"), ("invalidos", "invalid"), ("pendentes", "pending"))}


def preview(config, session: Authenticated, data: dict) -> dict:
    with authorized_read(config, session) as db:
        plan = _plan(db, data)
        catalogs = {
            table: [r[0] for r in db.execute(
                f"SELECT nome FROM {table} WHERE ativo=1 AND excluido=0 ORDER BY nome COLLATE NOCASE")]
            for table in ("unidades", "cargos")}
    return {
        "assinatura": _signature(plan),
        "contagem": _summary(plan),
        # CPF não é devolvido: o cliente já o possui na planilha local.
        "linhas": [{"linha": p.row.line, "nome": p.row.name, "unidade": p.row.unit,
                    "cargo": p.row.role, "situacao": p.status, "motivo": p.reason} for p in plan],
        "pendencias": {
            # Grafias equivalentes geram uma única pendência (e um único cadastro).
            "unidades": sorted({unit_key(p.missing_unit): p.missing_unit
                                for p in plan if p.missing_unit}.values()),
            "cargos": sorted({p.missing_role for p in plan if p.missing_role}),
        },
        "cadastros": catalogs,
    }


def apply(config, session: Authenticated, data: dict, key):
    def run(db):
        plan = _plan(db, data)
        if _signature(plan) != data["assinatura"]:
            raise ConflictError(
                "Cadastros mudaram desde a prévia. Nada foi gravado. Gere uma nova prévia.",
                code="previa_desatualizada")
        inserted, units, roles = importer.apply_plan_in(db, plan)
        return 200, {
            "inseridos": inserted,
            "unidades_criadas": units,
            "cargos_criados": roles,
            "contagem": _summary(plan),
            "nao_importadas": [{"linha": p.row.line, "situacao": p.status}
                               for p in plan if p.status != "new"],
        }

    return run_session_mutation(
        config, session, method="POST", operation="/api/v1/funcionarios/import",
        payload=data, idempotency_key=key, apply=run)
