"""Medições da Entrega 2 (cadastros e importação) com dados fictícios, HTTPS em loopback.

Uso:
    .venv/bin/python scripts/benchmark-cadastros.py [--samples 30]
    xvfb-run -a .venv/bin/python scripts/benchmark-cadastros.py --ui
"""
from __future__ import annotations

import argparse
from concurrent.futures import ThreadPoolExecutor
import platform
import sqlite3
import statistics
import sys
import tempfile
import threading
import time
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path[:0] = [str(ROOT), str(ROOT / "scripts")]

from app.backend.config import Settings
from app.backend.dev_certs import generate_dev_certificates
from app.backend.local_server import LocalUvicornServer
from app.backend.main import create_app
from app.backend.user_service import create_first_account
from app.client.config import ClientConfig
from app.client.http import ApiClient
from app.services.employee_sheet import read_employees
from synthetic_data import ROLES, UNITS, fake_cpf, rows, write_sheet

PIN = "083619"
EMPLOYEES = 350


def measure(operation, samples):
    values = []
    for index in range(samples):
        started = time.perf_counter()
        operation(index)
        values.append((time.perf_counter() - started) * 1000)
    return values


def report(label, values, errors=0, target=None):
    ordered = sorted(values)
    p95 = ordered[max(0, round(0.95 * (len(ordered) - 1)))]
    verdict = "" if target is None else f" meta={target}ms {'OK' if p95 <= target else 'ACIMA'}"
    print(f"{label:<46} n={len(values):<4} mediana={statistics.median(ordered):8.2f} "
          f"p95={p95:8.2f} ms erros={errors}{verdict}")


class Environment:
    def __init__(self, root, certs, name):
        self.settings = Settings(database_path=root / name / "dados" / "controle.db",
                                 log_level="CRITICAL").validated()
        create_first_account(self.settings, "Operador", "operador", PIN)
        self.server = LocalUvicornServer(create_app(self.settings), certfile=certs["cert"],
                                         keyfile=certs["key"]).start()
        self.config = ClientConfig(server_url=self.server.base_url, ca_bundle=certs["ca"],
                                   read_timeout=60.0, write_timeout=60.0).validated()

    def client(self, login="operador"):
        api = ApiClient(self.config)
        api.login(login, PIN)
        return api


def import_data(workbook):
    return {
        "linhas": [{"linha": r.line, "nome": r.name, "cpf": r.cpf, "unidade": r.unit,
                    "cargo": r.role, "matricula": r.registration, "departamento": r.department}
                   for r in workbook.rows],
        "tem_unidade": workbook.has_unit,
        "criar_unidades": list(UNITS), "criar_cargos": list(ROLES),
    }


def concurrent(env, size, rounds):
    barrier = threading.Barrier(size)
    clients = [env.client(f"cliente {i}") for i in range(size)]
    lists, writes, errors = [], [], []

    def cycle(index, turn):
        api = clients[index]
        barrier.wait(timeout=30)
        try:
            started = time.perf_counter()
            api.list_records("funcionarios")
            lists.append((time.perf_counter() - started) * 1000)
            number = 20000 + size * 1000 + turn * size + index
            started = time.perf_counter()
            api.create_record("funcionarios", {
                "nome": f"Simultaneo {number}", "cpf": fake_cpf(number), "unidade_id": 1,
                "cargo_id": 1}, idempotency_key=f"sim-{number}")
            writes.append((time.perf_counter() - started) * 1000)
        except Exception as exc:
            errors.append(type(exc).__name__)

    with ThreadPoolExecutor(size) as pool:
        for turn in range(rounds):
            list(pool.map(cycle, range(size), [turn] * size))
    for api in clients:
        api.close()
    report(f"{size} clientes: listar funcionários", lists, len(errors))
    report(f"{size} clientes: criar funcionário", writes, len(errors))
    return len(errors)


def interface(env, samples):
    from app.views import main_window

    window = main_window.MainWindow(config=env.config)

    def pump(condition):
        deadline = time.monotonic() + 30
        while not condition():
            window.update()
            if time.monotonic() > deadline:
                raise TimeoutError("interface")
            time.sleep(0.002)

    try:
        pump(lambda: window.login_view is not None)
        window.login_view.user_field.insert(0, "operador")
        window.login_view.password_field.insert(0, PIN)
        window.login_view.submit()
        pump(lambda: window.authenticated and window.users_view is not None)
        window.request_navigation("Funcionários")
        view = window.catalog_views["Funcionários"]
        pump(lambda: view.revision is not None and not view.loading)

        def reload(_):
            view.revision = None
            view.refresh()
            pump(lambda: view.revision is not None and not view.loading)
            window.update()

        report("Interface: atualização da lista (rede + tabela)", measure(reload, samples))

        def open_form(index):
            view.table.selection_set(view.table.get_children()[index])
            view.select()
            window.update()

        values = []
        for index in range(samples + 1):
            values.extend(measure(lambda _: open_form(index), 1))
            view.editor.hide(keep=False)
            window.update()
        report("Interface: primeira abertura do formulário", values[:1])
        report("Interface: abertura de formulário em cache", values[1:], target=250)
    finally:
        window.destroy()


def run(samples, ui):
    print("Benchmark local - Entrega 2 | dados fictícios, banco temporário, HTTPS em loopback")
    print(f"{platform.system()} {platform.release()} | Python {platform.python_version()} | "
          f"SQLite {sqlite3.sqlite_version} | {EMPLOYEES} funcionários\n")
    with tempfile.TemporaryDirectory(prefix="sst-bench2-") as folder:
        root = Path(folder)
        certs = generate_dev_certificates(root / "certs")
        workbook = read_employees(write_sheet(root / "amostra.xlsx", rows(EMPLOYEES)))
        data = import_data(workbook)
        report("Cliente: leitura local do XLSX", measure(
            lambda _: read_employees(root / "amostra.xlsx"), 7))

        # Cada aplicação exige um banco vazio.
        applications, env = [], None
        for index in range(5):
            if env is not None:
                env.server.stop()
            env = Environment(root, certs, f"lote-{index}")
            with env.client() as api:
                preview = api.preview_import(data)
                confirm = dict(data, assinatura=preview["assinatura"])
                applications.extend(measure(
                    lambda _: api.apply_import(confirm, idempotency_key="lote"), 1))
        report(f"Aplicação da importação ({EMPLOYEES} registros)", applications)

        try:
            with env.client() as api:
                report(f"Prévia de importação ({EMPLOYEES} linhas)",
                       measure(lambda _: api.preview_import(data), samples))
                queries = {
                    "Consulta de funcionários (todos)": {},
                    "Pesquisa por nome": {"busca": "FICTICIA 0123"},
                    "Pesquisa por CPF": {"busca": fake_cpf(123)},
                    "Filtro por unidade": {"unidade_id": 1},
                    "Filtro por cargo": {"cargo_id": 1},
                    "Filtro por situação": {"situacao": "ativo"},
                }
                for label, filters in queries.items():
                    report(label, measure(
                        lambda _: api.list_records("funcionarios", **filters), samples), target=200)
                report("Consulta de revisão", measure(lambda _: api.revision(), samples))
                created = []

                def create(index):
                    created.append(api.create_record("funcionarios", {
                        "nome": f"Novo {index}", "cpf": fake_cpf(5000 + index), "unidade_id": 1,
                        "cargo_id": 1}, idempotency_key=f"novo-{index}"))

                report("Criação de funcionário", measure(create, samples), target=500)

                def edit(index):
                    record = created[index]
                    api.update_record("funcionarios", record["id"], {
                        "nome": f"Editado {index}", "cpf": fake_cpf(5000 + index), "unidade_id": 2,
                        "cargo_id": 2, "versao": record["versao"]}, idempotency_key=f"edit-{index}")

                report("Edição de funcionário", measure(edit, samples), target=500)
                for i in range(10):
                    api.create_user(f"Cliente {i}", f"cliente {i}", PIN, PIN,
                                    idempotency_key=f"conta-{i}")
            failures = sum(concurrent(env, size, 10) for size in (2, 5, 10))
            if ui:
                interface(env, min(samples, 30))
        finally:
            env.server.stop()
    return 1 if failures else 0


def main(argv=None):
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--samples", type=int, default=30)
    parser.add_argument("--ui", action="store_true")
    args = parser.parse_args(argv)
    if not 1 <= args.samples <= 200:
        parser.error("--samples deve estar entre 1 e 200.")
    return run(args.samples, args.ui)


if __name__ == "__main__":
    raise SystemExit(main())
