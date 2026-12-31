"""Threading de rede, indicador TLS, troca obrigatória, sessão e usuários na UI."""
from types import SimpleNamespace
import os
import sys
import threading
import time

import pytest

ctk = pytest.importorskip("customtkinter")
import tkinter as tk

from app.backend.config import Settings
from app.backend.dev_certs import generate_dev_certificates
from app.backend.local_server import LocalUvicornServer
from app.backend.main import create_app
from app.backend.user_service import create_first_account
from app.client.config import ClientConfig
from app.views.backup_v2 import BackupView
from app.client.worker import BackgroundRunner
from app.database.connection import connect
from app.views import main_window
from dialog_support import install

pytestmark = pytest.mark.skipif(
    sys.platform.startswith("linux") and not os.environ.get("DISPLAY"),
    reason="Sessão gráfica X11 indisponível.",
)


def _pump(root, predicate, timeout=25.0, description="condição da interface"):
    deadline = time.monotonic() + timeout
    while time.monotonic() < deadline:
        try:
            root.update()
        except Exception:
            break
        if predicate():
            return True
        time.sleep(0.01)
    raise AssertionError(f"Tempo esgotado aguardando {description}")


@pytest.fixture(scope="module")
def cert_set(tmp_path_factory):
    return generate_dev_certificates(tmp_path_factory.mktemp("ui-certs"))


@pytest.fixture
def ui_backend(cert_set, tmp_path):
    settings = Settings(
        database_path=tmp_path / "dados" / "controle.db",
        log_level="CRITICAL",
    ).validated()
    create_first_account(settings, "Operadora Teste", "operadora teste", "083619")
    # Os fluxos existentes partem de Usuários; a tela inicial é preferência da conta
    # (o padrão, Visão geral, é verificado nos testes da Entrega 5).
    with connect(settings.database_path) as db:
        db.execute("INSERT INTO preferencias(usuario_id,menu_recolhido,tela_inicial) "
                   "VALUES (1,0,'usuarios')")
    server = LocalUvicornServer(
        create_app(settings),
        certfile=cert_set["cert"],
        keyfile=cert_set["key"],
    ).start()
    try:
        yield SimpleNamespace(server=server, settings=settings, certs=cert_set)
    finally:
        server.stop()


def _window_config(server, ca_bundle, **overrides):
    values = dict(
        server_url=server.base_url,
        ca_bundle=ca_bundle,
        # No Windows a recusa de conexão demora ~2 s; menos que isso viraria "tempo esgotado".
        connect_timeout=5.0,
        read_timeout=8.0,
        write_timeout=8.0,
        pool_timeout=2.0,
        health_interval_ms=250,
    )
    values.update(overrides)
    return ClientConfig(**values).validated()


def _login(window, username="operadora teste", pin="083619"):
    _pump(window, lambda: window.login_view is not None, description="login")
    _pump(
        window,
        lambda: window._connection_state[0] == "connected",
        description="health check",
    )
    panel = window.login_view
    panel.user_field.insert(0, username)
    panel.password_field.insert(0, pin)
    panel.submit()
    try:
        _pump(
            window,
            lambda: window.authenticated and window.users_view is not None,
            description="painel autenticado",
        )
    except AssertionError as exc:
        raise AssertionError(
            f"{exc} | mensagem={panel.info_label.cget('text')!r} "
            f"busy={panel.busy} conexao={window._connection_state!r} "
            f"autenticado={window.api.is_authenticated}"
        ) from exc
    _pump(
        window,
        lambda: str(1) in window.users_view.table.tree.get_children(),
        description="lista de usuários",
    )


def test_background_runner_off_main_thread_with_main_thread_callbacks():
    try:
        root = tk.Tk()
    except tk.TclError as exc:
        pytest.skip(f"Sessão gráfica indisponível: {exc}")
    root.withdraw()
    main_thread = threading.get_ident()
    results = []
    errors = []
    worker_threads = []
    runner = BackgroundRunner(root, max_workers=2, poll_ms=5)
    try:
        def success_work():
            worker_threads.append(threading.get_ident())
            time.sleep(0.05)
            return 42

        def failure_work():
            worker_threads.append(threading.get_ident())
            raise ValueError("falha fictícia")

        runner.submit(
            success_work,
            lambda result: results.append((result, threading.get_ident())),
            lambda exc: errors.append(exc),
        )
        runner.submit(
            failure_work,
            lambda _result: None,
            lambda exc: errors.append((type(exc).__name__, threading.get_ident())),
        )
        _pump(
            root,
            lambda: len(results) == 1 and len(errors) == 1,
            timeout=5.0,
            description="callbacks do executor",
        )
        assert results[0] == (42, main_thread)
        assert errors[0] == ("ValueError", main_thread)
        assert len(worker_threads) == 2
        assert all(identifier != main_thread for identifier in worker_threads)
    finally:
        runner.close()
        root.destroy()
    with pytest.raises(RuntimeError):
        runner.submit(lambda: 1)


def test_tls_failure_is_shown_without_disabling_verification(ui_backend):
    config = _window_config(
        ui_backend.server, None, connect_timeout=1.0, read_timeout=2.0
    )
    window = main_window.MainWindow(config=config)
    try:
        _pump(
            window,
            lambda: window._connection_state[0] == "tls",
            description="indicador de TLS inválido",
        )
        assert "TLS" in window.login_view.connection_label.cget("text")
        panel = window.login_view
        panel.user_field.insert(0, "operadora teste")
        panel.password_field.insert(0, "083619")
        panel.submit()
        _pump(
            window,
            lambda: not panel.busy and "TLS" in panel.info_label.cget("text"),
            description="erro TLS no login",
        )
        assert not window.authenticated
        assert not window.api.is_authenticated
    finally:
        window.destroy()


def test_mandatory_pin_change_blocks_dashboard_until_completed(ui_backend):
    with connect(ui_backend.settings.database_path) as db:
        db.execute("UPDATE usuarios SET trocar_pin=1 WHERE id=1")
    config = _window_config(ui_backend.server, ui_backend.certs["ca"])
    window = main_window.MainWindow(config=config)
    try:
        _pump(window, lambda: window.login_view is not None, description="login")
        _pump(
            window,
            lambda: window._connection_state[0] == "connected",
            description="health check",
        )
        panel = window.login_view
        panel.user_field.insert(0, "operadora teste")
        panel.password_field.insert(0, "083619")
        panel.submit()
        _pump(
            window,
            lambda: window.authenticated and window.mandatory_pin_change,
            description="troca obrigatória",
        )
        assert window.account_view is not None and window.account_view.mandatory
        assert window.users_view is None and window.sidebar is None
        account = window.account_view
        account.current_pin.insert(0, "083619")
        account.new_pin.insert(0, "927405")
        account.confirm_pin.insert(0, "927405")
        assert account.current_pin.cget("show") == "*"
        account.submit()
        _pump(
            window,
            lambda: (
                window.authenticated
                and not window.mandatory_pin_change
                and window.users_view is not None
            ),
            description="painel após troca obrigatória",
        )
        assert window.user["trocar_pin"] is False
        assert window.sidebar is not None
        with connect(ui_backend.settings.database_path) as db:
            row = db.execute(
                "SELECT trocar_pin FROM usuarios WHERE id=1"
            ).fetchone()
            assert row["trocar_pin"] == 0
            actions = [r[0] for r in db.execute("SELECT acao FROM auditoria")]
            assert "pin_alterado" in actions
    finally:
        window.destroy()


def test_expired_session_returns_to_login_and_allows_reauthentication(ui_backend):
    config = _window_config(ui_backend.server, ui_backend.certs["ca"])
    window = main_window.MainWindow(config=config)
    try:
        _login(window)
        with connect(ui_backend.settings.database_path) as db:
            db.execute(
                "UPDATE sessoes SET expira_absoluta_em=1 WHERE revogada_em IS NULL"
            )
        window.users_view.refresh()
        _pump(
            window,
            lambda: not window.authenticated and window.login_view is not None,
            description="retorno ao login após sessão expirada",
        )
        assert "Sessão expirada" in window.login_view.info_label.cget("text")
        assert not window.api.is_authenticated
        panel = window.login_view
        panel.user_field.insert(0, "operadora teste")
        panel.password_field.insert(0, "083619")
        panel.submit()
        _pump(
            window,
            lambda: window.authenticated and window.users_view is not None,
            description="novo login após expiração",
        )
        assert window.api.is_authenticated
    finally:
        window.destroy()


def _fill(field, value):
    field.delete(0, "end")
    field.insert(0, value)


def test_users_modals_create_edit_reset_deactivate_and_own_pin(ui_backend, monkeypatch):
    seen = install(monkeypatch)
    config = _window_config(ui_backend.server, ui_backend.certs["ca"])
    window = main_window.MainWindow(config=config)
    try:
        _login(window)
        view = window.users_view
        assert [view.table.tree.heading(c, "text") for c in view.table.tree["columns"]][0] == "Nome"

        modal = view.open_new()
        assert modal.account is None and not modal.has_unsaved()
        _fill(modal.nome, "RH Teste")
        _fill(modal.login, "rh teste")
        _fill(modal.pin, "222222")
        _fill(modal.pin_confirm, "222222")
        seen.answers["Cadastro salvo com sucesso!"] = "again"
        modal.save()
        modal.save()  # duplo clique
        _pump(window, lambda: 2 in view._users and "Cadastro salvo com sucesso!" in seen.titles())
        # Continuar cadastrando: formulário em branco, sem PIN retido.
        assert modal.winfo_exists() and modal.nome.get() == modal.pin.get() == ""
        assert not modal.has_unsaved()
        modal.request_close()
        assert "Alterações não salvas" not in seen.titles()

        _fill(view.search, "rh t")
        view.render()
        assert view.table.tree.get_children() == ("2",)
        _fill(view.search, "ninguem")
        view.render()
        assert view.table.tree.get_children() == ()
        _fill(view.search, "")
        view.render()

        view.select_user(2)
        modal = view.open_edit()
        assert modal.nome.get() == "RH TESTE" and not modal.has_unsaved()
        _fill(modal.nome, "RH Editado")
        seen.answers["Alterações salvas com sucesso!"] = "again"
        modal.save()
        _pump(window, lambda: not modal.busy and view._users[2]["nome"] == "RH EDITADO")
        _pump(window, lambda: "Alterações salvas com sucesso!" in seen.titles())
        assert modal.winfo_exists() and modal.nome.get() == "RH EDITADO"

        pin = view.open_pin(modal.account, parent=modal)
        assert not pin.own and pin.current.cget("show") == "•"
        _fill(pin.new, "333333")
        _fill(pin.again, "333333")
        _fill(pin.current, "000000")
        pin.save()
        _pump(window, lambda: not pin.busy)
        assert "confirmação" in pin.message.cget("text") and pin.current.get() == ""
        assert window.authenticated and view._users[2]["trocar_pin"] is False
        for field, value in ((pin.new, "333333"), (pin.again, "333333"), (pin.current, "083619")):
            _fill(field, value)
        pin.save()
        _pump(window, lambda: not pin.winfo_exists() and view._users[2]["trocar_pin"] is True)

        assert seen.titles().count("Confirmar operação") == 1  # só a criação; o nome não pede
        modal.active.deselect()
        seen.answers["Desativar usuário"] = False
        modal.save()
        assert not modal.busy and view._users[2]["ativo"] is True
        seen.answers["Desativar usuário"] = True
        modal.save()
        _pump(window, lambda: view._users[2]["ativo"] is False)
        assert "Inativo" in view.table.tree.item("2", "values")[2]
        modal.destroy()

        view.select_user(1)
        modal = view.open_edit()
        assert modal.pin_button.cget("text") == "Alterar meu PIN"
        _fill(modal.nome, "Operadora Renomeada")
        modal.save()
        _pump(window, lambda: window.user_label.cget("text") == "OPERADORA RENOMEADA")
        _pump(window, lambda: not modal.busy)
        pin = view.open_pin(view._users[1], parent=modal)
        assert pin.own
        for field, value in ((pin.current, "083619"), (pin.new, "927405"), (pin.again, "927405")):
            _fill(field, value)
        pin.save()
        _pump(window, lambda: not pin.winfo_exists())
        assert window.authenticated
        with connect(ui_backend.settings.database_path) as db:
            actions = [r[0] for r in db.execute("SELECT acao FROM auditoria ORDER BY id")]
            actors = {r[0] for r in db.execute(
                "SELECT ator FROM auditoria WHERE acao LIKE 'usuario_%' AND ator LIKE 'usuario:%'")}
        for action in ("usuario_criado", "usuario_editado", "pin_redefinido",
                       "usuario_desativado", "pin_alterado"):
            assert action in actions
        assert actors == {"usuario:1:OPERADORA TESTE"}
        modal.destroy()
        # Demais módulos não migrados ficam explicitamente indisponíveis.
        # Entrega 5: todos os itens do menu têm módulo (Backup era o último pendente).
        window.request_navigation("Backup")
        assert isinstance(window.catalog_views["Backup"], BackupView)
    finally:
        window.destroy()


@pytest.mark.parametrize("login", [False, True])
def test_real_main_enters_tk_and_closes(ui_backend, monkeypatch, tmp_path, login):
    import runpy
    from pathlib import Path

    script = Path(__file__).resolve().parents[1] / "main.py"
    monkeypatch.setattr(sys, "argv", [str(script)])
    monkeypatch.setenv("SST_SERVER_URL", ui_backend.server.base_url)
    monkeypatch.setenv("SST_CA_BUNDLE", str(ui_backend.certs["ca"]))
    monkeypatch.setenv("LOCALAPPDATA", str(tmp_path))
    real_init = main_window.MainWindow.__init__
    events = []

    def init(window):
        real_init(window)
        def drive():
            if not login or window.authenticated:
                events.append((window.winfo_viewable(), window.authenticated))
                window.close_session()
                return
            if not events:
                events.append("submitted")
                panel = window.login_view
                panel.user_field.insert(0, "operadora teste")
                panel.password_field.insert(0, "083619")
                panel.submit()
                panel.submit()
            window.after(20, drive)
        window.after(30, drive)
        window.after(5000, window.close_session)

    monkeypatch.setattr(main_window.MainWindow, "__init__", init)
    with pytest.raises(SystemExit) as result:
        runpy.run_path(str(script), run_name="__main__")
    assert result.value.code == 0
    assert events == (["submitted", (1, True)] if login else [(1, False)])
    with connect(ui_backend.settings.database_path) as db:
        assert db.execute("SELECT count(*) FROM sessoes").fetchone()[0] == int(login)
        assert db.execute("SELECT count(*) FROM sessoes WHERE revogada_em IS NULL").fetchone()[0] == 0


def test_unknown_result_reuses_intent_and_preserves_form(ui_backend, monkeypatch):
    from app.client.errors import ServerTimeoutError
    seen = install(monkeypatch)
    seen.answers["Cadastro salvo com sucesso!"] = "again"
    window = main_window.MainWindow(config=_window_config(ui_backend.server, ui_backend.certs["ca"]))
    keys = []
    try:
        _login(window)
        view = window.users_view
        send = window.api.create_user

        def lost(*args, **kwargs):
            keys.append(kwargs["idempotency_key"])
            result = send(*args, **kwargs)
            if len(keys) == 1:
                raise ServerTimeoutError("Resposta perdida")
            return result

        monkeypatch.setattr(window.api, "create_user", lost)
        modal = view.open_new()
        _fill(modal.nome, "Outra pessoa")
        _fill(modal.login, "outra")
        for attempt in range(2):
            assert modal.nome.get() == "Outra pessoa" and modal.login.get() == "outra"
            for field in (modal.pin, modal.pin_confirm):
                _fill(field, "222222")
            modal.save()
            modal.save()
            _pump(window, lambda: not modal.busy)
            assert modal.pin.get() == modal.pin_confirm.get() == ""
            assert "222222" not in repr(window._intents[1])
        _pump(window, lambda: 2 in view._users)
        assert len(keys) == 2 and keys[0] == keys[1] and not window._intents[1]
        with connect(ui_backend.settings.database_path) as db:
            assert db.execute("SELECT count(*) FROM auditoria WHERE acao='usuario_criado' "
                              "AND registro_id=2").fetchone()[0] == 1
    finally:
        window.destroy()


def test_close_during_slow_http_keeps_tk_responsive(monkeypatch):
    import httpx
    from app.client.http import ApiClient
    api = ApiClient(ClientConfig())
    entered, release, closed = threading.Event(), threading.Event(), threading.Event()
    close = api._client.close

    def slow(*args, **kwargs):
        entered.set()
        assert release.wait(5)
        return httpx.Response(200, json={"status": "ok"})

    def finish():
        close()
        closed.set()

    monkeypatch.setattr(api._client, "request", slow)
    monkeypatch.setattr(api._client, "close", finish)
    window = main_window.MainWindow(api=api, config=api.config)
    ticks = []
    try:
        _pump(window, entered.is_set)
        window.after(10, lambda: ticks.append(True))
        _pump(window, lambda: bool(ticks), timeout=1)
        window.close_session()
        assert window._closing and not window.runner._pending and not closed.is_set()
    finally:
        release.set()
    assert closed.wait(2)
    assert window._last_successful_health is None
