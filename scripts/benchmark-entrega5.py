"""Desempenho do backup da Entrega 5 com massa fictícia (2.000 e 10.000 atestados).

    xvfb-run -a -s "-screen 0 1366x768x24" .venv/bin/python scripts/benchmark-entrega5.py \
        --atestados 2000 10000 --trabalho PASTA_EM_DISCO --saida medicoes.json

Um em cada três atestados recebe um anexo PDF de 200 KB de bytes aleatórios (não
compressíveis). Servidor HTTPS local em processo separado; bancos temporários em PASTA,
apagados no fim. Use uma pasta em disco (não em memória) e a máquina ociosa. As operações
comuns são comparadas com o checkpoint por `benchmark-entrega4.py`, nas duas árvores.
"""
from __future__ import annotations

import argparse
import hashlib
import importlib.util
import json
import os
import resource
import socket
import subprocess
import sys
import tempfile
import threading
import time
import uuid
from datetime import date
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path[:0] = [str(ROOT), str(ROOT / "scripts")]
spec = importlib.util.spec_from_file_location("bench_e4", ROOT / "scripts" / "benchmark-entrega4.py")
e4 = importlib.util.module_from_spec(spec)
spec.loader.exec_module(e4)

from app.backend import backup_admin  # noqa: E402
from app.backend.backup_snapshot import check_database, take_snapshot  # noqa: E402
from app.backend.config import Settings  # noqa: E402
from app.backend.dev_certs import generate_dev_certificates  # noqa: E402
from app.backend.user_service import create_first_account  # noqa: E402
from app.client.backup_flow import BackupJob  # noqa: E402
from app.client.config import ClientConfig  # noqa: E402
from app.client.http import ApiClient  # noqa: E402
from app.database.connection import connect  # noqa: E402
from app.services import sstbackup  # noqa: E402

PIN = e4.PIN
PASSPHRASE = "frase-descartavel-do-benchmark"


def clock(call):
    started = time.perf_counter()
    value = call()
    return round(time.perf_counter() - started, 2), value


def peak_rss_mb(pid="self") -> float:
    for line in Path(f"/proc/{pid}/status").read_text().splitlines():
        if line.startswith("VmHWM:"):
            return round(int(line.split()[1]) / 1024, 1)
    return 0.0


def attach(database: Path) -> None:
    """Conteúdo não compressível e SHA-256 verdadeiro (o backup confere cada anexo)."""
    with connect(database) as db:
        ids = [r[0] for r in db.execute("SELECT id FROM anexos")]
        db.execute("BEGIN IMMEDIATE")
        for key in ids:
            data = b"%PDF-1.4\n" + os.urandom(200_000)
            db.execute("UPDATE anexos SET conteudo=?, sha256=? WHERE id=?",
                       (data, hashlib.sha256(data).hexdigest(), key))


# -- fases isoladas em processo próprio (tempo e pico de memória de cada uma) ----------
def phase(args) -> int:
    work = Path(args.trabalho)
    result = {}
    if args.fase == "geracao":
        snapshot, target = work / "fase.db", work / "fase.sstbackup"
        public = sstbackup.load_public_key(work / "publica.pem")
        result["instantaneo_s"], _ = clock(
            lambda: take_snapshot(work / "dados" / "controle.db", snapshot))

        def verify():
            with connect(snapshot) as db:
                check_database(db)

        result["verificacao_servidor_s"], _ = clock(verify)
        result["criptografia_s"], _ = clock(lambda: sstbackup.encrypt_file(
            snapshot, target, public, {"operacao": "0" * 32, "schema": 14, "criado_em_utc": "x"}))
        result["instantaneo_mb"] = round(snapshot.stat().st_size / 1e6, 1)
        result["arquivo_mb"] = round(target.stat().st_size / 1e6, 1)
        snapshot.unlink()
        target.unlink()
    else:
        private = sstbackup.load_private_key(work / "privada.pem", PASSPHRASE)
        result["restauracao_s"], _ = clock(
            lambda: backup_admin.restore(work / "medido.sstbackup", private, work / "restaurado"))
    result["pico_memoria_mb"] = peak_rss_mb()
    print(json.dumps(result))
    return 0


def run_phase(work, name) -> dict:
    done = subprocess.run([sys.executable, __file__, "--fase", name, "--trabalho", str(work)],
                          capture_output=True, text=True, check=True)
    return json.loads(done.stdout.strip().splitlines()[-1])


# -- impacto sobre quem está trabalhando ------------------------------------------------
def operations(api, today):
    period = {"inicio": today.replace(day=1).isoformat(), "fim": today.isoformat()}
    signature = api.report({**period, "relatorio": "detalhado"})["assinatura"]
    return {
        "consulta_painel": lambda: api.overview(period),
        "relatorio_mes": lambda: api.report({**period, "relatorio": "detalhado"}),
        "gravacao_cadastro": lambda: api.create_record(
            "unidades", {"nome": f"BENCH {uuid.uuid4().hex[:12]}"}, idempotency_key=uuid.uuid4().hex),
        "excel_mes": lambda: api.export_report({"inicio": period["inicio"], "fim": period["fim"],
                                                "relatorio": "detalhado", "formato": "xlsx",
                                                "assinatura": signature}),
    }


def sample(call, errors):
    started = time.perf_counter()
    try:
        call()
    except Exception as exc:  # contabilizado, não escondido
        key = type(exc).__name__ + ":" + str(getattr(exc, "code", ""))
        errors[key] = errors.get(key, 0) + 1
        return None
    return (time.perf_counter() - started) * 1000


def impact(config, work, repeats=15) -> dict:
    today = date.today()
    result = {}
    with ApiClient(config) as user, ApiClient(config) as operator:
        user.login("operadora teste", PIN)
        operator.login("operadora teste", PIN)
        # O relatório assinado muda quando há gravação: Excel é medido antes das gravações.
        for name in ("consulta_painel", "relatorio_mes", "excel_mes", "gravacao_cadastro"):
            call = operations(user, today)[name]
            errors: dict = {}
            idle = [s for _ in range(repeats) if (s := sample(call, errors)) is not None]
            if name == "excel_mes":
                call = operations(user, today)[name]
            busy, backups, number = [], [], 0
            while len(busy) < repeats and number < 8:
                number += 1
                destination = work / f"{name}-{number}.sstbackup"
                job = BackupJob(operator, destination)
                outcome: list = []
                thread = threading.Thread(
                    target=lambda: outcome.append(clock(job.run)), daemon=True)
                thread.start()
                while thread.is_alive() and len(busy) < repeats * 3:
                    value = sample(call, errors)
                    if value is not None and thread.is_alive():
                        busy.append(value)
                thread.join()
                if outcome:
                    backups.append(outcome[0][0])
                destination.unlink(missing_ok=True)
            result[name] = {"sem_backup": e4.stats(idle), "durante_backup":
                            e4.stats(busy) if busy else {"n": 0}, "erros": errors,
                            "duracao_backup_s": backups[:3]}
    return result


def interface(config, work) -> dict:
    """Maior intervalo entre passagens do laço da interface, com e sem backup."""
    from app.views import backup_v2, main_window

    window = main_window.MainWindow(config=config)

    def pump(condition, timeout=300):
        end = time.monotonic() + timeout
        while not condition():
            window.update()
            time.sleep(0.005)
            assert time.monotonic() < end, "tempo esgotado"

    def gaps(condition):
        values, last = [], time.perf_counter()

        def step():
            nonlocal last
            now = time.perf_counter()
            values.append((now - last) * 1000)
            last = now
            return condition()

        pump(step)
        ordered = sorted(values)
        return {"p95_ms": round(ordered[int(.95 * (len(ordered) - 1))], 1),
                "max_ms": round(ordered[-1], 1), "n": len(ordered)}

    try:
        pump(lambda: window._connection_state[0] == "connected")
        window.login_view.user_field.insert(0, "operadora teste")
        window.login_view.password_field.insert(0, PIN)
        window.login_view.submit()
        pump(lambda: window.authenticated and window.catalog_views)
        window.request_navigation("Backup")
        view = window.catalog_views["Backup"]
        pump(lambda: view.indicators.pairs and not view._loading)
        until = time.monotonic() + 3
        idle = gaps(lambda: time.monotonic() > until)
        backup_v2.filedialog.asksaveasfilename = lambda **_: str(work / "tela.sstbackup")
        view.start_button.invoke()
        busy = gaps(lambda: not view.busy)
        ok = bool(view.result and view.result["registrado"])
        return {"sem_backup": idle, "durante_backup": busy, "concluido": ok}
    finally:
        window.destroy()


def measure(documents: int, base: Path) -> dict:
    result: dict = {"atestados": documents, "funcionarios": e4.EMPLOYEES}
    with tempfile.TemporaryDirectory(prefix="e5-bench-", dir=base) as folder:
        work = Path(folder)
        certificates = generate_dev_certificates(work / "certs")
        private, public, _ = sstbackup.generate_key_pair(PASSPHRASE)
        (work / "privada.pem").write_bytes(private)
        (work / "publica.pem").write_bytes(public)
        database = work / "dados" / "controle.db"
        settings = Settings(database_path=database, log_level="CRITICAL").validated()
        create_first_account(settings, "Operadora Teste", "operadora teste", PIN)
        e4.populate(database, documents, date.today())
        attach(database)
        result["banco_mb"] = round(database.stat().st_size / 1e6, 1)
        result["anexos"] = documents // 3
        result["fases"] = run_phase(work, "geracao")

        os.environ.update(SST_LOG_LEVEL="CRITICAL",
                          SST_BACKUP_PUBLIC_KEY=str(work / "publica.pem"))
        with socket.socket() as probe:
            probe.bind(("127.0.0.1", 0))
            port = probe.getsockname()[1]
        server = e4.base.start_server(work, certificates, port)
        try:
            config = ClientConfig(server_url=f"https://127.0.0.1:{port}",
                                  ca_bundle=certificates["ca"], read_timeout=120,
                                  health_interval_ms=1000)
            flow = {"memoria_servidor_antes_mb": peak_rss_mb(server.pid)}
            with ApiClient(config) as api:
                api.login("operadora teste", PIN)
                job = BackupJob(api, work / "medido.sstbackup")
                marks: dict = {}
                stop = threading.Event()
                temporary = [0]

                def watch():
                    folder_tmp = work / "dados" / "tmp-backup"
                    while not stop.is_set():
                        marks.setdefault(job.stage, time.perf_counter())
                        try:
                            temporary[0] = max(temporary[0], sum(
                                p.stat().st_size for p in folder_tmp.iterdir()))
                        except OSError:
                            pass
                        time.sleep(0.02)

                thread = threading.Thread(target=watch, daemon=True)
                thread.start()
                started = time.perf_counter()
                flow["total_s"], saved = clock(job.run)
                stop.set()
                thread.join()
                ends = started + flow["total_s"]
                order = sorted(marks.items(), key=lambda item: item[1])
                for (name, moment), following in zip(order, [t for _, t in order[1:]] + [ends]):
                    flow[f"etapa_{name}_s"] = round(following - moment, 2)
                flow["registrado"] = saved["registrado"]
            flow["memoria_servidor_pico_mb"] = peak_rss_mb(server.pid)
            flow["espaco_temporario_pico_mb"] = round(temporary[0] / 1e6, 1)
            result["fluxo"] = flow
            result["restauracao"] = run_phase(work, "restauracao")
            (work / "medido.sstbackup").unlink()
            result["impacto"] = impact(config, work)
            result["interface"] = interface(config, work)
        finally:
            server.terminate()
            server.wait(30)
    return result


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    parser.add_argument("--atestados", type=int, nargs="+", default=[2000, 10000])
    parser.add_argument("--trabalho", required=True, help="Pasta em disco para os bancos temporários.")
    parser.add_argument("--saida")
    parser.add_argument("--fase", choices=("geracao", "restauracao"), help="uso interno")
    args = parser.parse_args()
    if args.fase:
        return phase(args)
    base = Path(args.trabalho)
    base.mkdir(parents=True, exist_ok=True)
    results = []
    for documents in args.atestados:
        results.append(measure(documents, base))
        print(json.dumps(results[-1], ensure_ascii=False, indent=1), flush=True)
        if args.saida:
            Path(args.saida).write_text(json.dumps(results, ensure_ascii=False, indent=1))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
