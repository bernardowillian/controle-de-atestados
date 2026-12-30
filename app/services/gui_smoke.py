"""Exercise real v2 login/logout against a temporary HTTPS backend.

Uses only fictitious data in a temporary SQLite database owned by the local
backend process (in-process Uvicorn thread strictly on loopback).
"""
from __future__ import annotations

import time
from pathlib import Path
from tempfile import TemporaryDirectory


def _pump(root, predicate, timeout=10.0, description="condição da interface"):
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


def run_login_flow(path):
    from app.backend.config import Settings
    from app.backend.dev_certs import generate_dev_certificates
    from app.backend.local_server import LocalUvicornServer
    from app.backend.main import create_app
    from app.backend.user_service import create_first_account
    from app.client.config import ClientConfig
    from app.views import main_window

    path = Path(path)
    with TemporaryDirectory(prefix="sst-gui-certs-") as cert_dir:
        certs = generate_dev_certificates(cert_dir)
        settings = Settings(
            database_path=path,
            log_level="CRITICAL",
        ).validated()
        create_first_account(settings, "Operador teste", "operador teste", "083619")
        application = create_app(settings)
        with LocalUvicornServer(
            application,
            certfile=certs["cert"],
            keyfile=certs["key"],
        ) as server:
            config = ClientConfig(
                server_url=server.base_url,
                ca_bundle=certs["ca"],
                connect_timeout=3.0,
                read_timeout=10.0,
                write_timeout=10.0,
                pool_timeout=3.0,
                health_interval_ms=500,
            ).validated()
            for attempt in range(2):
                window = main_window.MainWindow(config=config)
                try:
                    _pump(
                        window,
                        lambda: window.login_view is not None,
                        description="tela de login",
                    )
                    _pump(
                        window,
                        lambda: window._connection_state[0] == "connected",
                        description="servidor disponível",
                    )
                    panel = window.login_view
                    panel.user_field.insert(0, "operador teste")
                    if attempt == 0:
                        panel.password_field.insert(0, "000000")
                        assert panel.password_field.cget("show") == "*"
                        panel.submit()
                        _pump(
                            window,
                            lambda: (
                                not panel.busy
                                and "inválid" in panel.info_label.cget("text").lower()
                            ),
                            description="recusa de PIN incorreto",
                        )
                        assert not window.authenticated
                        assert panel.password_field.get() == ""
                        panel.password_field.focus_set()
                        panel.password_field.delete(0, "end")
                        panel.password_field.insert(0, "083619")
                        assert panel.password_field.cget("show") == "*"
                    else:
                        panel.password_field.focus_set()
                        panel.password_field.insert(0, "083619")
                        assert panel.password_field.cget("show") == "*"
                    panel.submit()
                    _pump(
                        window,
                        lambda: window.authenticated,
                        description="painel após autenticação",
                    )
                    window.request_navigation("Usuários")
                    assert window.state() == "normal" and window.winfo_viewable()
                    assert window.content.winfo_viewable()
                    assert "Usuários" in window.buttons and "Visão geral" in window.buttons
                    assert window.user and window.user["usuario"]
                    _pump(
                        window,
                        lambda: str(1)
                        in window.users_view.table.tree.get_children(),
                        description="lista de usuários",
                    )
                    window.logout()
                    _pump(
                        window,
                        lambda: (
                            not window.authenticated and window.login_view is not None
                        ),
                        description="logout e retorno ao login",
                    )
                finally:
                    window.destroy()
