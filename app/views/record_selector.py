"""Seletor de registros em janela própria: pesquisa, filtros, teclado e confirmação.

A pesquisa roda em memória sobre a lista já recebida do servidor: nada trafega a cada
tecla. Ao abrir, a lista é pedida de novo; resposta atrasada ou de janela fechada é ignorada.
"""
from __future__ import annotations

import customtkinter as ctk

from app.client.errors import PinChangeRequiredError, SessionExpiredError
from app.services.text_rules import search_key
from app.theme import COLORS as C, FONTS
from app.views import dialogs
from app.views.account_v2 import friendly_error
from app.views.filters import FilterBar
from app.views.native_widgets import Frame, Label, pixels
from app.views.ui import ActionButton, SmartTable, entry

LIMIT = 500  # linhas desenhadas; a pesquisa sempre considera a lista inteira


class RecordSelector(ctk.CTkToplevel):
    """`filters`: lista de (rótulo, função que devolve o texto do registro).

    `search(linhas, texto)` devolve os registros correspondentes; `load(api)` devolve a lista
    atualizada. `on_confirm(registro)` só é chamado em confirmação; cancelar não muda nada.
    """

    def __init__(self, view, *, title, columns, table_id, rows, row_values, search, filters,
                 on_confirm, selected=None, load=None, search_hint="", badges=None):
        super().__init__(view, fg_color=C["background"])
        self.view, self.row_values, self.search_rows = view, row_values, search
        self.filter_getters = dict(filters)
        self.on_confirm, self.selected = on_confirm, selected
        self.rows = list(rows)
        self.shown: dict = {}
        self._debounce = None
        self.previous_grab = self.grab_current()
        self.title("Gaúcha | " + title)
        self.transient(view.editor if view.editor.winfo_viewable() else view.winfo_toplevel())
        self.protocol("WM_DELETE_WINDOW", self.destroy)
        self.bind("<Escape>", lambda _: self.destroy())
        self.grid_columnconfigure(0, weight=1)
        self.grid_rowconfigure(3, weight=1)
        Label(self, text=title, font=FONTS["heading"]).grid(
            row=0, column=0, sticky="w", padx=14, pady=(10, 4))
        self.query = entry(self, placeholder_text=search_hint)
        self.query.grid(row=1, column=0, sticky="ew", padx=14)
        self.filters = FilterBar(self, list(self.filter_getters), self.render, inline=True)
        for index, field in enumerate(self.filters.fields.values()):
            field.master.grid(row=0, column=index, sticky="ew", padx=(0, 6))
            self.filters.grid_columnconfigure(index, weight=1)
        self.filters.reset_button.grid(row=0, column=len(self.filter_getters), sticky="sw")
        self.filters.grid(row=2, column=0, sticky="ew", padx=14, pady=4)
        self.table_view = SmartTable(self, columns, height=10, table_id=table_id, badges=badges,
                                     empty="Nenhum registro encontrado.")
        self.table_view.grid(row=3, column=0, sticky="nsew", padx=14)
        self.table = self.table_view.tree
        self.count = Label(self, text="", text_color=C["muted"], wraplength=800, justify="left")
        self.count.grid(row=4, column=0, sticky="w", padx=14, pady=(4, 0))
        actions = Frame(self)
        actions.grid(row=5, column=0, sticky="ew", padx=14, pady=(4, 12))
        self.confirm_button = ActionButton(actions, "Selecionar", self.confirm, icon="check",
                                           state="disabled")
        self.confirm_button.pack(side="left")
        self.cancel_button = ActionButton(actions, "Cancelar", self.destroy, kind="cancel",
                                          icon="cancel")
        self.cancel_button.pack(side="right")

        self.query.bind("<KeyRelease>", self._typed)
        self.query.bind("<Return>", lambda _: self._enter())
        self.query.bind("<Down>", lambda _: self._focus_table())
        self.table.bind("<<TreeviewSelect>>", self._sync, add="+")
        self.table.bind("<Double-1>", self._double_click, add="+")
        self.table.bind("<Return>", lambda _: self.confirm() or "break", add="+")

        width = min(pixels(self, 980), self.winfo_screenwidth() - 40)
        height = min(pixels(self, 600), self.winfo_screenheight() - 90)
        dialogs.center_over(view, self, width, height)
        self.minsize(min(pixels(self, 640), width), min(pixels(self, 420), height))
        self.apply_rows()
        self.update_idletasks()
        self.lift()
        if not self.winfo_viewable():
            self.wait_visibility()
        self.grab_set()
        self.query.focus_set()
        if load is not None:
            view.runner.submit(lambda api=view.api: load(api), self._loaded, self._failed,
                               owner=self)

    def _loaded(self, rows):
        self.rows = list(rows)
        self.apply_rows()

    def _failed(self, exc):
        if isinstance(exc, (SessionExpiredError, PinChangeRequiredError)):
            if self.view.on_auth_error:
                self.view.on_auth_error(exc)
            return
        self.count.configure(text=friendly_error(exc) + " Exibindo a última lista recebida.",
                             text_color=C["danger"])

    def apply_rows(self):
        for label, getter in self.filter_getters.items():
            self.filters.options(label, sorted({getter(r) for r in self.rows} - {""}))
        self.render()

    def _typed(self, event):
        if event.keysym in ("Return", "Down", "Up", "Escape", "Tab"):
            return
        if self._debounce is not None:
            self.after_cancel(self._debounce)
        self._debounce = self.after(150, self.render)

    def render(self):
        if self._debounce is not None:
            self.after_cancel(self._debounce)
            self._debounce = None
        rows = self.search_rows(self.rows, self.query.get())
        for label, getter in self.filter_getters.items():
            wanted = search_key(self.filters.value(label))
            if wanted:
                rows = [r for r in rows if search_key(getter(r)) == wanted]
        self.shown = {str(r["id"]): r for r in rows[:LIMIT]}
        self.table_view.populate((key, self.row_values(r)) for key, r in self.shown.items())
        current = str(self.selected)
        if not self.table.selection() and current in self.shown:
            self.table.selection_set(current)
            self.table.focus(current)
            self.table.see(current)
        self.count.configure(
            text=f"{len(rows)} resultado(s)" + (f" • exibindo {LIMIT}; refine a pesquisa"
                                                if len(rows) > LIMIT else "")
                 + " • Enter ou duplo clique confirma", text_color=C["muted"])
        self._sync()

    def _sync(self, _event=None):
        self.confirm_button.configure(state="normal" if self.table.selection() else "disabled")

    def _focus_table(self):
        children = self.table.get_children()
        if children:
            current = (self.table.selection() or children)[0]
            self.table.selection_set(current)
            self.table.focus(current)
            self.table.see(current)
            self.table.focus_set()
        return "break"

    def _enter(self):
        self.render()  # não esperar o atraso da digitação
        if len(self.shown) == 1:
            self.table.selection_set(next(iter(self.shown)))
        if self.table.selection():
            self.confirm()
        return "break"

    def _double_click(self, event):
        key = self.table.identify_row(event.y)
        if key and self.table.identify_region(event.x, event.y) == "cell":
            self.table.selection_set(key)
            self.confirm()
        return "break"

    def confirm(self):
        selection = self.table.selection()
        if not selection:
            return
        row = self.shown.get(selection[0])
        if row is None:
            return
        self.destroy()
        self.on_confirm(row)

    def destroy(self):
        if self._debounce is not None:
            self.after_cancel(self._debounce)
            self._debounce = None
        previous = self.previous_grab
        super().destroy()
        try:
            if previous is not None and previous.winfo_exists() and previous.winfo_viewable():
                previous.grab_set()
        except Exception:
            pass
