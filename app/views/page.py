"""Peças de layout da Visão Geral e dos Relatórios: página rolável, painéis e grades fluidas.

A roda do mouse e o teclado são tratados por uma marca de vínculo própria de cada página
(`bindtags`), aplicada só aos widgets dela: nada global, nada que sobreviva à tela.
"""
from __future__ import annotations

import tkinter as tk
from tkinter import font as tkfont
from tkinter import ttk

from app.theme import COLORS as C, FONTS
from app.views.native_widgets import Frame, Label, pixels
from app.views.ui import ActionButton

SECTION_GAP = 22  # entre seções da página
PANEL_PAD = 18    # preenchimento interno dos painéis
STEP = 32         # passo de rolagem, em pixels lógicos
FIELD_GAP = 14    # entre campos e entre cartões
LABEL_GAP = 6     # entre rótulo e campo
_OWN_SCROLL = ("Treeview", "Listbox", "Text")


def wrap(label, margin=4):
    """Quebra o texto na largura que o rótulo realmente recebeu."""
    def fit(event):
        width = max(pixels(label, 120), event.width - margin)
        if int(str(label.tk.call(label, "cget", "-wraplength"))) != width:
            label.tk.call(label, "configure", "-wraplength", width)

    label.bind("<Configure>", fit, add="+")
    return label


def roomy(*buttons):
    """Altura confortável (cerca de 38 px lógicos) para os controles destas telas."""
    for button in buttons:
        button.configure(pady=pixels(button, 8), padx=pixels(button, 14))


class ScrollPage(Frame):
    """Conteúdo de altura natural com uma única rolagem vertical e nenhuma horizontal.

    O espaço da barra fica sempre reservado: ela aparece ou some sem mudar a largura do
    conteúdo, o que evitaria oscilação entre quebra de linhas e altura.
    """

    SEQUENCES = ("<Button-4>", "<Button-5>", "<MouseWheel>", "<Prior>", "<Next>", "<Up>",
                 "<Down>", "<KeyRelease-Tab>", "<KeyRelease-ISO_Left_Tab>")

    def __init__(self, master):
        super().__init__(master, fg_color=C["background"])
        self.on_scroll: list = []
        self.grid_columnconfigure(0, weight=1)
        self.grid_rowconfigure(0, weight=1)
        self.canvas = tk.Canvas(self, bg=C["background"], highlightthickness=0, width=1, height=1,
                                yscrollincrement=1)  # posições exatas
        self.canvas.grid(row=0, column=0, sticky="nsew")
        self.scrollbar = ttk.Scrollbar(self, orient="vertical", command=self._drag)
        self.scrollbar.grid(row=0, column=1, sticky="ns")
        self.grid_columnconfigure(1, minsize=self.scrollbar.winfo_reqwidth() + pixels(self, 8))
        self.scrollbar.grid_remove()
        self.canvas.configure(yscrollcommand=self.scrollbar.set)
        self.body = Frame(self.canvas, fg_color=C["background"])
        self.body.grid_columnconfigure(0, weight=1)
        self._window = self.canvas.create_window(0, 0, window=self.body, anchor="nw")
        self.canvas.bind("<Configure>", self._viewport, add="+")
        self.body.bind("<Configure>", self._content, add="+")
        self._tag = f"PageScroll{id(self)}"
        self._commands = {}
        for sequence in self.SEQUENCES:
            handler = {"<Prior>": self._page_key, "<Next>": self._page_key,
                       "<Up>": self._arrow, "<Down>": self._arrow,
                       "<KeyRelease-Tab>": self._tabbed,
                       "<KeyRelease-ISO_Left_Tab>": self._tabbed}.get(sequence, self._wheel)
            self._commands[sequence] = self.bind_class(self._tag, sequence, handler)
        self._tagged = None
        self._remapping = None
        self.bind("<Map>", self._shown, add="+")
        # A própria página também pode não ser mapeada: o quadro que a contém avisa.
        master.bind("<Configure>", self._shown, add="+")
        self.attach()

    # -- geometria ---------------------------------------------------------------
    def _shown(self, _event=None):
        if self._remapping is None and self.winfo_exists():
            self._remapping = self.after_idle(self._ensure_viewport)

    def _ensure_viewport(self):
        """Página criada com a janela já aberta (abas das Configurações): o Tk pode exibir o
        quadro sem calcular a área rolável, que ficaria com 1×1 e a página em branco."""
        self._remapping = None
        if not self.winfo_ismapped():
            if self.winfo_manager() == "grid" and self.master.winfo_ismapped():
                self.grid_remove()
                self.grid()  # o <Map> resultante volta aqui para conferir a área rolável
        elif not self.canvas.winfo_ismapped():
            self.canvas.grid_remove()
            self.canvas.grid()

    def _viewport(self, event):
        self.canvas.itemconfigure(self._window, width=event.width)
        self._content()

    def _content(self, _event=None):
        self._region()
        self.attach()

    def _region(self):
        height, view = self.body.winfo_reqheight(), self.canvas.winfo_height()
        self.canvas.configure(scrollregion=(0, 0, self.canvas.winfo_width(), max(height, view)))
        if height > view > 1:
            self.scrollbar.grid()
        else:
            self.scrollbar.grid_remove()
            self.canvas.yview_moveto(0)

    def attach(self):
        """Inclui a marca de rolagem em todo widget da página, inclusive nos recém-criados."""
        pending = [self.canvas]
        while pending:
            widget = pending.pop()
            if isinstance(widget, (tk.Toplevel, tk.Menu)):
                continue
            tags = widget.bindtags()
            if self._tag not in tags:
                widget.bindtags((tags[0], self._tag, *tags[1:]))
            pending.extend(widget.winfo_children())

    # -- rolagem -----------------------------------------------------------------
    @property
    def scrollable(self) -> bool:
        return self.body.winfo_reqheight() > self.canvas.winfo_height()

    def offset(self) -> int:
        return int(self.canvas.canvasy(0))

    def scroll(self, units: int):
        if not self.scrollable:
            return
        self.canvas.yview_scroll(units * pixels(self, STEP), "units")
        self._moved()

    def move_to(self, pixel: float):
        self._region()  # a altura pode ter mudado sem o evento ter sido processado ainda
        total = float(self.canvas.cget("scrollregion").split()[-1] or 1)
        self.canvas.yview_moveto(max(0, pixel) / total)
        self._moved()

    def _drag(self, *args):
        if args[0] == "scroll" and args[2] == "units":  # setas da barra
            self.scroll(int(float(args[1])))
        elif self.scrollable:
            self.canvas.yview(*args)
            self._moved()

    def _moved(self):
        for callback in self.on_scroll:
            callback()

    def _wheel(self, event):
        up = event.num == 4 or (event.num != 5 and getattr(event, "delta", 0) > 0)
        widget = event.widget
        if not isinstance(widget, str) and widget.winfo_class() == "TScrollbar":
            return None  # a barra de uma tabela rola a própria tabela
        if not isinstance(widget, str) and widget.winfo_class() in _OWN_SCROLL:
            first, last = widget.yview()
            # a tabela rola primeiro; no fim dela, a roda volta a mover a página
            if (up and first > 0) or (not up and last < 1):
                return None
        self.scroll(-3 if up else 3)
        return "break"

    def _page_key(self, event):
        if event.widget.winfo_class() in _OWN_SCROLL:
            return None
        step = max(1, self.canvas.winfo_height() // pixels(self, STEP) - 2)
        self.scroll(-step if event.keysym == "Prior" else step)
        return "break"

    def _arrow(self, event):
        if event.widget.winfo_class() != "Canvas":
            return None
        self.scroll(-2 if event.keysym == "Up" else 2)
        return "break"

    def _tabbed(self, event):
        self.reveal(event.widget)

    def reveal(self, widget):
        """Traz o widget para a área visível; o que é maior que a janela fica pelo topo."""
        self.update_idletasks()
        view = self.canvas.winfo_height()
        top = widget.winfo_rooty() - self.body.winfo_rooty()
        height, offset, margin = widget.winfo_height(), self.offset(), pixels(self, 12)
        if top < offset:
            self.move_to(top - margin)
        elif top + height > offset + view:
            self.move_to(top - margin if height > view else top + height - view + margin)

    def keep(self, anchor, change):
        """Executa `change` sem deslocar na tela o que o operador está vendo em `anchor`."""
        if not anchor.winfo_ismapped() or not self.offset():
            change()
            return
        before = anchor.winfo_rooty()
        change()
        self.update_idletasks()
        moved = anchor.winfo_rooty() - before
        if moved:
            self.move_to(self.offset() + moved)

    def destroy(self):
        if self._remapping is not None:
            self.after_cancel(self._remapping)
            self._remapping = None
        root = self._root()  # é na raiz que o tkinter registra vínculos de classe
        for sequence, command in self._commands.items():
            self.unbind_class(self._tag, sequence)
            try:
                root.deletecommand(command)
            except tk.TclError:  # janela já em encerramento
                pass
        self._commands = {}
        super().destroy()


class Section(Frame):
    """Painel branco com título; opcionalmente recolhível, sem perder o que está dentro."""

    def __init__(self, master, title, *, subtitle="", collapsible=False, expanded=True,
                 flat=False, on_toggle=None):
        super().__init__(master, fg_color=C["surface"], border_width=0 if flat else 1,
                         border_color=C["border"])
        self.title_text, self.expanded, self.on_toggle = title, expanded, on_toggle
        pad = 0 if flat else pixels(self, PANEL_PAD)
        self.grid_columnconfigure(0, weight=1)
        head = self.head = Frame(self)
        head.grid(row=0, column=0, sticky="ew", padx=pad, pady=(pad, 0))
        head.grid_columnconfigure(0, weight=1)
        titles = Frame(head)
        titles.grid(row=0, column=0, sticky="ew")
        self.title_label = Label(titles, text=title,
                                 font=FONTS["body_bold"] if flat else FONTS["heading"],
                                 anchor="w", justify="left")
        self.title_label.pack(fill="x")
        self.subtitle = Label(titles, text=subtitle, text_color=C["muted"], font=FONTS["small"],
                              anchor="w", justify="left")
        wrap(self.subtitle)
        if subtitle:
            self.subtitle.pack(fill="x", pady=(pixels(self, 2), 0))
        self.tools = Frame(head)
        self.tools.grid(row=0, column=1, sticky="e")
        self.toggle_button = None
        self.toggle_texts = ("Recolher ▲", "Expandir ▼")
        if collapsible:
            self.toggle_button = ActionButton(self.tools, "", self.toggle, kind="neutral")
            roomy(self.toggle_button)
            self.toggle_button.pack(side="right", padx=(pixels(self, FIELD_GAP), 0))
        self.summary = wrap(Label(self, text="", anchor="w", justify="left"))
        self.body = Frame(self)
        self.body.grid_columnconfigure(0, weight=1)
        self._pad = pad
        self.set_expanded(expanded)

    def set_subtitle(self, text):
        self.subtitle.configure(text=text)
        if text:
            self.subtitle.pack(fill="x", pady=(pixels(self, 2), 0))
        else:
            self.subtitle.pack_forget()

    def toggle(self):
        self.set_expanded(not self.expanded)
        if self.on_toggle:
            self.on_toggle()

    def set_expanded(self, expanded: bool):
        self.expanded = expanded
        pad, gap = self._pad, pixels(self, FIELD_GAP)
        if expanded:
            self.summary.grid_remove()
            self.body.grid(row=2, column=0, sticky="ew", padx=pad, pady=(gap, pad))
        else:
            self.body.grid_remove()
            self._show_summary()
        if self.toggle_button is not None:
            self.toggle_button.configure(text=self.toggle_texts[0 if expanded else 1])

    def set_summary(self, text):
        self.summary.configure(text=text)
        if not self.expanded:
            self._show_summary()

    def _show_summary(self):
        pad = self._pad
        if self.summary.cget("text"):
            self.summary.grid(row=1, column=0, sticky="ew", padx=pad,
                              pady=(pixels(self, 8), pad))
            self.head.grid_configure(pady=(pad, 0))
        else:
            self.summary.grid_remove()
            self.head.grid_configure(pady=(pad, pad))


class Flow(Frame):
    """Grade de colunas iguais cuja quantidade acompanha a largura disponível."""

    def __init__(self, master, min_width, *, max_columns=12, gap=FIELD_GAP):
        super().__init__(master)
        self.min_width, self.max_columns, self.gap = min_width, max_columns, gap
        self.items: list = []
        self.columns = 0
        self.bind("<Configure>", self._configured, add="+")

    def set_items(self, items):
        for item in self.items:
            if item not in items:
                item.grid_remove()
        self.items = list(items)
        self.columns = 0
        self._arrange(self.winfo_width())

    def _configured(self, event):
        if event.widget is self:
            self._arrange(event.width)

    def _arrange(self, width):
        gap = pixels(self, self.gap)
        limit = min(self.max_columns, max(1, len(self.items)))
        fit = (width + gap) // (pixels(self, self.min_width) + gap) if width > 1 else limit
        columns = max(1, min(limit, fit))
        if columns == self.columns:
            return
        for column in range(max(columns, self.columns, self.grid_size()[0])):
            self.grid_columnconfigure(column, weight=int(column < columns),
                                      uniform="flow" if column < columns else "")
        self.columns = columns
        for index, item in enumerate(self.items):
            row, column = divmod(index, columns)
            item.grid(row=row, column=column, sticky="nsew",
                      padx=(0 if column == 0 else gap, 0), pady=(0 if row == 0 else gap, 0))


class WrapRow(Frame):
    """Itens de larguras diferentes, lado a lado, passando para a linha seguinte."""

    def __init__(self, master, gap=10):
        super().__init__(master, width=1)
        self.gap = gap
        self.items: list = []
        self._width = 0
        self._layout = None
        self.bind("<Configure>", self._configured, add="+")

    def add(self, item):
        self.items.append(item)
        item.bind("<Configure>", lambda _: self.arrange(), add="+")
        self.arrange()

    def _configured(self, event):
        if event.widget is self:
            self._width = event.width
            self.arrange()

    def arrange(self):
        gap = pixels(self, self.gap)
        limit = self._width if self._width > 1 else 100000
        x = y = height = 0
        layout = []
        for item in self.items:
            width, item_height = item.winfo_reqwidth(), item.winfo_reqheight()
            if x and x + width > limit:
                x, y, height = 0, y + height + gap, 0
            layout.append((x, y))
            x += width + gap
            height = max(height, item_height)
        state = (layout, y + height)
        if state != self._layout:
            self._layout = state
            for item, (left, top) in zip(self.items, layout):
                item.place(x=left, y=top)
            tk.Frame.configure(self, height=max(1, y + height))


class MetricGrid(Flow):
    """Indicadores de um resultado: valor em destaque e rótulo, em quantas colunas couberem."""

    def __init__(self, master, min_width=190):
        super().__init__(master, min_width, max_columns=5)
        self.pairs: list = []

    def show(self, pairs):
        pairs = [(str(label), str(value)) for label, value in pairs]
        if pairs == self.pairs:
            return
        self.pairs = pairs
        for item in self.items:
            item.destroy()
        self.items = []
        cards = []
        for label, value in pairs:
            card = Frame(self, fg_color=C["background"])
            number = wrap(Label(card, text=value, font=FONTS["heading"],
                                fg_color=C["background"], anchor="w", justify="left"))
            number.pack(fill="x", padx=pixels(self, 14), pady=(pixels(self, 12), 0))
            caption = wrap(Label(card, text=label, fg_color=C["background"],
                                 text_color=C["muted"], font=FONTS["small"], anchor="w",
                                 justify="left"))
            caption.pack(fill="x", padx=pixels(self, 14), pady=(pixels(self, 4), pixels(self, 12)))
            cards.append(card)
        self.set_items(cards)

    def cget(self, key):
        if key == "text":
            return "  •  ".join(f"{label}: {value}" for label, value in self.pairs)
        return super().cget(key)


def measurer(widget, font):
    """Largura de texto a partir da largura de cada caractere, medida uma única vez.

    `font measure` custa cerca de 1 ms no Tk do Linux; um mês cheio pede mais de mil medidas.
    O Tk não aplica kerning, então a soma dos caracteres é a largura do texto.
    """
    root = widget._root()
    cache = getattr(root, "_sst_char_widths", None)
    if cache is None:
        cache = root._sst_char_widths = {}
    if font not in cache:
        cache[font] = (tkfont.Font(root=root, font=font), {})
    face, widths = cache[font]

    def measure(text: str) -> int:
        total = 0
        for char in text:
            size = widths.get(char)
            if size is None:
                size = widths[char] = face.measure(char)
            total += size
        return total

    return measure
