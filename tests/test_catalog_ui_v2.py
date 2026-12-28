"""Entrega 2 na interface: cadastros, importação, conflitos, falhas e dois clientes."""
import subprocess
import sys
import threading
from pathlib import Path

import pytest

ctk = pytest.importorskip("customtkinter")

from app.client.errors import ServerTimeoutError
from app.client.http import ApiClient
from app.database.connection import connect
from app.views import main_window
from catalog_support import PIN
from dialog_support import install
from synthetic_data import ROLES, UNITS, fake_cpf, rows, write_sheet
from test_client_ui_v2 import _login, _pump, _window_config, cert_set, pytestmark, ui_backend  # noqa: F401


@pytest.fixture
def quiet_dialogs(monkeypatch):
    return install(monkeypatch)


@pytest.fixture
def window(ui_backend, quiet_dialogs):
    value = main_window.MainWindow(config=_window_config(ui_backend.server, ui_backend.certs["ca"]))
    try:
        _login(value)
        yield value
    finally:
        if not value._closing:
            value.destroy()


@pytest.fixture
def other(ui_backend):
    """Segundo cliente, com sessão própria."""
    with ApiClient(_window_config(ui_backend.server, ui_backend.certs["ca"])) as api:
        api.login("operadora teste", PIN)
        yield api


def _idle(window, view):
    _pump(window, lambda: not view.loading and not view.busy and view.revision is not None,
          description="cadastro carregado")


def _open(window, module):
    window.request_navigation(module)
    view = window.catalog_views[module]
    _idle(window, view)
    return view


def _type(field, value):
    field.delete(0, "end")
    field.insert(0, value)


def _query(ui_backend, sql):
    with connect(ui_backend.settings.database_path) as db:
        return [tuple(r) for r in db.execute(sql)]


def _seed(other):
    unit = other.create_record("unidades", {"nome": "Unidade alfa"}, idempotency_key="u")["id"]
    role = other.create_record("cargos", {"nome": "Cargo alfa"}, idempotency_key="c")["id"]
    return unit, role


def _person(other, unit, role, number=1, name=None):
    return other.create_record("funcionarios", {
        "nome": name or f"Pessoa {number}", "cpf": fake_cpf(number), "unidade_id": unit,
        "cargo_id": role}, idempotency_key=f"p{number}")["id"]


def test_create_edit_search_and_filter_employee(window, ui_backend, other):
    _seed(other)
    view = _open(window, "Unidades")
    view.open_new()
    _type(view.name, "Unidade beta")
    view.save()
    view.save()  # duplo clique
    assert view.busy and str(view.save_button.cget("state")) == "disabled"
    _idle(window, view)
    assert view.name.get() == "UNIDADE BETA" and view.version == 1
    assert _query(ui_backend, "SELECT count(*) FROM unidades") == [(2,)]
    view.editor.hide()

    view = _open(window, "Funcionários")
    view.open_new()
    _type(view.name, "Pessoa da tela")
    _type(view.cpf, fake_cpf(7))
    view.unit.set(next(k for k in view.maps["unidade_id"] if "BETA" in k))
    view.role.set(next(iter(view.maps["cargo_id"])))
    view.save()
    _idle(window, view)
    _pump(window, lambda: len(view.rows) == 1 and view.name.get() == "PESSOA DA TELA")
    record = view.selected
    _type(view.name, "Pessoa editada")
    view.save()
    _idle(window, view)
    assert view.version == 2
    view.editor.hide()

    for query, expected in (("editada", 1), (fake_cpf(7), 1), ("beta", 1), ("zzz", 0)):
        _type(view.search, query)
        view.render_rows()
        assert len(view.table.get_children()) == expected, query
    _type(view.search, "")
    view.filters.fields["Situação"].set("Inativo")
    view.render_rows()
    assert view.table.get_children() == ()
    view.filters.reset()
    assert view.table.get_children() == (str(record),)

    # Navegar e voltar mantém o formulário desta sessão.
    view.open_new()
    _type(view.name, "Rascunho")
    view.editor.hide()
    window.request_navigation("Cargos")
    assert _open(window, "Funcionários") is view and view.name.get() == "Rascunho"


def test_lost_response_keeps_form_and_retry_does_not_duplicate(window, ui_backend, monkeypatch):
    view = _open(window, "Unidades")
    keys, real = [], window.api.create_record

    def lost(*args, **kwargs):
        keys.append(kwargs["idempotency_key"])
        result = real(*args, **kwargs)
        if len(keys) == 1:
            raise ServerTimeoutError("Resposta perdida")
        return result

    monkeypatch.setattr(window.api, "create_record", lost)
    view.open_new()
    _type(view.name, "Unidade incerta")
    view.save()
    _idle(window, view)
    assert view.name.get() == "Unidade incerta" and view.selected is None
    assert "não a aplicará em duplicidade" in view.form_status.cget("text")
    view.save()
    _idle(window, view)
    assert keys[0] == keys[1] and view.selected is not None
    assert _query(ui_backend, "SELECT count(*) FROM unidades") == [(1,)]


def test_server_down_preserves_form(window, ui_backend):
    view = _open(window, "Médicos")
    view.open_new()
    _type(view.name, "Médico digitado")
    ui_backend.server.stop()
    view.save()
    _pump(window, lambda: not view.busy)
    assert view.name.get() == "Médico digitado" and view.selected is None
    assert "indisponível" in view.form_status.cget("text")
    assert window.authenticated


def test_two_clients_refresh_and_version_conflict(window, ui_backend, other):
    unit, role = _seed(other)
    view = _open(window, "Funcionários")
    person = _person(other, unit, role)
    # A revisão global atualiza a lista sem ação do operador.
    _pump(window, lambda: view.row(person) is not None, description="atualização entre clientes")

    view.load_record(view.row(person))
    view.editor.open()
    _type(view.name, "Minha alteracao")
    other.update_record("funcionarios", person, {
        "nome": "Alteracao alheia", "cpf": fake_cpf(1), "unidade_id": unit, "cargo_id": role,
        "versao": 1}, idempotency_key="alheia")
    _pump(window, lambda: view.row(person)["versao"] == 2, description="revisão")
    assert view.name.get() == "Minha alteracao" and view.version == 1
    view.save()
    _idle(window, view)
    assert "Outra pessoa alterou" in view.form_status.cget("text")
    assert view.reload_button.winfo_manager() == "grid"
    assert view.name.get() == "Minha alteracao"
    assert _query(ui_backend, "SELECT nome, versao FROM funcionarios") == [("ALTERACAO ALHEIA", 2)]
    view.reload_current()
    _pump(window, lambda: view.version == 2 and view.name.get() == "ALTERACAO ALHEIA")
    _type(view.name, "Reconciliada")
    view.save()
    _idle(window, view)
    assert _query(ui_backend, "SELECT nome, versao FROM funcionarios") == [("RECONCILIADA", 3)]


def test_delete_respects_history(window, ui_backend, other, quiet_dialogs):
    from datetime import date
    from app.services.atestados import save_record
    unit, role = _seed(other)
    person = _person(other, unit, role, 1)
    clean = _person(other, unit, role, 2)
    save_record(ui_backend.settings.database_path, person, date(2025, 1, 2), date(2025, 1, 2),
                "medico", "doenca_comum")
    view = _open(window, "Funcionários")
    view.load_record(view.row(person))
    view.editor.open()
    view.delete_selected()
    _idle(window, view)
    assert "não pode ser excluído" in view.form_status.cget("text")
    assert "Excluir funcionário" not in quiet_dialogs.titles()
    view.load_record(view.row(clean))
    view.delete_selected()
    _pump(window, lambda: not view.busy and view.row(clean) is None)
    assert _query(ui_backend, "SELECT id FROM funcionarios") == [(person,)]
    assert _query(ui_backend, "SELECT count(*) FROM atestados") == [(1,)]


def test_doctor_homonym_choice(window, ui_backend, other, monkeypatch):
    other.create_record("medicos", {"nome": "Homonimo"}, idempotency_key="m")
    view = _open(window, "Médicos")
    offered = []
    monkeypatch.setattr(view, "choose_homonym", lambda rows: offered.append(rows) or True)
    view.open_new()
    _type(view.name, "Homonimo")
    view.save()
    _pump(window, lambda: view.selected is not None and not view.busy)
    assert offered and _query(ui_backend, "SELECT count(*) FROM medicos") == [(2,)]


def test_import_dialog_preview_resolution_and_confirmation(window, ui_backend, tmp_path, monkeypatch):
    view = _open(window, "Funcionários")
    view.import_employees()
    dialog = view.import_dialog
    bad = tmp_path / "ruim.xlsx"
    write_sheet(bad, [("x",)], ("Outra",))
    dialog.load_file(str(bad))
    _pump(window, lambda: not dialog.busy)
    assert "Nome e CPF" in dialog.info.cget("text") and dialog.workbook is None

    dialog.load_file(str(write_sheet(tmp_path / "ok.xlsx", rows(350))))
    _pump(window, lambda: not dialog.busy and dialog.workbook is not None)
    dialog.preview()
    _pump(window, lambda: not dialog.busy and dialog.plan is not None)
    assert dialog.plan["contagem"]["pendentes"] == 350
    assert str(dialog.apply_button.cget("state")) == "disabled"
    assert len(dialog.pending.tree.get_children()) == len(UNITS) + len(ROLES)
    assert _query(ui_backend, "SELECT count(*) FROM unidades") == [(0,)]

    dialog.create_all()
    _pump(window, lambda: not dialog.busy and dialog.plan is not None
          and dialog.plan["contagem"]["novos"] == 350)

    keys, real = [], window.api.apply_import

    def lost(data, *, idempotency_key):
        keys.append(idempotency_key)
        result = real(data, idempotency_key=idempotency_key)
        if len(keys) == 1:
            raise ServerTimeoutError("Resposta perdida")
        return result

    monkeypatch.setattr(window.api, "apply_import", lost)
    dialog.apply()
    dialog.apply()  # duplo clique
    dialog.close()  # não fecha enquanto grava
    assert dialog.winfo_exists()
    _pump(window, lambda: not dialog.busy)
    assert "resultado é desconhecido" in dialog.info.cget("text")
    dialog.apply()
    _pump(window, lambda: not dialog.busy and "concluída" in dialog.info.cget("text"))
    assert keys[0] == keys[1] and len(keys) == 2
    assert _query(ui_backend, "SELECT count(*) FROM funcionarios") == [(350,)]
    _pump(window, lambda: len(view.table.get_children()) == 350)
    dialog.close()


def test_import_cancel_and_stale_preview_write_nothing(window, ui_backend, other, tmp_path,
                                                      quiet_dialogs):
    unit, role = _seed(other)
    view = _open(window, "Funcionários")
    view.import_employees()
    dialog = view.import_dialog
    path = write_sheet(tmp_path / "um.xlsx", [("Nova", fake_cpf(5), "Unidade alfa", "Cargo alfa", "")])
    dialog.load_file(str(path))
    _pump(window, lambda: not dialog.busy and dialog.workbook is not None)
    dialog.preview()
    _pump(window, lambda: not dialog.busy and dialog.plan is not None)
    quiet_dialogs.answers["Importar funcionários"] = False
    dialog.apply()
    assert _query(ui_backend, "SELECT count(*) FROM funcionarios") == [(0,)]
    _person(other, unit, role, 5, "Concorrente")
    quiet_dialogs.answers["Importar funcionários"] = True
    dialog.apply()
    _pump(window, lambda: not dialog.busy and dialog.plan is None)
    assert "Nada foi gravado" in dialog.info.cget("text")
    assert _query(ui_backend, "SELECT nome FROM funcionarios") == [("CONCORRENTE",)]
    dialog.close()


def test_cid_dictionary_search_and_manual(window, ui_backend):
    view = _open(window, "Médicos")
    view.open_cid()
    dialog = view.cid_dialog
    _pump(window, lambda: "Dicionário vazio" in dialog.detail.cget("text"))
    _type(dialog.code, "B00")
    _type(dialog.description, "Exemplo ficticio")
    dialog.save()
    dialog.save()
    _pump(window, lambda: dialog.table.tree.exists("B00") and not dialog.saving)
    assert _query(ui_backend, "SELECT count(*) FROM cid_catalogo") == [(1,)]
    dialog.destroy()


@pytest.mark.parametrize("trigger", ["poll", "save"])
def test_revoked_session_returns_to_login_discarding_views(window, ui_backend, trigger):
    view = _open(window, "Unidades")
    view.open_new()
    _type(view.name, "Nao gravar")
    with connect(ui_backend.settings.database_path) as db:
        db.execute("UPDATE sessoes SET revogada_em=1")
    if trigger == "save":
        view.save()
    _pump(window, lambda: not window.authenticated and window.login_view is not None)
    assert not view.winfo_exists() and not window.catalog_views
    assert "Sessão expirada" in window.login_view.info_label.cget("text")
    assert _query(ui_backend, "SELECT count(*) FROM unidades") == [(0,)]


def test_close_while_saving_and_stale_response_is_ignored(window, ui_backend, monkeypatch):
    view = _open(window, "Unidades")
    entered, release = threading.Event(), threading.Event()
    real = window.api.create_record

    def slow(*args, **kwargs):
        # O servidor grava antes de a janela fechar; só a resposta fica retida.
        # Assim a ordem entre a gravação e o logout não depende das threads.
        result = real(*args, **kwargs)
        entered.set()
        assert release.wait(5)
        return result

    monkeypatch.setattr(window.api, "create_record", slow)
    view.open_new()
    _type(view.name, "Em andamento")
    view.save()
    _pump(window, entered.is_set)
    ticks = []
    window.after(10, lambda: ticks.append(True))
    _pump(window, lambda: bool(ticks), timeout=1)  # interface responsiva
    logins, errors = [], []
    monkeypatch.setattr(window, "_show_login", lambda *a: logins.append(a))
    monkeypatch.setattr(window, "report_callback_exception", lambda *a: errors.append(a))
    window.close_session()
    release.set()
    _pump(window, lambda: window._closing, timeout=3)
    assert window.runner._closed and not logins and not errors
    # Gravado uma única vez; fechar não desfaz nem repete a operação.
    assert _query(ui_backend, "SELECT count(*) FROM unidades") == [(1,)]


def test_new_client_modules_never_load_the_database_layer():
    root = Path(__file__).resolve().parents[1]
    code = ("import sys, app.views.main_window, app.views.catalogs_v2, app.views.cid_v2, "
            "app.views.employee_import_v2, app.views.sidebar, app.views.ui, app.views.dialogs; "
            "bad=[m for m in ('sqlite3','app.database.connection','app.services.cadastros') "
            "if m in sys.modules]; print(bad); sys.exit(1 if bad else 0)")
    result = subprocess.run([sys.executable, "-c", code], cwd=root, capture_output=True, text=True)
    assert result.returncode == 0, result.stdout + result.stderr
