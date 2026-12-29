"""Escolha de colunas visíveis e da ordem, também por teclado. Vale só para a sessão."""
from __future__ import annotations

import tkinter as tk

import customtkinter as ctk

from app.theme import COLORS as C, FONTS
from app.views import dialogs
from app.views.native_widgets import Frame, Label, font_spec, pixels
from app.views.ui import ActionButton


class ColumnsDialog(ctk.CTkToplevel):
    def __init__(self, table):
        super().__init__(table, fg_color=C["background"])
        self.table = table
        self.previous_grab = self.grab_current()
        self.title("Gaúcha | Colunas")
        self.resizable(False, False)
        self.transient(table.winfo_toplevel())
        self.protocol("WM_DELETE_WINDOW", self.destroy)
        self.bind("<Escape>", lambda _: self.destroy())
        Label(self, text="Colunas da tabela", font=FONTS["heading"]).grid(
            row=0, column=0, sticky="w", padx=14, pady=(10, 0))
        Label(self, text="Vale somente nesta sessão. Também é possível arrastar os\n"
                         "cabeçalhos para mover e as bordas para redimensionar.",
              text_color=C["muted"], justify="left").grid(row=1, column=0, sticky="w", padx=14)
        self.list = Frame(self, fg_color=C["surface"], border_width=1, border_color=C["border"])
        self.list.grid(row=2, column=0, sticky="ew", padx=14, pady=8)
        self.list.grid_columnconfigure(0, weight=1)
        self.checks, self.variables, self.arrows = {}, {}, {}
        actions = Frame(self)
        actions.grid(row=3, column=0, sticky="ew", padx=14, pady=(0, 12))
        self.reset_button = ActionButton(actions, "Redefinir colunas", self.reset, kind="aux",
                                         icon="refresh")
        self.reset_button.pack(side="left")
        self.close_button = ActionButton(actions, "Fechar", self.destroy, kind="neutral",
                                         icon="cancel")
        self.close_button.pack(side="right", padx=(16, 0))
        self.draw()
        self.update_idletasks()
        dialogs.center_over(table.winfo_toplevel(), self,
                            max(self.winfo_reqwidth(), pixels(self, 380)), self.winfo_reqheight())
        self.lift()
        if not self.winfo_viewable():
            self.wait_visibility()
        self.grab_set()
        self.checks[self.table.column_order()[0]].focus_set()

    def draw(self):
        for widget in self.list.winfo_children():
            widget.destroy()
        order, visible = self.table.column_order(), self.table.visible_columns()
        # Muitas colunas: linhas mais baixas para caber em 720 px de altura.
        pad = 0 if len(order) > 9 else 1
        for row, key in enumerate(order):
            variable = self.variables[key] = tk.BooleanVar(master=self, value=key in visible)
            check = tk.Checkbutton(
                self.list, text=self.table.titles[key], variable=variable, anchor="w",
                command=lambda k=key: self.toggle(k), bg=C["surface"], fg=C["text"],
                activebackground=C["surface"], highlightthickness=1, highlightcolor=C["focus"],
                highlightbackground=C["surface"], selectcolor=C["surface"],
                font=font_spec(self, FONTS["body"]), pady=pad)
            check.grid(row=row, column=0, sticky="ew", padx=6)
            if visible == [key]:
                check.configure(state="disabled")
            self.checks[key] = check
            for column, (symbol, step) in enumerate((("▲", -1), ("▼", 1)), start=1):
                button = tk.Button(
                    self.list, text=symbol, command=lambda k=key, s=step: self.move(k, s),
                    relief="flat", bd=0, bg=C["heading"], fg=C["text"], takefocus=1,
                    font=font_spec(self, FONTS["small"]), padx=pixels(self, 6), pady=0,
                    state="disabled" if not 0 <= row + step < len(order) else "normal")
                button.bind("<Return>", lambda _e, b=button: b.invoke())
                button.grid(row=row, column=column, padx=2, pady=pad)
                self.arrows[(key, step)] = button

    def toggle(self, key):
        self.table.set_column_visible(key, self.variables[key].get())
        self.draw()
        self.checks[key].focus_set()

    def move(self, key, step):
        self.table.move_column(key, self.table.column_order().index(key) + step)
        self.draw()
        button = self.arrows[(key, step)]
        (button if str(button.cget("state")) == "normal" else self.checks[key]).focus_set()

    def reset(self):
        self.table.reset_columns()
        self.draw()

    def destroy(self):
        previous = self.previous_grab
        super().destroy()
        try:
            if previous is not None and previous.winfo_exists() and previous.winfo_viewable():
                previous.grab_set()
        except tk.TclError:
            pass
