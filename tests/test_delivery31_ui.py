"""Entrega 3.1 na interface: tabelas, seletores, anexos, CAT e Configurações, com eventos reais."""
import subprocess
import sys
import threading
import time
from pathlib import Path

import pytest

ctk = pytest.importorskip("customtkinter")

from app.views import main_window
from app.views.cid_v2 import CidDialog
from app.views.settings_v2 import SettingsView
from catalog_support import PIN
from cid_support import cid_zip
from dialog_support import install
from synthetic_data import fake_cpf
from test_catalog_ui_v2 import _idle, _open, _person, _query, _seed, _type, other, quiet_dialogs, window  # noqa: F401
from test_client_ui_v2 import _login, _pump, cert_set, pytestmark, ui_backend  # noqa: F401
from test_records_ui_v2 import (PDF, PNG, _atestado, _count, _draft_then_expire, _highlight, _new,
                                _people, _pick, _relogin, _select, _state)

ROOT = Path(__file__).resolve().parents[1]


def _shown(tree):
    return [str(c) for c in tree["displaycolumns"]]


def _values(tree, column):
    index = [str(c) for c in tree["columns"]].index(column)
    return [str(tree.item(k, "values")[index]) for k in tree.get_children()]


def _boxes(tree):
    """Posição de cada coluna visível, medida na primeira linha desenhada."""
    tree.update()
    first = tree.get_children()[0]
    return {key: tree.bbox(first, key) for key in _shown(tree)}


def _mouse(tree, start, end, y):
    tree.event_generate("<Motion>", x=start, y=y, when="now")
    tree.event_generate("<ButtonPress-1>", x=start, y=y, when="now")
    for step in range(1, 9):
        x = start + (end - start) * step // 8
        tree.event_generate("<B1-Motion>", x=x, y=y, state=256, when="now")
    tree.event_generate("<ButtonRelease-1>", x=end, y=y, state=256, when="now")
    tree.update()


def _listed(window, ui_backend, other, total=3):
    people = _people(other, total)
    for number, person in enumerate(people, start=1):
        _atestado(other, person, key=f"a{number}")
    view = _open(window, "Atestados")
    _pump(window, lambda: len(view.table.get_children()) == total)
    window.update()
    return view


# -- tabelas ---------------------------------------------------------------
def test_columns_hide_move_reset_and_persist_for_the_session(window, ui_backend, other,
                                                             monkeypatch):
    view = _listed(window, ui_backend, other)
    table, tree = view.table_view, view.table
    original = _shown(tree)
    target = tree.get_children()[1]
    tree.selection_set(target)

    calls = []
    real = window.api._request if hasattr(window.api, "_request") else None
    if real:
        monkeypatch.setattr(window.api, "_request",
                            lambda *a, **k: calls.append(a) or real(*a, **k))
    table.columns_button.invoke()
    dialog = table.columns_dialog
    dialog.checks[original[2]].invoke()
    hidden = [c for c in original if c not in _shown(tree)]
    assert len(hidden) == 1
    moved = _shown(tree)[0]
    dialog.arrows[(moved, 1)].invoke()
    assert _shown(tree)[1] == moved
    assert tree.selection() == (target,) and not calls
    # Não é possível esconder todas as colunas.
    for key in list(_shown(tree))[:-1]:
        dialog.checks[key].invoke()
    last = _shown(tree)
    assert len(last) == 1 and str(dialog.checks[last[0]].cget("state")) == "disabled"
    assert table.set_column_visible(last[0], False) is False
    dialog.reset_button.invoke()
    assert _shown(tree) == original and tree.selection() == (target,)

    dialog.checks[original[2]].invoke()
    dialog.arrows[(original[0], 1)].invoke()
    chosen = _shown(tree)
    dialog.close_button.invoke()
    assert not dialog.winfo_exists()

    view.refresh_button.invoke()
    _idle(window, view)
    _type(view.search, "pessoa 1")
    view.render_rows()
    assert len(tree.get_children()) == 1 and _shown(tree) == chosen
    view.filters.reset()
    _new(window, view)
    view.editor.hide()
    other_view = _open(window, "Funcionários")
    assert _shown(other_view.table) == list(other_view.table["columns"])  # tabela independente
    window.toggle_sidebar()
    window.geometry("1280x720")
    window.set_fullscreen(True)
    window.update()
    window.set_fullscreen(False)
    view = _open(window, "Atestados")
    assert _shown(view.table) == chosen


def test_header_drag_and_separator_resize_with_real_events(window, ui_backend, other):
    view = _listed(window, ui_backend, other)
    table, tree = view.table_view, view.table
    original = _shown(tree)
    boxes = _boxes(tree)
    first, second = original[0], original[1]
    header_y = max(2, boxes[first][1] // 2)
    assert tree.identify_region(boxes[first][0] + 10, header_y) == "heading"

    start = boxes[first][0] + boxes[first][2] // 2
    end = boxes[second][0] + boxes[second][2] // 2
    _mouse(tree, start, end, header_y)
    assert _shown(tree)[:2] == [second, first]

    boxes = _boxes(tree)
    key = _shown(tree)[0]
    edge = boxes[key][0] + boxes[key][2]
    assert tree.identify_region(edge, header_y) == "separator"
    before = int(tree.column(key, "width"))
    order = _shown(tree)
    _mouse(tree, edge, edge + 70, header_y)
    after = int(tree.column(key, "width"))
    assert after > before and _shown(tree) == order  # redimensionar não move
    window.geometry("1280x720")
    window.update()
    view.render_rows()
    window.update()
    assert int(tree.column(key, "width")) == after  # o ajuste automático não sobrescreve

    table.reset_columns()
    assert _shown(tree) == original and int(tree.column(key, "width")) != after


def test_preferences_end_with_the_session_but_drafts_return(window, ui_backend, other,
                                                            quiet_dialogs):
    _draft_then_expire(window, ui_backend, other)
    assert window.table_prefs == {}
    _relogin(window)
    view = _open(window, "Atestados")
    assert _shown(view.table) == list(view.table["columns"]) and view.drafts
    view.table_view.set_column_visible(_shown(view.table)[0], False)
    window.logout_button.invoke()
    _pump(window, lambda: not window.authenticated and window.login_view is not None)
    assert window.table_prefs == {}
    _relogin(window)
    view = _open(window, "Atestados")
    assert _shown(view.table) == list(view.table["columns"])


# -- seletores -------------------------------------------------------------
def test_employee_selector_search_filters_keyboard_double_click_and_cancel(window, ui_backend,
                                                                           other):
    unit, role = _seed(other)
    second = other.create_record("unidades", {"nome": "Unidade beta"}, idempotency_key="u2")["id"]
    ana = _person(other, unit, role, 1, "Ana Ficticia")
    bia = _person(other, second, role, 2, "Bia Ficticia")
    view = _open(window, "Atestados")
    _new(window, view)

    view.employee_button.invoke()
    selector = view.selector
    _pump(window, lambda: len(selector.table.get_children()) == 2)
    assert _state(selector.confirm_button) == "disabled"
    selector.query.insert(0, "bia")
    selector.render()
    assert selector.table.get_children() == (str(bia),)
    _type(selector.query, fake_cpf(1))
    selector.render()
    assert selector.table.get_children() == (str(ana),)
    _type(selector.query, "")
    selector.filters.fields["Unidade"].set("UNIDADE BETA")
    selector.render()
    assert selector.table.get_children() == (str(bia),)
    selector.cancel_button.invoke()
    assert not selector.winfo_exists() and view.employee_id is None

    # Teclado: seta para a lista e Enter.
    view.employee_button.invoke()
    selector = view.selector
    selector.update()
    selector.query.focus_force()
    selector.query.event_generate("<Down>", when="now")
    selector.update()
    selector.table.focus_force()
    selector.table.event_generate("<Return>", when="now")
    window.update()
    assert not selector.winfo_exists() and view.employee_id == ana

    # Escape preserva a seleção anterior.
    view.employee_button.invoke()
    selector = view.selector
    selector.table.selection_set(str(bia))
    selector.focus_force()
    selector.event_generate("<Escape>", when="now")
    window.update()
    assert not selector.winfo_exists() and view.employee_id == ana

    # Duplo clique sobre a célula.
    view.employee_button.invoke()
    selector = view.selector
    window.update()
    box = selector.table.bbox(str(bia), selector.table["displaycolumns"][0]
                              if selector.table["displaycolumns"][0] != "#all"
                              else selector.table["columns"][0])
    x, y = box[0] + 10, box[1] + box[3] // 2
    for stamp in (1000, 1100):
        selector.table.event_generate("<ButtonPress-1>", x=x, y=y, time=stamp, when="now")
        if not selector.winfo_exists():
            break
        selector.table.event_generate("<ButtonRelease-1>", x=x, y=y, time=stamp + 20, when="now")
    window.update()
    assert not selector.winfo_exists() and view.employee_id == bia


def test_selector_with_many_employees_stale_response_and_server_failure(window, ui_backend,
                                                                        other, monkeypatch):
    from app.database.connection import connect
    from app.services.cadastros import save_employee_in

    unit, role = _seed(other)
    with connect(ui_backend.settings.database_path) as db:
        db.execute("BEGIN IMMEDIATE")
        for number in range(1, 361):
            save_employee_in(db, f"Pessoa numero {number:04d}", fake_cpf(number), unit, role)
        db.commit()
    view = _open(window, "Atestados")
    _new(window, view)
    view.employee_button.invoke()
    selector = view.selector
    _pump(window, lambda: len(selector.table.get_children()) == 360, description="lista")
    assert "360 resultado" in selector.count.cget("text")
    for text in ("n", "nu", "numero 03", "numero 0333"):
        _type(selector.query, text)
        selector.query.event_generate("<KeyRelease>", when="now")
    _pump(window, lambda: len(selector.table.get_children()) == 1, description="busca")
    # Resposta que chega depois do fechamento é ignorada.
    selector.cancel_button.invoke()
    release, finished = threading.Event(), threading.Event()
    real = window.api.list_records

    def slow(*args, **kwargs):
        release.wait(5)
        try:
            return real(*args, **kwargs)
        finally:
            finished.set()

    monkeypatch.setattr(window.api, "list_records", slow)
    errors = []
    monkeypatch.setattr(window, "report_callback_exception", lambda *a: errors.append(a))
    view.employee_button.invoke()
    view.selector.cancel_button.invoke()
    release.set()
    _pump(window, finished.is_set, description="resposta atrasada")
    for _ in range(20):
        window.update()
        time.sleep(0.01)
    assert not errors and view.employee_id is None and not view.selector.winfo_exists()


# -- documentos ------------------------------------------------------------
def test_new_atestado_with_several_files_remove_before_save_and_changed_source(
        window, ui_backend, other, quiet_dialogs, tmp_path):
    _people(other)
    view = _open(window, "Atestados")
    _new(window, view)
    _pick(view)
    _type(view.start, "01/09/2026")
    view._changed()
    files = {name: tmp_path / name for name in ("um.pdf", "dois.pdf", "tres.png")}
    files["um.pdf"].write_bytes(PDF)
    files["dois.pdf"].write_bytes(PDF + b"2")
    files["tres.png"].write_bytes(PNG)
    panel = view.panel
    panel.add_files(list(files.values()))
    assert [p["name"] for p in panel.pending] == ["um.pdf", "dois.pdf", "tres.png"]
    assert _count(ui_backend) == 0 and _count(ui_backend, "anexos") == 0
    _highlight(panel, "tres.png")
    panel.buttons["remove"].invoke()
    assert [p["name"] for p in panel.pending] == ["um.pdf", "dois.pdf"]

    files["dois.pdf"].unlink()
    quiet_dialogs.answers["Arquivo alterado no computador"] = False
    view.save_button.invoke()
    window.update()
    assert "Arquivo alterado no computador" in quiet_dialogs.titles()
    message = next(m for t, m, _ in quiet_dialogs.log if t == "Arquivo alterado no computador")
    assert "dois.pdf" in message and _count(ui_backend) == 0
    quiet_dialogs.answers.pop("Arquivo alterado no computador")
    view.save_button.invoke()
    _idle(window, view)
    _pump(window, lambda: len(panel.items) == 2 and not panel.pending, description="envio")
    assert _count(ui_backend) == 1 and _count(ui_backend, "anexos") == 2


def test_draft_keeps_pending_files_and_conflict_does_not_send_them(window, ui_backend, other,
                                                                  quiet_dialogs, tmp_path):
    person, = _people(other)
    record = _atestado(other, person)
    view = _open(window, "Atestados")
    _select(window, view, record)
    (tmp_path / "laudo.pdf").write_bytes(PDF)
    view.panel.add_files([tmp_path / "laudo.pdf"])
    view.editor.hide()
    view.show_record(None)  # trocar de registro guarda o rascunho
    assert view.drafts[record]["attachments"]["pending"]
    view.editor.hide()
    view.table.selection_set(str(record))
    view.update()
    view.edit_button.invoke()
    window.update()
    assert [p["name"] for p in view.panel.pending] == ["laudo.pdf"]

    data = other.document("atestados", record)
    other.update_document("atestados", record, {
        "funcionario_id": person, "inicio": data["inicio"], "termino": data["termino"],
        "tipo": "medico", "motivo": "doenca_comum", "afastamento": True, "minutos": None,
        "observacoes": "do primeiro", "cids": [], "medico_id": None, "versao": 1},
        idempotency_key="primeiro")
    view.notes.delete("1.0", "end")
    view.notes.insert("1.0", "meu texto")
    view.sync_save()
    view.save_button.invoke()
    _pump(window, lambda: not view.busy and (
        "Conflito de edição" in quiet_dialogs.titles() or
        str(view.save_button.cget("state")) == "disabled"), description="conflito")
    assert _count(ui_backend, "anexos") == 0
    assert [p["name"] for p in view.panel.pending] == ["laudo.pdf"]


def test_server_refusal_keeps_previous_files_and_allows_retry(window, ui_backend, other,
                                                              quiet_dialogs, monkeypatch):
    person, = _people(other)
    record = _atestado(other, person)
    other.upload_attachment("atestados", record, "antigo.pdf", PDF, idempotency_key="antigo")
    view = _open(window, "Atestados")
    _select(window, view, record)
    from app.client.errors import ServerUnavailableError

    real, keys = window.api.upload_attachment, []

    def refuse(*args, **kwargs):
        keys.append(kwargs["idempotency_key"])
        if len(keys) == 1:
            raise ServerUnavailableError("Servidor indisponível.")
        return real(*args, **kwargs)

    monkeypatch.setattr(window.api, "upload_attachment", refuse)
    view.panel.enqueue("novo.pdf", PDF + b"novo")
    view.save_button.invoke()
    _idle(window, view)
    _pump(window, lambda: "Salvamento parcial" in quiet_dialogs.titles())
    assert _count(ui_backend, "anexos") == 1 and len(view.panel.pending) == 1
    view.save_button.invoke()
    _idle(window, view)
    _pump(window, lambda: not view.panel.pending and len(view.panel.items) == 2)
    assert {a["nome_original"] for a in view.panel.items} == {"antigo.pdf", "novo.pdf"}


# -- CAT -------------------------------------------------------------------
def test_cat_selector_observations_shared_files_and_status_column(window, ui_backend, other,
                                                                  quiet_dialogs):
    person, = _people(other)
    record = _atestado(other, person, observacoes="observacao de origem")
    other.upload_attachment("atestados", record, "laudo.pdf", PDF, idempotency_key="laudo")
    view = _open(window, "Atestados")
    _pump(window, lambda: _values(view.table, "cat") == ["○ Não vinculada"])

    cats = _open(window, "Controle de CAT")
    _new(window, cats)
    cats.target_button.invoke()
    selector = cats.selector
    _pump(window, lambda: len(selector.table.get_children()) == 1)
    selector.cancel_button.invoke()
    assert _state(cats.save_button) == "disabled"
    _pick(cats)
    _pump(window, lambda: "OBSERVACAO DE ORIGEM" in cats.origin_notes.get("1.0", "end"),
          description="observação automática")
    _pump(window, lambda: len(cats.panel.shared) == 1, description="documento do atestado")
    cats.notes.insert("1.0", "complemento da cat")
    cats.sync_save()
    cats.save_button.invoke()
    _idle(window, cats)
    _pump(window, lambda: cats.selected is not None and not cats.busy)
    cats.panel.enqueue("cat.pdf", PDF + b"cat")
    cats.sync_save()
    cats.save_button.invoke()
    _idle(window, cats)
    _pump(window, lambda: len(cats.panel.items) == 1 and not cats.panel.pending)
    assert _values(cats.panel.table.tree, "arquivo") == ["laudo.pdf", "cat.pdf"]
    assert _count(ui_backend, "anexos") == 1 and _count(ui_backend, "cat_anexos") == 1
    _highlight(cats.panel, "laudo.pdf")
    assert _state(cats.panel.buttons["remove"]) == "disabled"  # o original não sai pela CAT
    _highlight(cats.panel, "cat.pdf")
    assert _state(cats.panel.buttons["remove"]) == "normal"
    cats.editor.hide()

    view = _open(window, "Atestados")
    _pump(window, lambda: _values(view.table, "cat") == ["▲ Pendente"], description="situação")
    assert any(b.iid == str(record) and b.cget("text") == "▲ Pendente"
               for b in view.table_view._badge_labels)
    view.filters.fields["CAT"].set("Pendente")
    view.render_rows()
    assert len(view.table.get_children()) == 1
    view.filters.fields["CAT"].set("Emitida")
    view.render_rows()
    assert not view.table.get_children()
    view.filters.reset()
    _select(window, view, record)
    assert view.notes.get("1.0", "end-1c") == "OBSERVACAO DE ORIGEM"
    assert "COMPLEMENTO DA CAT" in view.cat_notes.get("1.0", "end-1c")
    assert str(view.cat_notes._textbox.cget("state")) == "disabled"  # edição somente na CAT
    view.editor.hide()

    # Outro cliente emite a CAT: a lista acompanha a revisão.
    cat = other.list_documents("cats")["itens"][0]
    other.update_document("cats", cat["id"], {
        "atestado_id": record, "tipo": "inicial", "status": "emitida", "numero": "9",
        "data_emissao": "2026-09-02", "observacoes": "complemento", "versao": cat["versao"]},
        idempotency_key="emitir")
    _pump(window, lambda: _values(view.table, "cat") == ["● Emitida"], description="revisão")


# -- Configurações ---------------------------------------------------------
@pytest.fixture
def import_enabled(ui_backend):
    object.__setattr__(ui_backend.settings, "cid_import_enabled", True)


def _settings(window):
    window.request_navigation("Configurações")
    view = window.catalog_views["Configurações"]
    assert isinstance(view, SettingsView)
    view.show("Catálogo CID-10")  # Entrega 5: o catálogo é uma aba
    section = view.cid
    _pump(window, lambda: section.status_data is not None and view.revision is not None,
          description="situação do CID")
    return view, section


def test_settings_imports_cid_and_second_client_consults(window, ui_backend, other,
                                                         quiet_dialogs, import_enabled,
                                                         tmp_path):
    view, section = _settings(window)
    assert section.values["situacao"].cget("text") == "Vazio"
    assert _state(section.preview_button) == "disabled"
    assert _state(section.apply_button) == "disabled"
    path = tmp_path / "CID10CSV.zip"
    path.write_bytes(cid_zip())
    section.set_file(path)
    _type(section.source, "Fonte ficticia")
    section.preview_button.invoke()
    _pump(window, lambda: section.signature is not None, description="prévia")
    assert "nada foi gravado" in section.message.cget("text")
    assert _query(ui_backend, "SELECT count(*) FROM cid_catalogo") == [(0,)]
    quiet_dialogs.answers["Confirmar importação do CID"] = False
    section.apply_button.invoke()
    window.update()
    assert _query(ui_backend, "SELECT count(*) FROM cid_catalogo") == [(0,)]
    quiet_dialogs.answers.pop("Confirmar importação do CID")
    section.apply_button.invoke()
    section.apply_button.invoke()
    _pump(window, lambda: "Importação do CID concluída" in quiet_dialogs.titles(),
          description="importação")
    _pump(window, lambda: section.values["importados"].cget("text") == "11001")
    assert _query(ui_backend, "SELECT count(*) FROM cid_importacoes") == [(1,)]
    assert other.cid_status()["importados"] == 11001
    section.consult_button.invoke()
    dialog = section.cid_dialog
    assert isinstance(dialog, CidDialog)
    _pump(window, lambda: len(dialog.table.tree.get_children()) == 200, description="consulta")
    dialog.close()

    window.logout_button.invoke()
    _pump(window, lambda: not window.authenticated and window.login_view is not None)
    assert not window.catalog_views and not window.table_prefs
    _relogin(window)
    view, section = _settings(window)
    assert section.data is None and section.signature is None


def test_settings_disabled_server_and_invalid_file(window, ui_backend, quiet_dialogs, tmp_path):
    view, section = _settings(window)
    assert "desativada" in section.message.cget("text")
    assert _state(section.choose_button) == "disabled"
    assert _state(section.consult_button) == "normal"
    object.__setattr__(ui_backend.settings, "cid_import_enabled", True)
    section.refresh_button.invoke()
    _pump(window, lambda: _state(section.choose_button) == "normal")
    path = tmp_path / "ruim.zip"
    path.write_bytes(b"nao e zip")
    section.set_file(path)
    section.preview_button.invoke()
    _pump(window, lambda: not section.busy and "inválido" in section.message.cget("text"),
          description="erro do arquivo")
    assert _state(section.apply_button) == "disabled"


def test_new_client_modules_never_open_the_database():
    code = ("import sys\n"
            "import app.views.settings_v2, app.views.record_selector, app.views.columns_dialog\n"
            "import app.views.attachments_v2, app.views.atestados_v2, app.views.cats_v2\n"
            "print(sorted(m for m in sys.modules if m == 'sqlite3' or "
            "m.startswith(('app.database', 'app.backend'))))\n")
    result = subprocess.run([sys.executable, "-c", code], cwd=ROOT, capture_output=True,
                            text=True, timeout=60)
    assert result.returncode == 0, result.stderr
    assert result.stdout.strip() == "[]"
