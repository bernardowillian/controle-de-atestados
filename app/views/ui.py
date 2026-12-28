"""Componentes visuais do cliente 2.0: botões, dicas, tabelas e modais de formulário."""
from __future__ import annotations

import tkinter as tk
from tkinter import ttk
import tkinter.font as tkfont

import customtkinter as ctk

from app.theme import COLORS as C, FONTS, SIZES
from app.views.editor_modal import EditorModal
from app.views.fast_scroll import FastScrollFrame
from app.views.icons import icon as load_icon
from app.views.native_widgets import Frame, Label, color, font_spec, pixels

# tipo: (fundo, fundo no hover, texto, borda)
STYLES = {
    "create": (C["primary"], C["primary_hover"], "#FFFFFF", None),
    "edit": (C["blue"], C["blue_hover"], "#FFFFFF", None),
    "aux": (C["slate"], C["slate_hover"], "#FFFFFF", None),
    "warning": (C["accent"], C["accent_hover"], C["text"], None),
    "danger": (C["danger"], C["danger_hover"], "#FFFFFF", None),
    "cancel": (C["surface"], C["danger_soft"], C["danger"], C["danger"]),
    "neutral": (C["surface"], C["heading"], C["text"], C["slate"]),
}


class ActionButton(tk.Button):
    """Botão semântico: cor por tipo, ícone local, foco visível e estado de carregamento."""

    def __init__(self, master, text="", command=None, kind="create", icon=None, tooltip=None, **kwargs):
        self.kind, self.icon_name = kind, icon
        self._label = text
        self._idle = None  # (texto, estado) a restaurar enquanto carrega
        super().__init__(
            master, command=command, relief="flat", overrelief="flat", bd=0,
            font=font_spec(master, FONTS["body_bold"]), padx=pixels(master, 10),
            pady=pixels(master, 5), takefocus=1, **kwargs)
        self.set_style(kind)
        self.bind("<Enter>", lambda _: self._paint(True), add="+")
        self.bind("<Leave>", lambda _: self._paint(False), add="+")
        self.bind("<Return>", self._keyboard, add="+")
        self.tooltip = Tooltip(self, tooltip) if tooltip else None

    def set_style(self, kind):
        self.kind = kind
        background, _hover, foreground, border = STYLES[kind]
        disabled = str(super().cget("state")) == "disabled"
        options = dict(
            bg=C["disabled_bg"] if disabled else background,
            fg=foreground, activeforeground=foreground, activebackground=STYLES[kind][1],
            disabledforeground=C["disabled_text"],
            cursor="arrow" if disabled else "hand2",
            highlightthickness=pixels(self, 2),
            highlightbackground=border or (C["disabled_bg"] if disabled else background),
            highlightcolor=C["focus"],
        )
        if self.icon_name:
            tint = C["disabled_text"] if disabled else foreground
            options.update(image=load_icon(self, self.icon_name, tint, SIZES["icon"]),
                           compound="left" if self._label else "none")
        options["text"] = f" {self._label}" if self.icon_name and self._label else self._label
        super().configure(**options)

    def _paint(self, hover):
        if str(super().cget("state")) != "disabled":
            super().configure(bg=STYLES[self.kind][1 if hover else 0])

    def _keyboard(self, _event):
        self.invoke()
        return "break"

    def configure(self, cnf=None, **kwargs):
        if self._idle is not None and cnf is None:
            # Durante o carregamento o botão segue desabilitado: texto e estado
            # pedidos agora passam a valer quando ele terminar.
            label, state = self._idle
            self._idle = (kwargs.pop("text", label), kwargs.pop("state", state))
            if not kwargs:
                return None
        if cnf is not None or not ({"state", "text", "icon"} & set(kwargs)):
            return super().configure(cnf, **kwargs)
        self._label = kwargs.pop("text", self._label)
        self.icon_name = kwargs.pop("icon", self.icon_name)
        super().configure(**kwargs)
        self.set_style(self.kind)

    config = configure

    def cget(self, key):
        if key == "text":
            return self._label
        return super().cget(key)

    def loading(self, text):
        """Desabilita e informa o andamento; `text=None` restaura."""
        idle = self._idle
        if text is None:
            if idle is not None:
                self._idle = None
                self.configure(text=idle[0], state=idle[1])
            return
        if idle is None:
            idle = (self._label, str(super().cget("state")))
        self._idle = None
        self.configure(text=text, state="disabled")
        self._idle = idle


class Tooltip:
    def __init__(self, widget, text):
        self.widget, self.text, self.enabled = widget, text, True
        self.window = self._job = None
        widget.bind("<Enter>", self._schedule, add="+")
        widget.bind("<FocusIn>", self._schedule, add="+")
        for sequence in ("<Leave>", "<FocusOut>", "<ButtonPress>", "<Destroy>"):
            widget.bind(sequence, self.hide, add="+")

    def _schedule(self, _event=None):
        self.hide()
        if self.enabled:
            self._job = self.widget.after(350, self.show)

    def show(self):
        self._job = None
        if not self.enabled or self.window or not self.widget.winfo_exists():
            return
        self.window = tk.Toplevel(self.widget)
        self.window.wm_overrideredirect(True)
        tk.Label(self.window, text=self.text, bg=C["text"], fg="#FFFFFF",
                 font=font_spec(self.widget, FONTS["small"]), padx=8, pady=4).pack()
        self.window.wm_geometry(f"+{self.widget.winfo_rootx() + self.widget.winfo_width() + 4}"
                                f"+{self.widget.winfo_rooty() + 4}")

    def hide(self, _event=None):
        try:
            if self._job is not None:
                self.widget.after_cancel(self._job)
            if self.window is not None:
                self.window.destroy()
        except tk.TclError:
            pass
        self._job = self.window = None


def watch(callback, *widgets):
    """Chama `callback` a cada mudança de valor, digitada, colada ou por código."""
    for widget in widgets:
        if hasattr(widget, "cpf_var"):
            variable = widget.cpf_var
        else:
            kind = tk.IntVar if isinstance(widget, ctk.CTkCheckBox) else tk.StringVar
            variable = kind(master=widget, value=widget.get())
            option = "textvariable" if isinstance(widget, ctk.CTkEntry) else "variable"
            widget.configure(**{option: variable})
        widget.watched = variable
        variable.trace_add("write", lambda *_: callback())


def style_ttk(master):
    """Tema único para Linux e Windows: o tema nativo do Windows ignora cores de cabeçalho."""
    style = ttk.Style(master)
    style.theme_use("clam")
    style.configure("Gaucha.Treeview", background=C["surface"], fieldbackground=C["surface"],
                    foreground=C["text"], rowheight=pixels(master, SIZES["row"]),
                    font=font_spec(master, FONTS["body"]), borderwidth=0)
    style.map("Gaucha.Treeview", background=[("selected", C["selection"])],
              foreground=[("selected", "#FFFFFF")])
    style.configure("Gaucha.Treeview.Heading", background=C["heading"], foreground=C["text"],
                    font=font_spec(master, FONTS["body_bold"]), relief="flat",
                    padding=(pixels(master, 8), pixels(master, 6)))
    style.map("Gaucha.Treeview.Heading", background=[("active", C["border"])])
    style.configure("TScrollbar", background=C["border"], troughcolor=C["background"],
                    bordercolor=C["background"], arrowcolor=C["text"])
    style.configure("TCombobox", fieldbackground=C["surface"], padding=4)


STATUS_TEXT = {"Ativo": "● Ativo", "Inativo": "○ Inativo", "Excluído": "× Excluído"}


class SmartTable(Frame):
    """Treeview padronizada: zebrado, estado vazio e colunas proporcionais à largura.

    `columns`: (id, título, largura mínima, peso). Colunas de peso zero não recebem a sobra.
    Nenhuma coluna fica menor que o título. O ajuste por conteúdo é medido uma única vez,
    na primeira carga com dados.
    """

    MAX_CONTENT = 320

    def __init__(self, master, columns, height=8, empty="Nenhum registro encontrado."):
        super().__init__(master, fg_color=C["surface"], border_width=1, border_color=C["border"])
        self.columns = [tuple(c) for c in columns]
        self.grid_columnconfigure(0, weight=1)
        self.grid_rowconfigure(0, weight=1)
        ids = [c[0] for c in self.columns]
        self.tree = ttk.Treeview(self, columns=ids, show="headings", height=height,
                                 selectmode="browse", style="Gaucha.Treeview")
        self.minimum = {}
        heading = tkfont.Font(root=self, font=font_spec(self, FONTS["body_bold"]))
        for key, title, width, _weight in self.columns:
            self.minimum[key] = max(pixels(self, width), heading.measure(title) + pixels(self, 24))
            self.tree.heading(key, text=title, anchor="w")
            self.tree.column(key, width=self.minimum[key], minwidth=self.minimum[key],
                             anchor="w", stretch=False)
        self.tree.grid(row=0, column=0, sticky="nsew")
        vertical = ttk.Scrollbar(self, orient="vertical", command=self.tree.yview)
        vertical.grid(row=0, column=1, sticky="ns")
        horizontal = ttk.Scrollbar(self, orient="horizontal", command=self.tree.xview)
        horizontal.grid(row=1, column=0, sticky="ew")
        self.tree.configure(yscrollcommand=vertical.set,
                            xscrollcommand=lambda a, b: self._horizontal(horizontal, a, b))
        self.tree.tag_configure("even", background=C["surface"])
        self.tree.tag_configure("odd", background=C["stripe"])
        self.tree.tag_configure("muted", foreground=C["muted"])
        self.tree.tag_configure("attention", foreground=C["danger"])
        self.empty = Label(self, text=empty, text_color=C["muted"], fg_color=C["surface"])
        self._width = 0
        self._measured = False
        self.tree.bind("<Configure>", self._configure, add="+")
        for sequence in ("<Shift-Button-4>", "<Shift-Button-5>", "<Shift-MouseWheel>"):
            self.tree.bind(sequence, self._wheel_x)
        self._show_empty()

    @staticmethod
    def _horizontal(bar, first, last):
        if float(first) <= 0 and float(last) >= 1:
            bar.grid_remove()
        else:
            bar.grid()
        bar.set(first, last)

    def _wheel_x(self, event):
        step = -1 if getattr(event, "num", None) == 4 or getattr(event, "delta", 0) > 0 else 1
        self.tree.xview_scroll(step, "units")
        return "break"

    def _configure(self, event):
        if event.width != self._width:
            self._width = event.width
            self.fit()

    def fit(self):
        if self._width <= 1:
            return
        available = self._width - 4  # borda interna de 2 px de cada lado da Treeview
        spare = max(0, available - sum(self.minimum.values()))
        weights = sum(c[3] for c in self.columns) or 1
        for key, _title, _width, weight in self.columns:
            self.tree.column(key, width=self.minimum[key] + spare * weight // weights)

    def _measure(self, rows):
        font = tkfont.Font(root=self, font=font_spec(self, FONTS["body"]))
        limit, padding = pixels(self, self.MAX_CONTENT), pixels(self, 20)
        for index, (key, *_) in enumerate(self.columns):
            longest = max((str(values[index]) for _, values in rows[:200]), key=len, default="")
            self.minimum[key] = max(self.minimum[key], min(limit, font.measure(longest) + padding))
            self.tree.column(key, minwidth=self.minimum[key])
        self.fit()

    def _show_empty(self):
        if self.tree.get_children():
            self.empty.place_forget()
        else:
            self.empty.place(in_=self.tree, relx=0.5, rely=0.55, anchor="center")

    def set_empty_text(self, text):
        self.empty.configure(text=text)

    def populate(self, rows, tags=None):
        """`rows`: (iid, valores). `tags`: iid -> tag adicional ("muted" ou "attention")."""
        rows = [(str(key), tuple(values)) for key, values in rows]
        tags = {str(k): v for k, v in (tags or {}).items()}
        selected = self.tree.selection()
        self.tree.delete(*self.tree.get_children())
        for index, (key, values) in enumerate(rows):
            extra = (tags[key],) if tags.get(key) else ()
            self.tree.insert("", "end", iid=key, values=values,
                             tags=("odd" if index % 2 else "even", *extra))
        if selected and self.tree.exists(selected[0]):
            self.tree.selection_set(selected[0])
        if rows and not self._measured:
            self._measured = True
            self._measure(rows)
        self._show_empty()


class FormModal(EditorModal):
    """Modal dimensionado pelo conteúdo, com ações fixas no rodapé.

    A barra de rolagem só aparece quando o formulário não cabe na tela. Fechar,
    Esc ou "Voltar à lista" apenas ocultam: quem usa decide o que fazer no `hide`.
    """

    def __init__(self, master, title, width=640, *, on_close=None):
        super().__init__(master, title, width, 320)
        self.on_close = on_close or self.hide
        self.footer = None
        self.protocol("WM_DELETE_WINDOW", lambda: self.on_close())
        self.bind("<Escape>", lambda _: self.on_close(), add="+")

    @property
    def body(self):
        if self._body is not None:
            return self._body
        self._body = FastScrollFrame(self, fg_color=C["background"])
        self._body.grid(row=0, column=0, sticky="nsew", padx=12, pady=(12, 4))
        self._body.grid_columnconfigure(0, weight=1)
        outer = self._body._parent_frame
        scrollbar = outer.grid_slaves(row=0, column=1)[0]

        def scrolled(first, last):
            if float(first) <= 0 and float(last) >= 1:
                scrollbar.grid_remove()
            else:
                scrollbar.grid()
            scrollbar.set(first, last)

        self._body._parent_canvas.configure(yscrollcommand=scrolled)
        self.footer = Frame(self, fg_color=C["background"])
        self.footer.grid(row=1, column=0, sticky="ew", padx=12, pady=(0, 12))
        for sequence in ("<MouseWheel>", "<Button-4>", "<Button-5>"):
            self.bind(sequence, self._body.wheel, add="+")
        return self._body

    def fit_content(self):
        """Ajusta a janela ao conteúdo, limitada à tela."""
        self.update_idletasks()
        width = max(pixels(self, self.preferred_size[0]), self.body.winfo_reqwidth() + 24,
                    self.footer.winfo_reqwidth() + 24)
        height = self.body.winfo_reqheight() + self.footer.winfo_reqheight() + pixels(self, 32)
        width = min(width, self.winfo_screenwidth() - 40)
        height = min(height, self.winfo_screenheight() - 80)
        self.body._parent_canvas.configure(height=self.body.winfo_reqheight())
        root = self.master.winfo_toplevel()
        x = max(0, min(root.winfo_rootx() + (root.winfo_width() - width) // 2,
                       self.winfo_screenwidth() - width))
        y = max(0, min(root.winfo_rooty() + (root.winfo_height() - height) // 2,
                       self.winfo_screenheight() - height - 40))
        self.geometry(f"{width}x{height}+{x}+{y}")
        self.minsize(min(pixels(self, 420), width), min(pixels(self, 240), height))

    def open(self):
        if self.winfo_viewable():
            self.lift()
            return
        self.body
        self.fit_content()
        self.deiconify()
        self.lift()
        self.update_idletasks()
        if not self.winfo_viewable():
            self.wait_visibility()
        self.grab_set()
        self.focus_set()
        self.body._parent_canvas.yview_moveto(0)
        self.retained = True
        self.on_state()


def entry(master, **kwargs):
    kwargs.setdefault("height", SIZES["button_height"] + 2)
    return ctk.CTkEntry(master, border_color=C["border"], fg_color=C["surface"],
                        text_color=C["text"], **kwargs)
