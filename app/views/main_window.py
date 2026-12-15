import sys
from datetime import date
from time import perf_counter
import customtkinter as ctk
from tkinter import messagebox
from app import __version__
from app.database.connection import initialize, connect
from app.paths import database_path
from app.services.dashboard import summary
from app.theme import APP_NAME, COLORS as C, FONT
from app.views.cadastros import CadastroView
from app.views.atestados import AtestadosView
from app.views.medical import DoctorsView
from app.views.cats import CatsView
from app.views.relatorios import RelatoriosView
from app.services.atestados import monthly_days
from app.views.security import login, SecurityView, BackupView
from app.services.session import actor
from app.services.audit import event
from app.services.storage import prepare_storage
from app.services.startup_log import log_event

NAV = ("Visão geral", "Funcionários", "Unidades", "Cargos", "Médicos", "Atestados",
       "Controle de CAT", "Relatórios", "Backup", "Configurações")

class MainWindow(ctk.CTk):
    def __init__(self):
        ctk.set_appearance_mode("light")
        super().__init__(fg_color=C["background"])
        self.authenticated = False
        self.title(APP_NAME)
        self.geometry("480x450")
        self.path = database_path()
        log_event("janela_principal_criada",database=self.path)
        try:
            prepare_storage(self.path)
            initialize(self.path)
            log_event("banco_inicializado",database=self.path)
        except Exception as exc:
            log_event("falha_banco",exc,database=self.path)
            messagebox.showerror(APP_NAME, "Não foi possível iniciar o banco local. Verifique as permissões e a versão.")
            self.destroy()
            raise RuntimeError("Falha ao inicializar banco local") from exc
        try:
            username = login(self, self.path)
        except Exception as exc:
            log_event("falha_janela_login",exc,database=self.path)
            messagebox.showerror(APP_NAME, "Não foi possível iniciar a autenticação local. Consulte o log de inicialização.",parent=self)
            self.destroy()
            return
        if username is None:
            self.destroy()
            return
        actor.set(username)
        log_event("montando_painel",database=self.path)
        self.title(APP_NAME)
        self.resizable(True,True)
        self.minsize(960,640)
        self.geometry("1200x760+0+0")
        self.authenticated = True
        self.protocol("WM_DELETE_WINDOW", self.close_session)
        self.grid_columnconfigure(1, weight=1)
        self.grid_rowconfigure(0, weight=0)
        self.grid_rowconfigure(1, weight=1)
        self.sidebar_visible = True
        self.fullscreen = False
        self.sidebar = ctk.CTkFrame(self, width=232, corner_radius=0, fg_color=C["sidebar"])
        self.sidebar.grid(row=0, column=0, rowspan=2, sticky="nsew")
        self.sidebar.grid_propagate(False)
        self.sidebar.grid_columnconfigure(0, weight=1)
        self.sidebar.grid_rowconfigure(3+len(NAV), weight=1)
        ctk.CTkLabel(self.sidebar, text="Gaúcha", font=(FONT, 32, "bold"),
                     text_color=C["sidebar_text"], anchor="w").grid(row=0, column=0, padx=20, pady=(24, 0), sticky="ew")
        ctk.CTkLabel(self.sidebar, text="ALIMENTAÇÃO COLETIVA", font=(FONT, 11),
                     text_color=C["sidebar_text"]).grid(row=1, column=0, padx=20, sticky="w")
        ctk.CTkLabel(self.sidebar, text="SEGURANÇA DO TRABALHO", font=(FONT, 11, "bold"),
                     text_color=C["sidebar_text"]).grid(row=2, column=0, padx=20, pady=(26, 10), sticky="w")
        self.buttons = {}
        for row, name in enumerate(NAV, 3):
            button = ctk.CTkButton(self.sidebar, text=name, anchor="w",
                font=(FONT, 14), height=38, fg_color="transparent",
                hover_color=C["primary_hover"], text_color=C["sidebar_text"],
                command=lambda n=name: self.request_navigation(n))
            button.grid(row=row, column=0, sticky="ew", padx=12, pady=2)
            self.buttons[name] = button
        ctk.CTkLabel(self.sidebar, text=f"Uso interno • v{__version__}", font=(FONT, 12),
                     text_color=C["sidebar_text"]).grid(row=4+len(NAV), column=0, pady=16)
        self.toolbar = ctk.CTkFrame(self, fg_color=C["background"], corner_radius=0)
        self.toolbar.grid(row=0, column=1, sticky="ew", padx=30, pady=(12, 0))
        self.toolbar.grid_columnconfigure(1, weight=1)
        self.menu_toggle = ctk.CTkButton(
            self.toolbar, text="Recolher menu", width=145, height=32,
            fg_color=C["primary"], hover_color=C["primary_hover"],
            command=self.toggle_sidebar)
        self.menu_toggle.grid(row=0, column=0, sticky="w", padx=(0, 8))
        self.fullscreen_toggle = ctk.CTkButton(
            self.toolbar, text="Tela cheia (F11)", width=155, height=32,
            fg_color=C["surface"], hover_color=C["border"], text_color=C["text"],
            border_width=1, border_color=C["border"], command=self.toggle_fullscreen)
        self.fullscreen_toggle.grid(row=0, column=2, sticky="e")
        ctk.CTkButton(self.toolbar,text="Sair",width=70,height=32,fg_color=C["muted"],command=self.close_session).grid(row=0,column=3,padx=(8,0))
        self.content = ctk.CTkScrollableFrame(self, fg_color=C["background"], corner_radius=0)
        self.content.grid(row=1, column=1, sticky="nsew", padx=18, pady=(4,16))
        self.bind("<F11>", self.toggle_fullscreen, add="+")
        self.bind("<Escape>", self.exit_fullscreen, add="+")
        self.content.grid_columnconfigure((0, 1), weight=1)
        if sys.platform.startswith("linux"):
            self.bind("<Button-4>", self.linux_page_wheel, add="+")
            self.bind("<Button-5>", self.linux_page_wheel, add="+")
        self.draft_views = {}
        self.view_revisions = {}
        self._navigation_busy = False
        self._navigation_pending = False
        self.loading = ctk.CTkFrame(self,fg_color=C['background'],corner_radius=0)
        self.loading_label = ctk.CTkLabel(self.loading,text='',font=(FONT,20,'bold'),text_color=C['primary'])
        self.loading_label.place(relx=.5,rely=.46,anchor='center')
        ctk.CTkLabel(self.loading,text='Preparando a tela...',text_color=C['muted']).place(relx=.5,rely=.53,anchor='center')
        self.navigate("Visão geral")
        self.deiconify()
        self.update_idletasks()
        self.lift()
        log_event("painel_exibido",database=self.path)

    def report_callback_exception(self,exc_type,exc_value,exc_traceback):
        log_event("falha_interface",exc_value,database=getattr(self,"path",None))
        messagebox.showerror(APP_NAME,"Ocorreu um erro na interface. Consulte o log de inicialização.",parent=self)

    def close_session(self):
        try:
            event(self.path,"logout")
        except Exception:
            messagebox.showwarning(APP_NAME,"Não foi possível registrar o encerramento.")
        finally:
            actor.set("sistema")
            self.destroy()

    def toggle_sidebar(self):
        self.sidebar_visible = not self.sidebar_visible
        if self.sidebar_visible:
            self.sidebar.grid()
        else:
            self.sidebar.grid_remove()
        self.menu_toggle.configure(text="Recolher menu" if self.sidebar_visible else "Mostrar menu")

    def set_fullscreen(self, enabled):
        # Keep normal window decorations when fullscreen is disabled.
        self.attributes("-fullscreen", enabled)
        self.fullscreen = enabled
        self.fullscreen_toggle.configure(text="Sair da tela cheia (F11)" if enabled else "Tela cheia (F11)")

    def toggle_fullscreen(self, _event=None):
        self.set_fullscreen(not self.fullscreen)
        return "break"

    def exit_fullscreen(self, _event=None):
        if self.fullscreen:
            self.set_fullscreen(False)
            return "break"
        return None

    def linux_page_wheel(self, event):
        # Linux/X11 often reports wheel movement as buttons 4 and 5.
        widget = event.widget
        if not str(widget).startswith(str(self.content) + ".") and widget is not self.content:
            return
        if widget.winfo_class() in ("Treeview", "Listbox", "Text"):
            return  # Native scrollable controls retain their own wheel behavior.
        canvas = getattr(self.content, "_parent_canvas", None)
        if canvas is not None:
            canvas.yview_scroll(-1 if event.num == 4 else 1, "units")
            return "break"

    def request_navigation(self,name):
        if self._navigation_busy or self._navigation_pending:
            return
        self._navigation_pending=True
        self._show_loading(name)
        self.after_idle(lambda: self._requested_navigation(name))

    def _requested_navigation(self,name):
        self._navigation_pending=False
        self.navigate(name)

    def _show_loading(self,name):
        self.loading_label.configure(text=f"Carregando {name.lower()}...")
        self.loading.grid(row=1,column=1,sticky="nsew",padx=18,pady=(4,16))
        self.loading.tkraise()
        self.content.grid_remove()
        self.update_idletasks()

    def _revision(self):
        # All application mutations are audited; date also invalidates time-sensitive statuses.
        with connect(self.path) as db:
            return (db.execute("SELECT COALESCE(max(id),0) FROM auditoria").fetchone()[0],date.today())

    def navigate(self,name):
        if self._navigation_busy:
            return
        self._navigation_busy=True
        started=perf_counter()
        try:
            if not self.loading.winfo_manager():
                self._show_loading(name)
            revision=self._revision()
            self._navigate(name,revision)
            self.view_revisions[name]=revision
        except Exception as exc:
            self.view_revisions.pop(name,None)
            log_event("falha_navegacao",exc,database=self.path)
            messagebox.showerror(APP_NAME,"Não foi possível carregar a tela. Tente novamente.",parent=self)
        finally:
            self.content.grid()
            self.loading.tkraise()
            self.update_idletasks()
            self.loading.grid_remove()
            self._navigation_busy=False
            log_event(f"navegacao_{name} | {round((perf_counter()-started)*1000)}ms",database=self.path)

    def _navigate(self, name, revision):
        for label, button in self.buttons.items():
            selected = label == name
            button.configure(fg_color=C["accent"] if selected else "transparent",
                             hover_color=C["accent_hover"] if selected else C["primary_hover"],
                             text_color=C["text"] if selected else C["sidebar_text"])
        for child in self.content.winfo_children():
            if child in self.draft_views.values():
                child.grid_remove()
            else:
                child.destroy()
        canvas = getattr(self.content, "_parent_canvas", None)
        if canvas is not None:
            canvas.yview_moveto(0)
        ctk.CTkLabel(self.content, text=name, font=(FONT, 28, "bold"),
                     text_color=C["text"]).grid(row=0, column=0, columnspan=2, sticky="w", padx=12, pady=(8, 4))
        ctk.CTkLabel(self.content, text="AMBIENTE DE DESENVOLVIMENTO • Use apenas dados fictícios.",
                     font=(FONT, 13, "bold"), text_color=C["danger"],
                     wraplength=550, justify="left").grid(row=1, column=0, columnspan=2, sticky="w", padx=12, pady=(0, 20))
        if name in self.draft_views:
            view=self.draft_views[name]
            if self.view_revisions.get(name)!=revision:
                view.resume()
            view.grid()
            return
        if name == "Visão geral":
            self.dashboard()
        elif name in ("Funcionários", "Unidades", "Cargos"):
            kind = {"Funcionários": "funcionarios", "Unidades": "unidades", "Cargos": "cargos"}[name]
            try:
                view = CadastroView(self.content, self.path, kind)
                self.draft_views[name]=view
                view.grid(row=2, column=0, columnspan=2, sticky="ew", padx=12)
            except Exception:
                ctk.CTkLabel(self.content, text="Não foi possível abrir o cadastro.",
                             text_color=C["danger"]).grid(row=2, column=0, columnspan=2, sticky="w", padx=12)
        elif name in ("Atestados","Médicos"):
            view = (AtestadosView if name=="Atestados" else DoctorsView)(self.content,self.path)
            self.draft_views[name]=view
            view.grid(row=2, column=0, columnspan=2, sticky="ew", padx=12)
        elif name in ("Controle de CAT", "Relatórios"):
            view = (CatsView if name == "Controle de CAT" else RelatoriosView)(self.content, self.path)
            if name=="Controle de CAT":
                self.draft_views[name]=view
            view.grid(row=2, column=0, columnspan=2, sticky="ew", padx=12)
        elif name in ("Backup", "Configurações"):
            view = (BackupView if name == "Backup" else SecurityView)(self.content,self.path)
            if name=="Backup":
                view.on_restored=self.discard_drafts
            view.grid(row=2,column=0,columnspan=2,sticky="ew",padx=12)
        else:
            ctk.CTkLabel(self.content, text="Módulo previsto para uma próxima versão.",
                         font=(FONT, 16), text_color=C["muted"]).grid(row=2, column=0, columnspan=2, sticky="w", padx=12)

    def discard_drafts(self):
        for view in self.draft_views.values():
            view.destroy()
        self.draft_views.clear()
        self.view_revisions.clear()

    def dashboard(self):
        try:
            data = summary(self.path)
            data['dias_mes'] = monthly_days(self.path)
        except Exception:
            ctk.CTkLabel(self.content, text="Não foi possível consultar os indicadores.",
                         text_color=C["danger"]).grid(row=2, column=0, columnspan=2, sticky="w", padx=12)
            return
        cards = (("Atestados iniciados no mês", "atestados_mes", C["primary"]),
                 ("Funcionários afastados hoje", "afastados", C["accent"]),
                 ("Funcionários ativos", "funcionarios", C["text"]),
                 ("CATs emitidas no mês", "cats_mes", C["danger"]),
                 ("Dias de afastamento registrados no mês", "dias_mes", C["primary"]))
        for i, (label, key, color) in enumerate(cards):
            frame = ctk.CTkFrame(self.content, fg_color=C["surface"], border_width=1, border_color=C["border"])
            frame.grid(row=2+i//2, column=i%2, padx=10, pady=10, sticky="ew")
            ctk.CTkLabel(frame, text=label, font=(FONT, 14), text_color=C["muted"],
                         wraplength=250).pack(anchor="w", padx=18, pady=(18, 2))
            ctk.CTkLabel(frame, text=str(data[key]), font=(FONT, 34, "bold"),
                         text_color=color).pack(anchor="w", padx=18, pady=(0, 18))
        ctk.CTkLabel(self.content, text="Dias corridos por funcionário, sem duplicar sobreposições, incluindo afastamentos futuros já registrados neste mês.",
                     font=(FONT, 13), text_color=C["muted"], wraplength=550, justify="left").grid(row=5, column=0, columnspan=2, sticky="w", padx=12, pady=16)
        ctk.CTkButton(self.content, text="Atualizar indicadores", fg_color=C["primary"],
                      hover_color=C["primary_hover"], command=lambda: self.navigate("Visão geral")).grid(row=6, column=0, sticky="w", padx=12)
