"""Entrega 2.1: rascunhos, fluxo pós-salvamento, menu, barra, diálogos e componentes."""
import tkinter as tk

import pytest

ctk = pytest.importorskip("customtkinter")

from app.client.errors import ServerTimeoutError
from app.theme import COLORS
from app.views import dialogs, icons, main_window
from app.views.ui import ActionButton, SmartTable, style_ttk
from catalog_support import PIN
from dialog_support import install
from synthetic_data import fake_cpf
from test_catalog_ui_v2 import _idle, _open, _query, _seed, _type, other, quiet_dialogs, window  # noqa: F401
from test_client_ui_v2 import _login, _pump, _window_config, cert_set, pytestmark, ui_backend  # noqa: F401

CREATED, EDITED = "Cadastro salvo com sucesso!", "Alterações salvas com sucesso!"
DISCARD = "Alterações não salvas"


def _new(view, name):
    view.open_new()
    _type(view.name, name)


def test_opening_and_closing_without_changes_never_warns(window, other, quiet_dialogs):
    _seed(other)
    view = _open(window, "Unidades")
    for _ in range(2):
        view.open_new()
        view.close_editor()
        view.show_record(view.rows[0]["id"])
        view.close_editor()
    view.clear_progress()
    assert not quiet_dialogs.log and not view.drafts and not window.has_unsaved()
    assert str(view.resume_button.cget("state")) == "disabled"


def test_drafts_are_isolated_by_record_and_module(window, other, quiet_dialogs):
    _seed(other)
    second = other.create_record("unidades", {"nome": "Unidade beta"}, idempotency_key="u2")["id"]
    view = _open(window, "Unidades")
    first = next(r["id"] for r in view.rows if r["id"] != second)
    _new(view, "Rascunho novo")
    view.close_editor()
    view.show_record(first)
    assert view.name.get() == "UNIDADE ALFA"
    _type(view.name, "Alfa alterada")
    view.show_record(second)
    assert view.name.get() == "UNIDADE BETA"
    assert str(view.resume_button.cget("state")) == "normal"
    assert view.resume_button.cget("text") == "Retomar formulário (2)"

    cargos = _open(window, "Cargos")
    cargos.open_new()
    assert cargos.name.get() == "" and not cargos.drafts
    cargos.close_editor()
    view = _open(window, "Unidades")
    view.show_record(first)
    assert view.name.get() == "Alfa alterada" and view.selected == first
    view.open_new()
    assert view.name.get() == "Rascunho novo" and view.selected is None
    assert not quiet_dialogs.log and window.has_unsaved()

    quiet_dialogs.answers[DISCARD] = False
    view.clear_progress()
    assert view.name.get() == "Rascunho novo"
    quiet_dialogs.answers[DISCARD] = True
    view.clear_progress()
    assert view.name.get() == "" and None not in view.drafts and first in view.drafts


def test_logout_asks_only_with_drafts_and_next_user_gets_none(window, ui_backend, quiet_dialogs):
    view = _open(window, "Unidades")
    _new(view, "Segredo de rascunho")
    view.close_editor()
    quiet_dialogs.answers[DISCARD] = False
    window.logout()
    window.update()
    assert window.authenticated and view.name.get() == "Segredo de rascunho"
    quiet_dialogs.answers[DISCARD] = True
    window.logout()
    _pump(window, lambda: not window.authenticated and window.login_view is not None)
    assert not window.catalog_views and not view.winfo_exists()
    _login(window)
    fresh = _open(window, "Unidades")
    fresh.open_new()
    assert fresh is not view and fresh.name.get() == "" and not fresh.drafts


def test_continue_or_finish_after_create_and_edit(window, ui_backend, quiet_dialogs):
    view = _open(window, "Unidades")
    quiet_dialogs.answers[CREATED] = "again"
    _new(view, "Primeira")
    view.save()
    _pump(window, lambda: CREATED in quiet_dialogs.titles())
    assert quiet_dialogs.log[-1][2] == ["Encerrar cadastros", "Continuar cadastrando"]
    assert view.name.get() == "" and view.selected is None and view.editor.winfo_viewable()

    quiet_dialogs.answers[CREATED] = "close"
    _type(view.name, "Segunda")
    view.save()
    _pump(window, lambda: not view.busy and not view.editor.winfo_viewable())
    assert _query(ui_backend, "SELECT count(*) FROM unidades") == [(2,)]
    assert len(view.table.get_children()) == 2 and not view.drafts

    record = view.rows[0]["id"]
    quiet_dialogs.answers[EDITED] = "again"
    view.show_record(record)
    _type(view.name, "Primeira editada")
    view.save()
    _pump(window, lambda: EDITED in quiet_dialogs.titles())
    assert view.editor.winfo_viewable() and view.selected == record and view.version == 2
    assert view.name.get() == "PRIMEIRA EDITADA" and not view.is_dirty()

    quiet_dialogs.answers[EDITED] = "close"
    _type(view.name, "Primeira final")
    view.save()
    _pump(window, lambda: not view.busy and not view.editor.winfo_viewable())
    assert _query(ui_backend, "SELECT count(*) FROM unidades") == [(2,)]


def test_unknown_result_is_a_pending_draft_not_a_new_intent(window, ui_backend, monkeypatch,
                                                            quiet_dialogs):
    view = _open(window, "Unidades")
    keys, real = [], window.api.create_record

    def lost(*args, **kwargs):
        keys.append(kwargs["idempotency_key"])
        result = real(*args, **kwargs)
        if len(keys) == 1:
            raise ServerTimeoutError("Resposta perdida")
        return result

    monkeypatch.setattr(window.api, "create_record", lost)
    _new(view, "Incerta")
    view.save()
    _pump(window, lambda: "Resultado desconhecido" in quiet_dialogs.titles())
    assert view.unknown and view.name.get() == "Incerta" and CREATED not in quiet_dialogs.titles()
    view.close_editor()
    view.open_new()
    assert view.name.get() == "Incerta"

    # Alterar o conteúdo exige confirmação explícita antes de virar outra operação.
    _type(view.name, "Incerta mudada")
    quiet_dialogs.answers["Envio anterior sem resposta"] = False
    view.save()
    assert not view.busy and len(keys) == 1
    _type(view.name, "Incerta")
    view.save()
    _pump(window, lambda: CREATED in quiet_dialogs.titles())
    assert keys[0] == keys[1] and not view.unknown
    assert _query(ui_backend, "SELECT count(*) FROM unidades") == [(1,)]


def test_sidebar_keeps_module_and_form_without_requests(window, monkeypatch, quiet_dialogs):
    view = _open(window, "Funcionários")
    _new(view, "Em preenchimento")
    view.close_editor()
    window.update()
    wide, content = window.sidebar.winfo_width(), window.content.winfo_width()
    calls = []
    monkeypatch.setattr(window.api, "_send", lambda *a, **k: calls.append(a))
    window._health_after_id and window.after_cancel(window._health_after_id)
    window._cancel_revision()
    window.toggle_sidebar()
    window.update()
    assert window.sidebar.winfo_width() < wide / 3 and window.content.winfo_width() > content
    for name, button in window.buttons.items():
        assert button.cget("text") == "" and button.tooltip.enabled and button.tooltip.text == name
    assert window.buttons["Funcionários"].cget("bg") == COLORS["accent"]
    assert window._active_module == "Funcionários" and view.name.get() == "Em preenchimento"
    window.toggle_sidebar()
    window.update()
    assert window.sidebar.winfo_width() == wide and not calls
    assert window.buttons["Unidades"].cget("text").strip() == "Unidades"


@pytest.mark.parametrize("expanded", [True, False])
def test_navigation_works_in_both_menu_states(window, quiet_dialogs, expanded):
    if not expanded:
        window.toggle_sidebar()
    for name in ("Unidades", "Cargos", "Médicos", "Funcionários"):
        window.buttons[name].invoke()
        assert window._active_module == name
        _idle(window, window.catalog_views[name])


def test_top_bar_and_fullscreen(window, quiet_dialogs):
    assert window.user_label.cget("text") == "OPERADORA TESTE"
    assert window.logout_button.kind == "danger"
    assert window.logout_button.cget("bg") == COLORS["danger"]
    assert not hasattr(window, "account_button") and not hasattr(window, "menu_toggle")
    assert "Servidor conectado" in window.connection_label.cget("text")
    assert window.header_notice.winfo_manager() == "grid"
    window.toggle_fullscreen()
    assert window.fullscreen and window.fullscreen_toggle.cget("text") == "Sair da tela cheia"
    window.exit_fullscreen()
    assert not window.fullscreen


@pytest.mark.parametrize("size", ["1024x600", "1280x720", "1366x768", "1600x900"])
def test_screens_fit_the_window(window, other, quiet_dialogs, size):
    _seed(other)
    width, height = map(int, size.split("x"))
    window.geometry(size)
    for name in ("Usuários", "Funcionários", "Unidades", "Médicos"):
        window.request_navigation(name)
        view = window.users_view if name == "Usuários" else window.catalog_views[name]
        _pump(window, lambda: view.winfo_height() > 1 and view.winfo_width() > 1)
        window.update()
        right, bottom = window.winfo_rootx() + width, window.winfo_rooty() + height
        table = view.table if name == "Usuários" else view.table_view
        for widget in (table, window.logout_button,
                       view.new_button if name == "Usuários" else view.new_record_button,
                       view.refresh_button, view.status_label if name == "Usuários" else view.status):
            assert widget.winfo_rootx() + widget.winfo_width() <= right, (name, widget)
            assert widget.winfo_rooty() + widget.winfo_height() <= bottom, (name, widget)
        assert table.winfo_height() >= 150, name


def test_form_modals_are_sized_to_content(window, other, quiet_dialogs):
    _seed(other)
    heights = {}
    for name in ("Unidades", "Funcionários"):
        view = _open(window, name)
        view.open_new()
        window.update()
        editor = view.editor
        heights[name] = editor.winfo_height()
        assert editor.winfo_height() < 480
        assert view.save_button.winfo_rooty() + view.save_button.winfo_height() <= (
            editor.winfo_rooty() + editor.winfo_height())
        view.close_editor()
    assert heights["Unidades"] < heights["Funcionários"]


def test_dialog_close_and_escape_never_confirm():
    root = tk.Tk()
    try:
        results = []
        for action in ("escape", "close"):
            def act(action=action):
                top = next(w for w in root.winfo_children() if isinstance(w, tk.Toplevel))
                if action == "escape":
                    top.focus_force()
                    top.event_generate("<Escape>")
                else:
                    root.tk.call(top.protocol("WM_DELETE_WINDOW"))
            root.after(150, act)
            results.append(dialogs.confirm(root, "Excluir", "Excluir?", danger=True))
        assert results == [False, False]
    finally:
        root.destroy()


def test_components_icons_buttons_and_table():
    root = tk.Tk()
    try:
        style_ttk(root)
        for name in icons.SHAPES:
            assert icons.render(name, "#000000", 18).getbbox(), name
        button = ActionButton(root, "Salvar", icon="save")
        assert button.cget("text") == "Salvar" and button.cget("bg") == COLORS["primary"]
        button.loading("Salvando...")
        assert str(button.cget("state")) == "disabled" and button.cget("text") == "Salvando..."
        button.loading(None)
        assert str(button.cget("state")) == "normal" and button.cget("text") == "Salvar"
        table = SmartTable(root, [("a", "A", 100, 1), ("b", "B", 100, 0)], empty="Vazio")
        table.pack(fill="both", expand=True)
        root.geometry("500x300")
        root.update()
        assert table.empty.winfo_manager() == "place"
        table.populate([(1, ("um", "x")), (2, ("dois", "y"))], {2: "muted"})
        root.update()
        assert table.empty.winfo_manager() == ""
        assert table.tree.item("1", "tags") == ("even",)
        assert table.tree.item("2", "tags") == ("odd", "muted")
        assert table.tree.column("a", "width") > table.tree.column("b", "width")
        table.tree.selection_set("2")
        table.populate([(2, ("dois", "y"))])
        assert table.tree.selection() == ("2",)
    finally:
        root.destroy()


def test_unit_conflicts_are_reported_and_preserved(window, ui_backend, other, quiet_dialogs):
    from app.database.connection import connect
    other.create_record("unidades", {"nome": "A / B"}, idempotency_key="ab")
    with connect(ui_backend.settings.database_path) as db:
        db.execute("INSERT INTO unidades(id,nome,ativo) VALUES (90,'A/B',1)")
    view = _open(window, "Unidades")
    assert "nomes equivalentes" in view.status.cget("text")
    assert all("attention" in view.table.item(i, "tags") for i in view.table.get_children())
    assert _query(ui_backend, "SELECT count(*) FROM unidades") == [(2,)]
