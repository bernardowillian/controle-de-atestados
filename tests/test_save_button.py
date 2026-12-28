"""Entrega 2.1.1: estado do botão Salvar. Todo salvamento aqui passa pelo clique no botão."""
import pytest

ctk = pytest.importorskip("customtkinter")

from app.client.errors import ServerTimeoutError, ServerUnavailableError
from catalog_support import PIN  # noqa: F401
from synthetic_data import fake_cpf
from test_catalog_ui_v2 import _idle, _open, _query, _seed, _type, other, quiet_dialogs, window  # noqa: F401
from test_client_ui_v2 import _pump, cert_set, pytestmark, ui_backend  # noqa: F401

CREATED, EDITED = "Cadastro salvo com sucesso!", "Alterações salvas com sucesso!"


def _state(view):
    return str(view.save_button.cget("state"))


def _click(window, view, quiet_dialogs, title):
    """Clica em Salvar e espera a gravação e o diálogo que a segue."""
    assert _state(view) == "normal"
    before = quiet_dialogs.titles().count(title)
    view.save_button.invoke()
    _pump(window, lambda: quiet_dialogs.titles().count(title) > before and not view.busy
          and not view.loading)


def _edit(view, record_id):
    view.table.selection_set(str(record_id))
    view.select()


def _doctors(window, quiet_dialogs, total=7):
    view = _open(window, "Médicos")
    quiet_dialogs.answers[CREATED] = "again"
    view.open_new()
    for number in range(1, total + 1):
        assert _state(view) == "disabled", number
        _type(view.name, f"Medico ficticio {number}")
        _click(window, view, quiet_dialogs, CREATED)
    return view


def _id(view, name):
    return next(r["id"] for r in view.rows if r["nome"] == name)


def test_seven_doctors_in_a_row_then_successive_edits(window, ui_backend, quiet_dialogs):
    view = _doctors(window, quiet_dialogs)
    assert _query(ui_backend, "SELECT count(*) FROM medicos") == [(7,)]
    view.editor.hide()
    quiet_dialogs.answers[EDITED] = "again"
    _edit(view, _id(view, "MEDICO FICTICIO 1"))
    for version, name in enumerate(("Primeira troca", "Segunda troca", "Terceira troca"), 2):
        assert _state(view) == "disabled" and not view.is_dirty()
        _type(view.name, name)
        _click(window, view, quiet_dialogs, EDITED)
        assert view.version == version and view.name.get() == name.upper()
    assert _query(ui_backend, "SELECT count(*) FROM medicos") == [(7,)]


def test_resumed_draft_can_be_saved(window, ui_backend, quiet_dialogs):
    view = _doctors(window, quiet_dialogs, 2)
    view.editor.hide()
    record = _id(view, "MEDICO FICTICIO 1")
    _edit(view, record)
    _type(view.name, "Medico ficticio 1aaa")
    view.close_editor()
    view.open_new()  # outro formulário: a edição vira rascunho
    view.close_editor()
    view.resume_button.invoke()
    assert view.selected == record and view.name.get() == "Medico ficticio 1aaa"
    assert "retomado" in view.form_status.cget("text")
    _click(window, view, quiet_dialogs, EDITED)
    assert view.version == 2


def test_saving_does_not_depend_on_a_deletion(window, ui_backend, quiet_dialogs):
    view = _doctors(window, quiet_dialogs, 3)
    view.editor.hide()
    _edit(view, _id(view, "MEDICO FICTICIO 3"))
    view.delete_button.invoke()
    _pump(window, lambda: not view.busy and not view.loading and not view.editor.winfo_viewable())
    quiet_dialogs.answers[EDITED] = "again"
    _edit(view, _id(view, "MEDICO FICTICIO 1"))
    _type(view.name, "Depois da exclusao")
    _click(window, view, quiet_dialogs, EDITED)
    _edit(view, _id(view, "MEDICO FICTICIO 2"))
    _type(view.name, "Outro registro")
    _click(window, view, quiet_dialogs, EDITED)
    _type(view.name, "Outro registro de novo")
    _click(window, view, quiet_dialogs, EDITED)


@pytest.mark.parametrize("module", ["Unidades", "Cargos", "Médicos", "Funcionários"])
def test_every_catalog_keeps_saving(window, other, quiet_dialogs, module):
    _seed(other)
    view = _open(window, module)
    quiet_dialogs.answers[CREATED] = quiet_dialogs.answers[EDITED] = "again"
    view.open_new()
    for number in (1, 2):
        assert _state(view) == "disabled"
        _type(view.name, f"Novo registro {number}")
        if module == "Funcionários":
            assert _state(view) == "disabled"  # faltam CPF, unidade e cargo
            _type(view.cpf, "111.111")
            view.unit.set(next(iter(view.maps["unidade_id"])))
            view.role.set(next(iter(view.maps["cargo_id"])))
            assert _state(view) == "disabled"  # CPF inválido
            _type(view.cpf, fake_cpf(number))
        _click(window, view, quiet_dialogs, CREATED)
    record = next(r["id"] for r in view.rows if r["nome"] == "NOVO REGISTRO 1")
    view.editor.hide()
    _edit(view, record)
    assert _state(view) == "disabled"
    view.active.toggle()
    assert _state(view) == "normal"
    view.active.toggle()
    assert _state(view) == "disabled"  # voltou ao original
    _type(view.name, "Alterado")
    _click(window, view, quiet_dialogs, EDITED)
    _type(view.name, "Alterado outra vez")
    _click(window, view, quiet_dialogs, EDITED)


def test_drafts_in_two_modules_stay_savable(window, other, quiet_dialogs):
    units = _open(window, "Unidades")
    units.open_new()
    _type(units.name, "Rascunho de unidade")
    units.close_editor()
    roles = _open(window, "Cargos")
    roles.open_new()
    assert _state(roles) == "disabled"
    _type(roles.name, "Rascunho de cargo")
    roles.close_editor()
    for module in ("Unidades", "Cargos"):
        view = _open(window, module)
        view.resume_button.invoke()
        _click(window, view, quiet_dialogs, CREATED)
        view.editor.hide()


@pytest.mark.parametrize("failure", [ServerUnavailableError("fora"), ServerTimeoutError("perdida")])
def test_failure_allows_a_safe_retry_without_duplicates(window, ui_backend, monkeypatch,
                                                        quiet_dialogs, failure):
    view = _open(window, "Médicos")
    keys, real = [], window.api.create_record

    def flaky(*args, **kwargs):
        keys.append(kwargs["idempotency_key"])
        lost = isinstance(failure, ServerTimeoutError)
        result = real(*args, **kwargs) if lost or len(keys) > 1 else None
        if len(keys) == 1:
            raise failure
        return result

    monkeypatch.setattr(window.api, "create_record", flaky)
    view.open_new()
    _type(view.name, "Medico da falha")
    view.save_button.invoke()
    _pump(window, lambda: view.unknown and not view.busy)
    _click(window, view, quiet_dialogs, CREATED)
    assert keys[0] == keys[1]
    assert _query(ui_backend, "SELECT count(*) FROM medicos") == [(1,)]


def test_version_conflict_blocks_until_reload(window, ui_backend, other, quiet_dialogs):
    record = other.create_record("medicos", {"nome": "Medico base"}, idempotency_key="m")["id"]
    view = _open(window, "Médicos")
    _edit(view, record)
    _type(view.name, "Minha edicao")
    other.update_record("medicos", record, {"nome": "Edicao alheia", "versao": 1},
                        idempotency_key="alheia")
    view.save_button.invoke()
    _pump(window, lambda: "Conflito de edição" in quiet_dialogs.titles() and not view.loading)
    assert _state(view) == "disabled" and view.name.get() == "Minha edicao"
    view.reload_button.invoke()
    _pump(window, lambda: not view.loading and view.version == 2)
    assert _state(view) == "disabled"
    _type(view.name, "Minha edicao refeita")
    _click(window, view, quiet_dialogs, EDITED)
    assert view.version == 3


def test_repeated_clicks_record_once(window, ui_backend, monkeypatch, quiet_dialogs):
    view = _open(window, "Médicos")
    calls, real = [], window.api.create_record
    monkeypatch.setattr(window.api, "create_record",
                        lambda *a, **k: calls.append(1) or real(*a, **k))
    view.open_new()
    _type(view.name, "Medico unico")
    for _ in range(5):
        view.save_button.invoke()
    assert _state(view) == "disabled"
    _pump(window, lambda: CREATED in quiet_dialogs.titles() and not view.loading)
    assert calls == [1] and _query(ui_backend, "SELECT count(*) FROM medicos") == [(1,)]


def test_loading_restores_the_state_asked_for_meanwhile():
    """Causa do defeito: estado pedido durante o carregamento era sobrescrito ao terminar."""
    import tkinter as tk
    from app.views.ui import ActionButton
    root = tk.Tk()
    try:
        button = ActionButton(root, "Salvar", icon="save")
        for _ in range(2):
            button.configure(state="disabled")
            button.loading("Salvando...")
            button.configure(state="normal")
            assert str(button.cget("state")) == "disabled" and button.cget("text") == "Salvando..."
            button.loading(None)
            assert str(button.cget("state")) == "normal" and button.cget("text") == "Salvar"
    finally:
        root.destroy()


def test_users_modal_save_state_and_pin_prompt(window, ui_backend, quiet_dialogs):
    window.request_navigation("Usuários")
    view = window.users_view
    _pump(window, lambda: view._users and not view.busy)
    quiet_dialogs.answers[CREATED] = quiet_dialogs.answers[EDITED] = "again"
    modal = view.open_new()
    assert _state(modal) == "disabled"
    _type(modal.nome, "Segunda Pessoa")
    _type(modal.login, "segunda")
    _type(modal.pin, "245731")
    assert _state(modal) == "disabled"  # falta a confirmação do PIN inicial
    _type(modal.pin_confirm, "245731")
    assert _state(modal) == "normal"

    quiet_dialogs.answers["Confirmar operação"] = None  # cancelou: nada é enviado
    modal.save_button.invoke()
    assert not modal.busy and modal.pin.get() == "245731" and _state(modal) == "normal"
    quiet_dialogs.answers["Confirmar operação"] = "000000"
    modal.save_button.invoke()
    _pump(window, lambda: not modal.busy)
    assert "confirmação" in modal.message.cget("text") and window.authenticated
    for field in (modal.pin, modal.pin_confirm):  # apagados: basta redigitar
        _type(field, "245731")
    assert _state(modal) == "normal"
    del quiet_dialogs.answers["Confirmar operação"]
    modal.save_button.invoke()
    _pump(window, lambda: CREATED in quiet_dialogs.titles() and 2 in view._users)
    modal.destroy()

    view.select_user(2)
    modal = view.open_edit()
    assert _state(modal) == "disabled"
    asked = quiet_dialogs.titles().count("Confirmar operação")
    _type(modal.nome, "Nome Novo")
    modal.save_button.invoke()
    _pump(window, lambda: not modal.busy and view._users[2]["nome"] == "NOME NOVO")
    assert quiet_dialogs.titles().count("Confirmar operação") == asked
    _pump(window, lambda: EDITED in quiet_dialogs.titles())
    assert _state(modal) == "disabled"
    _type(modal.login, "trocado")
    modal.save_button.invoke()
    _pump(window, lambda: not modal.busy and view._users[2]["login"] == "TROCADO")
    assert quiet_dialogs.titles().count("Confirmar operação") == asked + 1
    modal.destroy()


def test_pin_dialog_is_masked_cleared_and_cancellable():
    import tkinter as tk
    from app.views import dialogs
    from app.views.ui import style_ttk
    root = tk.Tk()
    try:
        style_ttk(root)
        seen, results = [], []
        for action in ("confirm", "empty", "escape", "close"):
            def act(action=action):
                top = next(w for w in root.winfo_children() if isinstance(w, tk.Toplevel))
                field = top.field
                assert field.cget("show") == "•" and field.get() == ""
                if action != "empty":
                    field.insert(0, "083619")
                if action in ("confirm", "empty"):
                    top.buttons[True].invoke()
                    if action == "empty":
                        seen.append(bool(top.winfo_exists()))
                        top.buttons[False].invoke()
                elif action == "escape":
                    top.focus_force()
                    top.event_generate("<Escape>")
                else:
                    root.tk.call(top.protocol("WM_DELETE_WINDOW"))
            root.after(150, act)
            results.append(dialogs.ask_pin(root))
        assert results == ["083619", None, None, None] and seen == [True]
    finally:
        root.destroy()


def test_cid_button_follows_required_fields(window, quiet_dialogs):
    view = _open(window, "Médicos")
    view.open_cid()
    dialog = view.cid_dialog
    assert _state(dialog) == "disabled"
    _type(dialog.code, "Z99")
    assert _state(dialog) == "disabled"
    _type(dialog.description, "Descricao ficticia")
    for _ in range(2):  # salvar e voltar a cadastrar
        assert _state(dialog) == "normal"
        dialog.save_button.invoke()
        _pump(window, lambda: not dialog.saving)
        assert _state(dialog) == "disabled"
        _type(dialog.code, "Z98")
        _type(dialog.description, "Outra descricao ficticia")
    _type(dialog.code, "")
    _type(dialog.description, "")
    dialog.close()
