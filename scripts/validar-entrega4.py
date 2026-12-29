"""Validação da Entrega 4: capturas reais e dois clientes em processos separados.

    xvfb-run -a -s "-screen 0 1366x768x24" .venv/bin/python scripts/validar-entrega4.py telas \
        --saida DIR
    xvfb-run -a -s "-screen 0 2560x900x24" .venv/bin/python scripts/validar-entrega4.py multiusuario

Somente Linux/X11 e dados fictícios em diretório temporário, com HTTPS e certificados de
desenvolvimento gerados na hora. O seletor de arquivos do sistema não é automatizado.
"""
from __future__ import annotations

import argparse
import fcntl
import importlib.util
import json
import os
import subprocess
import sys
import tempfile
import time
import uuid
from datetime import date, timedelta
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path[:0] = [str(ROOT), str(ROOT / "scripts")]


def _load(name, file):
    spec = importlib.util.spec_from_file_location(name, ROOT / "scripts" / file)
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    return module


data_script = _load("dados_e4", "dados-entrega4.py")
base = _load("base_e3", "validar-entrega3.py")

from app.backend.config import Settings
from app.backend.dev_certs import generate_dev_certificates
from app.backend.local_server import LocalUvicornServer
from app.backend.main import create_app
from app.backend.user_service import create_first_account
from app.client.config import ClientConfig
from app.client.errors import ServerTimeoutError
from app.client.http import ApiClient

PIN = "083619"


def pump(window, condition, timeout=60, label="condição"):
    end = time.monotonic() + timeout
    while time.monotonic() < end:
        window.update()
        if condition():
            return
        time.sleep(0.01)
    raise AssertionError(f"Tempo esgotado aguardando {label}.")


def settle(window, seconds=0.4):
    end = time.monotonic() + seconds
    while time.monotonic() < end:
        window.update()
        time.sleep(0.02)


def client_config(url, ca):
    return ClientConfig(server_url=url, ca_bundle=ca, read_timeout=30, health_interval_ms=1000)


def _reveal(widget):
    from app.views.page import ScrollPage

    parent = widget.master
    while parent is not None:
        if isinstance(parent, ScrollPage):
            parent.reveal(widget)
            return
        parent = parent.master


def open_window(url, ca, width, height):
    from app.views import main_window

    window = main_window.MainWindow(config=client_config(url, ca))
    pump(window, lambda: window._connection_state[0] == "connected", label="servidor")
    window.login_view.user_field.insert(0, "operadora teste")
    window.login_view.password_field.insert(0, PIN)
    window.login_view.submit()
    pump(window, lambda: window.authenticated and window.users_view is not None, label="login")
    window.geometry(f"{width}x{height}+0+0")
    settle(window)
    return window


def _toplevel(widget, title):
    for child in widget.winfo_children():
        if child.winfo_class() == "Toplevel" and title in str(child.title()):
            return child
        found = _toplevel(child, title)
        if found is not None:
            return found
    return None


def screens(arguments) -> int:
    from PIL import ImageGrab

    from app.services.relatorio_modelos import REPORTS

    output = Path(arguments.saida)
    output.mkdir(parents=True, exist_ok=True)
    with tempfile.TemporaryDirectory() as work:
        work = Path(work)
        certificates = generate_dev_certificates(work / "certs")
        settings = Settings(database_path=work / "dados" / "controle.db",
                            log_level="CRITICAL").validated()
        create_first_account(settings, "Operadora Teste", "operadora teste", PIN)
        server = LocalUvicornServer(create_app(settings), certfile=certificates["cert"],
                                    keyfile=certificates["key"]).start()
        try:
            return _screens(arguments, output, server.base_url, certificates["ca"], ImageGrab,
                            REPORTS)
        finally:
            server.stop()


def _screens(arguments, output, url, ca, grab, reports) -> int:
    with ApiClient(client_config(url, ca)) as api:
        api.login("operadora teste", PIN)
        info = data_script.seed(api, crowd=14)
    from tkinter import Tk

    screen = Tk()
    width, height = screen.winfo_screenwidth(), screen.winfo_screenheight()
    screen.destroy()
    window = open_window(url, ca, width, height)
    names = []

    def shot(name):
        settle(window, 0.5)
        file = output / f"{width}x{height}-{len(names) + 1:02d}-{name}.png"
        grab.grab().save(file)
        names.append(file.name)

    window.buttons["Visão geral"].invoke()
    view = window.catalog_views["Visão geral"]
    pump(window, lambda: not view.loading and view.data is not None, label="painel")
    shot("visao-calendario")
    view.page.move_to(view.page.body.winfo_reqheight())
    shot("calendario-rolado")
    view.calendar.list_day(info["hoje"].day)
    shot("calendario-dia")
    view.calendar.dialog.destroy()
    def capture_details():
        """O diálogo é modal: a captura e o fechamento são agendados antes de abri-lo."""
        dialog = _toplevel(window, "Detalhes do registro")
        if dialog is None or not dialog.winfo_viewable():
            window.after(200, capture_details)
            return
        window.after(400, lambda: (grab.grab().save(output / f"{width}x{height}-registro.png"),
                                   dialog.destroy()))

    window.after(200, capture_details)
    view.calendar.show_record_details(info["atestado_atual"])
    for key in ("afastados", "retornos", "cats", "anexos", "graficos"):
        view.tab_buttons[key].invoke()
        if key in view.tables:
            tree = view.tables[key].tree
            if tree.get_children():
                tree.selection_set(tree.get_children()[0])
        shot("aba-" + key)
    view.page.move_to(view.page.body.winfo_reqheight())
    shot("graficos-unidades")
    view.charts.show_values()
    shot("graficos-valores")
    view.charts.dialog.destroy()
    view.tab_buttons["calendario"].invoke()
    for key in ("dias", "sem_anexos"):
        view.detail_dialog = None
        view.open_detail(key)
        pump(window, lambda: view.detail_dialog is not None, label="detalhe")
        shot("detalhe-" + key)
        view.detail_dialog.destroy()
    view.filters.employee_button.invoke()
    pump(window, lambda: len(view.filters.selector.shown) > 5, label="seletor")
    shot("seletor-funcionario")
    view.filters.selector.destroy()
    window.toggle_sidebar()
    shot("menu-recolhido")
    window.toggle_sidebar()

    real = window.api.overview

    def slow(*args, **kwargs):
        time.sleep(3)
        return real(*args, **kwargs)

    window.api.overview = slow
    view.refresh_button.invoke()
    shot("carregando")
    pump(window, lambda: not view.loading, label="atualização")

    def fail(*_args, **_kwargs):
        raise ServerTimeoutError("x")

    window.api.overview = fail
    view.refresh_button.invoke()
    pump(window, lambda: view.stale, label="falha")
    shot("falha-comunicacao")
    window.api.overview = real

    window.buttons["Relatórios"].invoke()
    reports_view = window.catalog_views["Relatórios"]
    pump(window, lambda: reports_view._options_loaded, label="opções")
    shot("relatorio-inicial")
    for kind, model in reports.items():
        reports_view.kind_combo.set(model["rotulo"])
        reports_view.choose()
        if kind == "historico":
            reports_view.filters._set_employee({"id": info["delta"],
                                                "nome": "E4 DELTA COMPARECIMENTO"})
        else:
            reports_view.filters._set_employee(None)
        reports_view.filters_changed()
        reports_view.filters.set_period(info["mes_anterior"], info["hoje"] + timedelta(days=30))
        reports_view.generate_button.invoke()
        pump(window, lambda: not reports_view.generating, label="relatório " + kind)
        shot("relatorio-" + kind)
    reports_view.kind_combo.set(reports["detalhado"]["rotulo"])
    reports_view.choose()
    reports_view.generate_button.invoke()
    pump(window, lambda: not reports_view.generating, label="relatório")
    reports_view.table_view.open_columns()
    shot("colunas")
    reports_view.table_view.columns_dialog.destroy()
    reports_view.export_button.invoke()
    shot("exportacao")
    dialog = reports_view.export_dialog
    for extension, choice in (("xlsx", "padrao"), ("pdf", "padrao")):
        target = output / f"amostra-detalhado.{extension}"
        dialog.ask_path = lambda *_args, value=target: str(value)
        dialog.format.set(extension)
        dialog.columns_choice.set(choice)
        dialog.export_button.invoke()
        pump(window, lambda: not dialog.busy, label="exportação")
    shot("exportado")
    dialog.destroy()
    reports_view.filters.previous_button.invoke()
    shot("relatorio-desatualizado")
    reports_view.filters.set_period(date(2001, 1, 1), date(2001, 1, 31))
    reports_view.generate_button.invoke()
    pump(window, lambda: not reports_view.generating, label="vazio")
    shot("relatorio-vazio")
    window.destroy()
    print(f"{len(names) + 1} capturas em {output}")
    return 0


# -- dois clientes em processos separados ---------------------------------------------
class Client:
    """Janela real; cliques por XTEST nos botões e marcas em arquivo como barreiras."""

    def __init__(self, work: Path, port: int, ca: Path, name: str):
        from app.views import dialogs, main_window

        def answer(parent, kind, title, message, buttons, *, cancel=None, focus=None):
            self.messages.append(title)
            if title.startswith(("Cadastro salvo", "Alterações salvas")):
                return "close"
            return True if any(b[1] is True for b in buttons) else cancel

        self.messages: list = []
        dialogs.show = answer  # somente os avisos modais; o restante é a tela real
        self.work, self.name = work, name
        self.input = base.XInput()
        self.window = main_window.MainWindow(config=client_config(f"https://127.0.0.1:{port}", ca))
        self.window.geometry(f"1280x800+{0 if name == 'a' else 1280}+0")

    def pump(self, condition=lambda: True, label="condição", timeout=60):
        pump(self.window, condition, timeout=timeout, label=f"{self.name}: {label}")

    def click(self, widget):
        widget.winfo_toplevel().lift()
        self.window.update()
        self.pump(lambda: widget.winfo_viewable() and str(widget.cget("state")) != "disabled",
                  f"botão {widget.cget('text')}")
        _reveal(widget)  # Visão Geral e Relatórios rolam a página (Entrega 4.1)
        self.window.update()
        # O ponteiro é um só para os dois processos: mover e clicar não podem se intercalar.
        with open(self.work / "ponteiro.trava", "w") as lock:
            fcntl.flock(lock, fcntl.LOCK_EX)
            self.input.click(widget.winfo_rootx() + widget.winfo_width() // 2,
                             widget.winfo_rooty() + widget.winfo_height() // 2)
            time.sleep(0.1)
        settle(self.window, 0.25)

    def mark(self, name):
        (self.work / f"marca-{name}").touch()

    def await_mark(self, name):
        self.pump(lambda: (self.work / f"marca-{name}").exists(), "marca " + name, timeout=120)

    def login(self, user, secret):
        self.pump(lambda: self.window.login_view is not None
                  and self.window._connection_state[0] == "connected", "servidor")
        view = self.window.login_view
        view.user_field.insert(0, user)
        view.password_field.insert(0, secret)
        view.submit()
        self.pump(lambda: self.window.authenticated and self.window.users_view is not None, "login")
        # O login reposiciona a janela em +0+0: cada cliente volta para a sua metade.
        self.window.geometry(f"1280x800+{0 if self.name == 'a' else 1280}+0")
        settle(self.window)

    def module(self, name):
        self.click(self.window.buttons[name])
        view = self.window.catalog_views[name]
        if name == "Visão geral":
            self.pump(lambda: view.data is not None and not view.loading, "painel")
        elif name == "Relatórios":
            self.pump(lambda: view._options_loaded, "opções")
        else:
            self.pump(lambda: view.revision is not None and not view.loading, name)
        return view

    def value(self, view, key) -> int:
        return int(view.values[key].cget("text"))

    def generate(self, view):
        self.click(view.generate_button)
        self.pump(lambda: not view.generating and view.result is not None, "relatório")
        return view.result

    def export(self, view, target: Path):
        self.click(view.export_button)
        dialog = view.export_dialog
        dialog.format.set(target.suffix[1:])
        dialog.ask_path = lambda *_: str(target)
        self.click(dialog.export_button)
        self.pump(lambda: not dialog.busy, "exportação")
        text = dialog.message.cget("text")
        dialog.destroy()
        return text


def check(condition, text):
    if not condition:
        raise AssertionError(text)
    print(f"OK  {text}", flush=True)


def pick_first(client, view):
    client.click(view.employee_button)
    selector = view.selector
    client.pump(lambda: bool(selector.table.get_children()), "seletor")
    selector.table.selection_set(selector.table.get_children()[0])
    client.pump(lambda: str(selector.confirm_button.cget("state")) == "normal", "seleção")
    client.click(selector.confirm_button)


def client_a(c: Client):
    work = c.work
    c.login("primeira", PIN)
    records = c.module("Atestados")
    c.await_mark("b-pronto")

    c.click(records.new_record_button)
    c.pump(lambda: records.editor.winfo_viewable(), "formulário")
    pick_first(c, records)
    today = f"{date.today():%d/%m/%Y}"
    records.start.delete(0, "end")
    records.start.insert(0, today)
    records.value.delete(0, "end")
    records.value.insert(0, "2")
    records._changed()
    c.click(records.save_button)
    c.pump(lambda: not records.busy and not records.loading and records.selected is None,
           "gravação")
    c.mark("registrou")
    check(True, "01 A registra atestado pelo formulário")
    c.await_mark("b-atualizou")

    panel = c.module("Visão geral")
    c.click(panel.filters.previous_button)
    c.pump(lambda: not panel.loading, "mês anterior")
    check(c.value(panel, "atestados") == 0, "03 A altera o período sem afetar B")
    c.mark("periodo")
    c.await_mark("b-periodo")

    cats = c.module("Controle de CAT")
    c.click(cats.new_record_button)
    c.pump(lambda: cats.editor.winfo_viewable(), "formulário CAT")
    c.click(cats.target_button)
    selector = cats.selector
    c.pump(lambda: bool(selector.table.get_children()), "atestados vinculáveis")
    selector.table.selection_set(selector.table.get_children()[0])
    c.click(selector.confirm_button)
    c.pump(lambda: str(cats.save_button.cget("state")) == "normal", "CAT preenchida")
    c.click(cats.save_button)
    c.pump(lambda: not cats.busy and not cats.loading and cats.selected is None, "gravação CAT")
    c.mark("cat")
    check(True, "05 A cria CAT pelo formulário")
    c.await_mark("b-cat")

    records = c.module("Atestados")
    c.pump(lambda: bool(records.table.get_children()), "lista")
    records.table.selection_set(records.table.get_children()[0])
    c.pump(lambda: str(records.edit_button.cget("state")) == "normal", "seleção")
    c.click(records.edit_button)
    c.pump(lambda: records.selected is not None and records.editor.winfo_viewable(), "registro")
    attachment = work / "laudo-ficticio.pdf"
    attachment.write_bytes(data_script.PDF)
    records.panel.add_files([str(attachment)])  # mesma entrada do botão; sem o seletor do SO
    c.pump(lambda: str(records.save_button.cget("state")) == "normal", "anexo selecionado")
    c.click(records.save_button)
    c.pump(lambda: not records.busy and not records.loading and records.selected is None, "envio")
    c.mark("anexo")
    check(True, "07 A adiciona anexo")
    c.await_mark("b-anexo")

    report = c.module("Relatórios")
    c.mark("a-relatorio")
    c.await_mark("b-relatorio")
    c.click(report.generate_button)
    c.mark("a-gerando")
    c.pump(lambda: not report.generating and report.result is not None, "relatório")
    c.await_mark("b-gerou")
    check(len(report.result["linhas"]) == 2, "09 geração simultânea nos dois clientes")
    c.mark("a-exportar")
    c.await_mark("b-exportar")
    text = c.export(report, work / "a.xlsx")
    check(text.startswith("Arquivo salvo"), "10 exportação simultânea (A)")

    report.table_view.set_column_visible("motivo", False)
    c.mark("colunas")
    c.await_mark("b-colunas")
    c.click(c.window.logout_button)
    c.pump(lambda: not c.window.authenticated and c.window.login_view is not None, "logout")
    c.mark("a-saiu")
    c.await_mark("b-independente")

    c.login("primeira", PIN)
    records = c.module("Atestados")
    c.click(records.new_record_button)
    c.pump(lambda: records.editor.winfo_viewable(), "formulário")
    pick_first(c, records)
    later = date.today() + timedelta(days=10)
    records.start.delete(0, "end")
    records.start.insert(0, f"{later:%d/%m/%Y}")
    records.value.delete(0, "end")
    records.value.insert(0, "1")
    records._changed()
    c.await_mark("b-vai-gerar")
    c.click(records.save_button)
    c.pump(lambda: not records.busy and records.selected is None, "gravação concorrente")
    c.mark("a-gravou")

    panel = c.module("Visão geral")
    c.await_mark("derrubar-pronto")
    c.mark("derrubar")
    c.await_mark("derrubado")
    before = c.value(panel, "funcionarios_ativos")
    c.click(panel.refresh_button)
    c.pump(lambda: panel.stale and not panel.loading, "falha marcada", timeout=60)
    check("DESATUALIZADOS" in panel.status.cget("text")
          and c.value(panel, "funcionarios_ativos") == before,
          "14 servidor fora: dados marcados como desatualizados, nunca zerados")
    c.mark("religar")
    c.await_mark("religado")
    c.pump(lambda: not panel.stale and not panel.loading, "recuperação", timeout=90)
    check(True, "15 servidor volta e o painel se recupera sozinho")
    c.mark("a-fim")


def client_b(c: Client):
    work = c.work
    c.login("segunda", "741852")
    panel = c.module("Visão geral")
    before = c.value(panel, "atestados")
    c.mark("b-pronto")
    c.await_mark("registrou")
    c.pump(lambda: c.value(panel, "atestados") == before + 1, "atualização")
    check(c.value(panel, "afastados_hoje") == 1, "02 B vê o registro de A sem clicar")
    c.mark("b-atualizou")
    c.await_mark("periodo")
    settle(c.window, 1.5)
    check(c.value(panel, "atestados") == before + 1
          and str(panel.filters.current_button.kind) == "edit",
          "04 B mantém o próprio período e os totais")
    c.mark("b-periodo")
    c.await_mark("cat")
    c.pump(lambda: c.value(panel, "cats_pendentes") == 1, "CAT")
    check(True, "06 B vê a CAT criada por A")
    missing = c.value(panel, "sem_anexos")
    c.mark("b-cat")
    c.await_mark("anexo")
    c.pump(lambda: c.value(panel, "sem_anexos") == missing - 1, "sem anexos")
    check(len(panel.tables["anexos"].tree.get_children()) == missing - 1,
          "08 B vê a lista sem anexos atualizada")
    c.mark("b-anexo")

    report = c.module("Relatórios")
    c.mark("b-relatorio")
    c.await_mark("a-relatorio")
    c.await_mark("a-gerando")
    c.generate(report)
    c.mark("b-gerou")
    c.await_mark("a-exportar")
    c.mark("b-exportar")
    text = c.export(report, work / "b.pdf")
    check(text.startswith("Arquivo salvo"), "10 exportação simultânea (B)")
    c.await_mark("colunas")
    check("motivo" in report.table_view.visible_columns(),
          "11 colunas ocultas por A não mudam as de B")
    c.mark("b-colunas")
    c.await_mark("a-saiu")
    c.generate(report)
    check(c.window.authenticated, "12 logout de A não afeta a sessão de B")
    c.mark("b-independente")

    c.mark("b-vai-gerar")
    result = c.generate(report)
    total = dict(result["resumo"])["Documentos"]
    check(total == len(result["linhas"]), "13 consulta durante gravação é coerente")
    c.await_mark("a-gravou")
    c.pump(lambda: report.changed or report.result["revisao"] > result["revisao"]
           or len(result["linhas"]) == 3, "aviso de alteração")

    c.mark("revogar")
    c.await_mark("revogado")
    if c.window.authenticated and str(report.generate_button.cget("state")) == "normal":
        report.generate_button.invoke()
    c.pump(lambda: not c.window.authenticated, "sessão revogada")
    check(c.window.catalog_views == {} and c.window.table_prefs == {},
          "13b sessão revogada descarta resultados e preferências")
    c.mark("derrubar-pronto")
    c.await_mark("a-fim")


def client(arguments) -> int:
    work = Path(arguments.trabalho)
    window = None
    try:
        value = Client(work, arguments.porta, work / "certs" / "ca.pem", arguments.papel)
        window = value.window
        (client_a if arguments.papel == "a" else client_b)(value)
        return 0
    except Exception:
        import traceback

        traceback.print_exc()
        return 1
    finally:
        if window is not None and not window._closing:
            window.destroy()


def multiuser(arguments) -> int:
    from app.database.connection import connect
    from synthetic_data import fake_cpf

    with tempfile.TemporaryDirectory() as work:
        work = Path(work)
        certificates = generate_dev_certificates(work / "certs")
        database = work / "dados" / "controle.db"
        settings = Settings(database_path=database, log_level="CRITICAL").validated()
        create_first_account(settings, "Primeira Ficticia", "primeira", PIN)
        with __import__("socket").socket() as probe:
            probe.bind(("127.0.0.1", 0))
            port = probe.getsockname()[1]
        server = base.start_server(work, certificates, port)
        clients = []
        try:
            with ApiClient(client_config(f"https://127.0.0.1:{port}", certificates["ca"])) as api:
                api.login("primeira", PIN)
                api.create_user("Segunda Ficticia", "segunda", "741852", PIN)
                create = data_script.create
                unit = create(api, "unidades", {"nome": "Unidade Alfa"})
                role = create(api, "cargos", {"nome": "Auxiliar"})
                people = [create(api, "funcionarios", {
                    "nome": f"Pessoa Ficticia {n:02d}", "cpf": fake_cpf(n), "unidade_id": unit,
                    "cargo_id": role}) for n in (1, 2, 3)]
                data_script.atestado(api, people[2], date.today() - timedelta(days=20),
                                     date.today() - timedelta(days=19))
            clients = [subprocess.Popen(
                [sys.executable, str(Path(__file__).resolve()), "cliente", "--papel", role_,
                 "--trabalho", str(work), "--porta", str(port)], cwd=ROOT) for role_ in "ab"]
            deadline = time.monotonic() + 420
            done: set = set()
            while any(p.poll() is None for p in clients) and time.monotonic() < deadline:
                if any(p.poll() not in (None, 0) for p in clients):
                    break
                if (work / "marca-revogar").exists() and "revogar" not in done:
                    done.add("revogar")
                    with connect(database) as db:
                        db.execute("UPDATE sessoes SET revogada_em=strftime('%s','now') WHERE "
                                   "usuario_id=(SELECT id FROM usuarios WHERE login='segunda')")
                    (work / "marca-revogado").touch()
                if (work / "marca-derrubar").exists() and "derrubar" not in done:
                    done.add("derrubar")
                    server.terminate()
                    server.wait(15)
                    (work / "marca-derrubado").touch()
                if (work / "marca-religar").exists() and "religar" not in done:
                    done.add("religar")
                    server = base.start_server(work, certificates, port)
                    (work / "marca-religado").touch()
                time.sleep(0.05)
            codes = [p.poll() for p in clients]
            check(codes == [0, 0], f"clientes encerrados sem erro: {codes}")
            with connect(database) as db:
                integrity = db.execute("PRAGMA integrity_check").fetchone()[0]
                foreign = db.execute("PRAGMA foreign_key_check").fetchall()
                audit = [r[0] for r in db.execute("SELECT DISTINCT acao FROM auditoria")]
                total = db.execute("SELECT COUNT(*) FROM atestados").fetchone()[0]
            check(integrity == "ok" and not foreign and total == 3, "banco íntegro, sem duplicação")
            check({"consulta_visao_geral", "consulta_relatorio", "exportacao_xlsx",
                   "exportacao_pdf"} <= set(audit), "consultas e exportações auditadas")
            log = (work / "servidor.log").read_text()
            leaked = [s_ for s_ in (fake_cpf(1), PIN, "741852", "Pessoa Ficticia",
                                    "PESSOA FICTICIA", "laudo-ficticio") if s_ in log]
            check(not leaked and "Traceback" not in log, f"log do servidor limpo {leaked}")
        finally:
            for process in clients:
                if process.poll() is None:
                    process.kill()  # somente processos iniciados por este script
            server.terminate()
            server.wait(15)
    print("Validação multiusuário concluída.")
    return 0


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    commands = parser.add_subparsers(dest="command", required=True)
    telas = commands.add_parser("telas")
    telas.add_argument("--saida", required=True)
    telas.set_defaults(run=screens)
    commands.add_parser("multiusuario").set_defaults(run=multiuser)
    one = commands.add_parser("cliente", help="uso interno")
    one.add_argument("--papel", choices="ab", required=True)
    one.add_argument("--trabalho", required=True)
    one.add_argument("--porta", type=int, required=True)
    one.set_defaults(run=client)
    arguments = parser.parse_args()
    return arguments.run(arguments)


if __name__ == "__main__":
    raise SystemExit(main())
