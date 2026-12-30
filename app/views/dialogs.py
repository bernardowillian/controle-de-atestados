"""Diálogos padronizados do cliente 2.0.

Fechar a janela ou pressionar Esc devolve sempre o valor neutro (`cancel`):
nunca confirma uma ação destrutiva. O foco inicial fica na opção segura.
"""
from __future__ import annotations

import tkinter as tk

from app.theme import COLORS as C, FONTS
from app.views.icons import icon
from app.views.native_widgets import Frame, Label, pixels
from app.views.ui import ActionButton, entry

# tipo de diálogo: (ícone, cor do ícone)
KINDS = {
    "confirm": ("info", C["blue"]),
    "success": ("check", C["primary"]),
    "error": ("cancel", C["danger"]),
    "warning": ("warning", "#B26F00"),
    "offline": ("warning", C["danger"]),
}


def _window(parent, kind, title, message):
    """Janela oculta com o cartão padrão: ícone, título e mensagem."""
    window = tk.Toplevel(parent, bg=C["background"])
    window.withdraw()
    window.title(f"Gaúcha | {title}")
    window.resizable(False, False)
    top = parent.winfo_toplevel()
    if top.winfo_viewable():
        window.transient(top)
    card = Frame(window, fg_color=C["surface"], border_width=1, border_color=C["border"])
    card.pack(fill="both", expand=True, padx=14, pady=14)
    card.grid_columnconfigure(1, weight=1)
    name, tint = KINDS[kind]
    badge = tk.Label(card, image=icon(card, name, tint, 28), bg=C["surface"])
    badge.grid(row=0, column=0, rowspan=2, sticky="n", padx=(16, 10), pady=(18, 0))
    Label(card, text=title, font=FONTS["heading"], wraplength=400, justify="left").grid(
        row=0, column=1, sticky="w", padx=(0, 16), pady=(16, 6))
    Label(card, text=message, wraplength=400, justify="left").grid(
        row=1, column=1, sticky="w", padx=(0, 16))
    return window, card


def center_over(parent, window, width, height):
    """Define o tamanho e posiciona a janela sobre o aplicativo."""
    top = parent.winfo_toplevel().master or parent.winfo_toplevel()
    top = top.winfo_toplevel()
    x = max(0, min(top.winfo_rootx() + (top.winfo_width() - width) // 2,
                   window.winfo_screenwidth() - width))
    y = max(0, top.winfo_rooty() + (top.winfo_height() - height) // 3)
    window.geometry(f"{width}x{height}+{x}+{y}")


def _present(parent, window, target):
    """Centraliza sobre o pai, mostra em modo modal e espera fechar."""
    top = parent.winfo_toplevel()
    window.update_idletasks()
    width, height = window.winfo_reqwidth(), window.winfo_reqheight()
    x = max(0, top.winfo_rootx() + (top.winfo_width() - width) // 2)
    y = max(0, top.winfo_rooty() + (top.winfo_height() - height) // 3)
    previous = parent.grab_current()
    window.geometry(f"+{x}+{y}")
    window.deiconify()
    window.lift()
    if not window.winfo_viewable():
        window.wait_visibility()
    window.grab_set()
    target.focus_set()
    parent.wait_window(window)
    try:
        if previous is not None and previous.winfo_exists():
            previous.grab_set()
    except tk.TclError:
        pass


def show(parent, kind, title, message, buttons, *, cancel=None, focus=None):
    """`buttons`: (rótulo, valor, tipo de botão[, ícone]). Retorna o valor escolhido."""
    window, card = _window(parent, kind, title, message)
    result = [cancel]

    def choose(value):
        result[0] = value
        window.destroy()

    actions = Frame(card)
    actions.grid(row=2, column=0, columnspan=2, sticky="e", padx=16, pady=16)
    window.buttons = {}
    for label, value, style, *extra in buttons:
        button = ActionButton(actions, label, command=lambda v=value: choose(v), kind=style,
                              icon=extra[0] if extra else None)
        button.pack(side="left", padx=(pixels(card, 8), 0))
        window.buttons[value] = button
    window.protocol("WM_DELETE_WINDOW", lambda: choose(cancel))
    window.bind("<Escape>", lambda _: choose(cancel))
    target = window.buttons.get(focus if focus is not None else cancel)
    _present(parent, window, target or next(iter(window.buttons.values())))
    return result[0]


def ask_pin(parent):
    """PIN atual do responsável, para autorizar uma operação; None se cancelada.

    O valor só existe no retorno: o campo é apagado antes de a janela fechar.
    """
    window, card = _window(parent, "confirm", "Confirmar operação",
                           "Por segurança, informe seu PIN atual para autorizar esta operação.")
    result = [None]
    form = Frame(card)
    form.grid(row=2, column=1, sticky="ew", padx=(0, 16), pady=(12, 0))
    Label(form, text="Seu PIN atual").pack(anchor="w")
    field = entry(form, show="•", width=220)
    field.pack(anchor="w", pady=(2, 0))
    error = Label(form, text="", text_color=C["danger"])
    error.pack(anchor="w")

    def close(value=None):
        result[0] = value
        field.delete(0, "end")
        window.destroy()

    def accept(_event=None):
        value = field.get()
        if not value:
            error.configure(text="Informe seu PIN atual.")
            return
        close(value)

    actions = Frame(card)
    actions.grid(row=3, column=0, columnspan=2, sticky="e", padx=16, pady=(4, 16))
    window.buttons = {}
    for label, key, command, style, symbol in (
            ("Cancelar", False, close, "cancel", "cancel"),
            ("Confirmar", True, accept, "create", "check")):
        button = ActionButton(actions, label, command=command, kind=style, icon=symbol)
        button.pack(side="left", padx=(pixels(card, 8), 0))
        window.buttons[key] = button
    window.field = field
    field.bind("<Return>", accept)
    window.protocol("WM_DELETE_WINDOW", close)
    window.bind("<Escape>", lambda _: close())
    _present(parent, window, field)
    return result[0]


def confirm(parent, title, message, *, yes="Confirmar", no="Cancelar", danger=False, kind=None,
            yes_icon=None):
    return bool(show(
        parent, kind or ("warning" if danger else "confirm"), title, message,
        [(no, False, "neutral" if not danger else "cancel"),
         (yes, True, "danger" if danger else "create", yes_icon)],
        cancel=False))


def discard(parent, message, *, yes="Descartar alterações", no="Continuar editando",
            title="Alterações não salvas"):
    return bool(show(parent, "warning", title, message,
                     [(no, False, "neutral"), (yes, True, "danger", "delete")], cancel=False))


def notify(parent, kind, title, message):
    show(parent, kind, title, message, [("Entendi", True, "neutral")])
