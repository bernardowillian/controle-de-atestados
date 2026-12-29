"""Seleção de um ou mais CIDs do dicionário do servidor para o atestado."""
from __future__ import annotations

from app.theme import COLORS as C
from app.views import dialogs
from app.views.cid_v2 import CidDialog
from app.views.native_widgets import Frame, Label
from app.views.ui import ActionButton, SmartTable


class CidPicker(CidDialog):
    """O dicionário com cesta de seleção: mantém as escolhas entre pesquisas."""

    TABLE_ID = "cid_selecao"

    def __init__(self, parent, initial, on_confirm):
        self.chosen = {r["codigo"]: dict(r) for r in initial}
        self.found: dict = {}
        self.on_confirm = on_confirm
        super().__init__(parent)
        self.title("Gaúcha | Selecionar CID")
        self.detail.configure(wraplength=740)
        basket = Frame(self, fg_color=C["background"])
        basket.grid(row=6, column=0, sticky="ew", padx=16, pady=(0, 10))
        basket.grid_columnconfigure(0, weight=1)
        self.chosen_title = Label(basket, text="")
        self.chosen_title.grid(row=0, column=0, sticky="w")
        self.basket = SmartTable(basket, [("codigo", "CID", 90, 0),
                                          ("descricao", "Descrição (clique para remover)", 360, 1)],
                                 height=2, empty="Nenhum CID selecionado.",
                                 table_id="cid_selecionados")
        self.basket.grid(row=1, column=0, sticky="ew")
        ActionButton(basket, "Confirmar seleção", self.confirm, icon="check").grid(
            row=2, column=0, sticky="w", pady=(6, 0))
        ActionButton(basket, "Cancelar", self.destroy, kind="cancel", icon="cancel").grid(
            row=2, column=0, sticky="e", pady=(6, 0))
        self.footer_close.grid_remove()
        self.table.tree.bind("<ButtonRelease-1>", self._toggle_click, add="+")
        self.table.tree.bind("<space>", lambda _: self.toggle(self.table.tree.focus()) or "break")
        self.basket.tree.bind("<ButtonRelease-1>", self._remove_click, add="+")
        self._draw_basket()
        dialogs.center_over(parent, self, min(880, self.winfo_screenwidth() - 40),
                            min(720, self.winfo_screenheight() - 40))

    def _toggle_click(self, event):
        if self.table.tree.identify_region(event.x, event.y) == "cell":
            self.toggle(self.table.tree.identify_row(event.y))

    def _remove_click(self, event):
        if self.basket.tree.identify_region(event.x, event.y) == "cell":
            self.toggle(self.basket.tree.identify_row(event.y))

    def toggle(self, code):
        if code in self.chosen:
            del self.chosen[code]
        elif code in self.found:
            self.chosen[code] = dict(self.found[code])
        else:
            return
        self._draw_basket()
        self.show_rows(list(self.found.values()))

    def _draw_basket(self):
        self.chosen_title.configure(text=f"CIDs selecionados ({len(self.chosen)}) • clique no "
                                         "resultado para marcar ou desmarcar")
        self.basket.populate((code, (code, r["descricao"])) for code, r in self.chosen.items())

    def show_rows(self, rows):
        self.found = {r["codigo"]: r for r in rows}
        self.table.populate(
            (r["codigo"], (("✓ " if r["codigo"] in self.chosen else "") + r["codigo"],
                           r["descricao"], r["origem"])) for r in rows)

    def confirm(self):
        result = [{"codigo": r["codigo"], "descricao": r["descricao"]} for r in self.chosen.values()]
        self.destroy()
        self.on_confirm(result)

    def destroy(self):
        parent = self.parent_grab
        super().destroy()
        try:
            if parent is not None and parent.winfo_exists() and parent.winfo_viewable():
                parent.grab_set()
        except Exception:
            pass


def pick_cids(view, initial, on_confirm):
    return CidPicker(view, initial, on_confirm)
