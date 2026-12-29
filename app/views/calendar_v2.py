"""Calendário mensal da Visão Geral, em Canvas: faixas por período, sem dados clínicos."""
from __future__ import annotations

import tkinter as tk
from datetime import date

from app.services.afastamento import MOTIVOS, TIPOS
from app.services.calendario import calendar_weeks
from app.theme import COLORS as C, FONTS
from app.views import dialogs
from app.views.gestao_common import ListDialog, br
from app.views.native_widgets import Frame, Label, font_spec, pixels
from app.views.page import FIELD_GAP, PANEL_PAD, measurer, roomy, wrap
from app.views.ui import ActionButton

MONTHS = ("Janeiro", "Fevereiro", "Março", "Abril", "Maio", "Junho", "Julho", "Agosto",
          "Setembro", "Outubro", "Novembro", "Dezembro")
WEEKDAYS = ("Segunda", "Terça", "Quarta", "Quinta", "Sexta", "Sábado", "Domingo")
# situação: (rótulo, fundo, texto). As cores do afastamento são as da versão estável.
SITUATIONS = {
    "atual": ("● Em afastamento", "#118B38", "#FFFFFF"),
    "programado": ("▷ Programado", "#F59C00", C["text"]),
    "finalizado": ("■ Finalizado", "#426B87", "#FFFFFF"),
    "declaracao": ("◇ Sem afastamento em dias", C["surface"], C["text"]),
}
# medidas lógicas da grade: nada é escondido, a semana cresce com as faixas
DAY_HEAD, LANE, BAR, WEEK_PAD, MIN_WEEK = 30, 27, 23, 8, 100
HINT = "Clique em uma faixa ou em um dia para ver os registros."


def situation(row: dict, today: str) -> str:
    if not row["afastamento"]:
        return "declaracao"
    if row["inicio"] > today:
        return "programado"
    return "finalizado" if row["termino"] < today else "atual"


def duration_text(row: dict) -> str:
    if not row["afastamento"]:
        minutes = row["minutos"]
        return ("Sem afastamento em dias • duração não informada" if minutes is None
                else f"Sem afastamento em dias • {minutes} minuto(s)")
    days = (date.fromisoformat(row["termino"]) - date.fromisoformat(row["inicio"])).days + 1
    return f"{days} dia(s) corrido(s)"


def reference(row: dict) -> dict:
    return {"recurso": "atestados", "id": row["id"],
            "rotulo": f'#{row["id"]} — {row["nome"]} — {br(row["inicio"])} a {br(row["termino"])}'}


class CalendarPanel(Frame):
    """`on_month(ano, mes)` pede o mês ao servidor; `view` abre os registros.

    Não tem rolagem própria: a altura acompanha o mês inteiro e quem rola é a página.
    """

    def __init__(self, master, view, on_month, *, today: date):
        super().__init__(master, fg_color=C["surface"], border_width=1, border_color=C["border"])
        self.view, self.on_month = view, on_month
        self.today = today
        self.year, self.month = today.year, today.month
        self.data: dict | None = None
        self.records: dict = {}
        self.hits: dict = {}
        self.bars: list = []  # (id do registro, retângulo, texto) do último desenho
        self._tip = None
        self._width = 0
        self._held = 0
        self._redraw_job = None
        self.grid_columnconfigure(0, weight=1)
        pad, gap = pixels(self, PANEL_PAD), pixels(self, FIELD_GAP)

        bar = Frame(self)
        bar.grid(row=0, column=0, sticky="ew", padx=pad, pady=(pad, 0))
        self.previous_button = ActionButton(bar, "◀", lambda: self.shift(-1), kind="neutral",
                                            tooltip="Mês anterior")
        self.previous_button.pack(side="left")
        self.month_label = Label(bar, text="", font=FONTS["heading"], width=220)
        self.month_label.pack(side="left", padx=gap)
        self.next_button = ActionButton(bar, "▶", lambda: self.shift(1), kind="neutral",
                                        tooltip="Próximo mês")
        self.next_button.pack(side="left")
        self.today_button = ActionButton(bar, "Voltar ao mês atual", self.go_today, kind="aux",
                                         icon="refresh")
        self.today_button.pack(side="left", padx=(pixels(self, 24), 0))
        self.list_button = ActionButton(bar, "Listar registros do mês", self.list_month,
                                        kind="neutral", icon="book", state="disabled")
        self.list_button.pack(side="right")
        roomy(self.previous_button, self.next_button, self.today_button, self.list_button)

        legend = Frame(self)
        legend.grid(row=1, column=0, sticky="ew", padx=pad, pady=(pixels(self, 20), 0))
        for _key, (text, background, foreground) in SITUATIONS.items():
            tk.Label(legend, text=text, bg=background, fg=foreground, padx=pixels(self, 10),
                     pady=pixels(self, 4), font=font_spec(self, FONTS["small"]), bd=0,
                     highlightthickness=1,
                     highlightbackground=C["blue"] if background == C["surface"] else background
                     ).pack(side="left", padx=(0, gap))
        self.hint = wrap(Label(self, text=HINT, text_color=C["muted"], font=FONTS["small"],
                               anchor="w", justify="left"))
        self.hint.grid(row=2, column=0, sticky="ew", padx=pad, pady=(pixels(self, 10), 0))

        grid = Frame(self)
        grid.grid(row=3, column=0, sticky="ew", padx=pad, pady=(gap, pad))
        grid.grid_columnconfigure(0, weight=1)
        self.header = tk.Canvas(grid, height=pixels(self, 30), width=1, bg=C["heading"],
                                highlightthickness=0)
        self.header.grid(row=0, column=0, sticky="ew", padx=1)
        self.canvas = tk.Canvas(grid, bg=C["surface"], highlightthickness=1, takefocus=1,
                                highlightbackground=C["border"], highlightcolor=C["focus"],
                                width=1, height=pixels(self, 5 * MIN_WEEK))
        self.canvas.grid(row=1, column=0, sticky="ew")
        self.canvas.bind("<Configure>", self._resized)
        self.canvas.bind("<Motion>", self._motion)
        self.canvas.bind("<Leave>", lambda _: self._hide_tip())
        self.canvas.bind("<Unmap>", lambda _: self._hide_tip())
        self.canvas.bind("<Button-1>", self._click)
        for sequence, command in (("<Left>", lambda: self.shift(-1)),
                                  ("<Right>", lambda: self.shift(1)), ("<Home>", self.go_today),
                                  ("<Return>", self.list_month)):
            self.canvas.bind(sequence, lambda _e, c=command: c() or "break")
        self._title()

    # -- mês ---------------------------------------------------------------------
    def _title(self):
        self.month_label.configure(text=f"{MONTHS[self.month - 1]} de {self.year}")

    def shift(self, step: int):
        value = self.year * 12 + self.month - 1 + step
        if not 1900 * 12 <= value < 9999 * 12:
            return
        self.year, month = divmod(value, 12)
        self.month = month + 1
        self._changed()

    def go_today(self):
        self.year, self.month = self.today.year, self.today.month
        self._changed()

    def _changed(self):
        self._title()
        self.clear("Carregando o mês...")
        self.on_month(self.year, self.month)

    def clear(self, message=""):
        """Sem dados do mês pedido: nunca deixar o mês anterior sob o título novo."""
        # enquanto não há dados a altura se mantém, para a página não saltar
        self._held = max(self._held, self.height_total)
        self.data = None
        self.records = {}
        self.list_button.configure(state="disabled")
        self._message = message
        self.draw()

    def show(self, data: dict):
        if (data["ano"], data["mes"]) != (self.year, self.month):
            return
        self.data = data
        self._held = 0
        self.today = date.fromisoformat(data["hoje"])
        self.records = {r["id"]: r for r in data["registros"]}
        self.list_button.configure(state="normal" if self.records else "disabled")
        self._message = "" if self.records else "Nenhum registro neste mês com os filtros atuais."
        self.hint.configure(text=self._message or HINT)
        self.draw()

    _message = ""
    height_total = 0
    week_tops: list = []

    # -- desenho ---------------------------------------------------------------
    def _resized(self, event):
        if event.width != self._width:
            self._width = event.width
            if self._redraw_job is None:
                self._redraw_job = self.after_idle(self.draw)

    def draw(self):
        if self._redraw_job is not None:
            self.after_cancel(self._redraw_job)
            self._redraw_job = None
        canvas, header = self.canvas, self.header
        self._hide_tip()
        canvas.delete("all")
        header.delete("all")
        self.hits = {}
        self.bars = []
        width = max(self._width - 4, pixels(self, 420))
        column = width / 7
        small = font_spec(self, FONTS["small"])
        measure = measurer(canvas, small)
        for index, name in enumerate(WEEKDAYS):
            header.create_text(index * column + pixels(self, 10), pixels(self, 15), text=name,
                               anchor="w", fill=C["text"],
                               font=font_spec(self, FONTS["body_bold"]))
        records = list(self.records.values())
        today = self.today.isoformat()
        head, lane, height_bar = pixels(self, DAY_HEAD), pixels(self, LANE), pixels(self, BAR)
        top = 1
        self.week_tops = []
        for week in calendar_weeks(self.year, self.month, records):
            height = max(pixels(self, MIN_WEEK),
                         head + week["lanes"] * lane + pixels(self, WEEK_PAD))
            self.week_tops.append((top, height))
            for index, day in enumerate(week["days"]):
                x = index * column + 1
                is_today = day and date(self.year, self.month, day) == self.today
                fill = "#FFF4D6" if is_today else C["surface"] if day else C["background"]
                canvas.create_rectangle(x, top, x + column, top + height, fill=fill,
                                        outline=C["border"], tags=(f"dia-{day}",))
                if day:
                    if is_today:
                        canvas.create_rectangle(x + pixels(self, 4), top + pixels(self, 4),
                                                x + pixels(self, 80), top + head - pixels(self, 4),
                                                fill=C["accent"], outline="")
                    canvas.create_text(x + pixels(self, 10), top + head / 2,
                                       text=f"{day} hoje" if is_today else str(day), anchor="w",
                                       fill=C["text"], tags=(f"dia-{day}",),
                                       font=font_spec(self, FONTS["body_bold"]) if is_today
                                       else small)
            for bar in week["bars"]:
                self._bar(bar, top + head + bar["lane"] * lane, height_bar, column, today, small,
                          measure)
            top += height
        if self.data is None and self._message:
            box = canvas.create_text(width / 2, pixels(self, 50), text=self._message,
                                     fill=C["muted"], font=font_spec(self, FONTS["body_bold"]))
            back = canvas.create_rectangle(canvas.bbox(box), fill=C["surface"], outline="")
            canvas.tag_lower(back, box)
        self.height_total = max(top + 1, self._held if self.data is None else 0)
        canvas.configure(height=self.height_total - 2 * int(canvas.cget("highlightthickness")) + 2)

    @staticmethod
    def _fit_text(text: str, width: float, measure) -> str:
        """Corta com "…" pela largura medida, para o nome não passar da faixa."""
        if measure(text) <= width:
            return text
        low, high = 0, len(text)
        while low < high:
            middle = (low + high + 1) // 2
            if measure(text[:middle] + "…") <= width:
                low = middle
            else:
                high = middle - 1
        return text[:low] + "…"

    def _bar(self, bar, y, height, column, today, font, measure):
        row, canvas = bar["record"], self.canvas
        _label, background, foreground = SITUATIONS[situation(row, today)]
        x0 = bar["first"] * column + pixels(self, 5)
        x1 = (bar["last"] + 1) * column - pixels(self, 4)
        declaration = not row["afastamento"]
        rect = canvas.create_rectangle(
            x0, y, x1, y + height, fill=background,
            outline=C["blue"] if declaration else background,
            dash=(3, 2) if declaration else "")
        mark = "◇ " if declaration else ""
        text = f'{"‹ " if bar["before"] else ""}{mark}{row["nome"]}{" ›" if bar["after"] else ""}'
        text = self._fit_text(text, x1 - x0 - pixels(self, 14), measure)
        label = canvas.create_text(x0 + pixels(self, 7), y + height / 2, text=text, anchor="w",
                                   fill=foreground, font=font)
        self.hits[rect] = self.hits[label] = row["id"]
        self.bars.append((row["id"], rect, label))

    # -- interação ---------------------------------------------------------------
    def _at(self, event):
        x, y = self.canvas.canvasx(event.x), self.canvas.canvasy(event.y)
        items = self.canvas.find_overlapping(x, y, x, y)
        record = next((self.hits[i] for i in reversed(items) if i in self.hits), None)
        day = next((int(t[4:]) for i in reversed(items) for t in self.canvas.gettags(i)
                    if t.startswith("dia-") and t != "dia-0"), None)
        return record, day

    def text_of(self, record_id) -> str:
        row = self.records[record_id]
        today = self.today.isoformat()
        return "\n".join((
            row["nome"], f'{row["unidade"]} | {row["cargo"]}',
            f'{TIPOS[row["tipo"]]} • {MOTIVOS[row["motivo"]]}',
            f'{br(row["inicio"])} a {br(row["termino"])} • {duration_text(row)}',
            SITUATIONS[situation(row, today)][0]))

    def _motion(self, event):
        record, day = self._at(event)
        self.canvas.configure(cursor="hand2" if record or day else "")
        if record is None:
            self._hide_tip()
            return
        if self._tip is not None and self._tip.record == record:
            return
        self._hide_tip()
        tip = self._tip = tk.Toplevel(self.canvas)
        tip.record = record
        tip.wm_overrideredirect(True)
        tk.Label(tip, text=self.text_of(record), bg=C["surface"], fg=C["text"], justify="left",
                 padx=8, pady=6, bd=1, relief="solid",
                 font=font_spec(self, FONTS["small"])).pack()
        tip.update_idletasks()
        x = min(event.x_root + 14, tip.winfo_screenwidth() - tip.winfo_reqwidth() - 4)
        y = event.y_root + 16
        if y + tip.winfo_reqheight() > tip.winfo_screenheight():
            y = event.y_root - tip.winfo_reqheight() - 8
        tip.wm_geometry(f"+{x}+{y}")

    def hide_tip(self):
        self._hide_tip()

    def _hide_tip(self):
        if self._tip is not None:
            self._tip.destroy()
            self._tip = None

    def _click(self, event):
        self.canvas.focus_set()
        self._hide_tip()
        record, day = self._at(event)
        if record is not None:
            self.show_record_details(record)
        elif day:
            self.list_day(day)

    def show_record_details(self, record_id):
        row = self.records.get(record_id)
        if row is None:
            return
        choice = dialogs.show(
            self.view, "confirm", "Detalhes do registro", self.text_of(record_id),
            [("Fechar", False, "neutral", "cancel"), ("Abrir registro", True, "edit", "search")],
            cancel=False)
        if choice and self.view.winfo_exists() and self.view.on_open_record:
            self.view.on_open_record("atestados", record_id)

    def list_day(self, day: int):
        chosen = date(self.year, self.month, day).isoformat()
        rows = [r for r in self.records.values() if r["inicio"] <= chosen <= r["termino"]]
        if rows:
            self._list(f"Registros em {br(chosen)}", rows)

    def list_month(self):
        if self.records:
            self._list(f"Registros de {MONTHS[self.month - 1].lower()} de {self.year}",
                       list(self.records.values()))

    def _list(self, title, rows):
        self.dialog = ListDialog(
            self.view, title,
            [("funcionario", "Funcionário", 190, 3), ("unidade", "Unidade", 120, 1),
             ("cargo", "Cargo", 100, 1), ("tipo", "Tipo", 170, 1), ("inicio", "Início", 92, 0),
             ("termino", "Término", 92, 0), ("situacao", "Situação", 180, 0)],
            [(r["id"], (r["nome"], r["unidade"], r["cargo"], TIPOS[r["tipo"]], br(r["inicio"]),
                        br(r["termino"]), SITUATIONS[situation(r, self.today.isoformat())][0]),
              [reference(r)])
             for r in sorted(rows, key=lambda r: (r["inicio"], r["nome"], r["id"]))],
            table_id="vg_calendario_lista", summary=f"{len(rows)} registro(s)")

    def destroy(self):
        if self._redraw_job is not None:
            self.after_cancel(self._redraw_job)
            self._redraw_job = None
        self._hide_tip()
        super().destroy()
