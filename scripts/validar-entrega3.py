"""Validação da Entrega 3 com backend e clientes em processos separados.

    xvfb-run -a -s "-screen 0 1600x900x24" .venv/bin/python scripts/validar-entrega3.py multiusuario
    xvfb-run -a -s "-screen 0 1366x768x24" .venv/bin/python scripts/validar-entrega3.py telas --saida DIR

Somente Linux/X11 e dados fictícios em diretório temporário. Os cliques e as teclas são
eventos reais do servidor X (XTEST). O seletor de arquivos do sistema não é automatizado.
"""
from __future__ import annotations

import argparse
import ctypes
import os
import socket
import sqlite3
import subprocess
import sys
import tempfile
import time
import uuid
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path[:0] = [str(ROOT), str(ROOT / "scripts")]

from app.backend.config import Settings
from app.backend.dev_certs import generate_dev_certificates
from app.backend.user_service import create_first_account
from app.client.config import ClientConfig
from app.client.http import ApiClient
from synthetic_data import fake_cpf

PIN = "083619"
PDF = b"%PDF-1.4\nficticio\n%%EOF\n"


class XInput:
    """Mouse e teclado reais pela extensão XTEST."""

    def __init__(self):
        self.x = ctypes.CDLL("libX11.so.6")
        self.t = ctypes.CDLL("libXtst.so.6")
        self.x.XOpenDisplay.restype = ctypes.c_void_p
        self.x.XStringToKeysym.restype = ctypes.c_ulong
        self.x.XKeysymToKeycode.argtypes = [ctypes.c_void_p, ctypes.c_ulong]
        self.x.XFlush.argtypes = [ctypes.c_void_p]
        self.display = ctypes.c_void_p(self.x.XOpenDisplay(None))

    def click(self, x, y):
        self.t.XTestFakeMotionEvent(self.display, -1, x, y, 0)
        self.t.XTestFakeButtonEvent(self.display, 1, 1, 0)
        self.t.XTestFakeButtonEvent(self.display, 1, 0, 0)
        self.x.XFlush(self.display)

    def key(self, name, shift=False):
        code = self.x.XKeysymToKeycode(self.display, self.x.XStringToKeysym(name.encode()))
        shift_code = self.x.XKeysymToKeycode(self.display, self.x.XStringToKeysym(b"Shift_L"))
        if shift:
            self.t.XTestFakeKeyEvent(self.display, shift_code, 1, 0)
        self.t.XTestFakeKeyEvent(self.display, code, 1, 0)
        self.t.XTestFakeKeyEvent(self.display, code, 0, 0)
        if shift:
            self.t.XTestFakeKeyEvent(self.display, shift_code, 0, 0)
        self.x.XFlush(self.display)

    def type(self, text):
        for char in text:
            self.key({"/": "slash", " ": "space", "-": "minus", ".": "period"}.get(char, char),
                     shift=char.isupper())


# -- servidor e dados ------------------------------------------------------------
def free_port():
    with socket.socket() as sock:
        sock.bind(("127.0.0.1", 0))
        return sock.getsockname()[1]


def start_server(work, certs, port):
    env = dict(os.environ, SST_LOG_LEVEL="INFO")
    log = open(work / "servidor.log", "a")
    process = subprocess.Popen(
        [sys.executable, "-m", "app.backend.server", "--port", str(port),
         "--database", str(work / "dados" / "controle.db"),
         "--certfile", str(certs["cert"]), "--keyfile", str(certs["key"])],
        cwd=ROOT, env=env, stdout=log, stderr=subprocess.STDOUT)
    deadline = time.monotonic() + 20
    while time.monotonic() < deadline:
        try:
            socket.create_connection(("127.0.0.1", port), 0.2).close()
            return process
        except OSError:
            time.sleep(0.1)
    process.kill()
    raise SystemExit("O servidor não iniciou.")


def config(port, ca):
    return ClientConfig(server_url=f"https://127.0.0.1:{port}", ca_bundle=ca,
                        health_interval_ms=500).validated()


def seed(port, ca, records=1):
    with ApiClient(config(port, ca)) as api:
        api.login("primeira", PIN)
        api.create_user("Segunda Ficticia", "segunda", "741852", PIN)
        units = [api.create_record("unidades", {"nome": n}, idempotency_key=uuid.uuid4().hex)["id"]
                 for n in ("Unidade Alfa", "Unidade Beta")]
        role = api.create_record("cargos", {"nome": "Auxiliar"}, idempotency_key=uuid.uuid4().hex)["id"]
        doctor = api.create_record("medicos", {"nome": "Medica Ficticia"},
                                   idempotency_key=uuid.uuid4().hex)["id"]
        people = [api.create_record("funcionarios", {
            "nome": f"Pessoa Ficticia {n:02d}", "cpf": fake_cpf(n), "unidade_id": units[n % 2],
            "cargo_id": role}, idempotency_key=uuid.uuid4().hex)["id"] for n in range(1, 13)]
        api.add_manual_cid("QD85", "Codigo ficticio de exemplo", idempotency_key=uuid.uuid4().hex)
        ids = []
        for n in range(records):
            ids.append(api.create_document("atestados", {
                "funcionario_id": people[1 + n % 11], "inicio": f"2026-{1 + n % 9:02d}-10",
                "termino": f"2026-{1 + n % 9:02d}-12",
                "tipo": ("medico", "odontologico")[n % 2], "motivo": "doenca_comum",
                "afastamento": True, "minutos": None, "observacoes": "registro ficticio",
                "cids": ["QD85"] if n % 3 == 0 else [], "medico_id": doctor,
                "permitir_sobreposicao": True},
                idempotency_key=uuid.uuid4().hex)["id"])
    with sqlite3.connect(ca.parent.parent / "dados" / "controle.db") as db:
        db.execute("UPDATE usuarios SET trocar_pin=0")


def environment(work, records):
    certs = generate_dev_certificates(work / "certs")
    settings = Settings(database_path=work / "dados" / "controle.db", log_level="CRITICAL").validated()
    create_first_account(settings, "Primeira Ficticia", "primeira", PIN)
    port = free_port()
    server = start_server(work, certs, port)
    seed(port, certs["ca"], records)
    return certs, port, server


# -- cliente dirigido ---------------------------------------------------------
def widgets(root):
    yield root
    for child in root.winfo_children():
        yield from widgets(child)


class Client:
    def __init__(self, work, port, ca, name):
        from app.views import main_window
        self.work, self.name = work, name
        self.window = main_window.MainWindow(config=config(port, ca))
        self.x = XInput()

    def button(self, text, root=None):
        for widget in widgets(root or self.window):
            try:
                if widget.winfo_viewable() and str(widget.cget("text")) == text \
                        and hasattr(widget, "invoke"):
                    return widget
            except Exception:
                continue
        return None

    def dialog(self, title):
        for widget in widgets(self.window):
            if widget.winfo_class() in ("Toplevel", "CTkToplevel") or hasattr(widget, "wm_title"):
                try:
                    if widget is not self.window and widget.winfo_viewable() \
                            and title in widget.title():
                        return widget
                except Exception:
                    continue
        return None

    def click(self, widget, dx=None, dy=None):
        widget.winfo_toplevel().lift()
        widget.update()
        self.x.click(widget.winfo_rootx() + (widget.winfo_width() // 2 if dx is None else dx),
                     widget.winfo_rooty() + (widget.winfo_height() // 2 if dy is None else dy))

    def enter(self, widget, text):
        """Clica no campo, apaga o conteúdo e digita pelo teclado do X."""
        self.click(widget)
        yield 0.15
        inner = getattr(widget, "_entry", getattr(widget, "_textbox", widget))
        inner.focus_force()
        yield 0.1
        current = inner.get() if not hasattr(inner, "tag_add") else inner.get("1.0", "end-1c")
        if current:
            if hasattr(inner, "tag_add"):
                inner.tag_add("sel", "1.0", "end-1c")
            else:
                inner.select_range(0, "end")
            self.x.key("BackSpace")
            yield 0.1
        self.x.type(text)
        yield 0.2

    def click_row(self, listbox_or_tree, index_or_iid):
        widget = listbox_or_tree
        widget.update()
        if hasattr(widget, "identify_region"):
            box = widget.bbox(str(index_or_iid))
        else:
            widget.see(index_or_iid)
            box = widget.bbox(index_or_iid)
        self.click(widget, box[0] + 20, box[1] + box[3] // 2)

    def wait(self, predicate, what, timeout=30):
        deadline = time.monotonic() + timeout
        while True:
            try:
                value = predicate()
            except Exception:
                value = None
            if value:
                return value
            if time.monotonic() > deadline:
                raise AssertionError(f"{self.name}: tempo esgotado em {what}")
            yield 0.05

    # -- sincronização entre processos ----------------------------------------
    def signal(self, mark):
        (self.work / f"marca-{mark}").touch()

    def marked(self, mark):
        yield from self.wait(lambda: (self.work / f"marca-{mark}").exists(), f"marca {mark}", 60)

    def passed(self, text):
        print(f"[{self.name}] OK {text}", flush=True)

    # -- ações -----------------------------------------------------------------
    def login(self, user, pin):
        w = self.window
        yield from self.wait(lambda: w.login_view is not None
                             and w._connection_state[0] == "connected", "tela de login")
        panel = w.login_view
        yield from self.enter(panel.user_field, user)
        yield from self.enter(panel.password_field, pin)
        self.x.key("Return")
        yield from self.wait(lambda: w.authenticated, "painel")

    def module(self, name):
        self.click(self.window.buttons[name])
        view = yield from self.wait(lambda: self.window.catalog_views.get(name), name)
        yield from self.idle(view)
        return view

    def idle(self, view):
        yield 0.2
        yield from self.wait(
            lambda: not view.loading and not view.busy and not view.fetching
            and view.revision is not None, "tela ociosa")

    def edit(self, view, record_id):
        self.click_row(view.table, record_id)
        yield 0.2
        self.click(view.edit_button)
        yield from self.wait(lambda: view.selected == record_id and not view.fetching
                             and view.editor.winfo_viewable(), "detalhe")
        yield 0.3

    def press(self, title, text):
        dialog = yield from self.wait(lambda: self.dialog(title), f"diálogo {title}")
        button = yield from self.wait(lambda: self.button(text, dialog), f"botão {text}")
        yield 0.2
        self.click(button)
        yield from self.wait(lambda: not dialog.winfo_exists(), "diálogo fechado")

    def run(self, scenario):
        failure = []

        def advance():
            try:
                delay = next(scenario)
            except StopIteration:
                self.window.destroy()
            except BaseException as exc:  # relata e encerra o processo
                failure.append(exc)
                self.window.destroy()
            else:
                self.window.after(int(delay * 1000) or 1, advance)

        self.window.after(300, advance)
        self.window.mainloop()
        if failure:
            raise failure[0]


def query(work, sql):
    with sqlite3.connect(work / "dados" / "controle.db") as db:
        return db.execute(sql).fetchall()


def client_a(c, work):
    yield from c.login("primeira", PIN)
    view = yield from c.module("Atestados")
    c.click(view.new_record_button)
    yield from c.wait(lambda: view.editor.winfo_viewable(), "formulário")
    yield 0.4
    yield from c.enter(view.employee_search, "pessoa ficticia 01")
    c.click_row(view.result_box, 0)
    yield 0.3
    yield from c.enter(view.start, "01/12/2026")
    yield from c.enter(view.value, "3")
    c.click(view.save_button)
    c.click(view.save_button)  # clique repetido
    yield from c.press("Cadastro salvo", "Encerrar cadastros")
    yield from c.idle(view)
    assert query(work, "SELECT count(*) FROM atestados") == [(2,)]
    record = query(work, "SELECT max(id) FROM atestados")[0][0]
    (work / "registro").write_text(str(record))
    c.passed("cadastro com mouse e teclado; clique repetido não duplicou")
    c.signal("criado")

    yield from c.marked("b-abriu")
    yield from c.edit(view, record)
    yield from c.enter(view.notes, "alteracao da primeira")
    c.click(view.save_button)
    yield from c.press("Alterações salvas", "Concluir edição")
    c.signal("a-salvou")
    c.passed("primeira gravação da edição concorrente")

    yield from c.marked("b-conflito")
    yield from c.edit(view, record)
    c.click(view.attachment_button)
    dialog = yield from c.wait(lambda: view.attachment_dialog, "anexos")
    yield 0.5
    source = work / "laudo-ficticio.pdf"
    source.write_bytes(PDF)
    dialog.add_files([source])  # substitui apenas o seletor de arquivos do sistema
    yield from c.wait(lambda: len(dialog.items) == 1 and not dialog.busy, "envio")
    yield 0.3
    c.click(c.button("Fechar", dialog))
    yield 0.3
    c.click(c.button("Voltar à lista", view.editor))
    c.signal("a-anexou")
    c.passed("anexo enviado")

    yield from c.marked("b-cat")
    yield from c.edit(view, record)
    c.click(view.delete_button)
    yield from c.press("Excluir atestado", "Excluir")
    yield from c.wait(lambda: not view.busy and "CAT" in view.form_status.cget("text"), "recusa")
    assert query(work, "SELECT count(*) FROM atestados") == [(2,)]
    c.passed("exclusão com CAT recusada pelo servidor")

    # Queda do servidor: o preenchimento fica e a repetição não duplica.
    c.click(c.button("Voltar à lista", view.editor))
    yield 0.3
    c.click(view.new_record_button)
    yield 0.4
    yield from c.enter(view.employee_search, "pessoa ficticia 03")
    c.click_row(view.result_box, 0)
    yield from c.enter(view.start, "05/12/2026")
    c.signal("derrubar")
    yield from c.marked("derrubado")
    c.click(view.save_button)
    yield from c.wait(lambda: not view.busy and view.unknown, "resultado desconhecido")
    yield 0.6
    alert = c.dialog("Servidor indisponível")
    if alert:
        alert.destroy()
    assert view.start.get() == "05/12/2026"
    c.signal("religar")
    yield from c.marked("religado")
    yield 1.0
    c.click(view.save_button)
    yield from c.press("Cadastro salvo", "Encerrar cadastros")
    assert query(work, "SELECT count(*) FROM atestados") == [(3,)]
    c.passed("servidor caiu e voltou: dados mantidos, um único registro")
    c.signal("a-fim")


def client_b(c, work):
    yield from c.marked("criado")
    record = int((work / "registro").read_text())
    yield from c.login("segunda", "741852")
    view = yield from c.module("Atestados")
    yield from c.edit(view, record)
    yield from c.enter(view.notes, "alteracao da segunda")
    c.signal("b-abriu")
    yield from c.marked("a-salvou")
    yield 0.5
    # A lista já pode ter avisado a mudança e desabilitado o botão.
    if str(view.save_button.cget("state")) == "normal":
        c.click(view.save_button)
    yield 1.0
    if c.dialog("Conflito de edição"):
        yield from c.press("Conflito de edição", "Manter meus dados")
    assert view.notes.get("1.0", "end-1c") == "alteracao da segunda"
    assert query(work, f"SELECT observacoes FROM atestados WHERE id={record}") == [
        ("ALTERACAO DA PRIMEIRA",)]
    message = view.form_status.cget("text") + view.save_hint.cget("text")
    assert "mudou" in message or "Outra pessoa" in message, message
    c.passed("conflito detectado; texto da segunda usuária preservado")
    c.click(c.button("Voltar à lista", view.editor))
    c.signal("b-conflito")

    yield from c.marked("a-anexou")
    cats = yield from c.module("Controle de CAT")
    c.click(cats.new_record_button)
    yield 0.4
    yield from c.enter(cats.query, "pessoa ficticia 01")
    c.click_row(cats.result_box, 0)
    yield 0.3
    c.click(cats.save_button)
    yield from c.press("Cadastro salvo", "Encerrar cadastros")
    assert query(work, "SELECT count(*) FROM cats") == [(1,)]
    c.passed("CAT criada pela segunda usuária")
    c.signal("b-cat")

    # Sessão expirada com rascunho.
    yield from c.marked("a-fim")
    view = yield from c.module("Atestados")
    view.clear()
    view.drafts.clear()
    yield from c.edit(view, record)
    yield from c.enter(view.notes, "rascunho da segunda")
    with sqlite3.connect(work / "dados" / "controle.db") as db:
        db.execute("UPDATE sessoes SET expira_absoluta_em=1 WHERE usuario_id="
                   "(SELECT id FROM usuarios WHERE login='segunda')")
    yield from c.wait(lambda: not c.window.authenticated, "expiração detectada")
    yield 0.8
    yield from c.login("segunda", "741852")
    yield from c.wait(lambda: c.dialog("Rascunhos recuperados"), "aviso de rascunho")
    c.dialog("Rascunhos recuperados").destroy()
    view = c.window.catalog_views["Atestados"]
    yield from c.idle(view)
    c.click(view.resume_button)
    yield from c.wait(lambda: view.selected == record and view.editor.winfo_viewable(), "retomada")
    assert view.notes.get("1.0", "end-1c") == "rascunho da segunda"
    yield 0.3
    c.click(view.save_button)
    yield from c.press("Alterações salvas", "Concluir edição")
    assert query(work, f"SELECT observacoes FROM atestados WHERE id={record}") == [
        ("RASCUNHO DA SEGUNDA",)]
    c.passed("sessão expirada: rascunho retomado pela mesma usuária e salvo")


def multiuser():
    with tempfile.TemporaryDirectory(prefix="sst-e3-") as directory:
        work = Path(directory)
        certs, port, server = environment(work, 1)
        clients = []
        try:
            clients = [subprocess.Popen(
                [sys.executable, str(Path(__file__).resolve()), "cliente", "--papel", role,
                 "--trabalho", str(work), "--porta", str(port)], cwd=ROOT) for role in "ab"]
            deadline = time.monotonic() + 240
            while any(p.poll() is None for p in clients) and time.monotonic() < deadline:
                if any(p.poll() not in (None, 0) for p in clients):
                    break
                if (work / "marca-derrubar").exists() and not (work / "marca-derrubado").exists():
                    server.terminate()
                    server.wait(10)
                    (work / "marca-derrubado").touch()
                if (work / "marca-religar").exists() and not (work / "marca-religado").exists():
                    server = start_server(work, certs, port)
                    (work / "marca-religado").touch()
                time.sleep(0.05)
            codes = [p.poll() for p in clients]
            log = (work / "servidor.log").read_text()
            leaked = [s for s in (fake_cpf(1), PIN, "741852", "ALTERACAO", "alteracao",
                                  "laudo-ficticio", "Pessoa") if s in log]
            actions = dict(query(work, "SELECT acao,count(*) FROM auditoria GROUP BY acao"))
            print("integridade:", query(work, "PRAGMA integrity_check")[0][0],
                  "| chaves estrangeiras:", query(work, "PRAGMA foreign_key_check"))
            print("auditoria:", actions)
            print("dados sensíveis no log do servidor:", leaked or "nenhum")
            ok = codes == [0, 0] and not leaked
            print("RESULTADO MULTIUSUÁRIO:", "APROVADO" if ok else f"REPROVADO {codes}")
            return 0 if ok else 1
        finally:
            for process in [*clients, server]:
                if process.poll() is None:
                    process.kill()


# -- capturas de tela ----------------------------------------------------------
def screens(c, work, output, size):
    from PIL import ImageGrab

    def shot(name):
        c.window.update()
        ImageGrab.grab().save(output / f"{size[0]}x{size[1]}-{name}.png")

    yield from c.login("primeira", PIN)
    # Simula a janela maximizada acima da barra de tarefas.
    c.window.geometry(f"{size[0]}x{size[1] - 48}+0+0")
    view = yield from c.module("Atestados")
    c.window.geometry(f"{size[0]}x{size[1] - 48}+0+0")
    yield 1.0
    shot("01-atestados-lista")
    c.click(view.new_record_button)
    yield 0.8
    shot("02-atestado-novo")
    c.click(c.button("Voltar à lista", view.editor))
    yield 0.3
    record = view.rows[0]["id"]
    yield from c.edit(view, record)
    yield 0.6
    shot("03-atestado-edicao")
    c.click(view.cid_button)
    yield 1.2
    shot("04-selecao-cid")
    picker = c.dialog("Selecionar CID")
    picker.destroy()
    yield 0.3
    c.click(view.attachment_button)
    dialog = yield from c.wait(lambda: view.attachment_dialog, "anexos")
    for name in ("laudo-ficticio.pdf", "declaracao-ficticia.pdf"):
        (work / name).write_bytes(PDF + name.encode())
    dialog.add_files([work / "laudo-ficticio.pdf", work / "declaracao-ficticia.pdf"])
    yield from c.wait(lambda: len(dialog.items) == 2 and not dialog.busy, "envio")
    yield 0.6
    shot("05-anexos")
    dialog.destroy()
    yield 0.3
    with ApiClient(c.api_config) as other:
        other.login("segunda", "741852")
        data = other.document("atestados", record)
        yield from c.enter(view.notes, "texto em edicao")
        other.update_document("atestados", record, {
            **{k: data[k] for k in ("funcionario_id", "inicio", "termino", "tipo", "motivo",
                                    "afastamento", "minutos", "medico_id", "versao")},
            "observacoes": "alterado por outra pessoa",
            "cids": [x["codigo"] for x in data["cids"]]}, idempotency_key=uuid.uuid4().hex)
        other.create_document("cats", {
            "atestado_id": record, "tipo": "inicial", "status": "emitida", "numero": "2026-0001",
            "data_emissao": "2026-09-01", "observacoes": "ficticia"}, idempotency_key=uuid.uuid4().hex)
    c.click(view.save_button)
    yield from c.wait(lambda: c.dialog("Conflito de edição"), "conflito")
    yield 0.6
    shot("06-conflito")
    c.dialog("Conflito de edição").destroy()
    yield 0.3
    shot("07-conflito-mantido")
    c.click(c.button("Voltar à lista", view.editor))
    yield 0.4
    cats = yield from c.module("Controle de CAT")
    yield 0.8
    shot("08-cat-lista")
    c.click(cats.new_record_button)
    yield 0.8
    shot("09-cat-nova")


def run_client(args):
    work = Path(args.trabalho)
    client = Client(work, args.porta, work / "certs" / "ca.pem", args.papel.upper())
    client.run((client_a if args.papel == "a" else client_b)(client, work))


def capture(output):
    output.mkdir(parents=True, exist_ok=True)
    with tempfile.TemporaryDirectory(prefix="sst-e3-") as directory:
        work = Path(directory)
        certs, port, server = environment(work, 14)
        try:
            client = Client(work, port, certs["ca"], "telas")
            client.api_config = config(port, certs["ca"])
            size = (client.window.winfo_screenwidth(), client.window.winfo_screenheight())
            client.run(screens(client, work, output, size))
            print(f"capturas {size[0]}x{size[1]} em {output}")
        finally:
            server.terminate()


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("modo", choices=["multiusuario", "telas", "cliente"])
    parser.add_argument("--saida", default=None)
    parser.add_argument("--papel")
    parser.add_argument("--trabalho")
    parser.add_argument("--porta", type=int)
    args = parser.parse_args()
    if args.modo == "multiusuario":
        return multiuser()
    if args.modo == "telas":
        return capture(Path(args.saida or "capturas-entrega3"))
    return run_client(args)


if __name__ == "__main__":
    raise SystemExit(main())
