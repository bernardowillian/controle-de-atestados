"""Menu lateral retrátil: expandido (ícone e nome) ou compacto (ícone com dica)."""
from __future__ import annotations

import tkinter as tk

from app.theme import COLORS as C, FONTS, SIZES
from app.views.icons import icon
from app.views.native_widgets import Frame, Label, font_spec, pixels
from app.views.ui import Tooltip


class NavButton(tk.Button):
    def __init__(self, master, name, icon_name, command):
        super().__init__(master, command=command, relief="flat", overrelief="flat", bd=0,
                         font=font_spec(master, FONTS["body"]), cursor="hand2", takefocus=1,
                         highlightthickness=pixels(master, 2), pady=pixels(master, 5))
        self.name, self.icon_name, self.selected = name, icon_name, False
        self.tooltip = Tooltip(self, name)
        self.bind("<Enter>", lambda _: self.paint(True), add="+")
        self.bind("<Leave>", lambda _: self.paint(False), add="+")
        self.bind("<Return>", lambda _: self.invoke() and "break", add="+")

    def paint(self, hover=False):
        if self.selected:
            background = C["accent_hover"] if hover else C["accent"]
            foreground = C["text"]
        else:
            background = C["sidebar_hover"] if hover else C["sidebar"]
            foreground = C["sidebar_text"]
        self.configure(bg=background, fg=foreground, activebackground=background,
                       activeforeground=foreground, highlightbackground=background,
                       highlightcolor="#FFFFFF",
                       image=icon(self, self.icon_name, foreground, SIZES["icon"]))

    def set_expanded(self, expanded):
        self.configure(text=f"  {self.name}" if expanded else "",
                       compound="left" if expanded else "none",
                       anchor="w" if expanded else "center",
                       padx=pixels(self, 8) if expanded else 0)
        self.tooltip.enabled = not expanded
        self.tooltip.hide()


class Sidebar(Frame):
    def __init__(self, master, entries, on_navigate, on_toggle, footer):
        super().__init__(master, fg_color=C["sidebar"], width=SIZES["sidebar"])
        self.grid_propagate(False)
        self.grid_columnconfigure(0, weight=1)
        self.expanded = True

        head = Frame(self)
        head.grid(row=0, column=0, sticky="ew", pady=(10, 4))
        head.grid_columnconfigure(0, weight=1)
        self.brand = Frame(head)
        Label(self.brand, text="Gaúcha", font=("Segoe UI", 26, "bold"),
              text_color=C["sidebar_text"]).pack(anchor="w")
        Label(self.brand, text="SEGURANÇA DO TRABALHO", font=("Segoe UI", 10, "bold"),
              text_color=C["sidebar_text"]).pack(anchor="w")
        self.brand.grid(row=0, column=0, sticky="w", padx=(14, 0))
        self.toggle = tk.Button(head, command=on_toggle, relief="flat", bd=0, cursor="hand2",
                                bg=C["sidebar"], activebackground=C["sidebar_hover"],
                                highlightthickness=pixels(self, 2),
                                highlightbackground=C["sidebar"], highlightcolor="#FFFFFF",
                                padx=pixels(self, 6), pady=pixels(self, 6))
        self.toggle.grid(row=0, column=1, sticky="ne", padx=8)
        self.toggle.bind("<Return>", lambda _: self.toggle.invoke() and "break")
        self.toggle_tooltip = Tooltip(self.toggle, "Recolher menu")

        self.buttons: dict[str, NavButton] = {}
        for row, (name, icon_name) in enumerate(entries, 1):
            button = NavButton(self, name, icon_name, lambda n=name: on_navigate(n))
            button.grid(row=row, column=0, sticky="ew", padx=6, pady=1)
            self.buttons[name] = button
        self.grid_rowconfigure(len(entries) + 1, weight=1)
        self.footer = Label(self, text=footer, font=FONTS["small"], text_color=C["sidebar_text"])
        self.footer.grid(row=len(entries) + 2, column=0, pady=10)
        self.set_expanded(True)

    def set_expanded(self, expanded):
        self.expanded = expanded
        self.configure(width=pixels(self, SIZES["sidebar" if expanded else "sidebar_compact"]))
        if expanded:
            self.brand.grid()
            self.footer.grid()
        else:
            self.brand.grid_remove()
            self.footer.grid_remove()
        self.toggle.grid_configure(column=1 if expanded else 0, sticky="ne" if expanded else "n")
        self.toggle.configure(image=icon(self, "collapse" if expanded else "expand", "#FFFFFF", 20))
        self.toggle_tooltip.text = "Recolher menu" if expanded else "Expandir menu"
        self.toggle_tooltip.hide()
        for button in self.buttons.values():
            button.set_expanded(expanded)
            button.paint()

    def select(self, name):
        for label, button in self.buttons.items():
            button.selected = label == name
            button.paint()
