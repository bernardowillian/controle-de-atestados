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

    Com `table_id` o operador escolhe colunas, ordem e larguras. A escolha fica somente em
    memória, em `table_prefs` da janela principal, que é trocado a cada sessão.

    `badges`: coluna -> {texto da célula: (fundo, texto)}. O Treeview não colore uma célula
    isolada, então a marca é um rótulo sobreposto que repete o texto (símbolo e palavra).
    """

    MAX_CONTENT = 320
    DRAG_THRESHOLD = 8

    def __init__(self, master, columns, height=8, empty="Nenhum registro encontrado.",
                 table_id=None, badges=None, measure=True, columns_button=True):
        super().__init__(master, fg_color=C["surface"], border_width=1, border_color=C["border"])
        self.columns = [tuple(c) for c in columns]
        self.table_id = table_id
        self.badges = badges or {}
        self.grid_columnconfigure(0, weight=1)
        self.grid_rowconfigure(0, weight=1)
        self.ids = [c[0] for c in self.columns]
        self.titles = {c[0]: c[1] for c in self.columns}
        self.tree = ttk.Treeview(self, columns=self.ids, show="headings", height=height,
                                 selectmode="browse", style="Gaucha.Treeview")
        self.minimum, self.floor = {}, {}
        heading = tkfont.Font(root=self, font=font_spec(self, FONTS["body_bold"]))
        for key, title, width, _weight in self.columns:
            self.floor[key] = heading.measure(title) + pixels(self, 24)
            self.minimum[key] = max(pixels(self, width), self.floor[key])
            self.tree.heading(key, text=title, anchor="w")
            self.tree.column(key, width=self.minimum[key], minwidth=self.floor[key],
                             anchor="w", stretch=False)
        self.tree.grid(row=0, column=0, sticky="nsew")
        self._badge_labels: list = []
        self._badge_job = None
        vertical = ttk.Scrollbar(self, orient="vertical", command=self.tree.yview)
        vertical.grid(row=0, column=1, sticky="ns")
        bottom = Frame(self, fg_color=C["surface"])
        bottom.grid(row=1, column=0, columnspan=2, sticky="ew")
        bottom.grid_columnconfigure(0, weight=1)
        horizontal = ttk.Scrollbar(bottom, orient="horizontal", command=self.tree.xview)
        horizontal.grid(row=0, column=0, sticky="ew")

        def scrolled_y(first, last):
            vertical.set(first, last)
            self._schedule_badges()

        def scrolled_x(first, last):
            self._horizontal(horizontal, first, last)
            self._schedule_badges()

        self.tree.configure(yscrollcommand=scrolled_y, xscrollcommand=scrolled_x)
        self.tree.tag_configure("even", background=C["surface"])
        self.tree.tag_configure("odd", background=C["stripe"])
        self.tree.tag_configure("muted", foreground=C["muted"])
        self.tree.tag_configure("attention", foreground=C["danger"])
        self.empty = Label(self, text=empty, text_color=C["muted"], fg_color=C["surface"])
        self._width = 0
        self._measured = not measure
        self._resizing = self._drag = self._marker = None
        self.columns_dialog = None
        self.tree.bind("<Configure>", self._configure, add="+")
        for sequence in ("<Shift-Button-4>", "<Shift-Button-5>", "<Shift-MouseWheel>"):
            self.tree.bind(sequence, self._wheel_x)
        if self.badges:
            self.tree.bind("<<TreeviewSelect>>", lambda _: self._schedule_badges(), add="+")
        self.columns_button = None
        if table_id is not None:
            if columns_button:  # a tela pode oferecer o botão fora da tabela
                self.columns_button = ActionButton(bottom, "Colunas", self.open_columns,
                                                   kind="neutral", icon="columns")
                self.columns_button.configure(pady=0, font=font_spec(self, FONTS["small"]))
                self.columns_button.grid(row=0, column=1, sticky="e", padx=1, pady=1)
            self.tree.bind("<ButtonPress-1>", self._press, add="+")
            self.tree.bind("<B1-Motion>", self._motion, add="+")
            self.tree.bind("<ButtonRelease-1>", self._release, add="+")
            self.tree.bind("<Button-3>", self._context, add="+")
            self._apply_prefs()
        self._show_empty()

    # -- preferências da sessão ------------------------------------------------
    def _store(self):
        root = self._root()
        store = getattr(root, "table_prefs", None)
        if store is None:
            store = root.table_prefs = {}
        return store

    def _prefs(self):
        return self._store().setdefault(
            self.table_id, {"order": list(self.ids), "hidden": set(), "widths": {}})

    def column_order(self) -> list:
        """Todas as colunas, na ordem escolhida (inclusive as ocultas)."""
        if self.table_id is None:
            return list(self.ids)
        order = [c for c in self._prefs()["order"] if c in self.ids]
        return order + [c for c in self.ids if c not in order]

    def visible_columns(self) -> list:
        hidden = self._prefs()["hidden"] if self.table_id is not None else set()
        return [c for c in self.column_order() if c not in hidden]

    def _apply_prefs(self):
        self.tree.configure(displaycolumns=self.visible_columns())
        self.fit()

    def set_column_visible(self, key, visible) -> bool:
        hidden = self._prefs()["hidden"]
        if visible:
            hidden.discard(key)
        elif self.visible_columns() == [key]:
            return False  # sempre resta ao menos uma coluna
        else:
            hidden.add(key)
        self._apply_prefs()
        return True

    def move_column(self, key, position):
        """`position`: índice em `column_order()` onde a coluna passa a ficar."""
        order = self.column_order()
        order.remove(key)
        order.insert(max(0, min(position, len(order))), key)
        self._prefs()["order"] = order
        self._apply_prefs()

    def set_column_width(self, key, width):
        width = max(self.floor[key], int(width))
        self._prefs()["widths"][key] = width
        self.tree.column(key, width=width)
        self._schedule_badges()

    def reset_columns(self):
        self._store().pop(self.table_id, None)
        self._apply_prefs()
        self.tree.xview_moveto(0)

    def open_columns(self):
        if self.columns_dialog is None or not self.columns_dialog.winfo_exists():
            from app.views.columns_dialog import ColumnsDialog
            self.columns_dialog = ColumnsDialog(self)
        self.columns_dialog.lift()

    # -- mouse: mover e redimensionar ------------------------------------------
    def _column_at(self, x):
        token = self.tree.identify_column(x)
        visible = self.visible_columns()
        index = int(token[1:]) - 1 if token and token != "#0" else -1
        return visible[index] if 0 <= index < len(visible) else None

    def _press(self, event):
        region = self.tree.identify_region(event.x, event.y)
        self._drag = self._resizing = None
        if region == "separator":
            self._resizing = {c: int(self.tree.column(c, "width")) for c in self.visible_columns()}
        elif region == "heading":
            key = self._column_at(event.x)
            if key:
                self._drag = {"key": key, "x": event.x, "moving": False}

    def _motion(self, event):
        if self._resizing is not None:
            self._schedule_badges()
        elif self._drag is not None:
            if abs(event.x - self._drag["x"]) < self.DRAG_THRESHOLD and not self._drag["moving"]:
                return None
            self._drag["moving"] = True
            self.tree.configure(cursor="fleur")
            target = self._column_at(event.x)
            if target:
                if self._marker is None:
                    self._marker = tk.Frame(self.tree, bg=C["accent"], width=pixels(self, 3))
                self._marker.place(x=self._column_left(target, event.x), y=0,
                                   height=pixels(self, SIZES["row"]))
            return "break"
        return None

    def _column_left(self, key, x):
        while x > 0 and self._column_at(x - 4) == key:
            x -= 4
        return max(0, x - 2)

    def _release(self, event):
        resizing, drag = self._resizing, self._drag
        self._resizing = self._drag = None
        if self._marker is not None:
            self._marker.place_forget()
        self.tree.configure(cursor="")
        if resizing is not None:
            for key, width in resizing.items():
                current = int(self.tree.column(key, "width"))
                if current != width:
                    self._prefs()["widths"][key] = current
            self._schedule_badges()
        elif drag is not None and drag["moving"]:
            target = self._column_at(max(1, min(event.x, self.tree.winfo_width() - 2)))
            if target and target != drag["key"]:
                self.move_column(drag["key"], self.column_order().index(target))
            return "break"
        return None

    def _context(self, event):
        if self.tree.identify_region(event.x, event.y) in ("heading", "separator"):
            self.open_columns()
            return "break"
        return None

    # -- marcas de situação ----------------------------------------------------
    def _schedule_badges(self):
        if self.badges and self._badge_job is None:
            self._badge_job = self.after_idle(self._paint_badges)

    def _paint_badges(self):
        self._badge_job = None
        used = 0
        selected = set(self.tree.selection())
        visible = self.visible_columns()
        height = self.tree.winfo_height()
        for key, styles in self.badges.items():
            if key not in visible:
                continue
            index = self.ids.index(key)
            for iid in self.tree.get_children():
                box = self.tree.bbox(iid, key)
                if not box:
                    continue
                x, y, width, row_height = box
                if y >= height:
                    continue
                text = str(self.tree.item(iid, "values")[index])
                if text not in styles:
                    continue
                if used == len(self._badge_labels):
                    self._badge_labels.append(self._new_badge())
                label = self._badge_labels[used]
                used += 1
                background, foreground = styles[text]
                label.iid = iid
                label.configure(text=text, bg=background, fg=foreground,
                                highlightbackground=C["selection"] if iid in selected else background)
                label.place(x=x + 2, y=y + 2, width=max(1, width - 6), height=max(1, row_height - 4))
        for label in self._badge_labels[used:]:
            label.iid = None
            label.place_forget()

    def _new_badge(self):
        label = tk.Label(self.tree, anchor="w", bd=0, padx=4, highlightthickness=2,
                         font=font_spec(self, FONTS["small"]))

        def forward(sequence):
            def handler(event):
                if label.iid and self.tree.exists(label.iid):
                    if sequence != "<Return>":
                        self.tree.selection_set(label.iid)
                        self.tree.focus(label.iid)
                        self.tree.focus_set()
                    if sequence == "<Double-1>":
                        self.tree.event_generate(sequence, x=label.winfo_x() + event.x,
                                                 y=label.winfo_y() + event.y)
                return "break"
            return handler

        label.bind("<Button-1>", forward("<Button-1>"))
        label.bind("<Double-1>", forward("<Double-1>"))
        for sequence, step in (("<Button-4>", -3), ("<Button-5>", 3)):
            label.bind(sequence, lambda _e, s=step: self.tree.yview_scroll(s, "units"))
        label.bind("<MouseWheel>", lambda e: self.tree.yview_scroll(-3 if e.delta > 0 else 3, "units"))
        label.iid = None
        return label

    # -- largura ----------------------------------------------------------------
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
        self._schedule_badges()

    def fit(self):
        """Distribui a sobra entre as colunas sem largura escolhida pelo operador."""
        manual = self._prefs()["widths"] if self.table_id is not None else {}
        visible = self.visible_columns()
        for key in visible:
            if key in manual:
                self.tree.column(key, width=manual[key])
        if self._width <= 1:
            return
        available = self._width - 4  # borda interna de 2 px de cada lado da Treeview
        spare = max(0, available - sum(manual.get(k, self.minimum[k]) for k in visible))
        weights = {c[0]: c[3] for c in self.columns}
        total = sum(weights[k] for k in visible if k not in manual) or 1
        for key in visible:
            if key not in manual:
                self.tree.column(key, width=self.minimum[key] + spare * weights[key] // total)
        self._schedule_badges()

    def _measure(self, rows):
        font = tkfont.Font(root=self, font=font_spec(self, FONTS["body"]))
        limit, padding = pixels(self, self.MAX_CONTENT), pixels(self, 20)
        for index, (key, *_) in enumerate(self.columns):
            longest = max((str(values[index]) for _, values in rows[:200]), key=len, default="")
            self.minimum[key] = max(self.minimum[key], min(limit, font.measure(longest) + padding))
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
        self._schedule_badges()

    def destroy(self):
        if self._badge_job is not None:
            self.after_cancel(self._badge_job)
            self._badge_job = None
        super().destroy()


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
