"""Módulo Relatórios 2.0: filtros pertinentes, conferência em tabela e exportação.

O resultado vale para os filtros com que foi gerado: se eles mudam, a exportação fica
bloqueada até gerar de novo. Se os dados mudam no servidor, a exportação confere o conteúdo
e é recusada quando o arquivo sairia diferente do que está na tela.
"""
from __future__ import annotations

import os
import threading
import tkinter as tk
from datetime import date, datetime
from pathlib import Path
from tkinter import filedialog
from uuid import uuid4

import customtkinter as ctk

from app.client.errors import ApiError, PinChangeRequiredError, SessionExpiredError
from app.client.opener import OpenFailed, open_path
from app.services.afastamento import CAT_SITUACAO, MOTIVOS, TIPOS
from app.services.relatorio_modelos import REPORTS, columns, format_value
from app.theme import COLORS as C, FONTS
from app.views import dialogs
from app.views.account_v2 import friendly_error
from app.views.filters import ALL
from app.views.form_fields import FullClickComboBox
from app.views.gestao_common import (CONTROL, ManagementFilters, open_record, present,
                                     restore_grab)
from app.views.native_widgets import Frame, Label, font_spec, pixels
from app.views.page import (FIELD_GAP, LABEL_GAP, SECTION_GAP, Flow, MetricGrid, ScrollPage,
                            Section, roomy, wrap)
from app.views.ui import ActionButton, SmartTable
from app.services import operational_time

PAGE = 100
EXTRA = (  # filtro, rótulo, {texto: valor}
    ("tipo", "Tipo de documento", {label: key for key, label in TIPOS.items()}),
    ("motivo", "Motivo registrado", {label: key for key, label in MOTIVOS.items()}),
    ("cat", "Situação da CAT", {label: key for key, label in CAT_SITUACAO.items()}),
    ("anexos", "Anexos", {"Com anexos": "com", "Sem anexos": "sem"}),
)
TITLES = {model["rotulo"]: key for key, model in REPORTS.items()}
INITIAL = "Escolha o relatório e os filtros e clique em Gerar relatório."
FORMATS = {"xlsx": ("Excel (.xlsx)", [("Planilha Excel", "*.xlsx")]),
           "pdf": ("PDF (.pdf)", [("Documento PDF", "*.pdf")])}


class ReportsView(Frame):
    def __init__(self, master, api, runner, *, on_auth_error=None, on_open_record=None):
        super().__init__(master, fg_color=C["background"])
        self.api, self.runner = api, runner
        self.on_auth_error, self.on_open_record = on_auth_error, on_open_record
        self.editor = self
        self.kind = "detalhado"
        self.result: dict | None = None
        self.query: dict | None = None  # filtros do resultado exibido
        self.outdated = False  # o servidor recusou a exportação
        self.changed = False  # outra pessoa gravou algo depois da geração
        self.failure = ""
        self.generating = False
        self.page = 0
        self.tables: dict = {}
        self.export_dialog = None
        self._sequence = 0
        self._options_loaded = False
        self.grid_columnconfigure(0, weight=1)
        self.grid_rowconfigure(0, weight=1)
        self.page_view = ScrollPage(self)
        self.page_view.grid(row=0, column=0, sticky="nsew")
        body = self.page_view.body
        gap, field, small = (pixels(self, SECTION_GAP), pixels(self, FIELD_GAP),
                             pixels(self, LABEL_GAP))

        config = self.config_section = Section(body, "Configuração do relatório",
                                               collapsible=True, on_toggle=self.sync)
        config.toggle_texts = ("Recolher configuração ▲", "Editar filtros ▼")
        config.set_expanded(True)
        config.grid(row=0, column=0, sticky="ew")
        kind_box = Frame(config.body)
        kind_box.grid(row=0, column=0, sticky="w")
        Label(kind_box, text="Tipo de relatório", text_color=C["muted"]).pack(
            anchor="w", pady=(0, small))
        self.kind_combo = FullClickComboBox(kind_box, values=list(TITLES), state="readonly",
                                            width=360, height=CONTROL, command=self.choose)
        self.kind_combo.set(REPORTS[self.kind]["rotulo"])
        self.kind_combo.pack(anchor="w")
        self._separator(config.body, 1)

        actions = Frame(config.body)
        self.filters = ManagementFilters(self, self.filters_changed, master=config.body,
                                         actions=actions)
        self.filters.grid(row=2, column=0, sticky="ew")
        for button_field in (self.filters.start, self.filters.end):
            button_field.bind("<KeyRelease>", lambda _: self.sync(), add="+")

        self.advanced = Section(config.body, "Filtros avançados", collapsible=True,
                                expanded=False, flat=True)
        self.advanced.toggle_texts = ("Ocultar ▲", "Mostrar ▼")
        self.advanced.set_expanded(False)
        self.advanced.grid(row=3, column=0, sticky="ew", pady=(gap, 0))
        self.extra_row = Flow(self.advanced.body, 230, max_columns=4)
        self.extra_row.grid(row=0, column=0, sticky="ew")
        self.extra, self.extra_boxes = {}, {}
        for key, label, choices in EXTRA:
            box = self.extra_boxes[key] = Frame(self.extra_row)
            Label(box, text=label, text_color=C["muted"]).pack(anchor="w", pady=(0, small))
            combo = FullClickComboBox(box, values=[ALL, *choices], state="readonly", width=120,
                                      height=CONTROL, command=lambda _: self.filters_changed())
            combo.set(ALL)
            combo.pack(fill="x")
            self.extra[key] = combo

        self._separator(config.body, 4)
        actions.grid(row=5, column=0, sticky="ew")
        self.generate_button = ActionButton(actions, "Gerar relatório", self.generate,
                                            icon="reports")
        clear = self.filters.restore_button
        clear.configure(text="Limpar filtros", command=self.clear_filters)
        clear.pack_forget()
        self.generate_button.pack(side="right")
        clear.pack(side="right", padx=(0, field))
        roomy(self.generate_button)

        self.status = wrap(Label(body, text="", text_color=C["muted"], justify="left",
                                 anchor="w"))
        self.status.grid(row=1, column=0, sticky="ew", pady=(field, 0))

        self.summary_section = Section(body, "Resumo dos resultados")
        self.summary_section.grid(row=2, column=0, sticky="ew", pady=(gap, 0))
        self.summary = MetricGrid(self.summary_section.body)
        self.summary.grid(row=0, column=0, sticky="ew")

        results = self.results_section = Section(body, "Registros encontrados", subtitle=" ")
        results.grid(row=3, column=0, sticky="ew", pady=(gap, 0))
        self.columns_button = ActionButton(results.tools, "Colunas",
                                           lambda: self.table_view.open_columns(),
                                           kind="neutral", icon="columns")
        self.columns_button.pack(side="left", padx=(field, field))
        self.export_button = ActionButton(results.tools, "Exportar...", self.open_export,
                                          kind="edit", icon="save", state="disabled")
        self.export_button.pack(side="left")
        roomy(self.columns_button, self.export_button)
        self.holder = Frame(results.body)
        self.holder.grid(row=0, column=0, sticky="ew")
        self.holder.grid_columnconfigure(0, weight=1)
        self.caution = wrap(Label(results.body, text="", text_color=C["text"], justify="left",
                                  anchor="w", font=FONTS["small"]))
        self.caution.grid(row=1, column=0, sticky="ew", pady=(field, 0))
        foot = Frame(results.body)
        foot.grid(row=2, column=0, sticky="ew", pady=(field, 0))
        self.open_button = ActionButton(foot, "Abrir registro", self.open_selected, kind="edit",
                                        icon="search", state="disabled")
        self.open_button.pack(side="left")
        self.next_button = ActionButton(foot, "Próxima ▶", lambda: self.turn(1), kind="neutral",
                                        state="disabled")
        self.next_button.pack(side="right")
        self.page_label = Label(foot, text="", text_color=C["muted"])
        self.page_label.pack(side="right", padx=field)
        self.previous_button = ActionButton(foot, "◀ Anterior", lambda: self.turn(-1),
                                            kind="neutral", state="disabled")
        self.previous_button.pack(side="right")
        roomy(self.open_button, self.next_button, self.previous_button)

        self.criteria = Section(body, "Critérios de cálculo deste relatório", collapsible=True,
                                expanded=False)
        self.criteria.grid(row=4, column=0, sticky="ew", pady=(gap, gap))
        self.notes = wrap(Label(self.criteria.body, text="", text_color=C["text"],
                                justify="left", anchor="w"))
        self.notes.grid(row=0, column=0, sticky="ew")
        self.table_view = None
        self._show_kind()
        self.page_view.attach()
        self.load_options()

    def _separator(self, master, row):
        Frame(master, fg_color=C["border"], height=1).grid(
            row=row, column=0, sticky="ew", pady=pixels(self, 16))

    def _sync_sections(self):
        """Seções de resultado só existem com resultado; configuração recolhida o resume."""
        result = self.result
        for section in (self.summary_section, self.results_section, self.criteria):
            if result is None:
                section.grid_remove()
            else:
                section.grid()
        config = self.config_section
        if result is None and not config.expanded:
            config.set_expanded(True)
        config.toggle_button.configure(state="normal" if result else "disabled")

        applicable = REPORTS[self.kind]["filtros"]
        active = [f"{label}: {self.extra[key].get()}" for key, label, _choices in EXTRA
                  if key in applicable and self.extra[key].get() != ALL]
        title = "Filtros avançados"
        if active:
            title += f" ({len(active)} ativo{'s' if len(active) > 1 else ''})"
        self.advanced.title_label.configure(text=title)
        self.advanced.set_subtitle(" • ".join(active) if active
                                   else "Nenhum filtro avançado ativo.")

        if result is None:
            config.set_summary("")
            return
        stale = self.is_stale()
        state = ("▲ Resultado desatualizado" if stale or self.changed or self.failure
                 else "Resultado atualizado")
        config.set_summary(
            f'{result["titulo"]} • {result["periodo_texto"]}\n'
            f'{"; ".join(result["filtros_texto"])}\n{state}'
            + ("\n▲ Os filtros foram alterados e ainda não aplicados." if stale else ""))
        count = len(result["linhas"])
        self.results_section.set_subtitle(
            f'{count} linha(s) • {result["periodo_texto"]} • {state}')

    # -- filtros ---------------------------------------------------------------
    def load_options(self):
        def success(options):
            self._options_loaded = True
            self.filters.set_options(options)
            self.sync()

        def failure(exc):
            if not self._auth_error(exc):
                self.failure = "Não foi possível carregar unidades e cargos. " + friendly_error(exc)
                self.sync()

        self.runner.submit(lambda api=self.api: api.management_options(), success, failure,
                           owner=self)

    def choose(self, _value=None):
        kind = TITLES[self.kind_combo.get()]
        if kind == self.kind:
            return
        self.kind = kind
        self._sequence += 1  # resposta do tipo anterior é ignorada
        self.generating = False
        self.generate_button.loading(None)
        self.result = self.query = None
        self.failure = ""
        self.page = 0
        self._show_kind()

    def _show_kind(self):
        applicable = REPORTS[self.kind]["filtros"]
        boxes = []
        for key, box in self.extra_boxes.items():
            if key in applicable:
                boxes.append(box)  # sem lacunas entre os filtros pertinentes
            else:
                self.extra[key].set(ALL)
        self.extra_row.set_items(boxes)
        if self.table_view is not None:
            self.table_view.grid_remove()
        table = self.tables.get(self.kind)
        if table is None:
            definition = [(k, title, width, weight)
                          for k, title, _f, width, weight in columns(self.kind)]
            table = self.tables[self.kind] = SmartTable(
                self.holder, definition, height=8, table_id="rel_" + self.kind, empty=INITIAL,
                columns_button=False)
            table.tree.bind("<<TreeviewSelect>>", lambda _: self._sync_open(), add="+")
            table.tree.bind("<Return>", lambda _: self.open_selected() or "break", add="+")
            table.tree.bind("<Double-1>", self._double_click, add="+")
        self.table_view = table
        table.grid(row=0, column=0, sticky="nsew")
        self.render()
        self.page_view.attach()

    def current_query(self) -> dict:
        data = {"relatorio": self.kind, **self.filters.values()}
        applicable = REPORTS[self.kind]["filtros"]
        for key, _label, choices in EXTRA:
            if key in applicable:
                data[key] = choices.get(self.extra[key].get(), "")
        return data

    def filters_changed(self):
        self.failure = ""
        self.sync()

    def clear_filters(self):
        for combo in self.extra.values():
            combo.set(ALL)
        self.filters.restore(notify=False)
        self.filters_changed()

    def is_stale(self) -> bool:
        if self.result is None:
            return False
        try:
            return self.outdated or self.current_query() != self.query
        except ValueError:
            return True

    # -- geração ---------------------------------------------------------------
    def generate(self):
        if self.generating:
            return
        try:
            query = self.current_query()
            if self.kind == "historico" and query["funcionario_id"] is None:
                raise ValueError("Selecione o funcionário do histórico.")
        except ValueError as exc:
            self.failure = str(exc)
            self.sync()
            return
        self.generating, self.failure = True, ""
        self._sequence += 1
        sequence = self._sequence
        self.generate_button.loading("Gerando...")
        self.sync()

        def success(result):
            if sequence != self._sequence:
                return
            self._finished()
            self.result, self.query = result, query
            self.outdated = self.changed = False
            self.page = 0
            self.render()

        def failure(exc):
            if sequence != self._sequence:
                return
            self._finished()
            if not self._auth_error(exc):
                self.failure = friendly_error(exc)
                self.sync()

        self.runner.submit(lambda api=self.api: api.report(query), success, failure, owner=self)

    def _finished(self):
        self.generating = False
        self.generate_button.loading(None)

    # -- exibição --------------------------------------------------------------
    def render(self):
        table, result = self.table_view, self.result
        rows = result["linhas"] if result else []
        pages = max(1, (len(rows) + PAGE - 1) // PAGE)
        self.page = min(self.page, pages - 1)
        start = self.page * PAGE
        table.set_empty_text("Nenhum registro para os filtros escolhidos." if result else INITIAL)
        definition = columns(self.kind)
        table.populate((row["_key"], [format_value(f, row.get(k))
                                      for k, _t, f, _w, _p in definition])
                       for row in rows[start:start + PAGE])
        table.tree.yview_moveto(0)
        # altura pelo total (não pela página): o rodapé não muda de lugar ao paginar
        table.tree.configure(height=max(6, min(15, len(rows))))
        self.summary.show(result["resumo"] if result else [])
        notes = result["notas"] if result else []
        self.notes.configure(text="\n".join("• " + n for n in notes))
        caution = [n for n in notes if "não são aditivos" in n or "não os some" in n]
        self.caution.configure(text="▲ " + " ".join(caution) if caution else "")
        if caution:
            self.caution.grid()
        else:
            self.caution.grid_remove()
        self.page_label.configure(
            text=f"{len(rows)} linha(s) • página {self.page + 1} de {pages}" if result else "")
        self.previous_button.configure(state="normal" if self.page > 0 else "disabled")
        self.next_button.configure(state="normal" if self.page < pages - 1 else "disabled")
        self.sync()
        self.page_view.attach()

    def turn(self, step):
        self.page = max(0, self.page + step)
        self.render()

    def sync(self):
        """Estado dos botões e da linha de situação."""
        stale = self.is_stale()
        history_missing = self.kind == "historico" and self.filters.employee_id is None
        if not self.generating:
            self.generate_button.configure(state="disabled" if history_missing else "normal")
        exportable = bool(self.result and self.result["linhas"]) and not stale \
            and not self.generating
        self.export_button.configure(state="normal" if exportable else "disabled")
        danger = True
        if self.generating:
            text, danger = "Gerando relatório...", False
        elif self.failure:
            text = "▲ " + self.failure
            if self.result:
                text += " O resultado abaixo é o da geração anterior."
        elif self.outdated:
            text = ("▲ DESATUALIZADO — os dados mudaram no servidor. Gere o relatório novamente "
                    "antes de exportar.")
        elif stale:
            text = ("▲ DESATUALIZADO — os filtros mudaram depois da geração. Clique em Gerar "
                    "relatório; a exportação fica bloqueada até lá.")
        elif self.result:
            text = f'Relatório gerado em {self.result["gerado_em"]}.'
            danger = False
            if self.changed:
                text += ("\n▲ Houve alterações no servidor depois da geração. Gere novamente para "
                         "conferir os dados atuais.")
                danger = True
        elif history_missing:
            text, danger = "Selecione o funcionário para gerar o histórico.", False
        else:
            text, danger = INITIAL, False
        self.status.configure(text=text, text_color=C["danger"] if danger else C["muted"])
        self._sync_sections()
        self._sync_open()

    # -- registros -----------------------------------------------------------------
    def _references(self) -> list:
        chosen = self.table_view.tree.selection() if self.table_view else ()
        if not chosen or not self.result:
            return []
        return next((r["_registros"] for r in self.result["linhas"] if r["_key"] == chosen[0]), [])

    def _sync_open(self):
        self.open_button.configure(state="normal" if self._references() else "disabled")

    def _double_click(self, event):
        tree = self.table_view.tree
        iid = tree.identify_row(event.y)
        if iid and tree.identify_region(event.x, event.y) == "cell":
            tree.selection_set(iid)
            self.open_selected()
        return "break"

    def open_selected(self):
        open_record(self, self._references())

    # -- exportação -----------------------------------------------------------------
    def open_export(self):
        if self.result is None or self.is_stale() or not self.result["linhas"]:
            return
        if self.export_dialog is not None and self.export_dialog.winfo_exists():
            self.export_dialog.lift()
            return
        self.export_dialog = ExportDialog(self)

    def server_refused(self):
        self.outdated = True
        self.sync()

    # -- integração com a janela principal ------------------------------------------
    def check_state(self, info: dict):
        if info.get("hoje"):
            self.filters.set_today(date.fromisoformat(info["hoje"]))
        if self.result and info.get("revisao") != self.result["revisao"]:
            self.changed = True
        if not self.generating:
            self.page_view.keep(self.results_section, self.sync)

    def mark_stale(self, exc):
        if self.result:
            self.changed = False
            self.status.configure(
                text="▲ Sem comunicação com o servidor: o resultado abaixo pode estar "
                     "desatualizado. " + friendly_error(exc), text_color=C["danger"])

    def on_return(self):
        if not self._options_loaded:
            self.failure = ""
            self.load_options()
            return
        self.load_options()
        self.runner.submit(lambda api=self.api: api.revision_info(), self.check_state,
                           lambda exc: self._auth_error(exc) or self.mark_stale(exc), owner=self)

    def refresh(self):
        self.on_return()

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


class ExportDialog(ctk.CTkToplevel):
    """Formato, colunas e CPF. Só diz "salvo" depois de o arquivo existir no computador."""

    def __init__(self, view: ReportsView):
        super().__init__(view, fg_color=C["background"])
        self.view = view
        self.previous_grab = self.grab_current()
        self.title("Gaúcha | Exportar relatório")
        self.resizable(False, False)
        self.transient(view.winfo_toplevel())
        self.protocol("WM_DELETE_WINDOW", self.cancel)
        self.bind("<Escape>", lambda _: self.cancel())
        self.cancelled = threading.Event()
        self.lock = threading.Lock()
        self.saved = ""
        self.busy = False
        self.query = dict(view.query)
        self.signature = view.result["assinatura"]
        self.visible = view.table_view.visible_columns()

        body = Frame(self)
        body.pack(fill="both", expand=True, padx=16, pady=12)
        Label(body, text="Exportar relatório", font=FONTS["heading"]).pack(anchor="w")
        Label(body, text=f'{view.result["titulo"]} • {len(view.result["linhas"])} linha(s), '
                         "todas as páginas", text_color=C["muted"]).pack(anchor="w", pady=(0, 8))
        self.format = tk.StringVar(self, "xlsx")
        self.columns_choice = tk.StringVar(self, "padrao")
        self.cpf = tk.BooleanVar(self, False)
        self.options = []
        self._group(body, "Formato", self.format,
                    [(key, text) for key, (text, _types) in FORMATS.items()])
        self._group(body, "Colunas", self.columns_choice,
                    [("padrao", "Colunas padrão do relatório"),
                     ("visiveis", "Colunas visíveis na tela, na ordem atual")])
        self.cpf_check = None
        if REPORTS[self.query["relatorio"]]["cpf"]:
            self.cpf_check = tk.Checkbutton(
                body, text="Incluir CPF (dado pessoal: somente se necessário)",
                variable=self.cpf, **self._style())
            self.cpf_check.pack(anchor="w", pady=(0, 6))
            self.options.append(self.cpf_check)
        Label(body, text="O arquivo será gravado neste computador, no local que você escolher, e "
                         "deixa de ser controlado pelo sistema. CID, observações e anexos não são "
                         "exportados.", wraplength=420, justify="left",
              text_color=C["muted"]).pack(anchor="w")
        self.message = Label(body, text="", wraplength=420, justify="left")
        self.message.pack(anchor="w", pady=(6, 0))
        actions = Frame(body)
        actions.pack(fill="x", pady=(8, 0))
        self.export_button = ActionButton(actions, "Escolher local e exportar", self.export,
                                          icon="save")
        self.export_button.pack(side="left")
        self.open_button = ActionButton(actions, "Abrir arquivo", self.open_saved, kind="edit",
                                        icon="book")
        self.open_button.pack(side="left", padx=(8, 0))
        self.cancel_button = ActionButton(actions, "Cancelar", self.cancel, kind="cancel",
                                          icon="cancel")
        self.cancel_button.pack(side="right", padx=(16, 0))
        self.update_idletasks()
        present(self, view, self.winfo_reqwidth(), self.winfo_reqheight() + 40)
        self.open_button.pack_forget()  # medido acima; só aparece com um arquivo salvo
        self.export_button.focus_set()

    def _style(self) -> dict:
        return dict(bg=C["background"], fg=C["text"], activebackground=C["background"],
                    selectcolor=C["surface"], anchor="w", highlightthickness=1,
                    highlightbackground=C["background"], highlightcolor=C["focus"],
                    font=font_spec(self, FONTS["body"]))

    def _group(self, parent, title, variable, choices):
        Label(parent, text=title, font=FONTS["body_bold"]).pack(anchor="w")
        for value, text in choices:
            button = tk.Radiobutton(parent, text=text, value=value, variable=variable,
                                    **self._style())
            button.pack(anchor="w")
            self.options.append(button)
        Frame(parent, height=6).pack()

    def _busy(self, busy):
        self.busy = busy
        for widget in self.options:
            widget.configure(state="disabled" if busy else "normal")
        self.export_button.loading("Exportando..." if busy else None)

    def _say(self, text, danger=False):
        self.message.configure(text=text, text_color=C["danger"] if danger else C["primary"])

    def ask_path(self, extension, types) -> str:
        name = (f'relatorio_{self.query["relatorio"]}_{self.query["inicio"]}_a_'
                f'{self.query["fim"]}.{extension}')
        return filedialog.asksaveasfilename(
            parent=self, title="Salvar relatório", initialfile=name,
            defaultextension="." + extension, filetypes=types)

    def export(self):
        if self.busy:
            return
        if self.view.is_stale():
            self._say("O relatório mudou. Feche e gere novamente.", danger=True)
            return
        extension = self.format.get()
        path = self.ask_path(extension, FORMATS[extension][1])
        if not path or not self.winfo_exists():
            return
        data = {**self.query, "formato": extension, "assinatura": self.signature,
                "incluir_cpf": bool(self.cpf.get()) and self.cpf_check is not None,
                "colunas": self.visible if self.columns_choice.get() == "visiveis" else None}
        target = Path(path)
        cancelled, lock = threading.Event(), self.lock
        self.cancelled = cancelled
        self.saved = ""
        self.open_button.pack_forget()
        self._busy(True)
        self._say("Gerando o arquivo no servidor...")

        def operation(api=self.view.api):
            content = api.export_report(data)
            with lock:
                if cancelled.is_set():
                    return ""
                temporary = target.with_name(f".{uuid4().hex}.parcial")
                try:
                    temporary.write_bytes(content)
                    os.replace(temporary, target)
                finally:
                    temporary.unlink(missing_ok=True)
                self.saved = str(target)
            return str(target)

        def success(saved):
            if cancelled.is_set() or not saved:
                return
            self._busy(False)
            self._say(f"Arquivo salvo em {saved} às {operational_time.now():%H:%M}.")
            self.export_button.configure(text="Exportar outro arquivo")
            self.cancel_button.configure(text="Fechar")
            self.open_button.pack(side="left", padx=(8, 0))

        def failure(exc):
            if cancelled.is_set():
                return
            self._busy(False)
            if self.view._auth_error(exc):
                return
            if isinstance(exc, ApiError) and exc.code == "relatorio_desatualizado":
                self.view.server_refused()
                self._say(exc.message + " Nenhum arquivo foi gravado.", danger=True)
                self.export_button.configure(state="disabled")
            elif isinstance(exc, OSError):
                self._say(f"Não foi possível salvar o arquivo ({exc.strerror or 'erro de escrita'})."
                          " Escolha outra pasta ou feche o arquivo, se estiver aberto.",
                          danger=True)
            else:
                self._say(friendly_error(exc) + " Nenhum arquivo foi gravado.", danger=True)

        self.view.runner.submit(operation, success, failure, owner=self.view)

    def open_saved(self):
        path = self.saved
        if not path or self.busy:
            return

        def success(_result):
            self._say(f"Arquivo salvo em {path} e aberto no aplicativo padrão.")

        def failure(exc):
            reason = str(exc) if isinstance(exc, OpenFailed) else "Não foi possível abrir."
            self._say(f"{reason} O arquivo continua salvo em {path}.", danger=True)

        self.view.runner.submit(lambda: open_path(path), success, failure, owner=self)

    def cancel(self):
        with self.lock:
            self.cancelled.set()
        if self.busy and not self.saved:
            self.view.failure = ""
            self.view.status.configure(text="Exportação cancelada; nenhum arquivo foi gravado.",
                                       text_color=C["muted"])
        self.destroy()

    def destroy(self):
        self.cancelled.set()  # logout ou fechamento: resposta atrasada não grava arquivo
        restore_grab(self, super().destroy)
