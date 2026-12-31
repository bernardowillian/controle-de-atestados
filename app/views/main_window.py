"""Janela principal do cliente 2.0: exclusivamente HTTP/HTTPS, sem banco local."""
from __future__ import annotations

import gc
import secrets
from time import perf_counter

import customtkinter as ctk

from app import __version__
from app.client.config import ClientConfig
from app.client.errors import (
    AuthenticationError,
    ClientConfigError,
    EnvironmentMismatchError,
    IncompatibleServerError,
    PinChangeRequiredError,
    ServerTimeoutError,
    SessionExpiredError,
    TlsError,
)
from app.client.http import ApiClient
from app.client.intents import Intents
from app.client.opener import cleanup as cleanup_temporary
from app.client.worker import BackgroundRunner
from app.services import preference_rules
from app.services.startup_log import log_event
from app.theme import APP_NAME, COLORS as C, FONT, FONTS, SIZES
from app.views import dialogs
from app.views.account_v2 import AccountView, friendly_error
from app.views.atestados_v2 import AtestadosView
from app.views.backup_v2 import BackupView
from app.views.catalogs_v2 import CatalogView
from app.views.cats_v2 import CatsView
from app.views.login_v2 import LoginView
from app.views.overview_v2 import OverviewView
from app.views.reports_v2 import ReportsView
from app.views.settings_v2 import SettingsView
from app.views.native_widgets import (
    Frame as NativeFrame,
    Label as NativeLabel,
    pixels,
)
from app.views.sidebar import Sidebar
from app.views.ui import ActionButton, style_ttk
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
DEFAULT_MODULE = "Visão geral"
NAV_ICONS = {
    "Visão geral": "overview", "Funcionários": "employees", "Unidades": "units", "Cargos": "roles",
    "Médicos": "doctors", "Atestados": "certificates", "Controle de CAT": "cat",
    "Relatórios": "reports", "Backup": "backup", "Configurações": "settings", "Usuários": "users",
}
MODULE_TITLES = {"Usuários": "Gerenciamento de usuários"}
CATALOG_MODULES = {
    "Funcionários": "funcionarios",
    "Unidades": "unidades",
    "Cargos": "cargos",
    "Médicos": "medicos",
}
DOCUMENT_MODULES = {"Atestados": AtestadosView, "Controle de CAT": CatsView}
MANAGEMENT_MODULES = {"Visão geral": OverviewView, "Relatórios": ReportsView}
SYSTEM_MODULES = ("Backup", "Configurações")
RECORD_MODULES = {"atestados": "Atestados", "cats": "Controle de CAT"}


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
        self.sidebar: Sidebar | None = None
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
        self.catalog_views: dict = {}
        self._retained: dict | None = None  # rascunhos de uma sessão expirada
        self._pending_backups: dict = {}  # cópias salvas sem registro, por conta
        self.table_prefs: dict = {}  # colunas das tabelas; somente memória, por sessão
        self.preferences = preference_rules.normalize(None)
        self._revision_after_id = None
        self._revision_inflight = False
        self._logout_inflight = False
        self._close_after_logout = False
        self._closing = False
        self._session_epoch = 0
        self._login_attempt = None
        self._close_grace_after_id = None
        self._connection_state = ("checking", "Verificando servidor...")
        self._last_successful_health = None

        try:
            self.config = (config or ClientConfig.load()).validated()
            self.api = api or ApiClient(self.config)
        except ClientConfigError:
            self._closing = True
            self._destroy_interpreter()
            raise

        self.runner = BackgroundRunner(
            self,
            max_workers=self.config.worker_threads,
        )
        self.environment = self.config.ambiente or "desenvolvimento"
        self.app_name = APP_NAME + (" [HOMOLOGAÇÃO]" if self.environment == "homologacao" else "")
        self.title(self.app_name)
        style_ttk(self)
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
        self._cancel_revision()
        self.catalog_views = {}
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
        if self._closing or getattr(self, "_reporting_error", False):
            return
        self._reporting_error = True  # uma falha dentro do aviso não abre outro
        try:
            dialogs.notify(self, "error", "Erro na interface",
                           "Ocorreu um erro na interface. Consulte o log de inicialização.")
        finally:
            self._reporting_error = False

    def destroy(self):
        self._closing = True
        self._login_attempt = None
        for name in ("_health_after_id", "_close_grace_after_id", "_revision_after_id"):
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
        cleanup_temporary(getattr(self, "environment", None))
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
            self._connection_state = ("checking", "Verificando servidor...")
            self._render_connection_state()
        self._health_inflight = True
        self.runner.submit(self.api.health, self._health_ok, self._health_failed)

    def _health_ok(self, _result) -> None:
        self._health_inflight = False
        if self._closing:
            return
        self._last_successful_health = perf_counter()
        self._connection_state = ("connected", "Servidor conectado")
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
        if isinstance(exc, EnvironmentMismatchError):
            return ("tls", "Servidor de outro ambiente")
        if isinstance(exc, IncompatibleServerError):
            return ("tls", "Versão incompatível com o servidor")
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
            # Símbolo e texto: o estado não depende só da cor.
            symbol = {"connected": "●", "checking": "○"}.get(state, "▲")
            label.configure(
                text=f"{symbol} {text}", text_color=colors.get(state, C["muted"])
            )

    # -- atualização entre clientes ----------------------------------------
    def _cancel_revision(self) -> None:
        if getattr(self, "_revision_after_id", None) is not None:
            try:
                self.after_cancel(self._revision_after_id)
            except Exception:
                pass
        self._revision_after_id = None
        self._revision_inflight = False

    def _schedule_revision(self) -> None:
        if not self._closing:
            self._revision_after_id = self.after(
                int(self.config.health_interval_ms), self._check_revision)

    def _check_revision(self) -> None:
        """Consulta leve enquanto um cadastro está visível; não renova a sessão."""
        self._revision_after_id = None
        if self._closing or not self.authenticated:
            return
        view = self.catalog_views.get(self._active_module)
        if view is None or self._revision_inflight or self._logout_inflight:
            self._schedule_revision()
            return
        self._revision_inflight = True
        # Telas gerenciais também acompanham a virada do dia no servidor.
        managed = hasattr(view, "check_state")

        def success(value):
            self._revision_inflight = False
            (view.check_state if managed else view.check_revision)(value)

        def failure(exc):
            self._revision_inflight = False
            if isinstance(exc, (SessionExpiredError, PinChangeRequiredError)):
                self._handle_auth_error_from_view(exc)
            elif managed:
                view.mark_stale(exc)

        self.runner.submit(
            lambda api=self.api: api.revision_info() if managed else api.revision(),
            success, failure, owner=view)
        self._schedule_revision()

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
        cleanup_temporary(self.environment)  # cópias de anexos abertos em sessões anteriores
        self._intents = (secrets.token_bytes(32), {})
        self.table_prefs = {}
        self._login_attempt = None
        self.authenticated = False
        self.user = None
        self.mandatory_pin_change = False
        self._logout_inflight = False
        self._close_after_logout = False
        self._clear_root()
        self.title("Gaúcha | Acesso ao sistema" + (
            " [HOMOLOGAÇÃO]" if self.environment == "homologacao" else ""))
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
            environment=self.environment,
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
        if isinstance(exc, (TlsError, ServerTimeoutError, EnvironmentMismatchError,
                            IncompatibleServerError)):
            self._connection_state = self._connection_from_error(exc)
            self._render_connection_state()
        log_event("login_recusado")
        view.show_error(message)

    def _on_login_success(self, data: dict) -> None:
        self._session_epoch += 1
        self.table_prefs = {}  # cada sessão começa no padrão
        # Preferências são da conta: vêm do servidor a cada autenticação.
        self.preferences = preference_rules.normalize(data.get("preferencias"))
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
        if self._retained and self._retained["user_id"] != self.user["id_usuario"]:
            self._retained = None  # outro usuário nunca recebe o rascunho
        if self._alive(self.login_view):
            self.login_view.destroy()
        self.login_view = None
        log_event("login_autorizado")
        self.title(f"{self.app_name} • {self.user['nome']}")
        self.resizable(True, True)
        screen_w, screen_h = self.winfo_screenwidth(), self.winfo_screenheight()
        width, height = min(pixels(self, 1280), screen_w), min(pixels(self, 800), screen_h - 48)
        # Em pixels físicos, para caber em 1280x720 mesmo com escala de 125%.
        self.minsize(min(1024, screen_w), min(600, screen_h - 48))
        self.geometry(f"{width}x{height}+0+0")
        if self.user["trocar_pin"]:
            self._build_mandatory_account_change()
        else:
            self._build_dashboard()

    # -- painel -------------------------------------------------------------
    def _user_identification(self) -> str:
        user = self.user or {}
        return user.get("nome", "")

    def _build_dashboard(self) -> None:
        self._clear_root()
        self.mandatory_pin_change = False
        self._active_module = None
        self._navigation_busy = False
        self.sidebar_visible = True
        self.fullscreen = False
        self.grid_columnconfigure(0, weight=0)
        self.grid_columnconfigure(1, weight=1)
        self.grid_rowconfigure(0, weight=0)
        self.grid_rowconfigure(1, weight=1)

        self.sidebar = Sidebar(self, [(name, NAV_ICONS[name]) for name in NAV],
                               self.request_navigation, self.toggle_sidebar,
                               f"Uso interno • v{__version__}")
        self.sidebar.grid(row=0, column=0, rowspan=2, sticky="nsew")
        self.buttons = self.sidebar.buttons

        self.toolbar = NativeFrame(self, fg_color=C["surface"], corner_radius=0)
        self.toolbar.grid(row=0, column=1, sticky="ew")
        self.toolbar.grid_columnconfigure(1, weight=1)
        self.connection_label = NativeLabel(self.toolbar, text="", text_color=C["muted"],
                                            font=FONTS["small"])
        self.connection_label.grid(row=0, column=0, sticky="w", padx=(16, 12), pady=8)
        self.user_label = NativeLabel(self.toolbar, text=self._user_identification(),
                                      font=FONTS["body_bold"])
        self.user_label.grid(row=0, column=2, sticky="e", padx=(0, 16))
        self.fullscreen_toggle = ActionButton(
            self.toolbar, "Tela cheia", self.toggle_fullscreen, kind="neutral",
            icon="fullscreen", tooltip="Alternar tela cheia (F11)")
        self.fullscreen_toggle.grid(row=0, column=3, sticky="e", pady=6)
        self.logout_button = ActionButton(self.toolbar, "Sair", self.logout, kind="danger",
                                          icon="logout")
        self.logout_button.grid(row=0, column=4, padx=(8, 16), pady=6)

        self.content = NativeFrame(self, fg_color=C["background"])
        self.content.grid(row=1, column=1, sticky="nsew", padx=20, pady=(4, 12))
        # Coluna única: assim o conteúdo encolhe junto com a janela.
        self.content.grid_columnconfigure(0, weight=1)
        self.content.grid_rowconfigure(1, weight=1)
        self.header = NativeFrame(self.content)
        self.header.grid(row=0, column=0, sticky="ew")
        self.header.grid_columnconfigure(0, weight=1)
        self.header_title = NativeLabel(self.header, text="", font=FONTS["title"])
        self.header_title.grid(row=0, column=0, sticky="w", pady=(4, 2))
        self.header_notice = NativeLabel(
            self.header,
            text=("AMBIENTE DE HOMOLOGAÇÃO" if self.environment == "homologacao"
                  else "AMBIENTE DE DESENVOLVIMENTO") + " • Use apenas dados fictícios.",
            font=FONTS["small"],
            text_color=C["danger"],
        )
        if self.environment != "producao":
            self.header_notice.grid(row=0, column=1, sticky="e")
        self._render_connection_state()
        if self.preferences["menu_recolhido"]:
            self.toggle_sidebar()
        self.navigate(preference_rules.SCREENS.get(self.preferences["tela_inicial"],
                                                   DEFAULT_MODULE))
        self._restore_drafts()
        self._schedule_revision()

    def _build_mandatory_account_change(self) -> None:
        self._clear_root()
        self.mandatory_pin_change = True
        self.grid_columnconfigure(0, weight=1)
        self.grid_columnconfigure(1, weight=0)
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
        self.logout_button = ActionButton(header, "Sair", self.logout, kind="danger",
                                          icon="logout")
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
        if self.sidebar is not None:
            self.sidebar.select(name)

    def _clear_content(self) -> None:
        for child in list(self.content.winfo_children()):
            if child is self.header:
                continue
            if child in self.catalog_views.values():
                # Mantém lista e formulário em edição durante a sessão.
                child.grid_remove()
                continue
            try:
                child.destroy()
            except Exception:
                pass
        self.users_view = None
        self.account_view = None

    def navigate(self, name: str) -> None:
        if not self.authenticated or self.mandatory_pin_change or self.content is None:
            return
        started = perf_counter()
        self._clear_content()
        self._active_module = name
        self._highlight_navigation(name)
        self.header_title.configure(text=MODULE_TITLES.get(name, name))
        if name == "Usuários":
            view = UsersView(
                self.content,
                self.api,
                self.runner,
                self.user,
                on_auth_error=self._handle_auth_error_from_view,
                intents=self._intents,
                on_self_changed=self._on_self_changed,
            )
            self.users_view = view
            view.grid(row=1, column=0, sticky="nsew", pady=(6, 0))
        elif (name in CATALOG_MODULES or name in DOCUMENT_MODULES or name in MANAGEMENT_MODULES
              or name in SYSTEM_MODULES):
            view = self.catalog_views.get(name)
            if view is None:
                view = self.catalog_views[name] = self._create_view(name)
            else:
                getattr(view, "on_return", view.refresh)()
            view.grid(row=1, column=0, sticky="nsew", pady=(6, 0))
        else:
            NativeLabel(
                self.content,
                text=(
                    f"O módulo “{name}” não está disponível nesta etapa da versão 2.0.\n"
                    "Nenhum banco de dados local é utilizado pelo cliente: os módulos "
                    "operacionais serão migrados para a API nas próximas entregas."
                ),
                font=(FONT, 15),
                text_color=C["muted"],
                wraplength=680,
                justify="left",
            ).grid(row=1, column=0, sticky="nw", pady=16)
        log_event(
            f"navegacao_v2_{name} | {round((perf_counter() - started) * 1000)}ms"
        )

    def _create_view(self, name: str):
        options = dict(on_auth_error=self._handle_auth_error_from_view)
        if name == "Configurações":
            return SettingsView(self.content, self.api, self.runner, Intents(*self._intents),
                                window=self, **options)
        if name == "Backup":
            return BackupView(self.content, self.api, self.runner, Intents(*self._intents),
                              user_id=self.user["id_usuario"], pending=self._pending_backups,
                              **options)
        if name in MANAGEMENT_MODULES:
            return MANAGEMENT_MODULES[name](
                self.content, self.api, self.runner, on_open_record=self.open_record, **options)
        if name in DOCUMENT_MODULES:
            return DOCUMENT_MODULES[name](
                self.content, self.api, self.runner, Intents(*self._intents), **options)
        return CatalogView(self.content, self.api, self.runner, CATALOG_MODULES[name],
                           Intents(*self._intents), **options)

    def open_record(self, resource: str, record_id: int) -> None:
        """Abre um registro a partir da Visão Geral ou de um relatório.

        A tela de origem fica guardada com os filtros; o rascunho de outro registro, se houver,
        é preservado pela própria tela de destino.
        """
        name = RECORD_MODULES[resource]
        self.request_navigation(name)
        view = self.catalog_views.get(name)
        if view is None or self._active_module != name:
            return
        if view.busy:
            view._open_editor()
        else:
            view.refresh(then=lambda: view.show_record(record_id))

    # -- rascunhos através da expiração da sessão ---------------------------
    def _retain_drafts(self) -> None:
        """Somente memória. Sem PIN nem token: apenas o que foi digitado nos módulos."""
        if self.user is None:
            return
        modules = {}
        for name, view in self.catalog_views.items():
            if self._alive(view):
                drafts = view.export_drafts()
                if drafts:
                    modules[name] = drafts
        if modules:
            self._retained = {"user_id": self.user["id_usuario"], "modules": modules,
                              "intents": self._intents, "active": self._active_module}

    def _restore_drafts(self) -> None:
        retained, self._retained = self._retained, None
        if not retained or retained["user_id"] != self.user["id_usuario"]:
            return
        # As chaves de idempotência continuam as mesmas para o mesmo usuário.
        self._intents = retained["intents"]
        for name, drafts in retained["modules"].items():
            view = self.catalog_views[name] = self._create_view(name)
            view.grid(row=1, column=0, sticky="nsew", pady=(6, 0))
            view.import_drafts(drafts)
            view.grid_remove()
        total = sum(len(d) for d in retained["modules"].values())
        active = retained["active"]
        self.navigate(active if active in retained["modules"] else next(iter(retained["modules"])))
        self.after_idle(lambda: self.authenticated and dialogs.notify(
            self, "confirm", "Rascunhos recuperados",
            f"{total} formulário(s) não salvo(s) voltaram em: "
            f"{', '.join(retained['modules'])}. Use Retomar formulário; a situação atual do "
            "registro será conferida antes de salvar."))

    def _on_self_changed(self, account: dict) -> None:
        """A própria conta foi editada no gerenciamento de usuários."""
        if not self.authenticated:
            return
        self.user.update(nome=account.get("nome", self.user["nome"]),
                         usuario=account.get("login", self.user["usuario"]))
        self.title(f"{self.app_name} • {self.user['nome']}")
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
        if self._logout_inflight and isinstance(exc, SessionExpiredError):
            # A saída foi pedida: o 401 de uma consulta concorrente não a transforma em
            # expiração, que guardaria rascunhos. O retorno do logout conclui.
            return
        if isinstance(exc, PinChangeRequiredError):
            if self.authenticated:
                self._retain_drafts()
                self.user["trocar_pin"] = True
                self._build_mandatory_account_change()
            return
        if isinstance(exc, SessionExpiredError):
            if not self.authenticated:
                return
            self._retain_drafts()
            self.api.clear_session()
            self._show_login(
                "Sessão expirada. Entre novamente com a mesma conta para recuperar os rascunhos."
                if self._retained else "Sessão expirada. Entre novamente.")
            self._connection_state = ("checking", "Verificando servidor...")
            self._render_connection_state()
            self._schedule_health(0)

    # -- aparência / menu ---------------------------------------------------
    def toggle_sidebar(self) -> None:
        """Só muda a apresentação: nenhuma tela é recriada e nada é requisitado."""
        if self.sidebar is None:
            return
        self.sidebar_visible = not self.sidebar_visible
        self.sidebar.set_expanded(self.sidebar_visible)

    def set_fullscreen(self, enabled: bool) -> None:
        self.attributes("-fullscreen", bool(enabled))
        self.fullscreen = bool(enabled)
        button = getattr(self, "fullscreen_toggle", None)
        if self._alive(button):
            button.configure(text="Sair da tela cheia" if enabled else "Tela cheia")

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
    def has_unsaved(self) -> bool:
        views = [*self.catalog_views.values(), self.users_view]
        return any(self._alive(v) and v.has_unsaved() for v in views)

    def _may_discard(self, leave: str) -> bool:
        if not (self.authenticated and self.has_unsaved()):
            return True
        title = "Alterações não salvas"
        pending = [v for v in (*self.catalog_views.values(), self.users_view)
                   if self._alive(v) and v.has_unsaved()]
        if all(isinstance(v, BackupView) for v in pending):
            # Aqui nada foi digitado, e sair interrompe de fato a cópia.
            message = f"Há um backup em andamento. {leave} cancela a cópia: nenhum arquivo é salvo."
            yes, title = f"Cancelar backup e {leave.lower()}", "Backup em andamento"
        else:
            message = ("Há formulários com alterações não salvas ou envios sem resposta. "
                       f"{leave} descarta o preenchimento; o que já foi enviado não é cancelado.")
            yes = f"Descartar e {leave.lower()}"
        accepted = dialogs.discard(self, message, yes=yes, no="Voltar ao sistema",
                                   title=title)
        return accepted and not self._closing

    def logout(self) -> None:
        if self._logout_inflight or self._closing or not self._may_discard("Sair"):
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
        self._retained = None  # saída explícita: nada é guardado
        leaving = (self.user or {}).get("id_usuario")
        if close_after or self._close_after_logout:
            self._finish_close()
            return
        log_event("logout_realizado")
        self._show_login("Sessão encerrada com segurança.")
        self._pending_backups.pop(leaving, None)  # depois de as telas serem destruídas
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
        if not self._may_discard("Fechar"):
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
