"""Entrega 5: dois clientes reais (processos separados) e capturas da interface.

    xvfb-run -a -s "-screen 0 2560x900x24" .venv/bin/python scripts/validar-entrega5.py \
        multiusuario
    xvfb-run -a -s "-screen 0 1366x768x24" .venv/bin/python scripts/validar-entrega5.py \
        telas --saida DIR

Somente Linux/X11, com dados fictícios em diretório temporário e HTTPS gerado na hora.
Mouse e teclado são reais (XTEST). Só o diálogo nativo de arquivo é substituído, e as
falhas de transferência são provocadas envolvendo `download_backup`.
"""
from __future__ import annotations

import argparse
import fcntl
import importlib.util
import os
import sqlite3
import subprocess
import sys
import tempfile
import threading
import time
import zipfile
from datetime import date, timedelta
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path[:0] = [str(ROOT), str(ROOT / "scripts")]
spec = importlib.util.spec_from_file_location("val_e4", ROOT / "scripts" / "validar-entrega4.py")
e4 = importlib.util.module_from_spec(spec)
spec.loader.exec_module(e4)

from app.backend.backup_snapshot import check_database  # noqa: E402
from app.backend.recovery import recover_access  # noqa: E402
from app.client.errors import TransferCancelled  # noqa: E402
from app.database.connection import connect  # noqa: E402
from app.services import sstbackup  # noqa: E402
from app.services.anexos import add_attachment_bytes  # noqa: E402
from synthetic_data import fake_cpf  # noqa: E402

check, settle = e4.check, e4.settle
PIN, PIN_B = e4.PIN, "741852"
FIRST, SECOND = "primeira", "segunda"
PASSPHRASE = "frase-descartavel-de-validacao"


def seed(api, database: Path, people: int = 6, attachment_mb: int = 3) -> None:
    unit = e4.data_script.create(api, "unidades", {"nome": "Unidade Ficticia Alfa"})
    role = e4.data_script.create(api, "cargos", {"nome": "Auxiliar Ficticio"})
    first = None
    for number in range(1, people + 1):
        person = e4.data_script.create(api, "funcionarios", {
            "nome": f"Pessoa Ficticia {number:02d}", "cpf": fake_cpf(number),
            "unidade_id": unit, "cargo_id": role})
        if number > 1:
            record = e4.data_script.atestado(api, person, date.today(), date.today())
            first = first or record
    for index in range(attachment_mb):  # dá volume à cópia para a transferência ser visível
        add_attachment_bytes(database, first, f"ficticio{index}.pdf",
                             b"%PDF-1.4\n" + os.urandom(1024 * 1024))


def public_key(folder: Path) -> Path:
    _private, public, _ = sstbackup.generate_key_pair(PASSPHRASE)
    path = folder / "chave-backup-publica.pem"
    path.write_bytes(public)
    return path


# -- apoio de uma janela -------------------------------------------------------------
class Gate:
    """Segura a transferência até o arquivo de liberação existir (ou provoca falha)."""

    def __init__(self, window):
        self.release, self.fail = threading.Event(), threading.Event()
        self.held = False
        original = window.api.download_backup

        def download(operation, write, *, cancel=None):
            def gated(chunk):
                if not self.held:
                    write(chunk[:512])
                    chunk = chunk[512:]
                    while not (self.release.is_set() or self.fail.is_set() or cancel.is_set()):
                        time.sleep(0.01)
                    if self.fail.is_set():
                        raise OSError(5, "destino removido (simulado)")
                    if cancel.is_set():
                        raise TransferCancelled("Backup cancelado.")
                    self.held = True
                write(chunk)

            original(operation, gated, cancel=cancel)

        window.api.download_backup = download

    def reset(self):
        self.release.clear()
        self.fail.clear()
        self.held = False


class Client(e4.Client):
    def click_field(self, widget):
        """Clique real em campo de texto (o `click` herdado só serve a botões)."""
        widget.winfo_toplevel().lift()
        self.pump(lambda: widget.winfo_viewable(), "campo visível")
        e4._reveal(widget)
        self.window.update()
        with open(self.work / "ponteiro.trava", "w") as lock:
            fcntl.flock(lock, fcntl.LOCK_EX)
            self.input.click(widget.winfo_rootx() + widget.winfo_width() // 2,
                             widget.winfo_rooty() + widget.winfo_height() // 2)
            time.sleep(0.1)
        settle(self.window, 0.25)

    def type_into(self, widget, text, *, clear=True):
        """Clica no campo e digita com o teclado (XTEST), sem intercalar com o outro cliente."""
        for _attempt in range(3):
            self.click_field(widget)
            with open(self.work / "ponteiro.trava", "w") as lock:
                fcntl.flock(lock, fcntl.LOCK_EX)
                widget.focus_force()
                settle(self.window, 0.2)
                if clear:
                    widget.delete(0, "end")
                self.input.type(text)
                settle(self.window, 0.5)
            if widget.get() == text:
                return
            print(f"    (digitação repetida em {self.name}: o foco mudou de janela)", flush=True)
        raise AssertionError(f"{self.name}: o teclado não preencheu o campo.")

    def login(self, user, secret, *, expect=None):
        self.pump(lambda: self.window.login_view is not None
                  and self.window._connection_state[0] == "connected", "servidor")
        view = self.window.login_view
        self.type_into(view.user_field, user)
        self.type_into(view.password_field, secret)
        self.click(view.submit_button)
        self.pump(lambda: self.window.authenticated and self.window.catalog_views, "login")
        self.window.geometry(f"1280x800+{0 if self.name == 'a' else 1280}+0")
        settle(self.window)

    def open(self, name):
        self.click(self.window.buttons[name]) if self.window.sidebar_visible \
            else self.window.request_navigation(name)
        self.pump(lambda: name in self.window.catalog_views, name)
        return self.window.catalog_views[name]

    def backup(self, name):
        from app.views import backup_v2

        view = self.open("Backup")
        self.pump(lambda: view.indicators.pairs and not view._loading, "histórico")
        target = self.work / name
        backup_v2.filedialog.asksaveasfilename = lambda **_: str(target)
        self.click(view.start_button)
        return view, target

    def held(self, view):
        self.pump(lambda: view.job.stage == "transferindo" and view.job.done > 0, "transferência")

    def finished(self, view):
        self.pump(lambda: not view.busy and not view._loading, "fim do backup", timeout=60)
        settle(self.window)

    def history_state(self, view, expected):
        self.pump(lambda: view.table.tree.exists("0")
                  and view.table.tree.item("0", "values")[3] == expected,
                  f"histórico {expected}", timeout=60)

    def new_record(self, days="2"):
        records = self.open("Atestados")
        self.pump(lambda: records.revision is not None and not records.loading, "atestados")
        self.click(records.new_record_button)
        self.pump(lambda: records.editor.winfo_viewable(), "formulário")
        e4.pick_first(self, records)
        self.type_into(records.start, f"{date.today():%d/%m/%Y}")
        self.type_into(records.value, days)
        return records

    def save_record(self, records):
        self.click(records.save_button)
        self.pump(lambda: not records.busy and not records.loading and records.selected is None,
                  "gravação")

    def preferences(self, menu, screen):
        view = self.open("Configurações")
        self.click(view.section_buttons["Preferências"])
        section = view.sections["Preferências"]
        self.pump(lambda: section.saved is not None, "preferências")
        section.menu.set(menu)
        section.screen.set(screen)
        section.sync()
        settle(self.window, 0.5)
        self.click(section.save_button)
        self.pump(lambda: not section.busy, "salvar preferências")

    def relogin(self, user, secret):
        self.click(self.window.logout_button)
        self.pump(lambda: not self.window.authenticated and self.window.login_view is not None,
                  "logout")
        self.login(user, secret)


def open_window(url, ca, width, height):
    """Como o da Entrega 4, mas a tela inicial padrão agora é a Visão geral."""
    from app.views import main_window

    window = main_window.MainWindow(config=e4.client_config(url, ca))
    e4.pump(window, lambda: window._connection_state[0] == "connected", label="servidor")
    window.login_view.user_field.insert(0, "operadora teste")
    window.login_view.password_field.insert(0, PIN)
    window.login_view.submit()
    e4.pump(window, lambda: window.authenticated and window.catalog_views, label="login")
    window.geometry(f"{width}x{height}+0+0")
    settle(window)
    return window


def database_of(work: Path) -> Path:
    return work / "dados" / "controle.db"


def client_a(c: Client):
    c.login(FIRST, PIN)
    gate = Gate(c.window)
    # -- B trabalha enquanto A transfere; A cancela -----------------------------
    view, target = c.backup("a1.sstbackup")
    c.held(view)
    c.mark("a1")
    c.await_mark("b1")
    view = c.open("Backup")
    c.click(view.cancel_button)
    c.finished(view)
    check("cancelado" in view.message.cget("text").lower() and not target.exists()
          and not list(c.work.glob("a1.sstbackup*")), "05 A cancela: nenhum arquivo, nem parcial")
    c.mark("a2")
    c.await_mark("b2")
    # -- falha no destino de A ---------------------------------------------------
    gate.reset()
    view, target = c.backup("a3.sstbackup")
    c.held(view)
    c.mark("a3")
    c.await_mark("b3")
    gate.fail.set()
    c.finished(view)
    check("pendrive continua conectado" in view.message.cget("text")
          and not list(c.work.glob("a3.sstbackup*")), "06 falha no destino de A: aviso, sem arquivo")
    c.mark("a4")
    c.await_mark("b4")
    # -- B exporta enquanto A transfere; A conclui --------------------------------
    gate.reset()
    view, target = c.backup("a5.sstbackup")
    c.held(view)
    c.mark("a5")
    c.await_mark("b5")
    gate.release.set()
    view = c.open("Backup")
    c.finished(view)
    check(target.is_file() and "concluído" in view.done_title.cget("text"),
          "A conclui o backup depois da exportação de B")
    c.mark("a6")
    c.await_mark("b6")
    c.pump(lambda: view.table.tree.exists("0")
           and view.table.tree.item("0", "values")[1].lower() == "segunda ficticia"
           and view.table.tree.item("0", "values")[3] == "● Concluído", "backup de B", timeout=60)
    check(True, "07 A vê no histórico o backup feito por B")
    # -- preferências independentes ----------------------------------------------
    c.preferences("Recolhido", "Backup")
    c.mark("a7")
    c.await_mark("b7")
    c.relogin(FIRST, PIN)
    gate = Gate(c.window)
    check(c.window._active_module == "Backup" and not c.window.sidebar_visible,
          "08 A entra na própria tela inicial com o menu recolhido")
    c.window.toggle_sidebar()
    c.mark("a8")
    # -- alterações de A enquanto B tem filtros e rascunho ------------------------
    c.await_mark("b9")
    records = c.new_record("3")
    c.save_record(records)
    c.mark("a9")
    c.await_mark("b10")
    records = c.new_record("1")
    c.save_record(records)
    c.mark("a10")
    c.await_mark("b11")
    # -- sessão expira durante o backup -------------------------------------------
    gate.reset()
    view, target = c.backup("a11.sstbackup")
    c.held(view)
    with sqlite3.connect(database_of(c.work), timeout=10) as db:
        db.execute("UPDATE sessoes SET expira_inatividade_em=0, expira_absoluta_em=0 WHERE revogada_em IS NULL "
                   "AND usuario_id=(SELECT id FROM usuarios WHERE login=?)", (FIRST,))
    gate.release.set()
    c.pump(lambda: not c.window.authenticated and c.window.login_view is not None,
           "tela de login", timeout=60)
    settle(c.window, 2)
    check(not list(c.work.glob("a11.sstbackup.*")),
          f"09 sessão expirada durante o backup: volta ao login, sem parcial "
          f"(arquivo final {'salvo' if target.exists() else 'não criado'})")
    c.login(FIRST, PIN)
    view = c.open("Backup")
    c.pump(lambda: view.indicators.pairs and not view._loading, "histórico")
    if target.exists():
        c.click(view.register_button)
        c.pump(lambda: view.result["registrado"], "registro posterior")
        check(True, "09c a cópia salva é registrada depois de A entrar de novo")
    c.mark("a11")
    # -- recuperação administrativa revoga B --------------------------------------
    c.await_mark("b12")
    settings = e4.Settings(database_path=database_of(c.work)).validated()
    recover_access(settings, SECOND, "359174")
    c.mark("a12")
    c.await_mark("b13")


def client_b(c: Client):
    c.login(SECOND, PIN_B)
    gate = Gate(c.window)
    c.await_mark("a1")
    panel = c.open("Visão geral")
    c.pump(lambda: panel.data is not None and not panel.loading, "painel")
    check(c.value(panel, "atestados") >= 5, "01 B consulta durante o backup de A")
    records = c.new_record("2")
    c.save_record(records)
    check(True, "02 B cadastra atestado (formulário, teclado real) durante o backup de A")
    c.pump(lambda: bool(records.table.get_children()), "lista")
    records.table.selection_set(records.table.get_children()[0])
    c.click(records.edit_button)
    c.pump(lambda: records.editor.winfo_viewable() and records.selected is not None, "edição")
    c.click_field(records.notes)
    records.notes.focus_force()
    c.input.type("editado durante o backup")
    settle(c.window, 0.4)
    records.sync_save()
    c.save_record(records)
    check(True, "03 B edita atestado durante o backup de A")
    view, target = c.backup("b1.sstbackup")
    c.finished(view)
    check("andamento" in view.message.cget("text").lower() and not target.exists(),
          "04 B pede backup simultâneo e é recusado com aviso")
    c.history_state(view, "○ Em transferência")
    check("primeira ficticia" in view.situation.cget("text").lower(),
          "04b B vê quem está fazendo o backup")
    c.mark("b1")

    c.await_mark("a2")
    c.history_state(view, "× Cancelado")
    check(c.window.authenticated, "05b B segue trabalhando e vê o cancelamento de A")
    c.mark("b2")

    c.await_mark("a3")
    panel = c.open("Visão geral")
    check(c.value(panel, "atestados") >= 6, "06b B continua consultando")
    c.mark("b3")
    c.await_mark("a4")
    c.mark("b4")

    c.await_mark("a5")
    report = c.open("Relatórios")
    c.pump(lambda: report._options_loaded, "opções")
    c.generate(report)
    exported = c.work / "b.xlsx"
    text = c.export(report, exported)
    check(text.startswith("Arquivo salvo") and exported.is_file(),
          "13 B exporta durante o backup de A")
    c.mark("b5")
    c.await_mark("a6")
    view = c.open("Backup")
    c.history_state(view, "● Concluído")
    c.pump(lambda: "em dia" in view.situation.cget("text"), "situação")
    check(True, "07b histórico e situação de B atualizam sem ação")
    gate.release.set()
    view, target = c.backup("b6.sstbackup")
    c.finished(view)
    check(target.is_file(), "B faz o próprio backup depois que A termina")
    c.mark("b6")

    c.await_mark("a7")
    c.preferences("Expandido", "Relatórios")
    c.mark("b7")
    c.await_mark("a8")
    c.relogin(SECOND, PIN_B)
    gate = Gate(c.window)
    check(c.window._active_module == "Relatórios" and c.window.sidebar_visible,
          "08b B mantém preferências próprias")

    panel = c.open("Visão geral")
    c.pump(lambda: panel.data is not None and not panel.loading, "painel")
    before = c.value(panel, "atestados")
    c.type_into(panel.filters.start, "01/01/2020")
    applied = dict(panel.applied)
    c.mark("b9")
    c.await_mark("a9")
    c.pump(lambda: c.value(panel, "atestados") == before + 1, "atualização automática", timeout=60)
    check(True, "11 Visão geral atualiza sozinha após cadastro de A")
    check(panel.filters.start.get() == "01/01/2020" and panel.applied == applied,
          "12 filtro digitado e não aplicado é preservado")
    records = c.new_record("7")
    c.mark("b10")
    c.await_mark("a10")
    settle(c.window, 8)
    check(records.value.get() == "7" and records.editor.winfo_viewable(),
          "12b rascunho do formulário é preservado após alteração remota")
    records.close_editor()
    c.mark("b11")

    c.await_mark("a11")
    check(c.window.authenticated, "09b expiração da sessão de A não afeta B")
    for child in c.window.winfo_children():
        if child.winfo_class() == "Toplevel" and child.winfo_viewable():
            child.withdraw()
    gate.reset()
    view, target = c.backup("b12.sstbackup")
    c.held(view)
    c.mark("b12")
    c.await_mark("a12")
    gate.release.set()
    c.pump(lambda: not c.window.authenticated and c.window.login_view is not None,
           "tela de login", timeout=60)
    settle(c.window, 2)
    check(not list(c.work.glob("b12.sstbackup.*")),
          "10 recuperação administrativa encerra a sessão de B durante o backup, sem parcial")
    c.mark("b13")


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
        try:
            from PIL import ImageGrab

            ImageGrab.grab().save(Path(tempfile.gettempdir()) / f"e5-falha-{arguments.papel}.png")
        except Exception:
            pass
        return 1
    finally:
        if window is not None and not window._closing:
            window.destroy()


def multiuser(arguments) -> int:
    with tempfile.TemporaryDirectory() as folder:
        work = Path(folder)
        certificates = e4.generate_dev_certificates(work / "certs")
        settings = e4.Settings(database_path=database_of(work), log_level="CRITICAL").validated()
        e4.create_first_account(settings, "Primeira Ficticia", FIRST, PIN)
        os.environ["SST_BACKUP_PUBLIC_KEY"] = str(public_key(work))
        with __import__("socket").socket() as probe:
            probe.bind(("127.0.0.1", 0))
            port = probe.getsockname()[1]
        server = e4.base.start_server(work, certificates, port)
        clients = []
        try:
            url = f"https://127.0.0.1:{port}"
            with e4.ApiClient(e4.client_config(url, certificates["ca"])) as api:
                api.login(FIRST, PIN)
                api.create_user("Segunda Ficticia", SECOND, PIN_B, PIN)
                seed(api, database_of(work))
            clients = [subprocess.Popen(
                [sys.executable, "-u", str(Path(__file__).resolve()), "cliente", "--papel", role,
                 "--trabalho", str(work), "--porta", str(port)], cwd=ROOT) for role in "ab"]
            deadline = time.monotonic() + 600
            while any(p.poll() is None for p in clients) and time.monotonic() < deadline:
                if any(p.poll() not in (None, 0) for p in clients):
                    break
                time.sleep(0.1)
            codes = [p.poll() for p in clients]
            check(codes == [0, 0], f"clientes encerrados sem erro: {codes}")
        finally:
            for process in clients:
                if process.poll() is None:
                    process.kill()  # somente processos iniciados por este script
            server.terminate()
            server.wait(15)
        with connect(database_of(work)) as db:
            check_database(db)
            state = db.execute("PRAGMA integrity_check").fetchone()[0]
            states = db.execute("SELECT estado, count(*) FROM backups GROUP BY estado").fetchall()
        check(state == "ok", f"14 integridade do banco e dos anexos após o roteiro; {states}")
        leftovers = list((work / "dados" / "tmp-backup").glob("*.db*"))
        check(not leftovers, "nenhum instantâneo sem criptografia permaneceu no servidor")
    print("Validação multiusuário da Entrega 5 concluída.")
    return 0


# -- capturas -------------------------------------------------------------------------
def cid_archive(path: Path) -> Path:
    with zipfile.ZipFile(path, "w") as archive:
        # O leitor exige ao menos 10.000 códigos para aceitar o arquivo como completo.
        categories = [f"{letter}{n:02d}" for letter in "ABCDEFGHIJKL" for n in range(100)]
        for name, key, codes in (("CID-10-CATEGORIAS.CSV", "CAT", categories),
                                 ("CID-10-SUBCATEGORIAS.CSV", "SUBCAT",
                                  [f"{code}{n}" for code in categories for n in range(9)])):
            archive.writestr(name, f"{key};DESCRICAO\n" + "".join(
                f"{code};Condicao ficticia de demonstracao {code}\n" for code in codes))
    return path


def screens(arguments) -> int:
    from tkinter import Tk

    from PIL import ImageGrab

    from app.views import backup_v2, settings_v2

    output = Path(arguments.saida)
    output.mkdir(parents=True, exist_ok=True)
    screen = Tk()
    width, height = screen.winfo_screenwidth(), screen.winfo_screenheight()
    screen.destroy()
    names = []
    with tempfile.TemporaryDirectory() as folder:
        work = Path(folder)
        certificates = e4.generate_dev_certificates(work / "certs")
        settings = e4.Settings(database_path=database_of(work), log_level="CRITICAL",
                               cid_import_enabled=True,
                               backup_public_key=public_key(work)).validated()
        e4.create_first_account(settings, "Operadora Teste", "operadora teste", PIN)
        server = e4.LocalUvicornServer(e4.create_app(settings), certfile=certificates["cert"],
                                       keyfile=certificates["key"]).start()
        window = None
        try:
            with e4.ApiClient(e4.client_config(server.base_url, certificates["ca"])) as api:
                api.login("operadora teste", PIN)
                seed(api, database_of(work), attachment_mb=2)
            window = open_window(server.base_url, certificates["ca"], width, height)
            gate = Gate(window)

            def shot(name):
                settle(window, 0.6)
                file = output / f"{width}x{height}-{len(names) + 1:02d}-{name}.png"
                ImageGrab.grab().save(file)
                names.append(file.name)

            def dialog_shot(name, action):
                def grab():
                    window.update_idletasks()
                    file = output / f"{width}x{height}-{len(names) + 1:02d}-{name}.png"
                    ImageGrab.grab().save(file)
                    names.append(file.name)
                    pending = [window]
                    while pending:
                        widget = pending.pop()
                        if widget.winfo_class() == "Toplevel" and widget.winfo_viewable():
                            widget.destroy()
                        else:
                            pending.extend(widget.winfo_children())

                window.after(1500, grab)
                action()

            def bottom(view):
                page = view.scroller
                settle(window, 0.2)
                page.move_to(page.body.winfo_reqheight())

            def finished(view):
                e4.pump(window, lambda: not view.busy and not view._loading, label="backup",
                        timeout=60)

            def start(view, name, reset=True):
                if reset:
                    gate.reset()
                view.scroller.move_to(0)
                backup_v2.filedialog.asksaveasfilename = lambda **_: str(work / name)
                view.start_button.invoke()

            window.request_navigation("Backup")
            backup = window.catalog_views["Backup"]
            e4.pump(window, lambda: backup.indicators.pairs, label="histórico")
            shot("backup-sem-historico")
            start(backup, "um.sstbackup")
            e4.pump(window, lambda: backup.job.stage == "transferindo" and backup.job.done,
                    label="transferência")
            shot("backup-em-andamento")
            dialog_shot("dialogo-sair-durante-backup", window.logout)
            backup.cancel_button.invoke()
            finished(backup)
            shot("backup-cancelado")
            start(backup, "dois.sstbackup")
            e4.pump(window, lambda: backup.job.stage == "transferindo" and backup.job.done,
                    label="transferência")
            gate.fail.set()
            finished(backup)
            shot("backup-falha-destino")
            (work / "existente.sstbackup").write_bytes(b"x")
            start(backup, "existente.sstbackup")
            shot("backup-arquivo-existente")
            start(backup, "tres.sstbackup")
            gate.release.set()
            finished(backup)
            shot("backup-concluido")
            bottom(backup)
            shot("backup-historico")
            now = time.time()
            for label, age in (("pendente", 1), ("atrasado", 5)):
                with sqlite3.connect(database_of(work), timeout=10) as db:
                    db.execute("UPDATE backups SET concluido_em=?, criado_em=? "
                               "WHERE estado='concluido'", (now - age * 86400, now - age * 86400))
                backup.dismiss()
                backup.scroller.move_to(0)
                backup.refresh()
                e4.pump(window, lambda: not backup._loading, label=label)
                shot(f"backup-aviso-{label}")

            window.request_navigation("Configurações")
            settings_view = window.catalog_views["Configurações"]
            for title, slug in (("Geral", "geral"), ("Preferências", "preferencias"),
                                ("Catálogo CID-10", "cid"), ("Sobre o sistema", "sobre")):
                settings_view.section_buttons[title].invoke()
                settle(window, 1.2)
                shot(f"config-{slug}")
                page = getattr(settings_view.sections[title], "scroller", None)
                if page is not None:  # o teste automatizado não reproduz a aba vazia
                    check(page.canvas.winfo_ismapped() and page.canvas.winfo_height() > 200,
                          f"aba {title} com conteúdo visível")
            settings_view.section_buttons["Catálogo CID-10"].invoke()
            cid = settings_view.cid
            settings_v2.filedialog.askopenfilename = lambda **_: str(
                cid_archive(work / "cid-ficticio.zip"))
            cid.choose()
            settle(window, 0.5)
            cid.preview_button.invoke()
            settle(window, 3)
            e4.pump(window, lambda: cid.signature and not cid.busy, label="prévia do CID",
                    timeout=60)
            shot("config-cid-previa")
            dialog_shot("dialogo-confirmar-cid", cid.apply)
            page = getattr(cid, "scroller", None) or getattr(cid, "page", None)
            if page is not None:
                page.move_to(page.body.winfo_reqheight())
                shot("config-cid-previa-fim")

            window.toggle_sidebar()
            shot("menu-recolhido")
            window.request_navigation("Backup")
            backup.scroller.move_to(0)
            shot("menu-recolhido-backup")
            window.toggle_sidebar()
            shot("menu-expandido-backup")
            window.set_fullscreen(True)
            shot("tela-cheia")
            window.set_fullscreen(False)
            server.stop()
            e4.pump(window, lambda: window._connection_state[0] != "connected", label="queda",
                    timeout=30)
            shot("conexao-indisponivel")
            start(backup, "quatro.sstbackup")
            finished(backup)
            shot("backup-servidor-indisponivel")
        finally:
            if window is not None:
                window.destroy()
            server.stop()
    print(f"{len(names)} capturas em {output}")
    return 0


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    commands = parser.add_subparsers(dest="command", required=True)
    commands.add_parser("multiusuario").set_defaults(run=multiuser)
    telas = commands.add_parser("telas")
    telas.add_argument("--saida", required=True)
    telas.set_defaults(run=screens)
    one = commands.add_parser("cliente", help="uso interno")
    one.add_argument("--papel", choices="ab", required=True)
    one.add_argument("--trabalho", required=True)
    one.add_argument("--porta", type=int, required=True)
    one.set_defaults(run=client)
    arguments = parser.parse_args()
    return arguments.run(arguments)


if __name__ == "__main__":
    raise SystemExit(main())
