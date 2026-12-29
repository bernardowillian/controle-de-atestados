"""Prévia consultável da importação do CID-10: pesquisa, filtro e páginas em memória.

Os registros chegam uma única vez, na própria prévia. A tabela recebe só a página visível.
Nada aqui grava dados: a confirmação envia o arquivo, e o servidor importa o conjunto completo.
"""
from __future__ import annotations

from app.services.text_rules import search_key
from app.theme import COLORS as C
from app.views.form_fields import FullClickComboBox
from app.views.native_widgets import Frame, Label
from app.views.ui import ActionButton, SmartTable, entry

PAGE = 100

SITUATIONS = {
    "novo": ("Novo", "Será incluído no catálogo"),
    "existente": ("Já existente", "Mesma descrição: nada muda"),
    "divergente": ("Descrição divergente", "A importação atualiza a descrição"),
    "manual": ("Conflito com manual", "Manual: o catálogo é mantido"),
    "duplicado": ("Duplicado no arquivo", ""),
    "invalido": ("Inválido", ""),
    "ausente": ("Ausente (mantido)", "Fora do arquivo: permanece no catálogo"),
}
VALID = ("novo", "existente", "divergente", "manual")
DEFAULT = "Registros válidos"
FILTERS = {
    DEFAULT: VALID,
    "Todos": tuple(SITUATIONS),
    "Precisam de atenção": ("divergente", "manual", "duplicado", "invalido"),
    "Novos": ("novo",),
    "Já existentes": ("existente",),
    "Descrições divergentes": ("divergente",),
    "Conflitos com manuais": ("manual",),
    "Duplicados no arquivo": ("duplicado",),
    "Inválidos": ("invalido",),
    "Ausentes no arquivo": ("ausente",),
}
STATES = {
    "sem_previa": "Selecione o arquivo e gere a prévia para consultar os registros.",
    "processando": "Gerando a prévia...",
    "sem_resultado": "Nenhum registro corresponde à pesquisa e ao filtro.",
    "falha": "A prévia não pôde ser gerada. Veja a mensagem acima.",
    "descartada": "Prévia descartada. Selecione o arquivo para gerar outra.",
    "substituida": "Arquivo trocado: a prévia anterior foi descartada. Gere a nova prévia.",
    "expirada": "Prévia expirada: o catálogo ou o arquivo mudou. Gere a prévia novamente.",
    "importada": "Importação concluída. Gere outra prévia para conferir um novo arquivo.",
}


def prepare(report: dict) -> dict:
    """Acrescenta as chaves de pesquisa; pode rodar fora da thread da interface."""
    report["registros"] = [
        (row, row[1].replace(".", "").upper(), search_key(f"{row[2]} {row[3]}"))
        for row in report["registros"]]
    return report


def _cells(row):
    kind, code, incoming, current, table, line, detail = row
    label, reason = SITUATIONS[kind]
    source = ("sub. " if "SUBCATEGORIAS" in table else "cat. " if table else "") \
        + (str(line) if line else "")
    return label, code or "—", incoming or "—", current or "—", source or "—", detail or reason


class CidPreview(Frame):
    def __init__(self, master):
        super().__init__(master, fg_color=C["background"])
        self.records: list = []
        self.matches: list = []
        self.page = 0
        self.state = "sem_previa"
        self._debounce = None
        self.grid_columnconfigure(0, weight=1)
        self.grid_rowconfigure(1, weight=1)

        bar = Frame(self)
        bar.grid(row=0, column=0, sticky="ew", pady=(0, 4))
        bar.grid_columnconfigure(0, weight=1)
        self.query = entry(bar, placeholder_text="Pesquisar código ou descrição")
        self.query.grid(row=0, column=0, sticky="ew", padx=(0, 6))
        self.filter = FullClickComboBox(bar, values=list(FILTERS), state="readonly", width=200,
                                        command=lambda _: self.apply_filters())
        self.filter.set(DEFAULT)
        self.filter.grid(row=0, column=1, padx=(0, 8))
        self.count = Label(bar, text="", text_color=C["muted"])
        self.count.grid(row=0, column=2, padx=(0, 8))
        self.previous_button = ActionButton(bar, "Anterior", lambda: self.turn(-1), kind="neutral")
        self.previous_button.grid(row=0, column=3, padx=(0, 4))
        self.next_button = ActionButton(bar, "Próxima", lambda: self.turn(1), kind="neutral")
        self.next_button.grid(row=0, column=4)

        self.table = SmartTable(
            self, [("situacao", "Situação", 172, 0), ("codigo", "Código", 65, 0),
                   ("novo", "No arquivo", 220, 2), ("atual", "No catálogo", 160, 1),
                   ("linha", "Linha", 90, 0), ("motivo", "Motivo", 200, 1)],
            height=3, empty=STATES["sem_previa"], table_id="cid_previa", measure=False)
        self.table.grid(row=1, column=0, sticky="nsew")
        self.detail = Label(self, text="", wraplength=900, justify="left", text_color=C["muted"])
        self.detail.grid(row=2, column=0, sticky="w")
        self.detail.grid_remove()
        self.query.bind("<KeyRelease>", lambda _: self._typed())
        self.table.tree.bind("<<TreeviewSelect>>", self._selected, add="+")
        self.clear("sem_previa")

    def show(self, records):
        self.records = records
        self.state = "gerada"
        self._enable(True)
        self.query.delete(0, "end")
        self.filter.set(DEFAULT)
        self.apply_filters()

    def clear(self, state):
        self._cancel()
        self.records, self.matches, self.page, self.state = [], [], 0, state
        if self.query.get():
            self.query.delete(0, "end")
        self.filter.set(DEFAULT)
        self._enable(False)
        self.count.configure(text="")
        self._draw()

    def _enable(self, active):
        self.query.configure(state="normal" if active else "disabled")
        self.filter.configure(state="readonly" if active else "disabled")

    def _cancel(self):
        if self._debounce is not None:
            self.after_cancel(self._debounce)
            self._debounce = None

    def _typed(self):
        self._cancel()
        self._debounce = self.after(200, self.apply_filters)

    def apply_filters(self):
        self._cancel()
        if self.state != "gerada":
            return
        kinds = set(FILTERS[self.filter.get()])
        query = search_key(self.query.get())
        code, terms = query.replace(".", ""), query.split()
        self.matches = [
            row for row, code_key, text in self.records
            if row[0] in kinds and (not query or code_key.startswith(code)
                                    or all(term in text for term in terms))]
        self.page = 0
        self._draw()

    def pages(self):
        return max(1, -(-len(self.matches) // PAGE))

    def turn(self, step):
        page = min(max(self.page + step, 0), self.pages() - 1)
        if page != self.page:
            self.page = page
            self._draw()

    def _draw(self):
        first = self.page * PAGE
        rows = self.matches[first:first + PAGE]
        empty = STATES["sem_resultado" if self.state == "gerada" else self.state]
        self.table.empty.configure(text=empty)
        self.table.tree.selection_set(())  # os identificadores se repetem entre filtros
        self.table.populate(
            ((str(first + i), _cells(row)) for i, row in enumerate(rows)),
            {str(first + i): "attention" for i, row in enumerate(rows)
             if row[0] in ("divergente", "manual", "invalido")})
        self.table.tree.yview_moveto(0)
        if self.state == "gerada":
            total = len(self.matches)
            self.count.configure(
                text=f"{first + 1}–{first + len(rows)} de {total} • página {self.page + 1} "
                     f"de {self.pages()}" if total else "0 resultados")
        self.previous_button.configure(state="normal" if self.page else "disabled")
        self.next_button.configure(
            state="normal" if self.page + 1 < self.pages() and self.matches else "disabled")
        self.detail.grid_remove()

    def _selected(self, _event=None):
        selection = self.table.tree.selection()
        if not selection:
            self.detail.grid_remove()
            return
        label, code, incoming, current, source, reason = _cells(self.matches[int(selection[0])])
        self.detail.configure(text=f"{code} • {label} • linha {source} • {reason}\n"
                                   f"Arquivo: {incoming}\nCatálogo: {current}")
        self.detail.grid()
