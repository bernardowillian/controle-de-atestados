"""Entrega 5 na interface: Backup e Configurações contra o backend HTTPS real."""
import sys
import threading
import time

import pytest

from app.views import dialogs
from app.client.errors import ApiError, SessionExpiredError
from app.client import backup_flow
from app.database.connection import connect
from app.views import backup_v2, main_window
from delivery5_support import write_keys
from dialog_support import install
from test_client_ui_v2 import _pump, _window_config, cert_set, pytestmark, ui_backend  # noqa: F401
from test_client_ui_v2 import _login

PIN = "083619"


@pytest.fixture
def backend(ui_backend, tmp_path):
    private, public = write_keys(tmp_path / "chaves")
    object.__setattr__(ui_backend.settings, "backup_public_key", public)
    ui_backend.private = private
    return ui_backend


@pytest.fixture
def window(backend, monkeypatch):
    install(monkeypatch)
    value = main_window.MainWindow(config=_window_config(backend.server, backend.certs["ca"]))
    try:
        _login(value)
        yield value
    finally:
        if not value._closing:
            value.destroy()


def _query(backend, sql):
    with connect(backend.settings.database_path) as db:
        return [tuple(r) for r in db.execute(sql)]


def _open(window):
    window.request_navigation("Backup")
    view = window.catalog_views["Backup"]
    _pump(window, lambda: view.indicators.pairs, description="histórico")
    return view


def _finish(window, view):
    _pump(window, lambda: not view.busy, timeout=40, description="fim do backup")
    _pump(window, lambda: not view._loading, description="histórico recarregado")


def _save_as(monkeypatch, path):
    monkeypatch.setattr(backup_v2.filedialog, "asksaveasfilename", lambda **_: str(path))


def test_generate_save_register_and_show_history(window, backend, monkeypatch, tmp_path):
    view = _open(window)
    assert "Nenhum backup" in view.situation.cget("text")
    destination = tmp_path / "pendrive" / "copia.sstbackup"
    destination.parent.mkdir()
    _save_as(monkeypatch, destination)
    view.start_button.invoke()
    assert view.busy and view.has_unsaved()
    _finish(window, view)
    assert destination.read_bytes().startswith(b"SSTBACKUP3\n")
    assert list(destination.parent.iterdir()) == [destination]
    assert view.done_box.winfo_ismapped() and "concluído" in view.done_title.cget("text")
    assert str(destination) in view.done_detail.cget("text")
    assert not view.register_button.winfo_ismapped()
    assert "em dia" in view.situation.cget("text")
    assert view.table.tree.item("0", "values")[3] == "● Concluído"
    assert _query(backend, "SELECT estado FROM backups") == [("concluido",)]
    opened = []
    monkeypatch.setattr(backup_v2, "open_folder", opened.append)
    view.open_button.invoke()
    assert opened == [str(destination)]
    view.close_button.invoke()
    window.update()
    assert not view.done_box.winfo_ismapped()


def test_existing_file_and_cancelled_dialog_change_nothing(window, backend, monkeypatch, tmp_path):
    view = _open(window)
    existing = tmp_path / "antigo.sstbackup"
    existing.write_bytes(b"copia anterior valida")
    _save_as(monkeypatch, existing)
    view.start_button.invoke()
    window.update()
    assert not view.busy and "já existe" in view.message.cget("text").lower()
    assert existing.read_bytes() == b"copia anterior valida"
    _save_as(monkeypatch, "")
    view.start_button.invoke()
    assert not view.busy
    assert _query(backend, "SELECT count(*) FROM backups") == [(0,)]


def _slow_download(monkeypatch, window, gate):
    original = window.api.download_backup

    def slow(operation, write, *, cancel=None):
        def held(chunk):
            write(chunk[:100])
            while not gate.is_set() and not cancel.is_set():
                time.sleep(0.01)
            write(chunk[100:])

        original(operation, held, cancel=cancel)
        if cancel.is_set():
            raise backup_flow.TransferCancelled("Backup cancelado.")

    monkeypatch.setattr(window.api, "download_backup", slow)


def test_cancel_during_transfer_removes_partial_and_navigation_keeps_it(window, backend,
                                                                        monkeypatch, tmp_path):
    view = _open(window)
    gate = threading.Event()
    _slow_download(monkeypatch, window, gate)
    _save_as(monkeypatch, tmp_path / "cancelado.sstbackup")
    view.start_button.invoke()
    _pump(window, lambda: view.job.stage == "transferindo" and view.job.done,
          description="transferência")
    window.request_navigation("Usuários")
    window.request_navigation("Backup")
    assert window.catalog_views["Backup"] is view and view.busy
    view.cancel_button.invoke()
    _finish(window, view)
    assert "cancelado" in view.message.cget("text").lower()
    assert not list(tmp_path.glob("*.sstbackup*"))
    assert _query(backend, "SELECT estado FROM backups") == [("cancelado",)]


def test_leaving_during_a_backup_warns_that_it_will_be_cancelled(window, monkeypatch):
    view = _open(window)
    asked = []
    monkeypatch.setattr(dialogs, "discard",
                        lambda master, message, **options: asked.append((message, options)))
    monkeypatch.setattr(type(view), "has_unsaved", lambda self: True)
    window.logout()
    assert window.authenticated and "cancela a cópia" in asked[0][0]
    assert asked[0][1]["yes"] == "Cancelar backup e sair"
    assert asked[0][1]["title"] == "Backup em andamento"


@pytest.mark.parametrize("failure,expected", [
    (OSError(28, "cheio"), "espaço suficiente no destino"),
    (OSError(5, "removido"), "pendrive continua conectado"),
    ("divergente", "incompleto ou alterado"),
])
def test_destination_failures_leave_no_file_and_release_the_server(window, backend, monkeypatch,
                                                                   tmp_path, failure, expected):
    view = _open(window)
    previous = tmp_path / "anterior.sstbackup"
    previous.write_bytes(b"intacto")

    def broken(operation, write, *, cancel=None):
        write(b"parcial")
        if failure != "divergente":
            raise failure

    monkeypatch.setattr(window.api, "download_backup", broken)
    _save_as(monkeypatch, tmp_path / "novo.sstbackup")
    view.start_button.invoke()
    _finish(window, view)
    assert expected in view.message.cget("text")
    assert sorted(p.name for p in tmp_path.glob("*.sstbackup*")) == ["anterior.sstbackup"]
    assert previous.read_bytes() == b"intacto"
    assert _query(backend, "SELECT estado FROM backups") == [("cancelado",)]


@pytest.mark.skipif(sys.platform == "win32",
                    reason="o modo 0o500 não impede gravação no Windows; negação por ACL fica "
                           "para a homologação física")
def test_destination_without_permission_never_asks_the_server(window, backend, monkeypatch,
                                                              tmp_path):
    view = _open(window)
    locked = tmp_path / "somente-leitura"
    locked.mkdir(mode=0o500)
    _save_as(monkeypatch, locked / "c.sstbackup")
    view.start_button.invoke()
    _finish(window, view)
    assert "permissão" in view.message.cget("text")
    assert _query(backend, "SELECT count(*) FROM backups") == [(0,)]


def test_lost_confirmation_keeps_the_copy_and_registers_later(window, backend, monkeypatch,
                                                              tmp_path):
    view = _open(window)
    original = window.api.confirm_backup

    def lost(*_args):
        raise backup_flow.ServerUnavailableError("sem rede")

    monkeypatch.setattr(window.api, "confirm_backup", lost)
    destination = tmp_path / "salvo.sstbackup"
    _save_as(monkeypatch, destination)
    view.start_button.invoke()
    _finish(window, view)
    assert destination.is_file() and "não registrado" in view.done_title.cget("text")
    assert view.register_button.winfo_ismapped()
    monkeypatch.setattr(window.api, "confirm_backup", original)
    view.register_button.invoke()
    _pump(window, lambda: view.result["registrado"], description="registro")
    assert _query(backend, "SELECT estado FROM backups") == [("concluido",)]
    assert _query(backend, "SELECT count(*) FROM backups") == [(1,)]


def _expire_during_confirmation(window, backend, monkeypatch, destination):
    """A cópia é salva e conferida; a sessão cai antes do registro."""
    original = window.api.confirm_backup

    def expired(*args):
        with connect(backend.settings.database_path) as db:
            db.execute("UPDATE sessoes SET expira_absoluta_em=0 WHERE revogada_em IS NULL")
        return original(*args)

    monkeypatch.setattr(window.api, "confirm_backup", expired)
    view = _open(window)
    _save_as(monkeypatch, destination)
    view.start_button.invoke()
    _pump(window, lambda: not window.authenticated and window.login_view is not None,
          timeout=40, description="volta ao login")
    monkeypatch.setattr(window.api, "confirm_backup", original)
    assert destination.is_file()


def _enter(window):
    panel = window.login_view
    panel.user_field.insert(0, "operadora teste")
    panel.password_field.insert(0, PIN)
    panel.submit()
    _pump(window, lambda: window.authenticated, description="entrada")


def test_saved_copy_can_be_registered_after_the_session_expires(window, backend, monkeypatch,
                                                               tmp_path):
    destination = tmp_path / "salvo.sstbackup"
    _expire_during_confirmation(window, backend, monkeypatch, destination)
    _enter(window)
    view = _open(window)
    _pump(window, lambda: view.register_button.winfo_viewable(), description="pendência")
    assert str(destination) in view.done_detail.cget("text")
    view.register_button.invoke()
    _pump(window, lambda: view.result["registrado"], description="registro")
    assert _query(backend, "SELECT estado FROM backups") == [("concluido",)]
    assert window._pending_backups == {}


def test_pending_copy_is_dropped_on_explicit_logout(window, backend, monkeypatch, tmp_path):
    _expire_during_confirmation(window, backend, monkeypatch, tmp_path / "salvo.sstbackup")
    _enter(window)
    _open(window)
    window.logout()
    _pump(window, lambda: window.login_view is not None and not window.authenticated,
          description="saída")
    assert window._pending_backups == {}


def test_late_401_during_explicit_logout_does_not_keep_the_pending_copy(window, backend,
                                                                      monkeypatch, tmp_path):
    """Uma consulta concorrente recebe 401 antes de a resposta do logout ser processada."""
    _expire_during_confirmation(window, backend, monkeypatch, tmp_path / "salvo.sstbackup")
    _enter(window)
    _open(window)
    window.logout()
    window._handle_auth_error_from_view(SessionExpiredError("Sessão expirada."))
    _pump(window, lambda: window.login_view is not None and not window.authenticated,
          description="saída")
    assert window._pending_backups == {} and window._retained is None
    assert "encerrada com segurança" in window.login_view.info_label.cget("text")


def test_momentarily_busy_database_does_not_lose_the_backup(window, backend, monkeypatch,
                                                            tmp_path):
    """Disco lento durante a cópia: o servidor responde 503 por um instante."""
    def busy_once(name, times):
        original, left = getattr(window.api, name), [times]

        def call(*args, **kwargs):
            if left[0]:
                left[0] -= 1
                raise ApiError(503, "banco_indisponivel", "Banco de dados ocupado.")
            return original(*args, **kwargs)

        monkeypatch.setattr(window.api, name, call)
        return left

    pending = [busy_once("request_backup", 2), busy_once("backup_status", 3),
               busy_once("download_backup", 1), busy_once("confirm_backup", 1)]
    view = _open(window)
    destination = tmp_path / "ocupado.sstbackup"
    _save_as(monkeypatch, destination)
    view.start_button.invoke()
    _pump(window, lambda: view.result is not None, timeout=40, description="conclusão")
    assert view.result["registrado"] and destination.is_file()
    assert pending == [[0], [0], [0], [0]]
    assert _query(backend, "SELECT estado FROM backups") == [("concluido",)]


def test_server_unavailable_is_explained(window, backend, monkeypatch, tmp_path):
    view = _open(window)
    backend.server.stop()
    _save_as(monkeypatch, tmp_path / "x.sstbackup")
    view.start_button.invoke()
    _finish(window, view)
    assert "Servidor indisponível" in view.message.cget("text")
    assert not list(tmp_path.glob("*.sstbackup*"))


# -- Configurações -------------------------------------------------------------
def _settings(window):
    window.request_navigation("Configurações")
    return window.catalog_views["Configurações"]


def test_settings_tabs_show_real_information(window):
    view = _settings(window)
    assert list(view.section_buttons) == ["Geral", "Preferências", "Catálogo CID-10",
                                          "Sobre o sistema"]
    general = view.sections["Geral"]
    _pump(window, lambda: general.values["ambiente"].cget("text") == "Desenvolvimento",
          description="ambiente")
    _pump(window, lambda: "certificado validado" in general.values["https"].cget("text"),
          timeout=5, description="https")
    view.section_buttons["Sobre o sistema"].invoke()
    about = view.sections["Sobre o sistema"]
    _pump(window, lambda: "Compatível" in about.values["compatibilidade"].cget("text"),
          description="compatibilidade")
    assert about.values["desenvolvimento"].cget("text") == "Bernardo Willian"
    view.section_buttons["Catálogo CID-10"].invoke()
    _pump(window, lambda: "desabilitada" in view.cid.permission.cget("text"),
          description="permissão do CID")
    assert str(view.cid.choose_button.cget("state")) == "disabled"


def test_every_settings_tab_is_really_visible_on_first_visit(window):
    """Regressão: abas abertas depois da primeira apareciam em branco (área de 1×1)."""
    view = _settings(window)
    buttons = view.section_buttons
    for name in ("Preferências", "Catálogo CID-10", "Sobre o sistema", "Geral", "Sobre o sistema"):
        buttons[name].invoke()
        section = view.sections[name]
        if name != "Catálogo CID-10":
            end = time.monotonic() + 1
            while time.monotonic() < end:
                window.update()
            page = section.scroller
            state = {"aba": name, **{key: (w.winfo_ismapped(), w.winfo_width(), w.winfo_height(),
                                           w.winfo_y()) for key, w in
                     (("secao", section), ("pagina", page), ("canvas", page.canvas),
                      ("corpo", page.body))},
                     "yview": page.canvas.yview(), "regiao": page.canvas.cget("scrollregion")}
            assert (page.body.winfo_viewable() and page.body.winfo_height() > 100
                    and page.canvas.yview()[0] == 0), state
    section = view.sections["Preferências"]
    buttons["Preferências"].invoke()
    _pump(window, lambda: section.save_button.winfo_viewable(), timeout=5, description="botão")


def test_preferences_apply_on_next_login_per_account(window, backend):
    view = _settings(window)
    view.section_buttons["Preferências"].invoke()
    section = view.sections["Preferências"]
    _pump(window, lambda: section.saved is not None, description="preferências")
    assert str(section.save_button.cget("state")) == "disabled"
    section.menu.set("Recolhido")
    section.screen.set("Backup")
    section.sync()
    assert view.has_unsaved()
    section.save_button.invoke()
    _pump(window, lambda: not section.busy, description="salvar")
    assert not view.has_unsaved() and window.sidebar_visible
    window.logout()
    _pump(window, lambda: window.login_view is not None and not window.authenticated,
          description="saída")
    panel = window.login_view
    panel.user_field.insert(0, "operadora teste")
    panel.password_field.insert(0, PIN)
    panel.submit()
    _pump(window, lambda: window.authenticated and "Backup" in window.catalog_views,
          description="tela inicial escolhida")
    assert not window.sidebar_visible and window._active_module == "Backup"
    view = _settings(window)
    view.show("Preferências")
    section = view.sections["Preferências"]
    _pump(window, lambda: section.saved is not None, description="preferências")
    section.default_button.invoke()
    _pump(window, lambda: not section.busy, description="padrões")
    assert section.chosen() == {"menu_recolhido": False, "tela_inicial": "visao_geral"}
    assert window.preferences == section.chosen()


def test_default_start_screen_is_overview(backend, monkeypatch):
    install(monkeypatch)
    with connect(backend.settings.database_path) as db:
        db.execute("DELETE FROM preferencias")
    window = main_window.MainWindow(config=_window_config(backend.server, backend.certs["ca"]))
    try:
        _pump(window, lambda: window._connection_state[0] == "connected", description="saúde")
        window.login_view.user_field.insert(0, "operadora teste")
        window.login_view.password_field.insert(0, PIN)
        window.login_view.submit()
        _pump(window, lambda: window.authenticated, description="entrada")
        assert window._active_module == "Visão geral" and window.sidebar_visible
    finally:
        window.destroy()
