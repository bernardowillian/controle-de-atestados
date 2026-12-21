"""Medições locais da Entrega 1 com dados fictícios (loopback HTTPS).

Uso:
    .venv/bin/python scripts/benchmark-v2.py [--samples 7]

Não acessa banco de produção nem dados reais. Resultados são apenas
referências do ambiente de desenvolvimento Linux.
"""
from __future__ import annotations

import argparse
from concurrent.futures import ThreadPoolExecutor
import threading
from pathlib import Path
import platform
import sqlite3
import statistics
import sys
import tempfile
import time

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

from app.backend.config import Settings
from app.backend.dev_certs import generate_dev_certificates
from app.backend.local_server import LocalUvicornServer
from app.backend.main import create_app
from app.backend.user_service import create_first_account
from app.client.config import ClientConfig
from app.client.http import ApiClient

LOGIN = "operador benchmark"
PIN = "083619"


def _measure_ms(operation, samples: int, setup=None) -> list[float]:
    values: list[float] = []
    for _ in range(samples):
        if setup is not None:
            setup()
        started = time.perf_counter()
        operation()
        values.append((time.perf_counter() - started) * 1000.0)
    return values


def _summary(values: list[float]) -> dict[str, float]:
    ordered = sorted(values)
    p95_index = max(0, int(round(0.95 * (len(ordered) - 1))))
    return {
        "min": ordered[0],
        "mediana": statistics.median(ordered),
        "p95": ordered[p95_index],
        "max": ordered[-1],
    }


def _format(label: str, values: list[float]) -> str:
    summary = _summary(values)
    return (
        f"{label:<40} n={len(values):<3} "
        f"min={summary['min']:7.2f} ms  "
        f"mediana={summary['mediana']:7.2f} ms  "
        f"p95={summary['p95']:7.2f} ms  "
        f"max={summary['max']:7.2f} ms"
    )


def concurrent_clients(config, size, samples):
    """Uma sessão completa por cliente e rodada, com início simultâneo."""
    barrier = threading.Barrier(size)
    def cycle(i):
        with ApiClient(config) as api:
            barrier.wait(timeout=10)
            started = time.perf_counter()
            try:
                api.login(f"cliente {i}", PIN)
                api.me()
                api.list_users()
                api.list_audit()
                api.logout()
            except Exception as error:
                return type(error).__name__
            return (time.perf_counter() - started) * 1000

    results = []
    with ThreadPoolExecutor(size) as pool:
        for _ in range(samples):
            results.extend(pool.map(cycle, range(size)))
    errors = [value for value in results if isinstance(value, str)]
    good = [value for value in results if isinstance(value, float)]
    label = f"Ciclo simultâneo ({size} clientes)"
    print(_format(label, good) if good else label, f"erros={len(errors)}/{len(results)}")
    return len(errors)


def run(samples: int) -> int:
    print("Benchmark local — Controle de Atestados 2.0 (Entrega 1)")
    print(f"Ambiente: {platform.system()} {platform.release()} | Python {platform.python_version()}")
    print(f"SQLite: {sqlite3.sqlite_version} | amostras por operação: {samples}")
    print("Dados: exclusivamente fictícios, banco temporário, HTTPS em loopback.")
    print()

    with tempfile.TemporaryDirectory(prefix="sst-bench-") as directory:
        root = Path(directory)
        certs = generate_dev_certificates(root / "certificados-dev")
        settings = Settings(
            database_path=root / "dados" / "controle.db",
            log_level="CRITICAL",
        ).validated()
        create_first_account(settings, "Operador Benchmark", LOGIN, PIN)

        startup_values: list[float] = []
        server = None
        # Cronometrar apenas a inicialização até Uvicorn sinalizar prontidão.
        for _ in range(3):
            if server is not None:
                server.stop()
            started = time.perf_counter()
            application = create_app(settings)
            candidate = LocalUvicornServer(
                application,
                certfile=certs["cert"],
                keyfile=certs["key"],
            ).start()
            server = candidate
            startup_values.append((time.perf_counter() - started) * 1000.0)

        assert server is not None
        config = ClientConfig(
            server_url=server.base_url,
            ca_bundle=certs["ca"],
            connect_timeout=2.0,
            read_timeout=10.0,
            write_timeout=10.0,
            pool_timeout=2.0,
        ).validated()

        try:
            with ApiClient(config) as api:
                first_started = time.perf_counter()
                assert api.health()["status"] == "ok"
                first_health_ms = (time.perf_counter() - first_started) * 1000.0
                print(_format("Inicialização + Uvicorn TLS", startup_values))
                print(_format("Primeiro health (handshake TLS)", [first_health_ms] * 1))

                health = _measure_ms(api.health, samples)
                print(_format("GET /health (conexão reutilizada)", health))

                login_values: list[float] = []
                for _ in range(samples):
                    started = time.perf_counter()
                    result = api.login(LOGIN, PIN)
                    login_values.append((time.perf_counter() - started) * 1000.0)
                    assert result["usuario"] == "OPERADOR BENCHMARK"
                print(_format("POST /auth/login (scrypt + sessão)", login_values))

                me_values = _measure_ms(api.me, samples * 2)
                print(_format("GET /auth/me", me_values))
                users_values = _measure_ms(api.list_users, samples * 2)
                print(_format("GET /users (lista)", users_values))
                audit_values = _measure_ms(lambda: api.list_audit(200), samples * 2)
                print(_format("GET /auditoria?limit=200", audit_values))

                logout_values = _measure_ms(api.logout, 1)
                print(_format("POST /auth/logout", logout_values))
                api.login(LOGIN, PIN)
                for i in range(10):
                    api.create_user(f"Pessoa {i}", f"cliente {i}", PIN, PIN, idempotency_key=f"cadastro-{i}")
                api.logout()
            failures = sum(concurrent_clients(config, size, samples) for size in (2, 5, 10))
            if sys.platform.startswith("linux"):
                import resource
                print(f"Pico RSS do processo (servidor e clientes): {resource.getrusage(resource.RUSAGE_SELF).ru_maxrss / 1024:.1f} MiB")
            if failures:
                return 1
        finally:
            server.stop()
    print()
    print("Concluído sem dados reais; medições válidas apenas para este ambiente.")
    return 0


def main(argv=None) -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--samples", type=int, default=7)
    args = parser.parse_args(argv)
    if args.samples < 1 or args.samples > 100:
        parser.error("--samples deve estar entre 1 e 100.")
    return run(args.samples)


if __name__ == "__main__":
    raise SystemExit(main())
