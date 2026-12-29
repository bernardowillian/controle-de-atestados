"""Base das telas de atestados e CAT: lista, formulário em modal, rascunhos e conflitos.

Rascunhos ficam somente em memória. Toda operação passa pela API. "Salvar" conduz o fluxo
completo: primeiro o registro, depois as remoções e os envios de documentos, um a um.
"""
from __future__ import annotations

import threading
from uuid import uuid4

from app.client.errors import (ApiError, PinChangeRequiredError, ServerUnavailableError,
                               SessionExpiredError, TransferCancelled)
from app.client.intents import unknown_outcome
from app.services.text_rules import search_key
from app.theme import COLORS as C, FONTS
from app.views import dialogs
from app.views.account_v2 import friendly_error
from app.views.attachments_v2 import FAILED, PENDING, SENDING, UNKNOWN, AttachmentsPanel
from app.views.filters import FilterBar
from app.views.form_fields import required_hint
from app.views.native_widgets import Frame, Label
from app.views.ui import ActionButton, FormModal, SmartTable, entry

CONFLICT_TEXT = ("Outra pessoa alterou este registro. Nada foi gravado e seus dados digitados foram "
                 "mantidos. Clique em Carregar versão atual para conferir e refazer a alteração.")
# Símbolo e palavra: a cor nunca é o único identificador.
CAT_MARKS = {"nao_vinculada": "○ Não vinculada", "pendente": "▲ Pendente", "emitida": "● Emitida"}
CAT_BADGES = {"cat": {CAT_MARKS["nao_vinculada"]: (C["heading"], C["text"]),
                      CAT_MARKS["pendente"]: (C["accent"], C["text"]),
                      CAT_MARKS["emitida"]: (C["primary"], "#FFFFFF")}}
NO_ATTACHMENTS = ((), ())


class DocumentView(Frame):
    """Subclasses definem os textos, as colunas e os campos do formulário."""

    resource = title = new_label = heading_new = heading_edit = description = search_hint = ""
    columns: list = []
    filter_labels: list = []
    form_width = 1200
    badges: dict = {}

    def __init__(self, master, api, runner, intents, *, on_auth_error=None):
        super().__init__(master, fg_color=C["background"])
        self.api, self.runner, self.intents = api, runner, intents
        self.on_auth_error = on_auth_error
        self.rows: list[dict] = []
        self.lookups: dict = {}
        self.revision = None
        self.loading = False
        self.busy = False
        self.fetching = False
        self.form = None
        self.selected = None
        self.version = None
        self.baseline = None
        self.unknown = False
        self.drafts: dict = {}
        self.panel = None
        self.cancel_event = None
        self._tick_job = None
        self._reload_requested = False
        self._after_load: list = []
        self.grid_columnconfigure(0, weight=1)
        self.grid_rowconfigure(3, weight=1)

        Label(self, text=self.description, text_color=C["muted"]).grid(
            row=0, column=0, sticky="w", pady=(0, 8))
        bar = Frame(self)
        bar.grid(row=1, column=0, sticky="ew", pady=(0, 8))
        self.new_record_button = ActionButton(bar, self.new_label, self.open_new, icon="new")
        self.new_record_button.pack(side="left", padx=(0, 8))
        self.edit_button = ActionButton(bar, "Editar selecionado", self.select, kind="edit",
                                        icon="edit", state="disabled")
        self.edit_button.pack(side="left", padx=(0, 8))
        self.resume_button = ActionButton(bar, "Retomar formulário", self.resume, kind="aux",
                                          icon="resume", state="disabled")
        self.resume_button.pack(side="left")
        self.refresh_button = ActionButton(bar, "Atualizar lista", self.refresh, kind="aux",
                                           icon="refresh")
        self.refresh_button.pack(side="right")

        panel = Frame(self)
        panel.grid(row=2, column=0, sticky="ew", pady=(0, 8))
        panel.grid_columnconfigure(0, weight=1)
        self.search = entry(panel, placeholder_text=self.search_hint)
        self.search.grid(row=0, column=0, sticky="ew", pady=(0, 4))
        self.filters = FilterBar(panel, self.filter_labels, self.render_rows, inline=True)
        # Todos os filtros em uma linha: sobra altura para a tabela.
        for index, field in enumerate(self.filters.fields.values()):
            field.master.grid(row=0, column=index, sticky="ew", padx=(0, 6))
            self.filters.grid_columnconfigure(index, weight=1)
        self.filters.reset_button.grid(row=0, column=len(self.filter_labels), sticky="sw")
        self.filters.grid(row=1, column=0, sticky="ew")
        self.search.bind("<KeyRelease>", lambda _: self.render_rows())

        self.table_view = SmartTable(self, self.columns, table_id=self.resource, badges=self.badges)
        self.table_view.grid(row=3, column=0, sticky="nsew")
        self.table = self.table_view.tree
        self.status = Label(self, text="", text_color=C["muted"], wraplength=900, justify="left")
        self.status.grid(row=4, column=0, sticky="w", pady=(6, 0))

        self.editor = FormModal(self, self.title, self.form_width, on_close=self.close_editor)
        self.editor.on_state = self.sync_actions
        self.table.bind("<<TreeviewSelect>>", self.sync_actions)
        self.table.bind("<Double-1>", self._double_click)
        self.table.bind("<Return>", lambda _: self.select() or "break")
        self.refresh()

    # -- ganchos das subclasses ---------------------------------------------
    def load_data(self, api) -> dict:
        """Executado fora da thread do Tk: {"main": lista, ...consultas auxiliares}."""
        return {"main": api.list_documents(self.resource)}

    def apply_lookups(self):
        """Opções de filtros e do formulário após cada carga."""

    def row_values(self, row) -> tuple:
        raise NotImplementedError

    def row_matches(self, row, matches) -> bool:
        raise NotImplementedError

    def search_text(self, row, values) -> str:
        return " ".join(str(v) for v in values) + " " + row.get("cpf", "")

    def build_form(self, form):
        raise NotImplementedError

    def blank_values(self) -> dict:
        raise NotImplementedError

    def record_values(self, record) -> dict:
        raise NotImplementedError

    def typed(self) -> dict:
        raise NotImplementedError

    def fill(self, values: dict):
        raise NotImplementedError

    def payload(self) -> dict:
        """Valida o formulário e devolve o corpo da requisição; ValueError explica."""
        raise NotImplementedError

    def form_widgets(self) -> list:
        return []

    def show_details(self, record):
        """Informações que vêm de registros vinculados (CAT, atestado de origem)."""

    def removal_warning(self) -> str:
        """Texto quando o documento também é visto por outro registro."""
        return ""

    # -- lista ---------------------------------------------------------------
    def sync_actions(self, _event=None):
        self.edit_button.configure(state="normal" if self.table.selection() else "disabled")
        count = len(self.drafts) + int(self.has_draft_in_form() and self.selected not in self.drafts)
        self.resume_button.configure(
            state="normal" if count else "disabled",
            text=f"Retomar formulário ({count})" if count > 1 else "Retomar formulário")

    def _double_click(self, event):
        key = self.table.identify_row(event.y)
        if key and self.table.identify_region(event.x, event.y) == "cell":
            self.table.selection_set(key)
            self.select()
        return "break"

    def refresh(self, then=None):
        if then is not None:
            self._after_load.append(then)
        if self.loading:
            self._reload_requested = True
            return
        self.loading = True
        self.refresh_button.loading("Carregando...")
        self.status.configure(text="Carregando...", text_color=C["muted"])
        load = self.load_data
        self.runner.submit(lambda api=self.api: load(api), self._loaded, self._load_failed,
                           owner=self)

    def _loaded(self, data):
        self.loading = False
        if self._reload_requested:
            self._reload_requested = False
            self.refresh()
            return
        self.refresh_button.loading(None)
        self.rows = data["main"]["itens"]
        self.revision = min(p["revisao"] for p in data.values() if "revisao" in p)
        self.lookups = data
        self.apply_lookups()
        self.render_rows()
        self._run_after_load()

    def _run_after_load(self):
        callbacks, self._after_load = self._after_load, []
        for callback in callbacks:
            callback()

    def _load_failed(self, exc):
        self.loading = False
        self._reload_requested = False
        self.refresh_button.loading(None)
        if self._auth_error(exc):
            return
        self.status.configure(text=friendly_error(exc), text_color=C["danger"])
        self._run_after_load()

    def check_revision(self, value):
        if self.revision is not None and value != self.revision and not self.loading:
            self.refresh()

    def render_rows(self):
        matches = self.filters.matcher()
        query = search_key(self.search.get())
        shown = []
        for row in self.rows:
            if not self.row_matches(row, matches):
                continue
            values = self.row_values(row)
            if query and query not in search_key(self.search_text(row, values)):
                continue
            shown.append((row["id"], values))
        self.table_view.populate(shown)
        self.sync_actions()
        self.sync_save()
        self.status.configure(
            text=f"{len(shown)} registro(s) • Selecione uma linha e clique em Editar selecionado, "
                 "ou dê duplo clique.", text_color=C["muted"])

    def row(self, record_id):
        return next((r for r in self.rows if r["id"] == record_id), None)

    # -- formulário -----------------------------------------------------------
    def ensure_form(self):
        if self.form is not None:
            return False
        form = self.form = Frame(self.editor.body, fg_color=C["surface"], border_width=1,
                                 border_color=C["border"])
        form.grid(row=0, column=0, sticky="ew")
        form.grid_columnconfigure(0, weight=1, uniform="coluna")
        form.grid_columnconfigure(1, weight=1, uniform="coluna")
        self.heading = Label(form, text=self.heading_new, font=FONTS["heading"])
        self.heading.grid(row=0, column=0, sticky="w", padx=14, pady=(6, 2))
        required_hint(form).grid(row=0, column=1, sticky="e", padx=14)
        self.left, self.right = Frame(form), Frame(form)
        self.left.grid(row=1, column=0, sticky="new", padx=(14, 8))
        self.right.grid(row=1, column=1, sticky="new", padx=(8, 14))
        self.build_form(form)
        self.form_status = Label(form, text="", wraplength=self.form_width - 80, justify="left")
        self.save_hint = Label(form, text="", text_color=C["muted"], justify="left",
                               wraplength=self.form_width - 80)
        self.reload_button = ActionButton(form, "Carregar versão atual", self.reload_current,
                                          kind="aux", icon="refresh")
        footer = self.editor.footer
        self.save_button = ActionButton(footer, "Salvar", self.save, icon="save")
        self.save_button.pack(side="left", padx=(0, 8))
        self.new_button = ActionButton(footer, "Limpar progresso", self.clear_progress,
                                       kind="neutral", icon="clear_filter")
        self.new_button.pack(side="left", padx=(0, 8))
        self.delete_button = None
        if self.resource == "atestados":  # a CAT não tem exclusão, como na versão estável
            self.delete_button = ActionButton(footer, "Excluir", self.delete_selected,
                                              kind="danger", icon="delete", state="disabled")
            self.delete_button.pack(side="left")
        ActionButton(footer, "Voltar à lista", self.close_editor, kind="neutral",
                     icon="back").pack(side="right", padx=(8, 0))
        self.clear()
        return True

    def section(self, column, title):
        """Grupo compacto: título discreto, divisória e grade rótulo/campo."""
        box = Frame(column)
        box.pack(fill="x", pady=(0, 6))
        Label(box, text=title, font=FONTS["body_bold"], text_color=C["brand"]).pack(anchor="w")
        Frame(box, fg_color=C["border"], height=1).pack(fill="x", pady=(1, 3))
        body = Frame(box)
        body.pack(fill="x")
        body.grid_columnconfigure(1, weight=1)
        return body

    def add_attachments(self, column, **options):
        body = self.section(column, "Documentos anexados")
        body.grid_columnconfigure(0, weight=1)
        self.panel = AttachmentsPanel(body, self, **options)
        self.panel.grid(row=0, column=0, columnspan=2, sticky="ew")

    def _message(self, text, danger=False, reload=False):
        if self.form is None:
            return
        if text:
            self.form_status.configure(text=text, text_color=C["danger"] if danger else C["primary"])
            self.form_status.grid(row=2, column=0, columnspan=2, sticky="w", padx=14, pady=(0, 4))
        else:
            self.form_status.configure(text="")
            self.form_status.grid_remove()
        if reload and self.selected is not None:
            self.reload_button.grid(row=3, column=0, sticky="w", padx=14, pady=(0, 6))
        else:
            self.reload_button.grid_remove()
        self._fit()

    def _fit(self):
        if self.editor.winfo_viewable():
            self.editor.fit_content()

    # -- estado do botão Salvar ----------------------------------------------
    def save_blocker(self):
        if self.busy or self.fetching:
            return ""
        editing = self.selected is not None and not self.unknown
        if editing and not self.is_dirty():
            return ""
        row = self.row(self.selected) if editing else None
        if editing and row is None and not self.loading:
            return "O registro foi excluído por outra pessoa."
        if row is not None and row["versao"] > self.version:
            return "O registro mudou no servidor. Carregue a versão atual para salvar."
        try:
            self.payload()
        except ValueError as exc:
            return str(exc) if self.is_dirty() else ""
        return None

    def sync_save(self):
        if self.form is None or self.baseline is None:
            return
        reason = self.save_blocker()
        self.save_button.configure(state="normal" if reason is None else "disabled")
        if (reason or "") == self.save_hint.cget("text"):
            return
        self.save_hint.configure(text=reason or "")
        if reason:
            self.save_hint.grid(row=4, column=0, columnspan=2, sticky="w", padx=14, pady=(0, 6))
        else:
            self.save_hint.grid_remove()
        self._fit()

    def _set_busy(self, busy):
        self.busy = busy
        if self.form is None:
            return
        for widget in self.form_widgets():
            widget.configure(state="disabled" if busy else
                             "readonly" if hasattr(widget, "_open_dropdown_menu") else "normal")
        state = "disabled" if busy else "normal"
        self.new_button.configure(state=state)
        self.reload_button.configure(state=state)
        self._sync_record_buttons()
        if not busy:
            self.after_fill()
        self.panel.set_locked(busy)
        self.sync_save()

    def after_fill(self):
        """Estados dependentes dos valores (campos desabilitados por regra)."""

    def _sync_record_buttons(self):
        if self.delete_button is not None:
            saved = self.selected is not None and not self.busy
            self.delete_button.configure(state="normal" if saved else "disabled")

    # -- rascunhos -----------------------------------------------------------
    def current(self):
        """Campos e documentos pendentes, para comparar com o que foi carregado."""
        return {**self.typed(), "_anexos": self.panel.signature()}

    def fields_dirty(self):
        saved = {k: v for k, v in self.baseline.items() if k != "_anexos"}
        return self.typed() != saved

    def is_dirty(self):
        return self.form is not None and self.baseline is not None and self.current() != self.baseline

    def has_draft_in_form(self):
        return self.form is not None and (self.unknown or self.is_dirty())

    def has_unsaved(self):
        return bool(self.busy or self.drafts or self.has_draft_in_form())

    def _draft(self):
        return {"values": self.typed(), "baseline": self.baseline, "version": self.version,
                "unknown": self.unknown, "attachments": self.panel.export()}

    def _stash(self):
        if self.form is None:
            return
        self.drafts.pop(self.selected, None)
        if self.has_draft_in_form():
            self.drafts[self.selected] = self._draft()

    def export_drafts(self) -> dict:
        """Para preservar o preenchimento quando a sessão expira."""
        drafts = dict(self.drafts)
        if self.form is not None:
            sending = self.busy and self._sending
            if sending or self.has_draft_in_form():
                draft = self._draft()
                draft["unknown"] = self.unknown or sending
                drafts.pop(self.selected, None)
                drafts[self.selected] = draft
        return drafts

    def import_drafts(self, drafts: dict):
        self.drafts.update(drafts)
        self.sync_actions()

    def show_record(self, record_id):
        self._stash()
        self.ensure_form()
        draft = self.drafts.pop(record_id, None)
        if draft is not None:
            self._restore(record_id, draft)
        elif record_id is None:
            self.clear()
        else:
            self._open_saved(record_id)
            return
        self._open_editor()

    def _open_editor(self):
        self.editor.open()
        self.editor.fit_content()

    def _open_saved(self, record_id, message=""):
        """A consulta individual é a leitura sensível: traz o conteúdo e é auditada."""
        self.fetching = True
        self.status.configure(text="Abrindo registro...", text_color=C["muted"])

        def success(record):
            self.fetching = False
            self.load_record(record)
            self.render_rows()
            if message:
                self._message(message)
            self._open_editor()

        def failure(exc):
            self.fetching = False
            if self._auth_error(exc):
                return
            self.status.configure(text=friendly_error(exc), text_color=C["danger"])
            if isinstance(exc, ApiError) and exc.code == "nao_encontrado":
                self.clear()
                self.editor.hide(keep=False)
                self.refresh()
                dialogs.notify(self, "warning", "Registro excluído",
                               "Este registro foi excluído por outra pessoa.")

        resource = self.resource
        self.runner.submit(lambda api=self.api: api.document(resource, record_id), success,
                           failure, owner=self)

    def _restore(self, record_id, draft):
        self.selected, self.version = record_id, draft["version"]
        self.heading.configure(text=self.heading_new if record_id is None else self.heading_edit)
        self.baseline, self.unknown = draft["baseline"], draft["unknown"]
        self.fill(draft["values"])
        self.panel.restore(draft["attachments"])
        self._sync_record_buttons()
        if record_id is not None and self.row(record_id) is not None:
            self._refresh_details(record_id)
        row = self.row(record_id)
        if record_id is not None and row is None:
            self._message("Rascunho retomado, mas o registro foi excluído por outra pessoa. Nada "
                          "será gravado sobre ele.", danger=True)
        elif self.unknown:
            self._message("Rascunho retomado. O último envio ficou sem resposta: confira a lista "
                          "ou salve novamente sem alterar os campos.", danger=True)
        elif record_id is not None and row["versao"] != draft["version"]:
            self._message("Rascunho retomado, mas o registro mudou no servidor desde então.",
                          danger=True, reload=True)
        else:
            self._message("Rascunho desta sessão retomado.")
        self.sync_save()

    def _refresh_details(self, record_id):
        """Atualiza documentos e vínculos de um rascunho sem tocar no que foi digitado."""
        resource = self.resource

        def success(record):
            if self.selected != record_id or self.busy:
                return
            self.panel.set_saved(record.get("anexos", []))
            self.show_details(record)
            self.sync_save()
            self._fit()

        self.runner.submit(lambda api=self.api: api.document(resource, record_id), success,
                           lambda exc: self._auth_error(exc), owner=self)

    def resume(self):
        if self.busy or self.has_draft_in_form():
            self._open_editor()
        elif self.drafts:
            # Primeiro a situação atual do servidor, depois o rascunho.
            key = next(reversed(self.drafts))
            self.refresh(then=lambda: self.show_record(key))

    def close_editor(self):
        if self.editor.winfo_exists():
            self.editor.hide()

    def clear(self):
        if self.busy:
            return
        self.selected = self.version = None
        self.unknown = False
        for item in self.table.selection():
            self.table.selection_remove(item)
        self.heading.configure(text=self.heading_new)
        self.panel.reset()
        self.fill(self.blank_values())
        self.baseline = self.current()
        self._sync_record_buttons()
        self._message("")
        self.sync_actions()
        self.sync_save()

    def clear_progress(self):
        if self.busy:
            return
        question = ("O último envio ficou sem resposta e pode ter sido gravado. Descartar o "
                    "preenchimento não cancela esse envio. Confira a lista depois."
                    if self.unknown else "Descartar as alterações não salvas deste formulário?")
        if self.has_draft_in_form() and not dialogs.discard(self.editor, question):
            return
        if not self.winfo_exists():
            return
        record_id = self.selected
        self.drafts.pop(record_id, None)
        self.clear()
        if record_id is not None and self.row(record_id) is not None:
            self._open_saved(record_id)

    def load_record(self, record):
        self.ensure_form()
        self.drafts.pop(record["id"], None)
        self.selected, self.version = record["id"], record["versao"]
        self.unknown = False
        self.heading.configure(text=self.heading_edit)
        self.panel.reset(record.get("anexos", []))
        self.fill(self.record_values(record))
        self.show_details(record)
        self.baseline = self.current()
        self._sync_record_buttons()
        self._message("")
        self.sync_actions()
        self.sync_save()

    def open_new(self):
        if self.busy:
            self._open_editor()
        elif not self.fetching:
            self.show_record(None)

    def select(self, _event=None):
        selection = self.table.selection()
        if not selection or self.fetching:
            return
        record_id = int(selection[0])
        if self.busy or (record_id == self.selected and self.has_draft_in_form()):
            self._open_editor()
        else:
            self.show_record(record_id)

    def reload_current(self):
        record_id = self.selected
        if record_id is None or self.busy:
            return
        self._open_saved(record_id, "Versão atual carregada. Refaça a alteração desejada.")

    # -- gravação -----------------------------------------------------------
    _sending = False

    def save(self, *, allow_overlap=False):
        if self.busy:
            return
        try:
            data = self.payload()
        except ValueError as exc:
            self._message(str(exc), danger=True)
            return
        record_id = self.selected
        send_record = record_id is None or self.unknown or self.fields_dirty()
        if not send_record and not self.panel.has_changes():
            self._message("Nenhuma alteração para salvar.")
            return
        changed = self.panel.changed_sources()
        if changed and not dialogs.confirm(
                self.editor, "Arquivo alterado no computador",
                "Depois de selecionado(s), foi(ram) movido(s), alterado(s) ou excluído(s): "
                f"{', '.join(changed)}. A cópia lida na seleção continua guardada.",
                yes="Enviar a cópia selecionada", no="Revisar", danger=True):
            return
        if not send_record:
            self._set_busy(True)
            self.save_button.loading("Salvando...")
            self._message("Salvando documentos...")
            self._start_attachments(False)
            return
        if record_id is not None:
            data["versao"] = self.version
        slot = (self.resource, "salvar", record_id)
        compare = dict(data)
        # Repetir um envio sem resposta precisa ser idêntico, inclusive a confirmação dada.
        overlap_slot = (*slot, "sobreposicao")
        if allow_overlap or self.intents.repeats(overlap_slot, compare):
            data["permitir_sobreposicao"] = True
            self.intents.key(overlap_slot, compare)
        if (record_id is None and self.unknown and self.intents.differs((*slot, "conteudo"), compare)
                and not dialogs.confirm(
                    self.editor, "Envio anterior sem resposta",
                    "O envio anterior pode ter sido gravado. Confira a lista antes. Enviar este "
                    "conteúdo alterado criará outro registro.", yes="Enviar como novo",
                    no="Conferir antes", danger=True)):
            return
        self.intents.key((*slot, "conteudo"), compare)
        key = self.intents.key(slot, data)
        resource, api = self.resource, self.api
        created = record_id is None

        def operation():
            if record_id is None:
                return api.create_document(resource, data, idempotency_key=key)
            return api.update_document(resource, record_id, data, idempotency_key=key)

        def success(saved):
            self.intents.finish(slot)
            self.intents.finish((*slot, "conteudo"))
            self.intents.finish(overlap_slot)
            self._sending = False
            self.drafts.pop(record_id, None)
            self.selected, self.version = saved["id"], saved["versao"]
            self.unknown = False
            self.baseline = {**self.typed(), "_anexos": NO_ATTACHMENTS}
            self._start_attachments(created)

        self._set_busy(True)
        self._sending = True
        self.save_button.loading("Salvando...")
        self._message("Salvando...")
        self.runner.submit(operation, success, lambda exc: self._failed(exc, slot), owner=self)

    # -- documentos ---------------------------------------------------------------
    def _start_attachments(self, created):
        queue = [("remove", i) for i in sorted(self.panel.removed)]
        queue += [("add", item) for item in self.panel.pending]
        self._next_attachment(queue, created, [])

    def _next_attachment(self, queue, created, problems):
        if not queue:
            self._finish_save(created, problems)
            return
        kind, target = queue.pop(0)
        if kind == "remove":
            self._remove_attachment(target, queue, created, problems)
        else:
            self._send_attachment(target, queue, created, problems)

    def _remove_attachment(self, attachment_id, queue, created, problems):
        resource, record_id = self.resource, self.selected
        slot = ("anexo", resource, record_id, attachment_id)
        key = self.intents.key(slot, "excluir")

        def success(_=None):
            self.intents.finish(slot)
            self.panel.removed.discard(attachment_id)
            self.panel.items = [a for a in self.panel.items if a["id"] != attachment_id]
            self.panel.render()
            self._next_attachment(queue, created, problems)

        def failure(exc):
            self.intents.finish(slot, exc)
            if self._expired_during_attachments(exc):
                return
            if getattr(exc, "code", None) == "nao_encontrado":
                success()  # outra pessoa já removeu
                return
            problems.append(f"remoção: {friendly_error(exc)}")
            self._next_attachment([] if unknown_outcome(exc) else queue, created, problems)

        self.runner.submit(
            lambda api=self.api: api.remove_attachment(resource, record_id, attachment_id,
                                                       idempotency_key=key),
            success, failure, owner=self)

    def _send_attachment(self, item, queue, created, problems):
        panel, resource, record_id = self.panel, self.resource, self.selected
        item["state"] = SENDING
        panel.progress = (0, len(item["data"]))
        cancel = panel.cancel_event = threading.Event()
        name, data, key = item["name"], item["data"], item["key"]

        def progress(done, total):
            panel.progress = (done, total)  # só dados: a tela é lida pela thread do Tk

        def operation(api=self.api):
            return api.upload_attachment(resource, record_id, name, data, idempotency_key=key,
                                         progress=progress, cancel=cancel)

        def done():
            self._stop_tick()
            panel.cancel_event = None

        def success(_=None):
            done()
            panel.pending.remove(item)
            panel.render()
            self._next_attachment(queue, created, problems)

        def failure(exc):
            done()
            code = getattr(exc, "code", None)
            if isinstance(exc, TransferCancelled):
                item["state"] = PENDING
                problems.append(f"{name}: envio cancelado, nada foi gravado.")
                self._next_attachment([], created, problems)
                return
            item["state"] = PENDING
            if self._expired_during_attachments(exc):
                return
            if code in ("anexo_duplicado", "anexo_compartilhado"):
                success()  # o conteúdo já está no servidor
                return
            if unknown_outcome(exc):
                # A chave é mantida: repetir não duplica o arquivo.
                item["state"] = UNKNOWN
                problems.append(f"{name}: {friendly_error(exc)} O servidor não o duplicará.")
                self._next_attachment([], created, problems)
            else:
                item["state"], item["key"] = FAILED, uuid4().hex
                problems.append(f"{name}: {friendly_error(exc)}")
                self._next_attachment(queue, created, problems)
            panel.render()

        self._message(f"Enviando {name}...")
        self.runner.submit(operation, success, failure, owner=self)
        self._tick()

    def _expired_during_attachments(self, exc):
        if not isinstance(exc, (SessionExpiredError, PinChangeRequiredError)):
            return False
        self.busy = False
        self._auth_error(exc)
        return True

    def _tick(self):
        self._stop_tick()
        if self.panel.cancel_event is None:
            return
        self.panel.render()
        self._tick_job = self.after(200, self._tick)

    def _stop_tick(self):
        if self._tick_job is not None:
            self.after_cancel(self._tick_job)
            self._tick_job = None

    def destroy(self):
        self._stop_tick()
        if self.panel is not None and self.panel.cancel_event is not None:
            self.panel.cancel_event.set()
        super().destroy()

    def _end_saving(self):
        self.save_button.loading(None)
        self._set_busy(False)

    def _finish_save(self, created, problems):
        """Só confirma na tela depois da resposta do servidor; então recarrega."""
        resource, record_id = self.resource, self.selected

        def finish():
            waiting = len(self.panel.pending) + len(self.panel.removed)
            if waiting:
                text = (f"Salvamento parcial: o registro está no servidor, mas {waiting} "
                        "documento(s) continuam pendentes. " + " ".join(problems)
                        + " Clique em Salvar para tentar novamente.")
                self._message(text, danger=True)
                self.after_idle(lambda: self._failure_dialog("warning", "Salvamento parcial", text))
                return
            self._message("Registro salvo no servidor.")
            self.after_idle(lambda: self._after_saved(created, record_id))

        def success(record):
            def listed():
                kept = self.panel.export()
                self._end_saving()
                self.load_record(record)
                ids = {a["id"] for a in self.panel.items}
                self.panel.pending, self.panel.removed = kept["pending"], kept["removed"] & ids
                self.panel.render()
                self.sync_save()
                finish()
            self.refresh(then=listed)

        def failure(exc):
            # A gravação já foi confirmada; só a releitura falhou.
            self._end_saving()
            if self._auth_error(exc):
                return
            finish()

        self.runner.submit(lambda api=self.api: api.document(resource, record_id), success,
                           failure, owner=self)

    def _after_saved(self, created, record_id):
        if not self.winfo_exists() or not self.editor.winfo_viewable():
            return
        if created:
            title = "Cadastro salvo com sucesso!"
            message = ("O registro foi salvo no servidor. Deseja realizar outro cadastro ou "
                       "retornar à listagem?")
            buttons = [("Encerrar cadastros", "close", "neutral", "back"),
                       ("Continuar cadastrando", "again", "create", "new")]
        else:
            title = "Alterações salvas com sucesso!"
            message = ("As alterações foram salvas no servidor. Deseja continuar editando ou "
                       "retornar à listagem?")
            buttons = [("Concluir edição", "close", "neutral", "check"),
                       ("Continuar editando", "again", "edit", "edit")]
        choice = dialogs.show(self.editor, "success", title, message, buttons, cancel="stay",
                              focus="again")
        if not self.winfo_exists() or self.selected != record_id:
            return
        if choice == "close":
            self.clear()
            self.editor.hide(keep=False)
        elif choice == "again" and created:
            self.clear()
            self.editor.fit_content()

    # -- exclusão ----------------------------------------------------------------
    def delete_selected(self):
        """Somente atestados; a subclasse de CAT não oferece o botão."""

    def attachments_edited(self):
        self.sync_save()
        self.sync_actions()

    # -- erros ------------------------------------------------------------------
    def _auth_error(self, exc):
        if isinstance(exc, (SessionExpiredError, PinChangeRequiredError)):
            if self.on_auth_error:
                self.on_auth_error(exc)
            return True
        return False

    def _failed(self, exc, slot):
        saving = slot is not None and slot[1] == "salvar"
        # A sessão expirou antes de qualquer gravação: o rascunho não fica "sem resposta".
        if isinstance(exc, (SessionExpiredError, PinChangeRequiredError)):
            self._sending = False
        if slot is not None:
            self.intents.finish(slot, exc)
            self.intents.finish((*slot, "sobreposicao"), exc)
        if isinstance(exc, (SessionExpiredError, PinChangeRequiredError)):
            self.busy = False
            self._auth_error(exc)
            return
        self._sending = False
        self._end_saving()
        if saving:
            self.unknown = unknown_outcome(exc)
            if not self.unknown:
                self.intents.finish((*slot, "conteudo"))
        self.sync_actions()
        self.sync_save()
        code = exc.code if isinstance(exc, ApiError) else None
        if code == "conflito_versao":
            self._message(CONFLICT_TEXT, danger=True, reload=True)
            self.refresh()
            self.after_idle(self._conflict_dialog)
            return
        if code == "periodo_sobreposto":
            self.after_idle(lambda: self._resolve_overlap(exc.message))
            return
        if code == "nao_encontrado":
            self._message(exc.message, danger=True)
            self.refresh()
            self.after_idle(lambda: self._failure_dialog("warning", "Registro excluído", exc.message))
            return
        text = friendly_error(exc)
        if unknown_outcome(exc):
            text += (" Os dados foram mantidos. Repita a operação sem alterar os campos: o "
                     "servidor não a aplicará em duplicidade. Se alterar ou fechar o aplicativo, "
                     "confira a lista antes.")
            offline = isinstance(exc, ServerUnavailableError)
            title = "Servidor indisponível" if offline else "Resultado desconhecido"
            self.after_idle(lambda: self._failure_dialog("offline" if offline else "warning",
                                                         title, text))
        self._message(text, danger=True)

    def _resolve_overlap(self, message):
        """A regra da versão estável: avisa e permite registrar mesmo assim."""

    def _failure_dialog(self, kind, title, message):
        if self.winfo_exists():
            self._fit()  # o layout já assentou: a mensagem não fica cortada atrás do aviso
            parent = self.editor if self.editor.winfo_viewable() else self
            dialogs.notify(parent, kind, title, message)

    def _conflict_dialog(self):
        if not self.winfo_exists():
            return
        choice = dialogs.show(
            self.editor if self.editor.winfo_viewable() else self, "warning", "Conflito de edição",
            "Outra pessoa alterou este registro. Nada foi gravado.",
            [("Manter meus dados", "keep", "neutral"),
             ("Carregar versão atual", "reload", "aux", "refresh")], cancel="keep")
        if choice == "reload" and self.winfo_exists():
            self.reload_current()
