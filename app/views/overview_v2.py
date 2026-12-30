"""Visão Geral 2.0: indicadores, calendário, listas operacionais e gráficos, só pela API.

Situação atual e pendências não dependem do período; os demais indicadores sim. Um pedido
por vez: mudanças durante uma consulta descartam a resposta atrasada e consultam de novo.
Falha de comunicação mantém os dados anteriores, marcados como possivelmente desatualizados.
"""
from __future__ import annotations

from datetime import date, datetime

from app.client.errors import PinChangeRequiredError, SessionExpiredError
from app.theme import COLORS as C, FONT, FONTS
from app.views.account_v2 import friendly_error
from app.views.calendar_v2 import CalendarPanel
from app.views.charts_v2 import ChartsPanel
from app.views.gestao_common import (ListDialog, ManagementFilters, br, cell, open_record,
                                     table_columns)
from app.views.icons import icon
from app.views.native_widgets import Frame, Label, pixels
from app.views.page import (FIELD_GAP, PANEL_PAD, SECTION_GAP, Flow, ScrollPage, Section, WrapRow,
                            roomy, wrap)
from app.views.ui import ActionButton, SmartTable
from app.services import operational_time

# grupo, título, referência temporal, [(indicador, rótulo, ícone)]
GROUPS = (
    ("atual", "Situação atual", "De hoje • não depende do período filtrado.",
     (("funcionarios_ativos", "Funcionários ativos", "employees"),
      ("afastados_hoje", "Afastados hoje", "certificates"),
      ("retornos", "Retornos em 7 dias", "resume"))),
    ("periodo", "Resumo do período", "Conforme o período filtrado.",
     (("atestados", "Atestados", "certificates"),
      ("afastados_periodo", "Funcionários afastados", "users"),
      ("dias", "Dias de afastamento", "calendar"),
      ("comparecimentos", "Comparecimentos", "check"),
      ("cats_emitidas", "CATs emitidas", "cat"))),
    ("pendencias", "Pendências operacionais", "De qualquer data.",
     (("cats_pendentes", "CATs pendentes", "warning"),
      ("sem_anexos", "Atestados sem anexos", "attach"))),
)
_PERSON = [("funcionario", "Funcionário", "text"), ("unidade", "Unidade", "text"),
           ("cargo", "Cargo", "text")]
_CHAIN = _PERSON + [("inicio", "Início consolidado", "date", 130, 0),
                    ("termino", "Término previsto", "date", 125, 0),
                    ("retorno", "Retorno previsto", "date", 125, 0)]
# aba: (título, chave nos dados, colunas, nota, texto de lista vazia)
LISTS = {
    "afastados": ("Afastados hoje", "afastados", _CHAIN,
                  "Afastamento registrado nos documentos; não é controle de presença.",
                  "Ninguém afastado hoje com os filtros atuais."),
    "retornos": ("Retornos previstos", "retornos",
                 [("quando", "Quando", "text", 120, 0)] + _CHAIN,
                 "Previsões: dia seguinte ao fim do período contínuo, sem considerar escalas, "
                 "folgas ou aptidão.", "Nenhum retorno previsto para hoje ou os próximos 7 dias."),
    "cats": ("CATs pendentes", "cats_pendentes",
             _PERSON + [("atestado", "Atestado", "text", 80, 0),
                        ("inicio", "Início do atestado", "date", 135, 0),
                        ("termino", "Término", "date", 100, 0),
                        ("tipo_cat", "Tipo da CAT", "text", 110, 0),
                        ("situacao", "Situação", "text", 90, 0)],
             "Pendências de qualquer data.", "Nenhuma CAT pendente com os filtros atuais."),
    "anexos": ("Sem anexos", "sem_anexos",
               _PERSON + [("tipo", "Tipo", "text", 170, 1), ("inicio", "Início", "date"),
                          ("termino", "Término", "date")],
               "Informação operacional: o anexo não é obrigatório.",
               "Nenhum documento sem anexo com os filtros atuais."),
}
TABS = (("calendario", "Calendário"), ("afastados", "Afastados hoje"),
        ("retornos", "Retornos previstos"), ("cats", "CATs pendentes"),
        ("anexos", "Sem anexos"), ("graficos", "Gráficos"))
TILE_MIN = 165  # largura lógica mínima de um indicador, sem partir palavras
LIST_ROWS = 12


class OverviewView(Frame):
    def __init__(self, master, api, runner, *, on_auth_error=None, on_open_record=None):
        super().__init__(master, fg_color=C["background"])
        self.api, self.runner = api, runner
        self.on_auth_error, self.on_open_record = on_auth_error, on_open_record
        self.editor = self  # o seletor de registros se ancora na janela da tela
        self.data: dict | None = None
        self.applied: dict | None = None  # filtros dos números exibidos
        self.updated_at: datetime | None = None
        self.loading = False
        self.stale = False
        self._again: bool | None = None
        self._calendar_seq = 0
        self.detail_dialog = None
        self.grid_columnconfigure(0, weight=1)
        self.grid_rowconfigure(0, weight=1)
        self.page = ScrollPage(self)
        self.page.grid(row=0, column=0, sticky="nsew")
        body, gap = self.page.body, pixels(self, SECTION_GAP)

        section = self.filter_section = Section(body, "Filtros", collapsible=True,
                                                on_toggle=self._sync_filters)
        section.grid(row=0, column=0, sticky="ew")
        self.filters = ManagementFilters(self, self.apply, master=section.body)
        self.filters.grid(row=0, column=0, sticky="ew")
        row = self.filters.actions
        self.refresh_button = ActionButton(row, "Atualizar", self.refresh, kind="aux",
                                           icon="refresh")
        self.refresh_button.pack(side="right")
        self.apply_button = ActionButton(row, "Aplicar período", self.apply, kind="edit",
                                         icon="check")
        self.apply_button.pack(side="right", padx=(0, pixels(self, FIELD_GAP)))
        roomy(self.refresh_button, self.apply_button)
        self.pending = Label(row, text="", text_color=C["danger"], font=FONTS["small"])
        self.pending.pack(side="right", padx=(0, pixels(self, FIELD_GAP)))
        for field in (self.filters.start, self.filters.end):
            field.bind("<KeyRelease>", lambda _: self._sync_filters(), add="+")

        self.status = wrap(Label(body, text="", text_color=C["muted"], justify="left",
                                 anchor="w"))
        self.status.grid(row=1, column=0, sticky="ew", pady=(pixels(self, 14), 0))

        self.groups, self.group_sections, self.tiles, self.values = {}, {}, {}, {}
        for row, (key, title, subtitle, items) in enumerate(GROUPS, start=2):
            panel = self.group_sections[key] = Section(body, title, subtitle=subtitle)
            panel.grid(row=row, column=0, sticky="ew", pady=(gap, 0))
            group = self.groups[key] = Flow(panel.body, TILE_MIN, max_columns=len(items))
            group.grid(row=0, column=0, sticky="ew")
            group.set_items([self._tile(group, *item) for item in items])

        tabs = self.tabs = WrapRow(body, gap=10)
        tabs.grid(row=5, column=0, sticky="ew", pady=(gap + pixels(self, 6), 0))
        self.tab_buttons = {}
        for key, title in TABS:
            button = ActionButton(tabs, title, lambda k=key: self.show_tab(k), kind="neutral")
            roomy(button)
            self.tab_buttons[key] = button
            tabs.add(button)

        holder = self.holder = Frame(body)
        holder.grid(row=6, column=0, sticky="ew", pady=(pixels(self, FIELD_GAP), gap))
        holder.grid_columnconfigure(0, weight=1)
        self.pages, self.tables, self.notes, self.open_buttons = {}, {}, {}, {}
        self.calendar = CalendarPanel(holder, self, self.load_month, today=self.filters.today)
        self.pages["calendario"] = self.calendar
        for key, (title, _data, columns, note, empty) in LISTS.items():
            self.pages[key] = self._list_page(holder, key, title, columns, note, empty)
        self.charts = ChartsPanel(holder, self)
        self.pages["graficos"] = self.charts
        for page in self.pages.values():
            page.grid(row=0, column=0, sticky="new")
            page.grid_remove()
        self.page.on_scroll += [self.calendar.hide_tip, self.charts.hide_tip]
        self.tab = None
        self.show_tab("calendario")
        self.page.attach()
        self._render_values()
        self.refresh()

    # -- montagem ----------------------------------------------------------------
    def _tile(self, group, name, label, symbol):
        tile = Frame(group, fg_color=C["surface"], border_width=1, border_color=C["border"])
        tile.configure(takefocus=1, cursor="hand2", highlightcolor=C["focus"],
                       highlightthickness=pixels(self, 2))
        head = Frame(tile, fg_color=C["surface"])
        head.pack(fill="x", padx=pixels(self, 14), pady=(pixels(self, 14), 0))
        mark = Label(head, fg_color=C["surface"], image=icon(self, symbol, C["blue"], 22))
        mark.pack(side="left", padx=(0, pixels(self, 10)))
        value = Label(head, text="—", font=(FONT, 28, "bold"), fg_color=C["surface"])
        value.pack(side="left")
        caption = wrap(Label(tile, text=label, fg_color=C["surface"], text_color=C["muted"],
                             justify="left", anchor="nw"))
        caption.pack(fill="both", expand=True, padx=pixels(self, 14),
                     pady=(pixels(self, 8), pixels(self, 14)))

        def border(color):
            tile.configure(highlightbackground=color)

        for widget in (tile, head, mark, value, caption):
            widget.bind("<Button-1>", lambda _e, k=name: self.open_detail(k))
            widget.bind("<Enter>", lambda _: border(C["blue"]), add="+")
        tile.bind("<Leave>", lambda _: border(C["border"]), add="+")
        for sequence in ("<Return>", "<space>"):
            tile.bind(sequence, lambda _e, k=name: self.open_detail(k) or "break")
        tile.bind("<FocusIn>", lambda _: border(C["focus"]))
        tile.bind("<FocusOut>", lambda _: border(C["border"]))
        self.tiles[name], self.values[name] = tile, value
        return tile

    def _list_page(self, holder, key, title, columns, note, empty):
        page = Section(holder, title)
        body = page.body
        label = wrap(Label(body, text=note, text_color=C["muted"], justify="left", anchor="w"))
        label.grid(row=0, column=0, sticky="ew", pady=(0, pixels(self, FIELD_GAP)))
        table = SmartTable(body, table_columns(columns), height=LIST_ROWS, table_id="vg_" + key,
                           empty=empty)
        table.grid(row=1, column=0, sticky="ew")
        foot = Frame(body)
        foot.grid(row=2, column=0, sticky="ew", pady=(pixels(self, FIELD_GAP), 0))
        button = ActionButton(foot, "Abrir registro", lambda: self.open_selected(key),
                              kind="edit", icon="search", state="disabled")
        roomy(button)
        button.pack(side="left")
        table.tree.bind("<<TreeviewSelect>>", lambda _: self._sync_open(key), add="+")
        table.tree.bind("<Return>", lambda _: self.open_selected(key) or "break", add="+")
        table.tree.bind("<Double-1>", lambda e: self._double_click(e, key), add="+")
        self.tables[key], self.notes[key], self.open_buttons[key] = table, label, button
        return page

    def _sync_filters(self):
        """Resumo do painel recolhido e aviso de datas digitadas ainda não aplicadas."""
        applied, filters = self.applied, self.filters
        try:
            typed = filters.values()
        except ValueError:
            typed = None
        pending = applied is not None and typed != applied
        self.pending.configure(text="▲ Alterações não aplicadas" if pending else "")
        start, end = ((br(applied["inicio"]), br(applied["fim"])) if applied
                      else (filters.start.get(), filters.end.get()))
        active = [f"{label}: {value}" for label, value in (
            ("Unidade", filters.combo_value("unidade")), ("Cargo", filters.combo_value("cargo")),
            ("Funcionário", filters.employee_label)) if value]
        text = (f"Período aplicado: {start} a {end}\n"
                + ("Filtros ativos: " + " • ".join(active) if active
                   else "Sem filtro de unidade, cargo ou funcionário."))
        if pending:
            text += (f"\n▲ Há alterações ainda não aplicadas "
                     f"(datas digitadas: {filters.start.get()} a {filters.end.get()}).")
        self.filter_section.set_summary(text)

    def show_tab(self, key):
        if self.tab is not None:
            self.pages[self.tab].grid_remove()
        self.calendar.hide_tip()
        self.charts.hide_tip()
        self.tab = key
        self.pages[key].grid()
        for name, button in self.tab_buttons.items():
            button.set_style("edit" if name == key else "neutral")

    # -- consulta ------------------------------------------------------------------
    def apply(self):
        self.load()

    def refresh(self):
        self.load()

    def load(self, automatic: bool = False, filters: dict | None = None):
        """`filters`: a atualização automática repete os aplicados, não datas ainda digitadas."""
        try:
            filters = dict(filters) if filters else self.filters.values()
        except ValueError as exc:
            self._sync_filters()
            self.status.configure(text=f"▲ {exc} Os números abaixo não foram alterados.",
                                  text_color=C["danger"])
            return
        if self.loading:
            self._again = automatic and self._again is not False
            return
        self.loading = True
        self.refresh_button.loading("Atualizando...")
        self.apply_button.configure(state="disabled")
        self.status.configure(text="Carregando..." if self.data is None else "Atualizando...",
                              text_color=C["muted"])
        month = {"ano": self.calendar.year, "mes": self.calendar.month,
                 **{k: filters[k] for k in ("unidade", "cargo", "funcionario_id")}}
        sequence = self._calendar_seq = self._calendar_seq + 1
        previous = self.applied
        if previous and any(previous[k] != month[k] for k in ("unidade", "cargo",
                                                              "funcionario_id")):
            self.calendar.clear("Carregando o mês...")

        def operation(api=self.api):
            result = {"painel": api.overview(filters, automatic=automatic),
                      "mes": api.calendar(month, automatic=automatic)}
            if not automatic:  # a lista de opções é uma consulta que renova a sessão
                result["opcoes"] = api.management_options()
            return result

        def success(result):
            if self._finished():
                return
            self._loaded(filters, result, sequence)

        def failure(exc):
            self.loading = False
            self._again = None
            self._buttons_idle()
            if self._auth_error(exc):
                return
            self.mark_stale(exc)

        self.runner.submit(operation, success, failure, owner=self)

    def _finished(self) -> bool:
        """Fim de um pedido; verdadeiro quando a resposta já nasceu velha."""
        self.loading = False
        again, self._again = self._again, None
        self._buttons_idle()
        if again is None:
            return False
        self.load(automatic=again)
        return True

    def _buttons_idle(self):
        self.refresh_button.loading(None)
        self.apply_button.configure(state="normal")

    def _loaded(self, filters, result, sequence):
        self.data, self.applied = result["painel"], filters
        self.updated_at, self.stale = operational_time.now(), False
        self.filters.set_today(date.fromisoformat(self.data["hoje"]))
        if "opcoes" in result:
            self.filters.set_options(result["opcoes"])
        if sequence == self._calendar_seq:
            self.calendar.show(result["mes"])
        self._render()

    def load_month(self, year, month):
        """Navegação do calendário: só o mês, com os mesmos filtros de dimensão."""
        source = self.applied or {"unidade": "", "cargo": "", "funcionario_id": None}
        query = {"ano": year, "mes": month,
                 **{k: source[k] for k in ("unidade", "cargo", "funcionario_id")}}
        sequence = self._calendar_seq = self._calendar_seq + 1

        def success(data):
            if sequence == self._calendar_seq:
                self.calendar.show(data)

        def failure(exc):
            if self._auth_error(exc) or sequence != self._calendar_seq:
                return
            self.calendar.clear("Não foi possível carregar este mês. " + friendly_error(exc))

        self.runner.submit(lambda api=self.api: api.calendar(query), success, failure, owner=self)

    # -- atualização entre clientes --------------------------------------------------
    def check_state(self, info: dict, automatic: bool = True):
        if self.loading:
            return
        if self.data is None or self.stale or info.get("hoje") != self.data["hoje"]:
            if info.get("hoje"):
                self.filters.set_today(date.fromisoformat(info["hoje"]))
            self.load(automatic=automatic)
        elif info.get("revisao") != self.data["revisao"]:
            self.load(automatic=automatic, filters=self.applied)

    def on_return(self):
        """Ao voltar ao módulo: consulta de novo só se algo mudou ou a última falhou."""
        if self.data is None or self.stale:
            self.load()
            return
        self.runner.submit(lambda api=self.api: api.revision_info(),
                           lambda info: self.check_state(info, automatic=False),
                           lambda exc: self._auth_error(exc) or self.mark_stale(exc), owner=self)

    def mark_stale(self, exc):
        if self.data is None:
            self.calendar.clear("Sem dados: a consulta falhou.")
            for table in self.tables.values():
                table.set_empty_text("Sem dados: a consulta falhou.")
            self.status.configure(
                text=f"▲ {friendly_error(exc)} Nenhum dado foi carregado; use Atualizar.",
                text_color=C["danger"])
            return
        self.stale = True
        if self.calendar.data is None:
            self.calendar.clear("Sem dados deste mês: a consulta falhou.")
        self.status.configure(
            text=f"▲ DADOS POSSIVELMENTE DESATUALIZADOS — obtidos em "
                 f"{self.updated_at:%d/%m/%Y às %H:%M:%S} ({self._period_text()}). "
                 f"{friendly_error(exc)}", text_color=C["danger"])

    # -- exibição --------------------------------------------------------------------
    def _period_text(self) -> str:
        period = self.data["periodo"]
        return f'período de {br(period["inicio"])} a {br(period["fim"])}'

    def _render_values(self):
        indicators = self.data["indicadores"] if self.data else {}
        for name, label in self.values.items():
            label.configure(text=str(indicators[name]) if name in indicators else "—")

    def _render(self):
        data = self.data
        self._render_values()
        self._sync_filters()
        period = data["periodo"]
        self.group_sections["atual"].set_subtitle(
            f'Hoje, {br(data["hoje"])} • não depende do período filtrado. '
            "Clique em um indicador para ver os registros.")
        self.group_sections["periodo"].set_subtitle(
            f'De {br(period["inicio"])} a {br(period["fim"])}.')
        narrowed = [text for text, key in (("unidade", "unidade"), ("cargo", "cargo"),
                                           ("funcionário", "funcionario_id"))
                    if self.applied[key]]
        started = data["indicadores"]["atestados_iniciados"]
        self.status.configure(
            text=f"Exibindo o {self._period_text()}"
                 + (f" • filtrado por {', '.join(narrowed)}" if narrowed else "")
                 + f" • {started} atestado(s) iniciado(s) no período"
                 + f" • atualizado às {self.updated_at:%H:%M:%S}", text_color=C["muted"])
        for key, (title, source, columns, note, empty) in LISTS.items():
            rows = data[source]
            table = self.tables[key]
            table.set_empty_text(empty)
            table.populate((r["_key"], [cell(r, c[0], c[2]) for c in columns]) for r in rows)
            total = data["indicadores"]["sem_anexos"] if key == "anexos" else len(rows)
            self.tab_buttons[key].configure(text=f"{title} ({total})")
            if key == "anexos" and total > len(rows):
                note = (f"Exibindo os {len(rows)} mais recentes de {total}. A relação completa "
                        "está no indicador e no relatório Documentos sem anexos.")
            self.notes[key].configure(text=note)
            self._sync_open(key)
        self.charts.show(data["graficos"], self._period_text())
        self.page.attach()

    # -- registros ------------------------------------------------------------------
    def _references(self, key) -> list:
        chosen = self.tables[key].tree.selection()
        if not chosen or not self.data:
            return []
        source = LISTS[key][1]
        return next((r["_registros"] for r in self.data[source] if r["_key"] == chosen[0]), [])

    def _sync_open(self, key):
        self.open_buttons[key].configure(state="normal" if self._references(key) else "disabled")

    def _double_click(self, event, key):
        tree = self.tables[key].tree
        iid = tree.identify_row(event.y)
        if iid and tree.identify_region(event.x, event.y) == "cell":
            tree.selection_set(iid)
            self.open_selected(key)
        return "break"

    def open_selected(self, key):
        open_record(self, self._references(key))

    def open_detail(self, key):
        """Lista exatamente os registros do número clicado, com os mesmos filtros."""
        if self.applied is None or self.data is None:
            return
        tile = self.tiles[key]
        if getattr(self, "_detail_loading", False):
            return
        self._detail_loading = True
        tile.configure(cursor="watch")
        query = {**self.applied, "indicador": key}
        revision = self.data["revisao"]

        def done():
            self._detail_loading = False
            tile.configure(cursor="hand2")

        def success(detail):
            done()
            self._show_detail(detail)
            if detail["revisao"] != revision:
                self.load()

        def failure(exc):
            done()
            if not self._auth_error(exc):
                self.mark_stale(exc)

        self.runner.submit(lambda api=self.api: api.indicator_detail(query), success, failure,
                           owner=self)

    def _show_detail(self, detail):
        columns = detail["colunas"]
        rows = [(r["_key"], [cell(r, c[0], c[2]) for c in columns], r["_registros"])
                for r in detail["linhas"]]
        unit = "dia(s)" if detail["indicador"] == "dias" else "registro(s)"
        period = detail["periodo"]
        summary = f'Total: {detail["total"]} {unit}'
        if detail["indicador"] not in ("funcionarios_ativos", "afastados_hoje", "retornos",
                                       "cats_pendentes", "sem_anexos"):
            summary += f' • período de {br(period["inicio"])} a {br(period["fim"])}'
        self.detail_dialog = ListDialog(
            self, detail["titulo"], table_columns(columns), rows,
            table_id="det_" + detail["indicador"], note=detail["nota"], summary=summary)

    # -- integração com a janela principal ------------------------------------------
    def export_drafts(self) -> dict:
        return {}

    def has_unsaved(self) -> bool:
        return False

    def _auth_error(self, exc) -> bool:
        if isinstance(exc, (SessionExpiredError, PinChangeRequiredError)):
            if self.on_auth_error:
                self.on_auth_error(exc)
            return True
        return False
