"""Medições das operações da Entrega 3.1 (seletores, CID, filtro CAT, colunas): dados fictícios.

    xvfb-run -a -s "-screen 0 1366x768x24" .venv/bin/python scripts/benchmark-entrega3_1.py --cid CID10CSV.zip

Backend em processo separado (HTTPS em loopback) e um cliente no próprio processo.
Os tempos de tela vão do acionamento até os dados estarem desenhados.
"""
from __future__ import annotations

import argparse
import base64
import importlib.util
import json
import os
import platform
import sqlite3
import statistics
import tempfile
import time
import uuid
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
spec = importlib.util.spec_from_file_location("validar31", ROOT / "scripts" / "validar-entrega3_1.py")
validar31 = importlib.util.module_from_spec(spec)
spec.loader.exec_module(validar31)
base = validar31.base

from app.client.http import ApiClient  # noqa: E402  (caminho preparado pelo módulo acima)
from app.views.record_selector import RecordSelector  # noqa: E402
from synthetic_data import fake_cpf  # noqa: E402

key = lambda: uuid.uuid4().hex


def report(label, times, errors=0):
    ordered = sorted(times)
    p95 = ordered[max(0, round(0.95 * len(ordered)) - 1)]
    print(f"{label:<52} n={len(ordered):<4} mediana={statistics.median(ordered):8.1f} "
          f"p95={p95:8.1f} ms erros={errors}", flush=True)


def timed(operation, repeats):
    times, errors = [], 0
    for n in range(repeats):
        started = time.perf_counter()
        try:
            operation(n)
        except Exception as exc:  # conta e mostra: medição com falha não passa em silêncio
            errors += 1
            print("  falha:", type(exc).__name__, exc)
        times.append((time.perf_counter() - started) * 1000)
    return times, errors


def interface(client, samples):
    window = client.window

    def until(condition, timeout=60):
        deadline = time.monotonic() + timeout
        while True:
            window.update()
            try:
                if condition():
                    return
            except Exception:
                pass
            if time.monotonic() > deadline:
                raise TimeoutError("condição da tela não atingida")
            time.sleep(0.001)

    loaded = []
    real_loaded = RecordSelector._loaded

    def mark_loaded(selector, rows):
        real_loaded(selector, rows)
        loaded.append(selector)

    RecordSelector._loaded = mark_loaded

    yield from client.login("primeira", base.PIN)
    settings = yield from client.module("Configurações")
    section = settings.cid
    until(lambda: section.enabled() and not section.busy)
    section.set_file(client.cid_file)

    def preview(_):
        section.preview_button.invoke()
        until(lambda: section.signature and not section.busy)
        window.update_idletasks()

    report("Tela: gerar prévia do CID até a primeira página", *timed(preview, samples))
    records = section.records

    def draw(_):
        records.apply_filters()
        window.update()

    report("Tela: filtrar 14 mil e desenhar (thread da tela)", *timed(draw, samples))

    def page(n):
        (records.next_button if n % 2 == 0 else records.previous_button).invoke()
        window.update()

    report("Tela: trocar de página na prévia", *timed(page, samples))

    def find(n):
        records.query.delete(0, "end")
        records.query.insert(0, ("e11", "diabetes", "fratura do femur", "b0")[n % 4])
        records.apply_filters()
        window.update()
        assert records.table.tree.get_children()

    report("Tela: pesquisar na prévia", *timed(find, samples))

    def choose(n):
        records.filter.set(("Novos", "Já existentes", "Todos", "Registros válidos")[n % 4])
        records.query.delete(0, "end")
        records.apply_filters()
        window.update()

    report("Tela: trocar o filtro da prévia", *timed(choose, samples))
    section.discard_button.invoke()
    window.update()

    view = yield from client.module("Atestados")

    def refresh(_):
        view.refresh()
        until(lambda: not view.loading)
        window.update_idletasks()

    report("Tela: atualizar lista de atestados", *timed(refresh, samples))

    def cat_filter(_):
        for value in ("Pendente", "— Todos —"):
            view.filters.fields["CAT"].set(value)
            view.render_rows()
            window.update()

    report("Tela: filtrar por CAT e voltar a Todos", *timed(cat_filter, samples))

    def open_form(_):
        view.new_record_button.invoke()
        until(lambda: view.editor.winfo_viewable())
        view.editor.hide(keep=False)
        view.clear()
        window.update()

    report("Tela: abrir e fechar formulário de atestado", *timed(open_form, samples))

    view.new_record_button.invoke()
    until(lambda: view.editor.winfo_viewable())

    def open_selector(_):
        before = len(loaded)
        view.employee_button.invoke()
        until(lambda: len(loaded) > before and view.selector.table.get_children())
        view.selector.destroy()
        window.update()

    report("Tela: abrir seletor de funcionários (612)", *timed(open_selector, samples))

    view.employee_button.invoke()
    until(lambda: view.selector.table.get_children())
    selector = view.selector

    def search(n):
        selector.query.delete(0, "end")
        selector.query.insert(0, f"extra {n * 7 % 600:03d}")
        selector.render()
        window.update()
        assert selector.table.get_children()

    report("Tela: pesquisar funcionário no seletor", *timed(search, samples))
    selector.destroy()
    view.editor.hide(keep=False)
    view.clear()
    window.update()

    table = view.table_view

    def personalize(_):
        table.set_column_visible("cpf", False)
        table.move_column("cat", 1)
        table.set_column_width("nome", 260)
        window.update()
        table.reset_columns()
        window.update()

    report("Tela: ocultar, mover, alargar e redefinir colunas", *timed(personalize, samples))

    cats = yield from client.module("Controle de CAT")
    cats.new_record_button.invoke()
    until(lambda: cats.editor.winfo_viewable())

    def open_targets(_):
        before = len(loaded)
        cats.target_button.invoke()
        until(lambda: len(loaded) > before and cats.selector.table.get_children())
        cats.selector.destroy()
        window.update()

    report("Tela: abrir seletor de atestados (2000)", *timed(open_targets, samples))
    cats.editor.hide(keep=False)
    RecordSelector._loaded = real_loaded


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--cid", required=True)
    parser.add_argument("--registros", type=int, default=2000)
    parser.add_argument("--amostras", type=int, default=20)
    args = parser.parse_args()
    os.environ["SST_CID_IMPORT_ENABLED"] = "1"
    print(f"{platform.platform()} | Python {platform.python_version()} | SQLite "
          f"{sqlite3.sqlite_version} | {os.cpu_count()} CPUs | {args.registros} atestados fictícios")
    with tempfile.TemporaryDirectory(prefix="sst-bench31-") as directory:
        work = Path(directory)
        certs, port, server = base.environment(work, args.registros)
        try:
            config = base.config(port, certs["ca"])
            apis = [ApiClient(config) for _ in range(10)]
            for api in apis:
                api.login("primeira", base.PIN)
            api = apis[0]
            unit = api.list_records("unidades")["itens"][0]["id"]
            role = api.list_records("cargos")["itens"][0]["id"]
            for n in range(600):
                api.create_record("funcionarios", {
                    "nome": f"Pessoa Extra {n:03d}", "cpf": fake_cpf(1000 + n),
                    "unidade_id": unit, "cargo_id": role}, idempotency_key=key())

            body = {"arquivo": "CID10CSV.zip", "fonte": "", "versao": "",
                    "conteudo": base64.b64encode(Path(args.cid).read_bytes()).decode("ascii")}
            preview = {}
            report("API: prévia da importação CID", *timed(
                lambda _: preview.update(api.preview_cid_import(body)), 5))
            print(f"  registros na prévia: {len(preview['registros'])} • resposta JSON: "
                  f"{len(json.dumps(preview, ensure_ascii=False, separators=(',', ':')).encode()) / 1024 / 1024:.2f} MiB")
            started = time.perf_counter()
            api.apply_cid_import({**body, "assinatura": preview["assinatura"]}, idempotency_key=key())
            report("API: importação CID (base vazia)", [(time.perf_counter() - started) * 1000])

            def reimport(_):
                again = api.preview_cid_import(body)
                api.apply_cid_import({**body, "assinatura": again["assinatura"]}, idempotency_key=key())

            report("API: prévia + reimportação CID sem mudanças", *timed(reimport, 3))
            report("API: estado do catálogo CID", *timed(lambda _: api.cid_status(), args.amostras))
            report("API: consulta do CID sem filtro (limite da API)", *timed(
                lambda _: api.search_cid(), args.amostras))
            report("API: lista de funcionários (612)", *timed(
                lambda _: api.list_records("funcionarios"), args.amostras))
            rows = api.list_documents("atestados")["itens"]
            for n, row in enumerate(rows[:300]):
                api.create_document("cats", {
                    "atestado_id": row["id"], "tipo": "inicial",
                    "status": "pendente" if n % 2 else "emitida",
                    "numero": "" if n % 2 else f"F{n}",
                    "data_emissao": None if n % 2 else "2026-10-01",
                    "observacoes": ""}, idempotency_key=key())
            report("API: lista de atestados com situação CAT", *timed(
                lambda _: api.list_documents("atestados"), args.amostras))
            target = rows[0]["id"]
            for n in range(5):
                api.upload_attachment("atestados", target, f"ficticio-{n}.pdf",
                                      b"%PDF-" + bytes(1024 * (n + 1)), idempotency_key=key())
            report("API: detalhe com 5 anexos", *timed(
                lambda _: api.document("atestados", target), args.amostras))

            def concurrent(index):
                def one(client):
                    started = time.perf_counter()
                    try:
                        client.search_cid()
                        client.list_documents("atestados")
                        client.document("atestados", target)
                        failed = 0
                    except Exception:
                        failed = 1
                    return (time.perf_counter() - started) * 1000, failed
                with ThreadPoolExecutor(index) as pool:
                    results = list(pool.map(one, apis[:index] * 3))
                report(f"API: CID + lista + detalhe, {index} clientes",
                       [t for t, _ in results], sum(f for _, f in results))

            for count in (2, 5, 10):
                concurrent(count)
            for client_api in apis:
                client_api.close()

            client = validar31.Client(work, port, certs["ca"], "M")
            client.cid_file = args.cid
            client.run(interface(client, args.amostras))
        finally:
            server.terminate()
            server.wait(10)
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
