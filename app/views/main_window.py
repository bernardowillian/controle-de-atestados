from datetime import date
from pathlib import Path
import sys
from time import perf_counter
import customtkinter as ctk
from app.views.native_widgets import Frame as NativeFrame, Label as NativeLabel, Button as NativeButton
from tkinter import messagebox
from app import __version__
from app.database.connection import initialize, connect
from app.paths import database_path, is_production
from app.theme import APP_NAME, COLORS as C, FONT
from app.views.security import login
from app.views.fast_scroll import FastScrollFrame
from app.services.session import actor
from app.services.audit import event
from app.services.storage import prepare_storage
from app.services.startup_log import log_event

NAV = ("Visão geral", "Funcionários", "Unidades", "Cargos", "Médicos", "Atestados",
       "Controle de CAT", "Relatórios", "Backup", "Configurações")

class MainWindow(ctk.CTk):
    def __init__(self):
        started=perf_counter()
        ctk.set_appearance_mode("light")
        super().__init__(fg_color=C["background"])
        self.authenticated = False
        if sys.platform == "win32":
            icon = Path(__file__).resolve().parents[1] / "assets" / "GauchaControle.ico"
            if icon.is_file():
                try:
                    self.iconbitmap(default=str(icon))
                except Exception as exc:
                    log_event("falha_icone_janela",exc)
        self.title(APP_NAME)
        self.geometry("480x450")
        self.path = database_path()
        log_event(f"janela_principal_criada | {round((perf_counter()-started)*1000)}ms",database=self.path)
        started=perf_counter()
        try:
            prepare_storage(self.path)
            initialize(self.path)
            log_event(f"banco_inicializado | {round((perf_counter()-started)*1000)}ms",database=self.path)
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
        started=perf_counter()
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
        self.sidebar = NativeFrame(self, width=232, corner_radius=0, fg_color=C["sidebar"])
        self.sidebar.grid(row=0, column=0, rowspan=2, sticky="nsew")
        self.sidebar.grid_propagate(False)
        self.sidebar.grid_columnconfigure(0, weight=1)
        self.sidebar.grid_rowconfigure(3+len(NAV), weight=1)
        NativeLabel(self.sidebar, text="Gaúcha", font=(FONT, 32, "bold"),
                     text_color=C["sidebar_text"], anchor="w").grid(row=0, column=0, padx=20, pady=(24, 0), sticky="ew")
        NativeLabel(self.sidebar, text="ALIMENTAÇÃO COLETIVA", font=(FONT, 11),
                     text_color=C["sidebar_text"]).grid(row=1, column=0, padx=20, sticky="w")
        NativeLabel(self.sidebar, text="SEGURANÇA DO TRABALHO", font=(FONT, 11, "bold"),
                     text_color=C["sidebar_text"]).grid(row=2, column=0, padx=20, pady=(26, 10), sticky="w")
        self.buttons = {}
        for row, name in enumerate(NAV, 3):
            button = NativeButton(self.sidebar, text=name, anchor="w",
                font=(FONT, 14), height=38, fg_color="transparent",
                hover_color=C["primary_hover"], text_color=C["sidebar_text"],
                command=lambda n=name: self.request_navigation(n))
            button.grid(row=row, column=0, sticky="ew", padx=12, pady=2)
            self.buttons[name] = button
        NativeLabel(self.sidebar, text=f"Uso interno • v{__version__}", font=(FONT, 12),
                     text_color=C["sidebar_text"]).grid(row=4+len(NAV), column=0, pady=16)
        self.toolbar = NativeFrame(self, fg_color=C["background"], corner_radius=0)
        self.toolbar.grid(row=0, column=1, sticky="ew", padx=30, pady=(12, 0))
        self.toolbar.grid_columnconfigure(1, weight=1)
        self.menu_toggle = NativeButton(
            self.toolbar, text="Recolher menu", width=145, height=32,
            fg_color=C["primary"], hover_color=C["primary_hover"],
            command=self.toggle_sidebar)
        self.menu_toggle.grid(row=0, column=0, sticky="w", padx=(0, 8))
        self.fullscreen_toggle = NativeButton(
            self.toolbar, text="Tela cheia (F11)", width=155, height=32,
            fg_color=C["surface"], hover_color=C["border"], text_color=C["text"],
            border_width=1, border_color=C["border"], command=self.toggle_fullscreen)
        self.fullscreen_toggle.grid(row=0, column=2, sticky="e")
        NativeButton(self.toolbar,text="Sair",width=70,height=32,fg_color=C["muted"],command=self.close_session).grid(row=0,column=3,padx=(8,0))
        self.content = FastScrollFrame(self, fg_color=C["background"])
        self.content.grid(row=1, column=1, sticky="nsew", padx=18, pady=(4,16))
        self.bind("<F11>", self.toggle_fullscreen, add="+")
        self.bind("<Escape>", self.exit_fullscreen, add="+")
        self.content.grid_columnconfigure((0, 1), weight=1)
        for sequence in ("<MouseWheel>","<Button-4>","<Button-5>"):
            self.bind(sequence,self.content.wheel,add="+")
        self.header_title = NativeLabel(self.content,text='',font=(FONT,28,'bold'),text_color=C['text'])
        self.header_title.grid(row=0,column=0,columnspan=2,sticky='w',padx=12,pady=(8,4))
        self.header_notice = NativeLabel(self.content,text='AMBIENTE DE DESENVOLVIMENTO • Use apenas dados fictícios.',font=(FONT,13,'bold'),text_color=C['danger'],wraplength=550,justify='left')
        if not is_production():
            self.header_notice.grid(row=1,column=0,columnspan=2,sticky='w',padx=12,pady=(0,10))
        self._active_module = None
        self.draft_views = {}
        self.view_revisions = {}
        self._navigation_busy = False
        self._navigation_pending = False
        self.loading = NativeFrame(self,fg_color=C['background'],corner_radius=0)
        self.loading_label = NativeLabel(self.loading,text='',font=(FONT,20,'bold'),text_color=C['primary'])
        self.loading_label.place(relx=.5,rely=.46,anchor='center')
        NativeLabel(self.loading,text='Preparando a tela...',text_color=C['muted']).place(relx=.5,rely=.53,anchor='center')
        log_event(f"estrutura_painel | {round((perf_counter()-started)*1000)}ms",database=self.path)
        self.navigate("Visão geral")
        self.deiconify()
        self.update_idletasks()
        self.lift()
        log_event(f"painel_exibido | {round((perf_counter()-started)*1000)}ms apos login",database=self.path)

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

    def request_navigation(self,name):
        if self._navigation_busy or self._navigation_pending:
            return
        self._navigation_pending=True
        if name not in self.draft_views:
            self._show_loading(name)
        self.after_idle(lambda: self._requested_navigation(name))

    def _requested_navigation(self,name):
        self._navigation_pending=False
        self.navigate(name)

    def _show_loading(self,name):
        self.loading_label.configure(text=f"Carregando {name.lower()}...")
        self.loading.grid(row=1,column=1,sticky="nsew",padx=18,pady=(4,16))
        self.loading.tkraise()
        # Keep the content mapped underneath the overlay, avoiding a second geometry pass.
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
            revision=self._revision()
            cached=name in self.draft_views and self.view_revisions.get(name)==revision
            if not cached and not self.loading.winfo_manager():
                self._show_loading(name)
            prepared=perf_counter()
            if not (cached and self._active_module==name):
                self._navigate(name,revision)
            log_event(f"montagem_{name} | {round((perf_counter()-prepared)*1000)}ms",database=self.path)
            self.view_revisions[name]=revision
            self._active_module=name
        except Exception as exc:
            self.view_revisions.pop(name,None)
            log_event("falha_navegacao",exc,database=self.path)
            messagebox.showerror(APP_NAME,"Não foi possível carregar a tela. Tente novamente.",parent=self)
        finally:
            if self.loading.winfo_manager():
                rendering=perf_counter()
                self.loading.tkraise()
                self.update_idletasks()
                log_event(f"layout_{name} | {round((perf_counter()-rendering)*1000)}ms",database=self.path)
                if name=="Visão geral" and name in self.draft_views:
                    panel=self.draft_views[name]
                    if panel.calendar.drawn_width!=panel.calendar.canvas.winfo_width():
                        panel.calendar.draw()
                self.loading.grid_remove()
            self._navigation_busy=False
            log_event(f"navegacao_{name} | {round((perf_counter()-started)*1000)}ms",database=self.path)
            self.after_idle(lambda:log_event(f"navegacao_idle_{name} | {round((perf_counter()-started)*1000)}ms",database=self.path))

    def _navigate(self, name, revision):
        for label, button in self.buttons.items():
            if self._active_module is not None and label not in (self._active_module,name):
                continue
            selected = label == name
            button.configure(fg_color=C["accent"] if selected else "transparent",
                             hover_color=C["accent_hover"] if selected else C["primary_hover"],
                             text_color=C["text"] if selected else C["sidebar_text"])
        for child in self.content.winfo_children():
            if child in (self.header_title,self.header_notice):
                continue
            if child in self.draft_views.values():
                child.grid_remove()
            else:
                child.destroy()
        canvas = getattr(self.content, "_parent_canvas", None)
        if canvas is not None:
            canvas.yview_moveto(0)
        self.header_title.configure(text=name)
        if name in self.draft_views:
            view=self.draft_views[name]
            if self.view_revisions.get(name)!=revision:
                view.resume()
            view.grid()
            return
        if name == "Visão geral":
            from app.views.overview import OverviewView
            view=OverviewView(self.content,self.path)
            self.draft_views[name]=view
            view.grid(row=2,column=0,columnspan=2,sticky="ew",padx=12)
        elif name in ("Funcionários", "Unidades", "Cargos"):
            from app.views.cadastros import CadastroView
            kind = {"Funcionários": "funcionarios", "Unidades": "unidades", "Cargos": "cargos"}[name]
            try:
                view = CadastroView(self.content, self.path, kind)
                self.draft_views[name]=view
                view.grid(row=2, column=0, columnspan=2, sticky="ew", padx=12)
            except Exception:
                NativeLabel(self.content, text="Não foi possível abrir o cadastro.",
                             text_color=C["danger"]).grid(row=2, column=0, columnspan=2, sticky="w", padx=12)
        elif name in ("Atestados","Médicos"):
            if name=="Atestados":
                from app.views.atestados import AtestadosView as View
            else:
                from app.views.medical import DoctorsView as View
            view=View(self.content,self.path)
            self.draft_views[name]=view
            view.grid(row=2, column=0, columnspan=2, sticky="ew", padx=12)
        elif name in ("Controle de CAT", "Relatórios"):
            if name=="Controle de CAT":
                from app.views.cats import CatsView as View
            else:
                from app.views.relatorios import RelatoriosView as View
            view=View(self.content,self.path)
            if name=="Controle de CAT":
                self.draft_views[name]=view
            view.grid(row=2, column=0, columnspan=2, sticky="ew", padx=12)
        elif name in ("Backup", "Configurações"):
            from app.views.security import BackupView, SecurityView
            view = (BackupView if name == "Backup" else SecurityView)(self.content,self.path)
            if name=="Backup":
                view.on_restored=self.discard_drafts
            view.grid(row=2,column=0,columnspan=2,sticky="ew",padx=12)
        else:
            NativeLabel(self.content, text="Módulo previsto para uma próxima versão.",
                         font=(FONT, 16), text_color=C["muted"]).grid(row=2, column=0, columnspan=2, sticky="w", padx=12)

    def discard_drafts(self):
        for view in self.draft_views.values():
            view.destroy()
        self.draft_views.clear()
        self.view_revisions.clear()

