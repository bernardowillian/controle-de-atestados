"""Gráficos da Visão Geral em Canvas. Cada métrica tem o próprio painel e a própria escala.

Nenhum gráfico tem rolagem própria: cada um ocupa a altura que precisa e quem rola é a página.
"""
from __future__ import annotations

import tkinter as tk

from app.theme import COLORS as C, FONTS
from app.views.gestao_common import ListDialog
from app.views.native_widgets import Frame, Label, font_spec, pixels
from app.views.page import (FIELD_GAP, PANEL_PAD, SECTION_GAP, Flow, measurer, roomy,
                             wrap)
from app.views.ui import ActionButton

SHORT_MONTHS = ("jan", "fev", "mar", "abr", "mai", "jun", "jul", "ago", "set", "out", "nov", "dez")
SIDE_BY_SIDE = 560  # largura lógica mínima de cada gráfico de evolução
PLOT = 210          # altura lógica da área das colunas


def month_label(value: str) -> str:
    return f"{SHORT_MONTHS[int(value[5:7]) - 1]}/{value[2:4]}"


def nice_step(maximum: int, lines: int = 4) -> int:
    """Passo inteiro "redondo" para a escala; a escala sempre começa em zero."""
    raw = max(1, -(-maximum // lines))
    power = 10 ** (len(str(raw)) - 1)
    return next(f * power for f in (1, 2, 5, 10) if f * power >= raw)


class ChartCard(Frame):
    """Painel de um gráfico: título, métrica, período e a área de desenho."""

    def __init__(self, master, panel, title, metric, draw):
        super().__init__(master, fg_color=C["surface"], border_width=1, border_color=C["border"])
        self.panel, self._draw, self.hits = panel, draw, {}
        self._width, self._job = 0, None
        pad = pixels(self, PANEL_PAD)
        self.grid_columnconfigure(0, weight=1)
        self.title = wrap(Label(self, text=title, font=FONTS["heading"], anchor="w",
                                justify="left"))
        self.title.grid(row=0, column=0, sticky="ew", padx=pad, pady=(pad, 0))
        self.metric = wrap(Label(self, text=metric, text_color=C["muted"], anchor="w",
                                 justify="left", font=FONTS["small"]))
        self.metric.grid(row=1, column=0, sticky="ew", padx=pad, pady=(pixels(self, 6), 0))
        self.period = wrap(Label(self, text="", text_color=C["muted"], anchor="w",
                                 justify="left", font=FONTS["small"]))
        self.period.grid(row=2, column=0, sticky="ew", padx=pad)
        self.canvas = tk.Canvas(self, bg=C["surface"], highlightthickness=1, takefocus=1,
                                highlightbackground=C["surface"], highlightcolor=C["focus"],
                                width=1, height=pixels(self, PLOT))
        self.canvas.grid(row=3, column=0, sticky="ew", padx=pad, pady=(pixels(self, 14), pad))
        self.canvas.bind("<Configure>", self._resized)
        self.canvas.bind("<Motion>", self._motion)
        self.canvas.bind("<Button-1>", lambda _: self.canvas.focus_set())
        for sequence in ("<Leave>", "<Unmap>"):
            self.canvas.bind(sequence, lambda _: panel.hide_tip())

    def _resized(self, event):
        if event.width != self._width:
            self._width = event.width
            if self._job is None:
                self._job = self.after_idle(self.draw)

    def draw(self):
        if self._job is not None:
            self.after_cancel(self._job)
            self._job = None
        self.panel.hide_tip()
        self.canvas.delete("all")
        self.hits = {}
        width = max(self._width - 4, pixels(self, 360))
        height = self._draw(self, width)
        self.canvas.configure(height=height)

    def _motion(self, event):
        x, y = self.canvas.canvasx(event.x), self.canvas.canvasy(event.y)
        items = self.canvas.find_overlapping(x, y, x, y)
        text = next((self.hits[i] for i in reversed(items) if i in self.hits), None)
        self.panel.show_tip(self.canvas, text, event)

    def destroy(self):
        if self._job is not None:
            self.after_cancel(self._job)
            self._job = None
        super().destroy()


class ChartsPanel(Frame):
    def __init__(self, master, view):
        super().__init__(master)
        self.view = view
        self.data: dict | None = None
        self.period_text = ""
        self._tip = None
        self.grid_columnconfigure(0, weight=1)
        bar = Frame(self)
        bar.grid(row=0, column=0, sticky="ew", pady=(0, pixels(self, FIELD_GAP)))
        bar.grid_columnconfigure(0, weight=1)
        self.note = wrap(Label(bar, text="", text_color=C["muted"], font=FONTS["small"],
                               justify="left", anchor="w"))
        self.note.grid(row=0, column=0, sticky="ew")
        self.values_button = ActionButton(bar, "Ver valores", self.show_values, kind="neutral",
                                          icon="book", state="disabled")
        self.values_button.grid(row=0, column=1, sticky="e", padx=(pixels(self, FIELD_GAP), 0))
        roomy(self.values_button)

        self.evolution = Flow(self, SIDE_BY_SIDE, max_columns=2, gap=SECTION_GAP)
        self.evolution.grid(row=1, column=0, sticky="ew")
        self.documents = ChartCard(
            self.evolution, self, "Evolução mensal de atestados",
            "Métrica: documentos (atestados) que alcançam cada mês",
            lambda card, width: self._columns(card, width, "documentos", C["blue"],
                                              "atestado(s)"))
        self.days = ChartCard(
            self.evolution, self, "Evolução mensal dos dias consolidados",
            "Métrica: dias de afastamento, sem repetir sobreposições",
            lambda card, width: self._columns(card, width, "dias", C["primary"], "dia(s)"))
        self.evolution.set_items([self.documents, self.days])
        self.units = ChartCard(
            self, self, "Distribuição dos afastamentos por unidade",
            "Métrica: dias consolidados por unidade registrada no documento", self._bars)
        self.units.grid(row=2, column=0, sticky="ew", pady=(pixels(self, SECTION_GAP), 0))
        self.cards = (self.documents, self.days, self.units)

    def show(self, graphs: dict | None, period_text: str = ""):
        self.data, self.period_text = graphs, period_text
        self.values_button.configure(state="normal" if graphs else "disabled")
        notes = ["Documentos, funcionários distintos e dias são medidas diferentes."]
        if graphs and graphs["evolucao_cortada"]:
            notes.append("A evolução mensal mostra os 60 meses finais do período.")
        self.note.configure(text=" ".join(notes) if graphs else "")
        span = ""
        if graphs:
            evolution = graphs["evolucao"]
            span = f'{month_label(evolution[0]["mes"])} a {month_label(evolution[-1]["mes"])}'
        for card in (self.documents, self.days):
            card.period.configure(text=f"Referência: {span}" if span else "")
        self.units.period.configure(text=f"Referência: {period_text}" if graphs else "")
        self.draw()

    # -- desenho -----------------------------------------------------------------
    def draw(self):
        for card in self.cards:
            card.draw()

    def _empty(self, card, width, text):
        card.canvas.create_text(width / 2, pixels(self, 50), text=text, fill=C["muted"],
                                font=font_spec(self, FONTS["body"]))
        return pixels(self, 100)

    def _columns(self, card, width, key, color, unit):
        if not self.data:
            return self._empty(card, width, "Sem dados para exibir.")
        rows, canvas = self.data["evolucao"], card.canvas
        small = font_spec(self, FONTS["small"])
        measure = measurer(canvas, small)
        maximum = max((r[key] for r in rows), default=0)
        step = nice_step(maximum)
        ceiling = max(step, -(-maximum // step) * step)
        left = measure(str(ceiling)) + pixels(self, 14)
        top, height = pixels(self, 26), pixels(self, PLOT)
        base = top + height
        for value in range(0, ceiling + 1, step):
            y = base - height * value / ceiling
            canvas.create_line(left, y, width, y, fill=C["border"] if not value else "#E8EDE7")
            canvas.create_text(left - pixels(self, 8), y, text=str(value), anchor="e",
                               fill=C["muted"], font=small)
        slot = (width - left) / len(rows)
        bar = min(slot * 0.6, pixels(self, 44))
        widest = max(measure(month_label(r["mes"])) for r in rows)
        every = max(1, int((widest + pixels(self, 6)) // slot) + 1)
        for index, row in enumerate(rows):
            center = left + slot * (index + 0.5)
            size = height * row[key] / ceiling
            rect = canvas.create_rectangle(center - bar / 2, base - size, center + bar / 2, base,
                                           fill=color, outline="", state="normal" if size
                                           else "hidden")
            # área sensível na coluna inteira: valores pequenos e zeros também são consultáveis
            area = canvas.create_rectangle(center - slot / 2, top, center + slot / 2, base,
                                           fill="", outline="")
            tip = (f'{month_label(row["mes"])}: {row[key]} {unit}\n'
                   f'{row["funcionarios"]} funcionário(s) afastado(s)')
            card.hits[rect] = card.hits[area] = tip
            if row[key] and slot >= measure(str(row[key])) + 2:
                canvas.create_text(center, base - size - pixels(self, 11), text=str(row[key]),
                                   fill=C["text"], font=small)
            if (len(rows) - 1 - index) % every == 0:
                canvas.create_text(center, base + pixels(self, 18), text=month_label(row["mes"]),
                                   fill=C["muted"], font=small)
        return base + pixels(self, 34)

    def _bars(self, card, width):
        if not self.data:
            return self._empty(card, width, "Sem dados para exibir.")
        rows, canvas = self.data["unidades"], card.canvas
        small = font_spec(self, FONTS["small"])
        if not rows:
            return self._empty(card, width, "Nenhum afastamento no período.")
        measure = measurer(canvas, small)
        gap = pixels(self, 16)
        label = min(max(measure(r["unidade"]) for r in rows) + gap, width * 0.38)
        texts = [f'{r["dias"]} dia(s) • {r["funcionarios"]} func.' for r in rows]
        room = max(pixels(self, 80), width - label - max(map(measure, texts)) - gap * 2)
        maximum = max(r["dias"] for r in rows) or 1
        top = pixels(self, 4)
        for row, value_text in zip(rows, texts):
            # nome inteiro, quebrando em linhas: a linha cresce com ele
            text = canvas.create_text(pixels(self, 4), 0, text=row["unidade"], anchor="w",
                                      width=label - gap, fill=C["text"], font=small)
            box = canvas.bbox(text)
            step = max(pixels(self, 36), box[3] - box[1] + pixels(self, 12))
            middle = top + step / 2
            canvas.coords(text, pixels(self, 4), middle)
            size = room * row["dias"] / maximum
            area = canvas.create_rectangle(0, top, width, top + step, fill="", outline="")
            rect = canvas.create_rectangle(label, middle - pixels(self, 10), label + size,
                                           middle + pixels(self, 10), fill=C["primary"],
                                           outline="")
            value = canvas.create_text(label + size + gap / 2, middle, anchor="w",
                                       text=value_text, fill=C["text"], font=small)
            tip = (f'{row["unidade"]}\n{row["dias"]} dia(s) • {row["funcionarios"]} '
                   f'funcionário(s) • {row["documentos"]} documento(s)')
            for item in (area, text, rect, value):
                card.hits[item] = tip
            top += step
        total = self.data["total_dias_periodo"]
        if sum(r["dias"] for r in rows) != total:
            canvas.create_text(pixels(self, 4), top + pixels(self, 18), anchor="w",
                               text=f"Unidades não são aditivas. Total geral: {total} dia(s).",
                               fill=C["muted"], font=small)
            top += pixels(self, 36)
        return top + pixels(self, 4)

    # -- valores ---------------------------------------------------------------
    def show_values(self):
        if not self.data:
            return
        rows = [(f'm{r["mes"]}', ("Mês", month_label(r["mes"]), r["documentos"],
                                  r["funcionarios"], r["dias"]), [])
                for r in self.data["evolucao"]]
        rows += [(f"u{i}", ("Unidade no período", r["unidade"], r["documentos"],
                            r["funcionarios"], r["dias"]), [])
                 for i, r in enumerate(self.data["unidades"])]
        self.dialog = ListDialog(
            self.view, "Valores dos gráficos",
            [("grupo", "Agrupamento", 150, 0), ("item", "Mês ou unidade", 200, 2),
             ("documentos", "Documentos", 100, 0), ("funcionarios", "Funcionários", 110, 0),
             ("dias", "Dias consolidados", 130, 0)],
            rows, table_id="vg_graficos_valores", width=820,
            summary=f"Unidades: {self.period_text}.",
            note="Na evolução mensal, documentos conta atestados (sem comparecimentos) que "
                 "alcançam o mês. Na distribuição por unidade, conta todos os documentos com "
                 "afastamento.")

    # -- dica ------------------------------------------------------------------
    def show_tip(self, canvas, text, event):
        if text is None:
            self.hide_tip()
            return
        if self._tip is None:
            self._tip = tk.Toplevel(canvas)
            self._tip.wm_overrideredirect(True)
            self._tip.label = tk.Label(self._tip, bg=C["surface"], fg=C["text"], justify="left",
                                       padx=8, pady=4, bd=1, relief="solid",
                                       font=font_spec(self, FONTS["small"]))
            self._tip.label.pack()
        self._tip.label.configure(text=text)
        self._tip.update_idletasks()
        x = min(event.x_root + 14, self._tip.winfo_screenwidth() - self._tip.winfo_reqwidth() - 4)
        self._tip.wm_geometry(f"+{x}+{event.y_root + 16}")

    def hide_tip(self):
        if self._tip is not None:
            self._tip.destroy()
            self._tip = None

    def destroy(self):
        self.hide_tip()
        super().destroy()
