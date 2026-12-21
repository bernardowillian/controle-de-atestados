"""Janela principal do cliente 2.0: exclusivamente HTTP/HTTPS, sem banco local."""
from __future__ import annotations

import gc
import secrets
from time import perf_counter

import customtkinter as ctk
from tkinter import messagebox

from app import __version__
from app.client.config import ClientConfig
from app.client.errors import (
    AuthenticationError,
    ClientConfigError,
    PinChangeRequiredError,
    ServerTimeoutError,
    SessionExpiredError,
    TlsError,
)
from app.client.http import ApiClient
from app.client.worker import BackgroundRunner
from app.paths import is_production
from app.services.startup_log import log_event
from app.theme import APP_NAME, COLORS as C, FONT
from app.views.account_v2 import AccountView, friendly_error
from app.views.fast_scroll import FastScrollFrame
from app.views.login_v2 import LoginView
from app.views.native_widgets import (
    Button as NativeButton,
    Frame as NativeFrame,
    Label as NativeLabel,
)
from app.views.users_v2 import UsersView

NAV = (
    "Visão geral",
    "Funcionários",
    "Unidades",
    "Cargos",
    "Médicos",
    "Atestados",
    "Controle de CAT",
    "Relatórios",
    "Backup",
    "Configurações",
    "Usuários",
)
DEFAULT_MODULE = "Usuários"


class MainWindow(ctk.CTk):
    def __init__(self, config: ClientConfig | None = None, api: ApiClient | None = None):
        started = perf_counter()
        ctk.set_appearance_mode("light")
        super().__init__(fg_color=C["background"])
        self.authenticated = False
        self.user: dict | None = None
        self.login_view: LoginView | None = None
        self.users_view: UsersView | None = None
        self.account_view: AccountView | None = None
        self.sidebar = None
        self.buttons: dict = {}
        self.content = None
        self.header_title = None
        self.header_notice = None
        self.sidebar_visible = True
        self.fullscreen = False
        self.mandatory_pin_change = False
        self._active_module = None
        self._navigation_busy = False
        self._health_after_id = None
        self._health_inflight = False
        self._logout_inflight = False
        self._close_after_logout = False
        self._closing = False
        self._session_epoch = 0
        self._login_attempt = None
        self._close_grace_after_id = None
        self._connection_state = ("checking", "Conexão: verificando servidor...")
        self._last_successful_health = None

        try:
            self.config = (config or ClientConfig.from_env()).validated()
            self.api = api or ApiClient(self.config)
        except ClientConfigError:
            self._closing = True
            self._destroy_interpreter()
            raise

        self.runner = BackgroundRunner(
            self,
            max_workers=self.config.worker_threads,
        )
        self.title(APP_NAME)
        self.protocol("WM_DELETE_WINDOW", self.close_session)
        self.bind("<F11>", self._toggle_fullscreen_event, add="+")
        self.bind("<Escape>", self._exit_fullscreen_event, add="+")
        self._show_login()
        self._schedule_health(0)
        self.deiconify()
        self.update_idletasks()
        self.lift()
        log_event(
            f"cliente_v2_criado | {round((perf_counter() - started) * 1000)}ms"
        )

    # -- ciclo de vida / limpeza -------------------------------------------
    def _alive(self, widget) -> bool:
        try:
            return widget is not None and bool(widget.winfo_exists())
        except Exception:
            return False

    def _clear_root(self) -> None:
        self._login_attempt = None
        for child in list(self.winfo_children()):
            try:
                child.destroy()
            except Exception:
                pass
        self.login_view = None
        self.users_view = None
        self.account_view = None
        self.sidebar = None
        self.buttons = {}
        self.content = None
        self.header_title = None
        self.header_notice = None
        self._active_module = None
        self._navigation_busy = False

    def report_callback_exception(self, exc_type, exc_value, exc_traceback):
        log_event("falha_interface", exc_value)
        messagebox.showerror(
            APP_NAME,
            "Ocorreu um erro na interface. Consulte o log de inicialização.",
            parent=self,
        )

    def destroy(self):
        self._closing = True
        self._login_attempt = None
        for name in ("_health_after_id", "_close_grace_after_id"):
            after_id = getattr(self, name, None)
            if after_id is not None:
                try:
                    self.after_cancel(after_id)
                except Exception:
                    pass
                setattr(self, name, None)
        runner = getattr(self, "runner", None)
        if runner is not None:
            try:
                runner.close()
            except Exception:
                pass
        api = getattr(self, "api", None)
        if api is not None:
            try:
                api.close()
            except Exception:
                pass
        self._clear_root()
        self._destroy_interpreter()

    def _destroy_interpreter(self):
        # Esta janela é a raiz exclusiva do interpretador. O CTk 5.2.2
        # mantém temporizadores globais de aparência e DPI após Tk.destroy.
        # Cancele os eventos Tcl antes de remover os comandos Python.
        for timer in self.tk.splitlist(self.tk.call("after", "info")):
            self.tk.call("after", "cancel", timer)
        super().destroy()
        appearance = ctk.AppearanceModeTracker
        scaling = ctk.ScalingTracker
        if self in appearance.app_list:
            appearance.app_list.remove(self)
        scaling.window_dpi_scaling_dict.pop(self, None)
        if not scaling.window_widgets_dict:
            scaling.update_loop_running = False
        if not appearance.app_list:
            appearance.update_loop_running = False
        gc.collect()  # Recolher ciclos de widgets na thread do Tcl.

    # -- indicador de conexão ----------------------------------------------
    def _schedule_health(self, delay: int | None = None) -> None:
        if self._closing:
            return
        if delay is None:
            delay = int(self.config.health_interval_ms)
        if self._health_after_id is not None:
            try:
                self.after_cancel(self._health_after_id)
            except Exception:
                pass
            self._health_after_id = None
        try:
            self._health_after_id = self.after(max(0, int(delay)), self._check_health_now)
        except Exception:
            self._closing = True

    def _check_health_now(self) -> None:
        self._health_after_id = None
        if self._closing or self._health_inflight:
            return
        if self._login_attempt is not None or self._logout_inflight:
            self._schedule_health()
            return
        if self._last_successful_health is None:
            self._connection_state = ("checking", "Conexão: verificando servidor...")
            self._render_connection_state()
        self._health_inflight = True
        self.runner.submit(self.api.health, self._health_ok, self._health_failed)

    def _health_ok(self, _result) -> None:
        self._health_inflight = False
        if self._closing:
            return
        self._last_successful_health = perf_counter()
        self._connection_state = ("connected", "Conexão: servidor disponível")
        self._render_connection_state()
        self._schedule_health()

    def _health_failed(self, exc: BaseException) -> None:
        self._health_inflight = False
        if self._closing:
            return
        self._connection_state = self._connection_from_error(exc)
        self._render_connection_state()
        self._schedule_health()

    @staticmethod
    def _connection_from_error(exc: BaseException) -> tuple[str, str]:
        if isinstance(exc, TlsError):
            return ("tls", "Conexão TLS não confiável")
        if isinstance(exc, ServerTimeoutError):
            return ("offline", "Servidor indisponível (tempo esgotado)")
        return ("offline", "Servidor indisponível")

    def _render_connection_state(self) -> None:
        state, text = self._connection_state
        if self._alive(self.login_view):
            self.login_view.set_connection(state, text)
        label = getattr(self, "connection_label", None)
        if self._alive(label):
            colors = {
                "connected": C["primary"],
                "checking": C["muted"],
                "offline": C["danger"],
                "tls": C["danger"],
            }
            label.configure(
                text=text, text_color=colors.get(state, C["muted"])
            )

    # -- login --------------------------------------------------------------
    def _center_window(self, width: int, height: int) -> None:
        try:
            x = max(0, (self.winfo_screenwidth() - width) // 2)
            y = max(0, (self.winfo_screenheight() - height) // 2)
            self.geometry(f"{width}x{height}+{x}+{y}")
        except Exception:
            self.geometry(f"{width}x{height}")

    def _show_login(self, message: str = "") -> None:
        self._session_epoch += 1
        self._intents = (secrets.token_bytes(32), {})
        self._login_attempt = None
        self.authenticated = False
        self.user = None
        self.mandatory_pin_change = False
        self._logout_inflight = False
        self._close_after_logout = False
        self._clear_root()
        self.title("Gaúcha | Acesso ao sistema")
        try:
            self.resizable(False, False)
            self.minsize(400, 340)
        except Exception:
            pass
        self._center_window(480, 450)
        view = LoginView(
            self,
            on_submit=self._login_submit,
            on_cancel=self.close_session,
            on_check_connection=self._check_health_now,
        )
        view.pack(fill="both", expand=True)
        self.login_view = view
        self._render_connection_state()
        if message:
            view.set_message(message, danger=True)
        try:
            view.user_field.focus_set()
        except Exception:
            pass

    def _login_submit(self, username: str, pin: str) -> None:
        view = self.login_view
        if self._closing or not self._alive(view) or self._login_attempt is not None:
            return
        attempt = object()
        self._login_attempt = attempt

        def success(data):
            if (
                self._closing
                or self.login_view is not view
                or self._login_attempt is not attempt
            ):
                return
            self._login_attempt = None
            view.mark_accepted()
            self._on_login_success(data)

        def failure(exc):
            if (
                self._closing
                or self.login_view is not view
                or self._login_attempt is not attempt
            ):
                return
            self._login_attempt = None
            self._on_login_failure(view, exc)

        self.runner.submit(lambda api=self.api: api.login(username, pin), success, failure, owner=view)

    def _on_login_failure(self, view: LoginView, exc: BaseException) -> None:
        if isinstance(exc, AuthenticationError):
            message = "Usuário ou PIN inválidos."
        else:
            message = friendly_error(exc)
        if isinstance(exc, (TlsError, ServerTimeoutError)):
            self._connection_state = self._connection_from_error(exc)
            self._render_connection_state()
        log_event("login_recusado")
        view.show_error(message)

    def _on_login_success(self, data: dict) -> None:
        self._session_epoch += 1
        self.authenticated = True
        self.user = {
            "id_usuario": data.get("id_usuario"),
            "usuario": data.get("usuario", ""),
            "nome": data.get("nome", ""),
            "trocar_pin": bool(data.get("trocar_pin", False)),
            "expira_em": data.get("expira_em"),
            "expira_inatividade_em": data.get("expira_inatividade_em"),
            "ativo": True,
        }
        if self._alive(self.login_view):
            self.login_view.destroy()
        self.login_view = None
        log_event("login_autorizado")
        self.title(f"{APP_NAME} • {self.user['nome']}")
        self.resizable(True, True)
        self.minsize(960, 640)
        self.geometry("1200x760+0+0")
        if self.user["trocar_pin"]:
            self._build_mandatory_account_change()
        else:
            self._build_dashboard()

    # -- painel -------------------------------------------------------------
    def _user_identification(self) -> str:
        user = self.user or {}
        return (
            f"Usuário: {user.get('nome', '')} ({user.get('usuario', '')}) "
            f"• id {user.get('id_usuario', '')}"
        )

    def _build_dashboard(self) -> None:
        self._clear_root()
        self.mandatory_pin_change = False
        self._active_module = None
        self._navigation_busy = False
        self.sidebar_visible = True
        self.fullscreen = False
        self.grid_columnconfigure(1, weight=1)
        self.grid_rowconfigure(0, weight=0)
        self.grid_rowconfigure(1, weight=1)

        self.sidebar = NativeFrame(
            self, width=232, corner_radius=0, fg_color=C["sidebar"]
        )
        self.sidebar.grid(row=0, column=0, rowspan=2, sticky="nsew")
        self.sidebar.grid_propagate(False)
        self.sidebar.grid_columnconfigure(0, weight=1)
        self.sidebar.grid_rowconfigure(3 + len(NAV), weight=1)
        NativeLabel(
            self.sidebar,
            text="Gaúcha",
            font=(FONT, 32, "bold"),
            text_color=C["sidebar_text"],
            anchor="w",
        ).grid(row=0, column=0, padx=20, pady=(24, 0), sticky="ew")
        NativeLabel(
            self.sidebar,
            text="ALIMENTAÇÃO COLETIVA",
            font=(FONT, 11),
            text_color=C["sidebar_text"],
        ).grid(row=1, column=0, padx=20, sticky="w")
        NativeLabel(
            self.sidebar,
            text="SEGURANÇA DO TRABALHO",
            font=(FONT, 11, "bold"),
            text_color=C["sidebar_text"],
        ).grid(row=2, column=0, padx=20, pady=(26, 10), sticky="w")
        self.buttons = {}
        for row, name in enumerate(NAV, 3):
            button = NativeButton(
                self.sidebar,
                text=name,
                anchor="w",
                font=(FONT, 14),
                height=38,
                fg_color="transparent",
                hover_color=C["primary_hover"],
                text_color=C["sidebar_text"],
                command=lambda n=name: self.request_navigation(n),
            )
            button.grid(row=row, column=0, sticky="ew", padx=12, pady=2)
            self.buttons[name] = button
        NativeLabel(
            self.sidebar,
            text=f"Uso interno • v{__version__}",
            font=(FONT, 12),
            text_color=C["sidebar_text"],
        ).grid(row=4 + len(NAV), column=0, pady=16)

        self.toolbar = NativeFrame(
            self, fg_color=C["background"], corner_radius=0
        )
        self.toolbar.grid(row=0, column=1, sticky="ew", padx=30, pady=(12, 0))
        self.toolbar.grid_columnconfigure(2, weight=1)
        self.menu_toggle = NativeButton(
            self.toolbar,
            text="Recolher menu",
            width=145,
            height=32,
            fg_color=C["primary"],
            hover_color=C["primary_hover"],
            command=self.toggle_sidebar,
        )
        self.menu_toggle.grid(row=0, column=0, sticky="w", padx=(0, 8))
        self.connection_label = NativeLabel(
            self.toolbar, text="", text_color=C["muted"]
        )
        self.connection_label.grid(row=0, column=1, sticky="w", padx=(0, 12))
        self.user_label = NativeLabel(
            self.toolbar,
            text=self._user_identification(),
            font=(FONT, 13, "bold"),
            text_color=C["text"],
        )
        self.user_label.grid(row=0, column=2, sticky="e", padx=(0, 10))
        self.account_button = NativeButton(
            self.toolbar,
            text="Alterar PIN",
            width=105,
            height=32,
            fg_color=C["surface"],
            hover_color=C["border"],
            text_color=C["text"],
            border_width=1,
            border_color=C["border"],
            command=self.show_account,
        )
        self.account_button.grid(row=0, column=3, sticky="e", padx=(0, 8))
        self.fullscreen_toggle = NativeButton(
            self.toolbar,
            text="Tela cheia (F11)",
            width=145,
            height=32,
            fg_color=C["surface"],
            hover_color=C["border"],
            text_color=C["text"],
            border_width=1,
            border_color=C["border"],
            command=self.toggle_fullscreen,
        )
        self.fullscreen_toggle.grid(row=0, column=4, sticky="e")
        self.logout_button = NativeButton(
            self.toolbar,
            text="Sair",
            width=70,
            height=32,
            fg_color=C["muted"],
            command=self.logout,
        )
        self.logout_button.grid(row=0, column=5, padx=(8, 0))

        self.content = FastScrollFrame(self, fg_color=C["background"])
        self.content.grid(row=1, column=1, sticky="nsew", padx=18, pady=(4, 16))
        self.content.grid_columnconfigure((0, 1), weight=1)
        for sequence in ("<MouseWheel>", "<Button-4>", "<Button-5>"):
            self.bind(sequence, self.content.wheel, add="+")
        self.header_title = NativeLabel(
            self.content, text="", font=(FONT, 28, "bold"), text_color=C["text"]
        )
        self.header_title.grid(row=0, column=0, columnspan=2, sticky="w", padx=12, pady=(8, 4))
        self.header_notice = NativeLabel(
            self.content,
            text="AMBIENTE DE DESENVOLVIMENTO • Use apenas dados fictícios.",
            font=(FONT, 13, "bold"),
            text_color=C["danger"],
            wraplength=550,
            justify="left",
        )
        if not is_production():
            self.header_notice.grid(
                row=1, column=0, columnspan=2, sticky="w", padx=12, pady=(0, 10)
            )
        self._render_connection_state()
        self.navigate(DEFAULT_MODULE)

    def _build_mandatory_account_change(self) -> None:
        self._clear_root()
        self.mandatory_pin_change = True
        self.grid_columnconfigure(0, weight=1)
        self.grid_rowconfigure(1, weight=1)
        header = NativeFrame(self, fg_color=C["background"], corner_radius=0)
        header.grid(row=0, column=0, sticky="ew", padx=30, pady=(12, 0))
        header.grid_columnconfigure(1, weight=1)
        NativeLabel(
            header,
            text=f"Gaúcha • v{__version__}",
            font=(FONT, 16, "bold"),
            text_color=C["primary"],
        ).grid(row=0, column=0, sticky="w")
        self.user_label = NativeLabel(
            header,
            text=self._user_identification(),
            font=(FONT, 13, "bold"),
            text_color=C["text"],
        )
        self.user_label.grid(row=0, column=1, sticky="e", padx=(0, 10))
        self.connection_label = NativeLabel(header, text="", text_color=C["muted"])
        self.connection_label.grid(row=0, column=2, sticky="e", padx=(0, 10))
        self.logout_button = NativeButton(
            header,
            text="Sair",
            width=70,
            height=32,
            fg_color=C["muted"],
            command=self.logout,
        )
        self.logout_button.grid(row=0, column=3, sticky="e")
        body = NativeFrame(self, fg_color=C["background"])
        body.grid(row=1, column=0, sticky="nsew", padx=30, pady=(8, 16))
        body.grid_columnconfigure(0, weight=1)
        self.account_view = AccountView(
            body,
            self.api,
            self.runner,
            self.user,
            mandatory=True,
            on_changed=self._on_mandatory_pin_changed,
            on_auth_error=self._handle_auth_error_from_view,
        )
        self.account_view.grid(row=0, column=0, sticky="ew")
        self._render_connection_state()

    # -- navegação ----------------------------------------------------------
    def request_navigation(self, name: str) -> None:
        if self._navigation_busy:
            return
        self.request_navigation_after(name)

    def request_navigation_after(self, name: str) -> None:
        if self._navigation_busy or self._closing:
            return
        self._navigation_busy = True
        try:
            self.navigate(name)
        finally:
            self._navigation_busy = False

    def _highlight_navigation(self, name: str | None) -> None:
        for label, button in self.buttons.items():
            selected = label == name
            try:
                button.configure(
                    fg_color=C["accent"] if selected else "transparent",
                    hover_color=C["accent_hover"] if selected else C["primary_hover"],
                    text_color=C["text"] if selected else C["sidebar_text"],
                )
            except Exception:
                pass

    def _clear_content(self) -> None:
        for child in list(self.content.winfo_children()):
            if child in (self.header_title, self.header_notice):
                continue
            try:
                child.destroy()
            except Exception:
                pass
        self.users_view = None
        self.account_view = None
        canvas = getattr(self.content, "_parent_canvas", None)
        if canvas is not None:
            try:
                canvas.yview_moveto(0)
            except Exception:
                pass

    def navigate(self, name: str) -> None:
        if not self.authenticated or self.mandatory_pin_change or self.content is None:
            return
        started = perf_counter()
        self._clear_content()
        self._active_module = name
        self._highlight_navigation(name)
        self.header_title.configure(text=name)
        if name == "Usuários":
            view = UsersView(
                self.content,
                self.api,
                self.runner,
                self.user,
                on_auth_error=self._handle_auth_error_from_view,
                intents=self._intents,
            )
            self.users_view = view
            view.grid(row=2, column=0, columnspan=2, sticky="ew", padx=12)
        else:
            NativeLabel(
                self.content,
                text=(
                    f"O módulo “{name}” não está disponível na Entrega 1 da versão 2.0.\n"
                    "Nenhum banco de dados local é utilizado pelo cliente: os módulos "
                    "operacionais serão migrados para a API nas próximas entregas."
                ),
                font=(FONT, 15),
                text_color=C["muted"],
                wraplength=680,
                justify="left",
            ).grid(row=2, column=0, columnspan=2, sticky="w", padx=12, pady=16)
        log_event(
            f"navegacao_v2_{name} | {round((perf_counter() - started) * 1000)}ms"
        )

    def show_account(self) -> None:
        if not self.authenticated or self.mandatory_pin_change or self.content is None:
            return
        self._clear_content()
        self._active_module = None
        self._highlight_navigation(None)
        self.header_title.configure(text="Minha conta")
        self.account_view = AccountView(
            self.content,
            self.api,
            self.runner,
            self.user,
            mandatory=False,
            on_changed=self._on_account_changed,
            on_auth_error=self._handle_auth_error_from_view,
        )
        self.account_view.grid(row=2, column=0, columnspan=2, sticky="ew", padx=12, pady=8)

    def _on_account_changed(self) -> None:
        if self.authenticated:
            self.user["trocar_pin"] = False
            if self._alive(getattr(self, "user_label", None)):
                self.user_label.configure(text=self._user_identification())

    def _on_mandatory_pin_changed(self) -> None:
        if not self.authenticated:
            return
        self.user["trocar_pin"] = False
        self._build_dashboard()

    def _handle_auth_error_from_view(self, exc: BaseException) -> None:
        if self._closing:
            return
        if getattr(exc, "stale", False):
            # Resposta de uma sessão antiga não pode derrubar a sessão atual.
            return
        if isinstance(exc, PinChangeRequiredError):
            if self.authenticated:
                self.user["trocar_pin"] = True
                self._build_mandatory_account_change()
            return
        if isinstance(exc, SessionExpiredError):
            if not self.authenticated:
                return
            self.api.clear_session()
            self._show_login("Sessão expirada. Entre novamente.")
            self._connection_state = ("checking", "Conexão: verificando servidor...")
            self._render_connection_state()
            self._schedule_health(0)

    # -- aparência / menu ---------------------------------------------------
    def toggle_sidebar(self) -> None:
        if self.sidebar is None:
            return
        self.sidebar_visible = not self.sidebar_visible
        if self.sidebar_visible:
            self.sidebar.grid()
        else:
            self.sidebar.grid_remove()
        self.menu_toggle.configure(
            text="Recolher menu" if self.sidebar_visible else "Mostrar menu"
        )

    def set_fullscreen(self, enabled: bool) -> None:
        self.attributes("-fullscreen", bool(enabled))
        self.fullscreen = bool(enabled)
        button = getattr(self, "fullscreen_toggle", None)
        if self._alive(button):
            button.configure(
                text="Sair da tela cheia (F11)" if enabled else "Tela cheia (F11)"
            )

    def toggle_fullscreen(self, _event=None):
        self.set_fullscreen(not self.fullscreen)
        return "break"

    def exit_fullscreen(self, _event=None):
        if self.fullscreen:
            self.set_fullscreen(False)
            return "break"
        return None

    def _toggle_fullscreen_event(self, event=None):
        if self._alive(getattr(self, "fullscreen_toggle", None)):
            return self.toggle_fullscreen(event)
        return None

    def _exit_fullscreen_event(self, event=None):
        if self._alive(getattr(self, "fullscreen_toggle", None)):
            return self.exit_fullscreen(event)
        return None

    # -- logout -------------------------------------------------------------
    def logout(self) -> None:
        if self._logout_inflight or self._closing:
            return
        if not self.authenticated or not self.api.is_authenticated:
            self._complete_logout(close_after=False, epoch=self._session_epoch)
            return
        self._logout_inflight = True
        epoch = self._session_epoch
        button = getattr(self, "logout_button", None)
        if self._alive(button):
            try:
                button.configure(state="disabled")
            except Exception:
                pass

        def done(_result=None):
            self._complete_logout(close_after=False, epoch=epoch)

        def failed(_exc):
            self._complete_logout(close_after=False, epoch=epoch)

        self.runner.submit(self.api.logout, done, failed)

    def _complete_logout(self, close_after: bool, epoch: int | None = None) -> None:
        if self._closing:
            return
        if epoch is not None and epoch != self._session_epoch:
            return
        self.api.clear_session()
        self._logout_inflight = False
        if close_after or self._close_after_logout:
            self._finish_close()
            return
        log_event("logout_realizado")
        self._show_login("Sessão encerrada com segurança.")
        self._close_after_logout = False
        self._schedule_health(0)

    def _schedule_close_grace(self, milliseconds: int = 800) -> None:
        if self._closing or self._close_grace_after_id is not None:
            return
        try:
            self._close_grace_after_id = self.after(
                max(0, int(milliseconds)), self._finish_close
            )
        except Exception:
            self._finish_close()

    def close_session(self) -> None:
        if self._closing:
            return
        if self._logout_inflight:
            self._close_after_logout = True
            try:
                self.withdraw()
            except Exception:
                pass
            self._schedule_close_grace()
            return
        if self.authenticated and self.api.is_authenticated:
            self._logout_inflight = True
            self._close_after_logout = True
            # Oculta imediatamente; o encerramento não depende do servidor.
            try:
                self.withdraw()
            except Exception:
                pass
            self._schedule_close_grace()

            def finish(_result=None):
                self._finish_close()

            def finish_error(_exc):
                self._finish_close()

            self.runner.submit(self.api.logout, finish, finish_error)
            return
        self._finish_close()

    def _finish_close(self) -> None:
        if self._closing:
            return
        self._closing = True
        self._login_attempt = None
        if self._close_grace_after_id is not None:
            try:
                self.after_cancel(self._close_grace_after_id)
            except Exception:
                pass
            self._close_grace_after_id = None
        api = getattr(self, "api", None)
        if api is not None:
            api.clear_session()
        log_event("cliente_v2_encerrado")
        self.destroy()
