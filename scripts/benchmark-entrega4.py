"""Medições da Entrega 4 com massa fictícia, HTTPS local e clientes simultâneos.

    .venv/bin/python scripts/benchmark-entrega4.py --atestados 2000 10000 --saida medicoes.json

Cria bancos temporários (350 funcionários), inicia o servidor em processo separado e mede pela
API. Não usa bancos de homologação. Os tempos valem para a máquina em que rodam; não são
garantia para o servidor da empresa.
"""
from __future__ import annotations

import argparse
import importlib.util
import json
import os
import random
import socket
import statistics
import sys
import tempfile
import time
import uuid
from concurrent.futures import ThreadPoolExecutor
from datetime import date, timedelta
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path[:0] = [str(ROOT), str(ROOT / "scripts")]
spec = importlib.util.spec_from_file_location("base_e3", ROOT / "scripts" / "validar-entrega3.py")
base = importlib.util.module_from_spec(spec)
spec.loader.exec_module(base)

from app.backend.config import Settings
from app.backend.dev_certs import generate_dev_certificates
from app.backend.user_service import create_first_account
from app.client.config import ClientConfig
from app.client.http import ApiClient
from app.database.connection import connect
from app.services import exportacao, gestao
from synthetic_data import fake_cpf

PIN = "083619"
EMPLOYEES, UNITS, ROLES = 350, 8, 12


def populate(database: Path, documents: int, today: date) -> None:
    random.seed(2026)
    with connect(database) as db:
        for n in range(1, UNITS + 1):
            db.execute("INSERT INTO unidades(id,nome) VALUES(?,?)", (n, f"UNIDADE FICTICIA {n:02d}"))
        for n in range(1, ROLES + 1):
            db.execute("INSERT INTO cargos(id,nome) VALUES(?,?)", (n, f"CARGO FICTICIO {n:02d}"))
        for n in range(1, EMPLOYEES + 1):
            db.execute("INSERT INTO funcionarios(id,nome,cpf,unidade_id,cargo_id) "
                       "VALUES(?,?,?,?,?)", (n, f"PESSOA FICTICIA {n:04d}", fake_cpf(n),
                                             1 + n % UNITS, 1 + n % ROLES))
        for n in range(1, documents + 1):
            person = random.randint(1, EMPLOYEES)
            start = today - timedelta(days=random.randint(-10, 540))
            declaration = n % 9 == 0
            end = start if declaration else start + timedelta(days=random.choice(
                (0, 0, 1, 1, 2, 4, 6, 14, 30)))
            db.execute("""INSERT INTO atestados(id,funcionario_id,unidade_historica,cargo_historico,
                inicio,termino,tipo,motivo,observacoes,afastamento,minutos)
                VALUES(?,?,?,?,?,?,?,?,?,?,?)""",
                       (n, person, f"UNIDADE FICTICIA {1 + person % UNITS:02d}",
                        f"CARGO FICTICIO {1 + person % ROLES:02d}", start.isoformat(),
                        end.isoformat(), "comparecimento" if declaration else "medico",
                        "doenca_comum", "", 0 if declaration else 1,
                        60 if declaration and n % 2 else None))
            if n % 25 == 0:
                issued = n % 50 == 0
                db.execute("INSERT INTO cats(atestado_id,tipo,status,numero,data_emissao,"
                           "observacoes) VALUES(?,?,?,?,?,'')",
                           (n, "inicial", "emitida" if issued else "pendente",
                            f"{n:08d}" if issued else "", start.isoformat() if issued else None))
            if n % 3 == 0:  # anexos de 200 KB: não podem ser lidos pelas consultas
                db.execute("INSERT INTO anexos(atestado_id,caminho_relativo,nome_original,conteudo,"
                           "sha256,criado_em) VALUES(?,?,?,?,?,CURRENT_TIMESTAMP)",
                           (n, f"bench/{n}", "laudo.pdf", b"%PDF" + bytes(200_000), "0" * 64))


def percentile(values, fraction):
    ordered = sorted(values)
    return ordered[min(len(ordered) - 1, int(round(fraction * (len(ordered) - 1))))]


def stats(samples):
    return {"n": len(samples), "mediana_ms": round(statistics.median(samples), 1),
            "p95_ms": round(percentile(samples, 0.95), 1), "max_ms": round(max(samples), 1)}


def timed(call):
    started = time.perf_counter()
    value = call()
    return (time.perf_counter() - started) * 1000, value


def measure(documents: int, clients_list, repeats: int) -> dict:
    today = date.today()
    start, end = today.replace(day=1), today
    period = {"inicio": start.isoformat(), "fim": end.isoformat()}
    year = {"inicio": (today - timedelta(days=365)).isoformat(), "fim": today.isoformat()}
    month = {"ano": today.year, "mes": today.month}
    result: dict = {"atestados": documents, "funcionarios": EMPLOYEES}
    with tempfile.TemporaryDirectory() as work:
        work = Path(work)
        certificates = generate_dev_certificates(work / "certs")
        database = work / "dados" / "controle.db"
        settings = Settings(database_path=database, log_level="CRITICAL").validated()
        create_first_account(settings, "Operadora Teste", "operadora teste", PIN)
        populate(database, documents, today)
        result["banco_mb"] = round(database.stat().st_size / 1e6, 1)

        # -- servidor sem rede: leitura, cálculo e montagem de arquivos
        server_side = {}
        with connect(database) as db:
            server_side["leitura"] = stats([timed(lambda: gestao.load(db))[0] for _ in range(7)])
            data = gestao.load(db)
        month_filters = gestao.parse_filters(period)
        year_filters = gestao.parse_filters(year)
        server_side["painel"] = stats([timed(lambda: gestao.overview(data, month_filters))[0]
                                       for _ in range(7)])
        server_side["relatorio_ano"] = stats(
            [timed(lambda: gestao.report(data, year_filters, "detalhado"))[0] for _ in range(5)])
        report = gestao.report(data, year_filters, "detalhado")
        meta = {"periodo": "x", "gerado_em": "x", "filtros": [], "usuario": "x"}
        server_side["excel_ano"] = stats(
            [timed(lambda: exportacao.excel(report, meta, None, None))[0] for _ in range(3)])
        if len(report["linhas"]) <= exportacao.MAX_PDF_ROWS:
            server_side["pdf_ano"] = stats(
                [timed(lambda: exportacao.pdf(report, meta, None, None))[0] for _ in range(3)])
        result["servidor"] = server_side
        result["linhas_relatorio_ano"] = len(report["linhas"])

        with socket.socket() as probe:
            probe.bind(("127.0.0.1", 0))
            port = probe.getsockname()[1]
        os.environ["SST_LOG_LEVEL"] = "CRITICAL"
        server = base.start_server(work, certificates, port)
        try:
            config = ClientConfig(server_url=f"https://127.0.0.1:{port}",
                                  ca_bundle=certificates["ca"], read_timeout=120)
            result["concorrencia"] = {}
            for count in clients_list:
                result["concorrencia"][str(count)] = concurrent(config, count, repeats, period,
                                                                year, month)
            result["gravacao_durante_relatorio"] = writes(config, period, year)
        finally:
            server.terminate()
            server.wait(20)
    return result


def concurrent(config, count, repeats, period, year, month) -> dict:
    apis = []
    for _ in range(count):
        api = ApiClient(config)
        api.login("operadora teste", PIN)
        apis.append(api)
    signature = apis[0].report({**year, "relatorio": "detalhado"})
    export = {**year, "relatorio": "detalhado", "assinatura": signature["assinatura"]}
    heavy = len(signature["linhas"]) <= exportacao.MAX_PDF_ROWS
    operations = {
        "painel": lambda api: api.overview(period),
        "filtro_unidade": lambda api: api.overview({**period, "unidade": "UNIDADE FICTICIA 01"}),
        "calendario": lambda api: api.calendar(month),
        "detalhamento": lambda api: api.indicator_detail({**period, "indicador": "sem_anexos"}),
        "relatorio_mes": lambda api: api.report({**period, "relatorio": "detalhado"}),
        "relatorio_ano": lambda api: api.report({**year, "relatorio": "detalhado"}),
        "excel_ano": lambda api: api.export_report({**export, "formato": "xlsx"}),
    }
    if heavy:
        operations["pdf_ano"] = lambda api: api.export_report({**export, "formato": "pdf"})
    result = {}
    with ThreadPoolExecutor(count) as pool:
        for name, operation in operations.items():
            samples, errors, size = [], {}, 0
            times = 2 if name.startswith(("pdf", "excel")) else repeats
            for _ in range(times):
                def one(api):
                    try:
                        elapsed, value = timed(lambda: operation(api))
                        return elapsed, value, None
                    except Exception as exc:  # contabilizado, não escondido
                        return 0, None, type(exc).__name__ + ":" + str(getattr(exc, "code", ""))
                for elapsed, value, error in pool.map(one, apis):
                    if error:
                        errors[error] = errors.get(error, 0) + 1
                    else:
                        samples.append(elapsed)
                        size = len(value) if isinstance(value, bytes) else len(
                            json.dumps(value, ensure_ascii=False).encode())
            result[name] = {**(stats(samples) if samples else {"n": 0}), "erros": errors,
                            "resposta_kb": round(size / 1024, 1)}
    for api in apis:
        api.logout()
        api.close()
    return result


def writes(config, period, year) -> dict:
    """Latência de gravação sozinha e com relatórios e exportações em paralelo."""
    with ApiClient(config) as writer, ApiClient(config) as reader:
        writer.login("operadora teste", PIN)
        reader.login("operadora teste", PIN)

        def save():
            return timed(lambda: writer.create_record(
                "unidades", {"nome": "Unidade " + uuid.uuid4().hex[:8]},
                idempotency_key=uuid.uuid4().hex))[0]

        alone = [save() for _ in range(10)]
        busy = []
        with ThreadPoolExecutor(1) as pool:
            def reading():
                report = reader.report({**year, "relatorio": "detalhado"})
                for _ in range(2):
                    reader.export_report({**year, "relatorio": "detalhado", "formato": "xlsx",
                                          "assinatura": report["assinatura"]})

            future = pool.submit(reading)
            while not future.done():
                busy.append(save())
                time.sleep(0.05)
            future.result()
        writer.logout()
        reader.logout()
    return {"sozinha": stats(alone), "com_exportacao": stats(busy)}


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    parser.add_argument("--atestados", type=int, nargs="+", default=[2000, 10000])
    parser.add_argument("--clientes", type=int, nargs="+", default=[1, 2, 5, 10])
    parser.add_argument("--repeticoes", type=int, default=5)
    parser.add_argument("--saida")
    arguments = parser.parse_args()
    results = []
    for documents in arguments.atestados:
        results.append(measure(documents, arguments.clientes, arguments.repeticoes))
        print(json.dumps(results[-1], ensure_ascii=False, indent=1), flush=True)
    if arguments.saida:
        Path(arguments.saida).write_text(json.dumps(results, ensure_ascii=False, indent=1))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
