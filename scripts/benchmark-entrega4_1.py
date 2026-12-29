"""Tempos de interface da Visão Geral e dos Relatórios (pedido, resposta e desenho).

    xvfb-run -a -s "-screen 0 1366x768x24" .venv/bin/python scripts/benchmark-entrega4_1.py \
        --atestados 2000 10000 [--raiz OUTRA_ARVORE] [--saida medicoes.json]

`--raiz` mede o código de outra cópia do projeto (por exemplo, a árvore anterior à 4.1
reconstruída do backup) com a mesma massa e o mesmo roteiro, para comparação justa.
Banco temporário, HTTPS em loopback, dados fictícios. Só Linux.
"""
from __future__ import annotations

import argparse
import importlib.util
import json
import os
import socket
import statistics
import sys
import tempfile
import time
from datetime import date, timedelta
from pathlib import Path

HERE = Path(__file__).resolve().parents[1]


def _load(root, name, file):
    spec = importlib.util.spec_from_file_location(name, root / "scripts" / file)
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    return module


def rss_mb() -> float:
    for line in Path("/proc/self/status").read_text().splitlines():
        if line.startswith("VmRSS"):
            return int(line.split()[1]) / 1024
    return 0.0


def widgets(widget) -> int:
    return 1 + sum(widgets(child) for child in widget.winfo_children())


def measure(root: Path, documents: int, repeats: int) -> dict:
    bench = _load(root, "bench_e4", "benchmark-entrega4.py")
    from app.backend.config import Settings
    from app.backend.dev_certs import generate_dev_certificates
    from app.backend.user_service import create_first_account
    from app.client.config import ClientConfig
    from app.client.http import ApiClient
    from app.views import main_window

    today, result = date.today(), {"atestados": documents}
    with tempfile.TemporaryDirectory() as work:
        work = Path(work)
        certificates = generate_dev_certificates(work / "certs")
        database = work / "dados" / "controle.db"
        settings = Settings(database_path=database, log_level="CRITICAL").validated()
        create_first_account(settings, "Operadora Teste", "operadora teste", bench.PIN)
        bench.populate(database, documents, today)
        with socket.socket() as probe:
            probe.bind(("127.0.0.1", 0))
            port = probe.getsockname()[1]
        os.environ["SST_LOG_LEVEL"] = "CRITICAL"
        server = bench.base.start_server(work, certificates, port)
        window = None
        try:
            config = ClientConfig(server_url=f"https://127.0.0.1:{port}",
                                  ca_bundle=certificates["ca"], read_timeout=120,
                                  health_interval_ms=600000)
            window = main_window.MainWindow(config=config)

            def pump(condition):
                end = time.monotonic() + 180
                while time.monotonic() < end:
                    window.update()
                    if condition():
                        window.update_idletasks()
                        window.update()
                        return
                    time.sleep(0.001)
                raise AssertionError("tempo esgotado")

            def timed(action, condition=lambda: True):
                started = time.perf_counter()
                action()
                pump(condition)
                return (time.perf_counter() - started) * 1000

            def median(action, condition=lambda: True, times=repeats):
                return round(statistics.median(timed(action, condition) for _ in range(times)), 1)

            pump(lambda: window._connection_state[0] == "connected")
            window.login_view.user_field.insert(0, "operadora teste")
            window.login_view.password_field.insert(0, bench.PIN)

            def overview():
                return window.catalog_views.get("Visão geral")

            def ready():
                view = overview()
                return view is not None and view.data is not None and not view.loading \
                    and view.calendar.data is not None

            window.login_view.submit()
            pump(lambda: window.authenticated and window.users_view is not None)
            window.geometry("1366x768+0+0")
            pump(lambda: True)
            result["painel_primeira_carga_ms"] = round(
                timed(lambda: window.navigate("Visão geral"), ready), 1)
            view = overview()
            idle = lambda: not view.loading
            window.navigate("Cargos")
            pump(lambda: not window.catalog_views["Cargos"].loading)
            result["volta_em_cache_ms"] = median(
                lambda: (window.navigate("Cargos"), window.navigate("Visão geral")))
            pump(idle)

            combo = view.filters.combos["unidade"]
            units = list(combo.cget("values"))

            def filter_next(index=[0]):
                index[0] += 1
                combo.set(units[1 + index[0] % (len(units) - 1)])
                view.apply()

            result["filtrar_ms"] = median(filter_next, idle)
            view.filters.restore()
            pump(idle)
            result["registros_no_mes"] = len(view.calendar.records)
            result["desenho_calendario_ms"] = median(view.calendar.draw)
            view.show_tab("graficos")
            pump(lambda: True)
            result["desenho_graficos_ms"] = median(view.charts.draw)
            view.show_tab("calendario")
            pump(lambda: True)
            result["redimensionar_ms"] = median(
                window.toggle_sidebar, times=repeats + repeats % 2)
            result["atualizacao_automatica_ms"] = median(
                lambda: view.load(automatic=True), idle)

            page = getattr(view, "page", None)
            if page is not None:  # só existe a partir da 4.1
                result["altura_pagina_px"] = page.body.winfo_reqheight()
                result["recolher_expandir_ms"] = median(view.filter_section.toggle,
                                                        times=repeats * 2)
                page.move_to(0)
                result["rolagem_por_passo_ms"] = median(lambda: page.scroll(3), times=40)
                page.move_to(0)

            window.navigate("Relatórios")
            reports = window.catalog_views["Relatórios"]
            pump(lambda: reports._options_loaded)
            reports.filters.set_period(today - timedelta(days=365), today)
            done = lambda: not reports.generating
            result["relatorio_ano_ms"] = median(reports.generate, done)
            result["linhas_relatorio"] = len(reports.result["linhas"])

            memory = rss_mb()
            count = widgets(window)
            for _ in range(15):
                window.navigate("Visão geral")
                pump(idle)
                filter_next()
                pump(idle)
                window.navigate("Relatórios")
                reports.generate()
                pump(done)
            result["memoria_apos_15_ciclos_mb"] = round(rss_mb() - memory, 1)
            result["widgets_criados_nos_ciclos"] = widgets(window) - count
            result["memoria_total_mb"] = round(rss_mb(), 1)
        finally:
            if window is not None:
                window.destroy()
            server.terminate()
            server.wait(20)
    return result


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    parser.add_argument("--atestados", type=int, nargs="+", default=[2000, 10000])
    parser.add_argument("--repeticoes", type=int, default=7)
    parser.add_argument("--raiz", default=str(HERE))
    parser.add_argument("--saida")
    arguments = parser.parse_args()
    root = Path(arguments.raiz).resolve()
    sys.path[:0] = [str(root), str(root / "scripts")]
    os.chdir(root)
    results = []
    for documents in arguments.atestados:
        results.append(measure(root, documents, arguments.repeticoes))
        print(json.dumps(results[-1], ensure_ascii=False), flush=True)
    if arguments.saida:
        Path(arguments.saida).write_text(json.dumps(results, ensure_ascii=False, indent=1))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
