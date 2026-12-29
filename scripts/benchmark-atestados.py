"""Medições da Entrega 3 (atestados, CAT e anexos): HTTPS em loopback, dados fictícios.

    .venv/bin/python scripts/benchmark-atestados.py [--registros 2000] [--amostras 20]
"""
from __future__ import annotations

import argparse
import importlib.util
import platform
import sqlite3
import statistics
import sys
import tempfile
import time
import uuid
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
spec = importlib.util.spec_from_file_location("validar", ROOT / "scripts" / "validar-entrega3.py")
validar = importlib.util.module_from_spec(spec)
spec.loader.exec_module(validar)

from app.client.http import ApiClient  # noqa: E402  (caminho preparado pelo módulo acima)

key = lambda: uuid.uuid4().hex


def run(clients, rounds, operation):
    """Executa `operation(api, n)` em paralelo; devolve tempos em ms e erros."""
    times, errors = [], 0

    def worker(index):
        local, failed = [], 0
        for n in range(rounds):
            started = time.perf_counter()
            try:
                operation(clients[index], index * 1000 + n)
            except Exception:
                failed += 1
            local.append((time.perf_counter() - started) * 1000)
        return local, failed

    with ThreadPoolExecutor(len(clients)) as pool:
        for local, failed in pool.map(worker, range(len(clients))):
            times += local
            errors += failed
    return times, errors


def report(label, clients, result, target=None):
    times, errors = result
    ordered = sorted(times)
    p95 = ordered[max(0, round(0.95 * len(ordered)) - 1)]
    verdict = "" if target is None else f"  meta documentada p95<={target} {'OK' if p95 <= target else 'ACIMA'}"
    print(f"{label:<34} c={clients:<3} n={len(times):<5} mediana={statistics.median(ordered):8.1f} "
          f"p95={p95:8.1f} ms erros={errors}{verdict}")


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--registros", type=int, default=2000)
    parser.add_argument("--amostras", type=int, default=20)
    args = parser.parse_args()
    print(f"{platform.platform()} | Python {platform.python_version()} | SQLite "
          f"{sqlite3.sqlite_version} | {args.registros} atestados fictícios")
    with tempfile.TemporaryDirectory(prefix="sst-bench-") as directory:
        work = Path(directory)
        certs, port, server = validar.environment(work, args.registros)
        try:
            config = validar.config(port, certs["ca"])
            apis = [ApiClient(config) for _ in range(10)]
            for api in apis:
                api.login("primeira", validar.PIN)
            people = [p["id"] for p in apis[0].list_records("funcionarios")["itens"]]
            first = apis[0].list_documents("atestados")["itens"]
            for n, row in enumerate(first[:300]):
                apis[0].create_document("cats", {
                    "atestado_id": row["id"], "tipo": "inicial", "status": "pendente",
                    "numero": "", "data_emissao": None, "observacoes": ""}, idempotency_key=key())
            files = {label: b"%PDF-" + bytes(size) for label, size in
                     (("100 KiB", 100 * 1024), ("1 MiB", 1024 * 1024), ("10 MiB", 10 * 1024 * 1024 - 5))}
            own = []  # um atestado por cliente para escritas e anexos
            for index, api in enumerate(apis):
                own.append(api.create_document("atestados", {
                    "funcionario_id": people[0], "inicio": f"2027-{index + 1:02d}-01",
                    "termino": f"2027-{index + 1:02d}-01", "tipo": "medico",
                    "motivo": "doenca_comum", "afastamento": True, "minutos": None,
                    "observacoes": "", "cids": [], "medico_id": None}, idempotency_key=key())["id"])

            def body(day, **extra):
                date = f"{2030 + day // 336}-{1 + (day // 28) % 12:02d}-{1 + day % 28:02d}"
                return {"funcionario_id": people[1 + day % 11], "inicio": date, "termino": date,
                        "tipo": "medico", "motivo": "doenca_comum", "afastamento": True,
                        "minutos": None, "observacoes": "medicao", "cids": [], "medico_id": None,
                        "permitir_sobreposicao": True, **extra}

            counter = iter(range(10**6))
            for count in (1, 2, 5, 10):
                group = apis[:count]
                rounds = args.amostras
                report("Lista de atestados", count,
                       run(group, rounds, lambda a, n: a.list_documents("atestados")))
                report("Pesquisa/filtro de atestados", count, run(group, rounds, lambda a, n:
                       a.search_documents("atestados", {"busca": "ficticia 05", "tipo": "medico"})))
                report("Detalhe (auditado)", count, run(group, rounds, lambda a, n:
                       a.document("atestados", first[n % 100]["id"])))
                report("Criação de atestado", count, run(group, rounds, lambda a, n:
                       a.create_document("atestados", body(next(counter)), idempotency_key=key())), 500)

                def edit(api, n):
                    record = own[apis.index(api)]
                    current = api.document("atestados", record)
                    api.update_document("atestados", record, body(
                        next(counter), funcionario_id=current["funcionario_id"],
                        versao=current["versao"]), idempotency_key=key())

                report("Edição (detalhe + gravação)", count, run(group, rounds, edit), 500)
                report("Lista de CAT", count,
                       run(group, rounds, lambda a, n: a.list_documents("cats")))
                for label, data in files.items():
                    sent = {}

                    def upload(api, n, data=data, sent=sent):
                        record = own[apis.index(api)]
                        content = data[:-8] + f"{n:08d}".encode()
                        sent.setdefault(record, []).append(api.upload_attachment(
                            "atestados", record, f"medicao-{key()}.pdf", content,
                            idempotency_key=key()))

                    def download(api, n, sent=sent):
                        record = own[apis.index(api)]
                        api.download_attachment("atestados", record, sent[record][0])

                    report(f"Envio de anexo {label}", count, run(group, 3, upload))
                    report(f"Download de anexo {label}", count, run(group, 3, download))
                    for api in group:
                        record = own[apis.index(api)]
                        for attachment in sent.get(record, []):
                            api.remove_attachment("atestados", record, attachment,
                                                  idempotency_key=key())
            for api in apis:
                api.close()
            database = work / "dados" / "controle.db"
            with sqlite3.connect(database) as db:
                print("integridade:", db.execute("PRAGMA integrity_check").fetchone()[0],
                      f"| banco {database.stat().st_size / 1048576:.1f} MiB")
        finally:
            server.terminate()


if __name__ == "__main__":
    main()
