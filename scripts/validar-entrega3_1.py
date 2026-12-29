"""Validação da Entrega 3.1 com backend e clientes em processos separados.

    xvfb-run -a -s "-screen 0 1600x900x24" .venv/bin/python scripts/validar-entrega3_1.py multiusuario --cid ZIP
    xvfb-run -a -s "-screen 0 1366x768x24" .venv/bin/python scripts/validar-entrega3_1.py telas --cid ZIP --saida DIR

Somente Linux/X11 e dados fictícios em diretório temporário. Cliques, arrastos e teclas são
eventos reais do servidor X (XTEST). O seletor de arquivos do sistema não é automatizado.
`--cid` é o CID10CSV.zip (tabela pública), lido sem alteração.
"""
from __future__ import annotations

import argparse
import importlib.util
import os
import sqlite3
import subprocess
import sys
import tempfile
import time
import uuid
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
spec = importlib.util.spec_from_file_location("base_e3", ROOT / "scripts" / "validar-entrega3.py")
base = importlib.util.module_from_spec(spec)
spec.loader.exec_module(base)

from app.client.http import ApiClient
from app.database.connection import connect
from synthetic_data import fake_cpf

PIN, PDF, query = base.PIN, base.PDF, base.query
os.environ["SST_CID_IMPORT_ENABLED"] = "1"  # herdado pelo servidor de validação


class Client(base.Client):
    def __init__(self, work, port, ca, name):
        super().__init__(work, port, ca, name)
        self.api_config = base.config(port, ca)

    # -- mouse real -------------------------------------------------------------
    def drag(self, widget, start, end, y):
        widget.winfo_toplevel().lift()
        widget.update()
        x_root, y_root = widget.winfo_rootx(), widget.winfo_rooty() + y
        x, t = self.x, self.x.t
        t.XTestFakeMotionEvent(x.display, -1, x_root + start, y_root, 0)
        t.XTestFakeButtonEvent(x.display, 1, 1, 0)
        x.x.XFlush(x.display)
        yield 0.15
        for step in range(1, 11):
            t.XTestFakeMotionEvent(x.display, -1, x_root + start + (end - start) * step // 10,
                                   y_root, 0)
            x.x.XFlush(x.display)
            yield 0.03
        t.XTestFakeButtonEvent(x.display, 1, 0, 0)
        x.x.XFlush(x.display)
        yield 0.3

    def double_click_row(self, tree, iid):
        self.click_row(tree, iid)
        yield 0.05
        self.click_row(tree, iid)
        yield 0.3

    # -- utilidades -------------------------------------------------------------
    def close_dialog(self, title, timeout=60):
        dialog = yield from self.wait(lambda: self.dialog(title), f"diálogo {title}", timeout)
        yield 0.2
        dialog.destroy()
        yield 0.2

    def idle(self, view):
        if not hasattr(view, "loading"):  # Configurações
            yield from self.wait(lambda: view.cid.status_data is not None, "Configurações")
            return
        yield from super().idle(view)

    def new(self, view):
        self.click(view.new_record_button)
        yield from self.wait(lambda: view.editor.winfo_viewable(), "formulário")
        yield 0.4

    def back(self, view):
        self.click(self.button("Voltar à lista", view.editor))
        yield 0.4

    def select_employee(self, view, text, *, keyboard=False):
        self.click(view.employee_button)
        selector = yield from self.wait(
            lambda: getattr(view, "selector", None) if view.selector.winfo_viewable() else None,
            "seletor de funcionário")
        yield 0.4
        yield from self.enter(selector.query, text)
        yield from self.wait(lambda: len(selector.table.get_children()) == 1, "um resultado")
        if keyboard:
            self.x.key("Return")
            yield 0.3
        else:
            yield from self.double_click_row(selector.table, selector.table.get_children()[0])
        yield from self.wait(lambda: not selector.winfo_exists() and view.employee_id, "escolhido")

    def select_target(self, view, text):
        self.click(view.target_button)
        selector = yield from self.wait(
            lambda: getattr(view, "selector", None) if view.selector.winfo_viewable() else None,
            "seletor de atestado")
        yield 0.4
        yield from self.enter(selector.query, text)
        yield from self.wait(lambda: len(selector.table.get_children()) == 1, "um resultado")
        yield from self.double_click_row(selector.table, selector.table.get_children()[0])
        yield from self.wait(lambda: not selector.winfo_exists(), "escolhido")

    def heading_boxes(self, tree):
        tree.update()
        first = tree.get_children()[0]
        shown = [str(c) for c in tree["displaycolumns"]]
        return shown, {k: tree.bbox(first, k) for k in shown}

    def logout_and_login(self, user, pin):
        self.click(self.window.logout_button)
        yield from self.wait(lambda: not self.window.authenticated and self.window.login_view,
                             "saída")
        yield 0.5
        yield from self.login(user, pin)


def cell(tree, iid, column):
    return str(tree.item(str(iid), "values")[[str(c) for c in tree["columns"]].index(column)])


def shown(tree):
    return [str(c) for c in tree["displaycolumns"]]


def client_a(c, work, cid_file):
    yield from c.login("primeira", PIN)
    # 1. CID pelo fluxo autorizado
    settings = yield from c.module("Configurações")
    section = settings.cid
    yield from c.wait(lambda: str(section.choose_button.cget("state")) == "normal", "liberado")
    section.set_file(cid_file)  # substitui apenas o seletor de arquivos do sistema
    yield 0.4
    c.click(section.preview_button)
    yield from c.wait(lambda: section.signature, "prévia", 90)
    assert query(work, "SELECT count(*) FROM cid_catalogo WHERE origem='importado'") == [(0,)]
    yield 0.5
    c.click(section.apply_button)
    yield from c.press("Confirmar importação do CID", "Importar")
    yield from c.close_dialog("Importação do CID concluída", 120)
    total = query(work, "SELECT count(*) FROM cid_catalogo WHERE origem='importado'")[0][0]
    assert total > 10000
    c.passed(f"CID importado pela tela após prévia ({total} códigos oficiais)")
    c.signal("cid")

    # 3 e 5. atestado sem anexo, funcionário pelo modal (duplo clique)
    yield from c.marked("b-consultou")
    view = yield from c.module("Atestados")
    yield from c.new(view)
    yield from c.select_employee(view, "pessoa ficticia 01")
    yield from c.enter(view.start, "01/12/2026")
    yield from c.enter(view.value, "3")
    c.click(view.save_button)
    c.click(view.save_button)
    yield from c.press("Cadastro salvo", "Encerrar cadastros")
    yield from c.idle(view)
    assert query(work, "SELECT count(*) FROM atestados") == [(2,)]
    assert query(work, "SELECT count(*) FROM anexos") == [(0,)]
    c.passed("modal com duplo clique; atestado sem anexo; clique repetido não duplicou")

    # 4. atestado com vários anexos (modal por Enter)
    yield from c.new(view)
    yield from c.select_employee(view, "pessoa ficticia 03", keyboard=True)
    yield from c.enter(view.start, "05/12/2026")
    yield from c.enter(view.notes, "origem do documento")
    files = [work / "laudo-ficticio.pdf", work / "declaracao-ficticia.pdf"]
    for path in files:
        path.write_bytes(PDF + path.name.encode())
    view.panel.add_files(files)
    yield 0.4
    assert query(work, "SELECT count(*) FROM anexos") == [(0,)]
    c.click(view.save_button)
    yield from c.press("Cadastro salvo", "Encerrar cadastros")
    yield from c.idle(view)
    record = query(work, "SELECT max(id) FROM atestados")[0][0]
    (work / "registro").write_text(str(record))
    assert query(work, "SELECT count(*) FROM anexos") == [(2,)]
    c.passed("modal por teclado; atestado e dois anexos em um único Salvar")
    c.signal("atestado")

    # 10, 8. situação da CAT e observação complementar vistas pelo outro cliente
    yield from c.marked("cat")
    yield from c.wait(lambda: cell(view.table, record, "cat") == "▲ Pendente", "situação")
    c.passed("situação Pendente chegou à lista do outro cliente")
    yield from c.edit(view, record)
    yield from c.wait(lambda: "COMPLEMENTO DA CAT" in view.cat_notes.get("1.0", "end"), "obs")
    assert view.notes.get("1.0", "end-1c") == "ORIGEM DO DOCUMENTO"
    c.passed("observação de origem e complementar visíveis no atestado")
    yield from c.back(view)

    # 11 e 12. personalização: arrastar, redimensionar, ocultar, redefinir
    tree, table = view.table, view.table_view
    original = shown(tree)
    order, boxes = c.heading_boxes(tree)
    y = max(3, boxes[order[0]][1] // 2)
    yield from c.drag(tree, boxes[order[0]][0] + boxes[order[0]][2] // 2,
                      boxes[order[1]][0] + boxes[order[1]][2] // 2, y)
    assert shown(tree)[:2] == [order[1], order[0]], shown(tree)[:3]
    c.passed("coluna movida arrastando o cabeçalho com o mouse")
    order, boxes = c.heading_boxes(tree)
    key = order[0]
    edge, width = boxes[key][0] + boxes[key][2], int(tree.column(key, "width"))
    yield from c.drag(tree, edge, edge + 80, y)
    assert int(tree.column(key, "width")) > width and shown(tree) == order
    c.passed("largura alterada arrastando a borda")
    c.click(table.columns_button)
    dialog = yield from c.wait(lambda: table.columns_dialog, "colunas")
    yield 0.5
    c.click(dialog.checks["cpf"], dx=14)
    yield from c.wait(lambda: "cpf" not in shown(tree), "coluna oculta")
    c.signal("personalizou")
    yield from c.marked("b-padrao")
    dialog = table.columns_dialog
    c.click(dialog.reset_button)
    yield from c.wait(lambda: shown(tree) == original, "redefinidas")
    c.passed("colunas ocultas e redefinidas pelo diálogo")
    c.click(dialog.close_button)
    yield 0.3
    table.set_column_visible("cpf", False)

    # 13. saída explícita restaura o padrão
    yield from c.logout_and_login("primeira", PIN)
    view = yield from c.module("Atestados")
    assert shown(view.table) == original
    c.passed("saída e novo login: tabelas no padrão")
    c.signal("a-relogou")  # as duas janelas dividem um único teclado

    # 14. conflito
    yield from c.marked("b-abriu")
    yield from c.edit(view, record)
    yield from c.enter(view.notes, "alteracao da primeira")
    c.click(view.save_button)
    yield from c.press("Alterações salvas", "Concluir edição")
    c.signal("a-salvou")

    # 15. queda do servidor durante o envio de documento
    yield from c.marked("b-conflito")
    yield from c.edit(view, record)
    extra = work / "complemento-ficticio.pdf"
    extra.write_bytes(PDF + b"extra")
    view.panel.add_files([extra])
    c.signal("derrubar")
    yield from c.marked("derrubado")
    c.click(view.save_button)
    yield from c.wait(lambda: not view.busy and c.dialog("Salvamento parcial"), "parcial", 60)
    yield from c.close_dialog("Salvamento parcial")
    assert len(view.panel.pending) == 1
    c.signal("religar")
    yield from c.marked("religado")
    yield 1.5
    c.click(view.save_button)
    yield from c.wait(lambda: not view.busy and not view.panel.pending, "reenvio", 60)
    assert query(work, "SELECT count(*) FROM anexos") == [(3,)]
    c.passed("servidor caiu no envio: pendência mantida e reenvio sem duplicar")
    c.signal("a-fim")


def client_b(c, work, cid_file):
    yield from c.marked("cid")
    yield from c.login("segunda", "741852")
    # 2. consulta do catálogo pelo segundo cliente
    settings = yield from c.module("Configurações")
    section = settings.cid
    assert int(section.values["importados"].cget("text")) > 10000
    c.click(section.consult_button)
    dialog = yield from c.wait(lambda: section.cid_dialog, "dicionário")
    yield 0.8
    yield from c.enter(dialog.query, "colera")
    yield from c.wait(lambda: any("COLERA" in cell(dialog.table.tree, i, "descricao")
                                  for i in dialog.table.tree.get_children()[:5]), "pesquisa")
    dialog.close()
    c.passed("segunda estação consultou o catálogo importado")
    atestados = yield from c.module("Atestados")
    default = shown(atestados.table)
    c.signal("b-consultou")

    # 6, 7 e 9. CAT pelo seletor, observação automática, documentos compartilhados
    yield from c.marked("atestado")
    record = int((work / "registro").read_text())
    cats = yield from c.module("Controle de CAT")
    yield from c.new(cats)
    yield from c.select_target(cats, "pessoa ficticia 03")
    yield from c.wait(lambda: "ORIGEM DO DOCUMENTO" in cats.origin_notes.get("1.0", "end"), "obs")
    yield from c.wait(lambda: len(cats.panel.shared) == 2, "documentos do atestado")
    yield from c.enter(cats.notes, "complemento da cat")
    c.click(cats.save_button)
    yield from c.press("Cadastro salvo", "Encerrar cadastros")
    assert query(work, "SELECT count(*) FROM cats") == [(1,)]
    assert query(work, "SELECT count(*) FROM cat_anexos") == [(0,)]
    c.passed("CAT pelo seletor com observação automática e 2 documentos sem cópia")
    c.signal("cat")

    yield from c.marked("personalizou")
    view = yield from c.module("Atestados")
    assert shown(view.table) == default, shown(view.table)
    c.passed("preferências da primeira estação não afetaram a segunda")
    c.signal("b-padrao")

    yield from c.marked("a-relogou")
    yield from c.edit(view, record)
    yield from c.enter(view.notes, "alteracao da segunda")
    c.signal("b-abriu")
    yield from c.marked("a-salvou")
    yield 0.8
    if str(view.save_button.cget("state")) == "normal":
        c.click(view.save_button)
    yield 1.2
    if c.dialog("Conflito de edição"):
        yield from c.press("Conflito de edição", "Manter meus dados")
    assert view.notes.get("1.0", "end-1c") == "alteracao da segunda"
    assert query(work, f"SELECT observacoes FROM atestados WHERE id={record}") == [
        ("ALTERACAO DA PRIMEIRA",)]
    c.passed("conflito entre estações: texto da segunda preservado, nada sobrescrito")
    yield from c.back(view)
    c.signal("b-conflito")
    yield from c.marked("a-fim")


def multiuser(cid_file):
    with tempfile.TemporaryDirectory(prefix="sst-e31-") as directory:
        work = Path(directory)
        certs, port, server = base.environment(work, 1)
        clients = []
        try:
            clients = [subprocess.Popen(
                [sys.executable, str(Path(__file__).resolve()), "cliente", "--papel", role,
                 "--trabalho", str(work), "--porta", str(port), "--cid", str(cid_file)],
                cwd=ROOT) for role in "ab"]
            deadline = time.monotonic() + 420
            while any(p.poll() is None for p in clients) and time.monotonic() < deadline:
                if any(p.poll() not in (None, 0) for p in clients):
                    break
                if (work / "marca-derrubar").exists() and not (work / "marca-derrubado").exists():
                    server.terminate()
                    server.wait(10)
                    (work / "marca-derrubado").touch()
                if (work / "marca-religar").exists() and not (work / "marca-religado").exists():
                    server = base.start_server(work, certs, port)
                    (work / "marca-religado").touch()
                time.sleep(0.05)
            codes = [p.poll() for p in clients]
            log = (work / "servidor.log").read_text()
            leaked = [s for s in (fake_cpf(1), PIN, "741852", "ALTERACAO", "alteracao",
                                  "ficticio.pdf", "Pessoa", "COMPLEMENTO", "colera") if s in log]
            print("integridade:", query(work, "PRAGMA integrity_check")[0][0],
                  "| chaves estrangeiras:", query(work, "PRAGMA foreign_key_check"))
            print("auditoria:", dict(query(
                work, "SELECT acao,count(*) FROM auditoria GROUP BY acao")))
            print("dados sensíveis no log do servidor:", leaked or "nenhum")
            ok = codes == [0, 0] and not leaked
            print("RESULTADO MULTIUSUÁRIO:", "APROVADO" if ok else f"REPROVADO {codes}")
            return 0 if ok else 1
        finally:
            for process in [*clients, server]:
                if process.poll() is None:
                    process.kill()


# -- capturas de tela ----------------------------------------------------------
def screens(c, work, output, size, cid_file):
    from PIL import ImageGrab

    def shot(name):
        c.window.update()
        target = output / f"{size[0]}x{size[1]}-{name}.png"
        if target.exists():
            raise SystemExit(f"{target} já existe; use outro diretório em --saida.")
        ImageGrab.grab().save(target)
        print(f"captura {target.name}", flush=True)

    def maximize():
        c.window.geometry(f"{size[0]}x{size[1] - 48}+0+0")  # acima da barra de tarefas

    yield from c.login("primeira", PIN)
    maximize()
    settings = yield from c.module("Configurações")
    maximize()
    section = settings.cid
    yield 1.0
    shot("01-configuracoes-cid")
    section.set_file(cid_file)
    c.click(section.preview_button)
    yield 0.05
    shot("02-cid-analisando")
    yield from c.wait(lambda: section.signature, "prévia", 90)
    yield 0.8
    shot("03-cid-previa")
    c.click(section.apply_button)
    yield from c.wait(lambda: c.dialog("Confirmar importação do CID"), "confirmação")
    yield 0.6
    shot("04-cid-confirmacao")
    yield from c.press("Confirmar importação do CID", "Importar")
    yield from c.wait(lambda: c.dialog("Importação do CID concluída"), "fim", 120)
    yield 0.6
    shot("05-cid-concluido")
    yield from c.close_dialog("Importação do CID concluída")
    yield 0.8
    shot("05b-configuracoes-catalogo-importado")
    c.click(section.consult_button)
    dictionary = yield from c.wait(lambda: section.cid_dialog, "dicionário")
    yield from c.wait(lambda: dictionary.table.tree.get_children(), "códigos", 60)
    yield 0.8
    shot("05c-dicionario-cid")
    dictionary.close()
    yield 0.3

    view = yield from c.module("Atestados")
    yield 0.8
    shot("06-atestados-menu-expandido")
    c.window.toggle_sidebar()
    yield 0.8
    shot("07-atestados-menu-recolhido")
    c.window.toggle_sidebar()
    yield 0.5
    yield from c.new(view)
    shot("08-atestado-novo-anexos-vazio")
    view.cid_button.invoke()
    from app.views.cid_picker_v2 import CidPicker
    picker = yield from c.wait(
        lambda: next((w for w in view.winfo_children() if isinstance(w, CidPicker)), None), "CID")
    yield from c.wait(lambda: picker.table.tree.get_children(), "códigos", 60)
    yield 0.8
    shot("08b-selecao-cid")
    picker.destroy()
    yield 0.3
    c.click(view.employee_button)
    yield from c.wait(lambda: view.selector.winfo_viewable(), "seletor")
    yield 1.0
    shot("09-seletor-funcionarios")
    view.selector.destroy()
    yield 0.3
    yield from c.select_employee(view, "pessoa ficticia 01")
    yield from c.enter(view.start, "01/12/2026")
    yield from c.enter(view.value, "3")
    yield from c.enter(view.notes, "observacao ficticia de origem")
    files = [work / "laudo-ficticio.pdf", work / "declaracao-ficticia-de-comparecimento.pdf"]
    for path in files:
        path.write_bytes(PDF + path.name.encode())
    view.panel.add_files(files)
    view.cids = []
    yield 0.8
    shot("10-atestado-pendentes-salvar")
    real = view.api.upload_attachment

    def slow(*args, **kwargs):
        time.sleep(1.5)
        return real(*args, **kwargs)

    view.api.upload_attachment = slow
    c.click(view.save_button)
    yield 0.8
    shot("11-atestado-enviando")
    yield from c.wait(lambda: c.dialog("Cadastro salvo"), "salvo", 60)
    view.api.upload_attachment = real
    yield 0.5
    shot("12-atestado-salvo")
    yield from c.press("Cadastro salvo", "Encerrar cadastros")
    yield from c.idle(view)
    record = query(work, "SELECT max(id) FROM atestados")[0][0]

    cats = yield from c.module("Controle de CAT")
    yield from c.new(cats)
    shot("13-cat-nova")
    c.click(cats.target_button)
    yield from c.wait(lambda: cats.selector.winfo_viewable(), "seletor")
    yield 1.0
    shot("14-seletor-atestados")
    cats.selector.destroy()
    yield 0.3
    yield from c.select_target(cats, "pessoa ficticia 01")
    yield from c.wait(lambda: len(cats.panel.shared) == 2, "compartilhados")
    yield from c.enter(cats.notes, "observacao complementar ficticia")
    yield 0.6
    shot("15-cat-observacoes-compartilhados")
    c.click(cats.save_button)
    yield from c.press("Cadastro salvo", "Encerrar cadastros")
    yield from c.idle(cats)

    view = yield from c.module("Atestados")
    yield 0.8
    shot("16-atestados-coluna-cat")
    yield from c.edit(view, record)
    yield 0.8
    shot("17-atestado-observacoes-e-anexos")
    body = view.editor
    body.scroll_to_end() if hasattr(body, "scroll_to_end") else None
    yield from c.back(view)
    view.filters.fields["CAT"].set("Pendente")
    view.render_rows()
    yield 0.6
    shot("18-filtro-cat-pendente")
    view.filters.reset()
    c.click(view.table_view.columns_button)
    dialog = yield from c.wait(lambda: view.table_view.columns_dialog, "colunas")
    yield 0.8
    shot("19-personalizacao-colunas")
    for key in ("cpf", "cargo", "cid"):
        dialog.checks[key].invoke()
    dialog.close_button.invoke()
    yield 0.6
    shot("20-colunas-ocultas")
    view.table_view.move_column("cat", 1)
    yield 0.6
    shot("21-colunas-reordenadas")
    view.table_view.reset_columns()
    yield 0.4
    tree = view.table
    order, boxes = c.heading_boxes(tree)
    y = max(3, boxes[order[0]][1] // 2)
    edge = boxes[order[0]][0] + boxes[order[0]][2]
    yield from c.drag(tree, edge, edge + 120, y)
    shot("21b-coluna-redimensionada")
    view.table_view.reset_columns()
    yield 0.6
    shot("21c-colunas-redefinidas")

    # Carregamento: resposta lenta na listagem.
    real_list = view.api.list_documents

    def slow_list(*args, **kwargs):
        time.sleep(2)
        return real_list(*args, **kwargs)

    view.api.list_documents = slow_list
    view.refresh_button.invoke()
    yield 0.5
    shot("21d-carregando")
    view.api.list_documents = real_list
    yield from c.idle(view)

    # Erro: servidor indisponível durante a gravação, sem perder o preenchimento.
    yield from c.edit(view, record)
    yield from c.enter(view.notes, "texto em edicao")
    real_update = view.api.update_document
    from app.client.errors import ServerUnavailableError

    def offline(*args, **kwargs):
        raise ServerUnavailableError("Servidor indisponível.")

    view.api.update_document = offline
    c.click(view.save_button)
    yield from c.wait(lambda: c.dialog("Servidor indisponível"), "erro")
    yield 0.6
    shot("22-erro-servidor")
    yield from c.close_dialog("Servidor indisponível")
    view.api.update_document = real_update
    shot("23-erro-mensagem-no-formulario")


def run_client(args):
    work = Path(args.trabalho)
    client = Client(work, args.porta, work / "certs" / "ca.pem", args.papel.upper())
    client.run((client_a if args.papel == "a" else client_b)(client, work, args.cid))


def capture(output, cid_file):
    output.mkdir(parents=True, exist_ok=True)
    with tempfile.TemporaryDirectory(prefix="sst-e31-") as directory:
        work = Path(directory)
        certs, port, server = base.environment(work, 14)
        try:
            client = Client(work, port, certs["ca"], "telas")
            size = (client.window.winfo_screenwidth(), client.window.winfo_screenheight())
            client.run(screens(client, work, output, size, cid_file))
            print(f"capturas {size[0]}x{size[1]} em {output}")
        finally:
            server.terminate()


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("modo", choices=["multiusuario", "telas", "cliente"])
    parser.add_argument("--cid", required=True, type=Path)
    parser.add_argument("--saida", default=None)
    parser.add_argument("--papel")
    parser.add_argument("--trabalho")
    parser.add_argument("--porta", type=int)
    args = parser.parse_args()
    if args.modo == "multiusuario":
        return multiuser(args.cid)
    if args.modo == "telas":
        return capture(Path(args.saida or "capturas-entrega3_1"), args.cid)
    return run_client(args)


if __name__ == "__main__":
    raise SystemExit(main())
