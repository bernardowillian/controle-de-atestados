"""Cadastros do cliente v2: toda operação via API.

Rascunhos ficam somente em memória, na própria tela: cada módulo, registro e
sessão tem os seus, e o logout ou a expiração da sessão os descarta.
"""
from __future__ import annotations


import customtkinter as ctk

from app.client.errors import (ApiError, PinChangeRequiredError, ServerUnavailableError,
                               SessionExpiredError)
from app.client.intents import unknown_outcome
from app.services.rules import (catalog_status, clean_name, equivalent_unit_names, format_cpf,
                                normalize_cpf)
from app.services.text_rules import search_key
from app.theme import COLORS as C, FONTS
from app.views import dialogs
from app.views.account_v2 import friendly_error
from app.views.filters import FilterBar
from app.views.form_fields import CPFEntry, FullClickComboBox, field_label, required_hint
from app.views.native_widgets import Frame, Label
from app.views.ui import STATUS_TEXT, ActionButton, FormModal, SmartTable, entry, watch

TITLES = {"funcionarios": "Funcionário", "unidades": "Unidade", "cargos": "Cargo", "medicos": "Médico"}
NEW_LABELS = {"funcionarios": "Novo funcionário", "unidades": "Nova unidade",
              "cargos": "Novo cargo", "medicos": "Novo médico"}
DESCRIPTIONS = {
    "funcionarios": "Cadastro de funcionários, com vínculo de unidade e cargo.",
    "unidades": "Unidades de trabalho usadas nos cadastros.",
    "cargos": "Cargos usados nos cadastros.",
    "medicos": "Profissionais informados nos atestados e dicionário CID.",
}
# (coluna, título, largura mínima, peso)
COLUMNS = {
    "funcionarios": [("nome", "Nome", 190, 3), ("cpf", "CPF", 125, 0), ("unidade", "Unidade", 130, 2),
                     ("cargo", "Cargo", 110, 2), ("ativo", "Situação", 100, 0)],
    "medicos": [("nome", "Nome", 260, 1), ("identificador", "Identificador", 120, 0),
                ("ativo", "Situação", 120, 0)],
}
COLUMNS["unidades"] = COLUMNS["cargos"] = [("nome", "Nome", 300, 1), ("ativo", "Situação", 130, 0)]


class CatalogView(Frame):
    def __init__(self, master, api, runner, resource, intents, *, on_auth_error=None):
        super().__init__(master, fg_color=C["background"])
        self.api, self.runner, self.resource = api, runner, resource
        self.intents = intents
        self.on_auth_error = on_auth_error
        self.employee = resource == "funcionarios"
        self.rows: list[dict] = []
        self.units: list[dict] = []
        self.roles: list[dict] = []
        self.revision = None
        self.loading = False
        self.busy = False
        self.form = None
        self.selected = None
        self.version = None
        self.baseline = None
        self.unknown = False  # envio do formulário atual sem resposta conhecida
        self.drafts: dict = {}  # id do registro (None = novo) -> rascunho
        self._reload_requested = False
        self._after_load: list = []
        self._load_fallback: list = []
        self.grid_columnconfigure(0, weight=1)
        self.grid_rowconfigure(3, weight=1)

        Label(self, text=DESCRIPTIONS[resource], text_color=C["muted"]).grid(
            row=0, column=0, sticky="w", pady=(0, 8))
        bar = Frame(self)
        bar.grid(row=1, column=0, sticky="ew", pady=(0, 8))
        self.new_record_button = ActionButton(bar, NEW_LABELS[resource], self.open_new, icon="new")
        self.new_record_button.pack(side="left", padx=(0, 8))
        self.edit_button = ActionButton(bar, "Editar selecionado", self.select, kind="edit",
                                        icon="edit", state="disabled")
        self.edit_button.pack(side="left", padx=(0, 8))
        self.resume_button = ActionButton(bar, "Retomar formulário", self.resume, kind="aux",
                                          icon="resume", state="disabled")
        self.resume_button.pack(side="left")
        self.import_dialog = None
        self.cid_dialog = None
        if self.employee:
            self.import_button = ActionButton(bar, "Importar planilha", self.import_employees,
                                              icon="import")
            self.import_button.pack(side="right")
        elif resource == "medicos":
            self.cid_button = ActionButton(bar, "Dicionário CID", self.open_cid, kind="edit",
                                           icon="book")
            self.cid_button.pack(side="right")
        self.refresh_button = ActionButton(bar, "Atualizar lista", self.refresh, kind="aux",
                                           icon="refresh")
        self.refresh_button.pack(side="right", padx=8)

        search_panel = Frame(self)
        search_panel.grid(row=2, column=0, sticky="ew", pady=(0, 8))
        search_panel.grid_columnconfigure(0, weight=1)
        hint = {"funcionarios": "Buscar por nome, CPF, unidade ou cargo",
                "medicos": "Buscar nome do médico ou identificador"}.get(resource, "Buscar por nome")
        self.search = entry(search_panel, placeholder_text=hint)
        self.filters = FilterBar(
            search_panel, ["Unidade", "Cargo", "Situação"] if self.employee else ["Situação"],
            self.render_rows, inline=True)
        self.filters.options("Situação", ["Ativo", "Inativo"] if self.employee
                             else ["Ativo", "Inativo", "Excluído"])
        if self.employee:
            self.search.grid(row=0, column=0, sticky="ew", pady=(0, 4))
            self.filters.grid(row=1, column=0, sticky="ew")
        else:
            self.search.grid(row=0, column=0, sticky="sew", padx=(0, 8))
            self.filters.grid(row=0, column=1, sticky="e")
        self.search.bind("<KeyRelease>", lambda _: self.render_rows())

        self.table_view = SmartTable(self, COLUMNS[resource], table_id=resource)
        self.table_view.grid(row=3, column=0, sticky="nsew")
        self.table = self.table_view.tree
        self.status = Label(self, text="", text_color=C["muted"], wraplength=700, justify="left")
        self.status.grid(row=4, column=0, sticky="w", pady=(6, 0))

        self.editor = FormModal(self, TITLES[resource], 760 if self.employee else 500,
                                on_close=self.close_editor)
        self.editor.on_state = self.sync_actions
        self.table.bind("<<TreeviewSelect>>", self.sync_actions)
        self.table.bind("<Double-1>", self._double_click)
        self.table.bind("<Return>", lambda _: self.select() or "break")
        self.refresh()

    # -- ações da lista -----------------------------------------------------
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

    # -- diálogos -----------------------------------------------------------
    def import_employees(self):
        from app.views.employee_import_v2 import EmployeeImportDialog
        if self.import_dialog is None or not self.import_dialog.winfo_exists():
            self.import_dialog = EmployeeImportDialog(self)
        self.import_dialog.lift()

    def open_cid(self):
        from app.views.cid_v2 import CidDialog
        if self.cid_dialog is None or not self.cid_dialog.winfo_exists():
            self.cid_dialog = CidDialog(self)
        self.cid_dialog.lift()

    def _dialog_parent(self):
        return self.editor if self.editor.winfo_viewable() else self

    # -- lista --------------------------------------------------------------
    def refresh(self, then=None):
        """`then` roda depois da carga; também se ela falhar."""
        if then is not None:
            self._after_load.append(then)
        if self.loading:
            # Há uma consulta em curso que pode ser anterior à alteração.
            self._reload_requested = True
            return
        self.loading = True
        self.refresh_button.loading("Carregando...")
        self.status.configure(text="Carregando...", text_color=C["muted"])
        resource, employee = self.resource, self.employee

        def load(api=self.api):
            data = {}
            if employee:
                data["unidades"] = api.list_records("unidades")
                data["cargos"] = api.list_records("cargos")
            data["main"] = api.list_records(resource)
            return data

        self.runner.submit(load, self._loaded, self._load_failed, owner=self)

    def _loaded(self, data):
        self.loading = False
        if self._reload_requested:
            self._reload_requested = False
            self.refresh()
            return
        self.refresh_button.loading(None)
        self.rows = data["main"]["itens"]
        self.revision = min(part["revisao"] for part in data.values())
        if self.employee:
            self.units = data["unidades"]["itens"]
            self.roles = data["cargos"]["itens"]
            self.filters.options("Unidade", sorted({search_key(r["nome"]) for r in self.units}))
            self.filters.options("Cargo", sorted({search_key(r["nome"]) for r in self.roles}))
            if self.form is not None:
                # Atualiza somente as opções; os campos digitados são preservados.
                self.fill_choices(self.chosen("unidade_id"), self.chosen("cargo_id"))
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
        conflicts = equivalent_unit_names(self.rows) if self.resource == "unidades" else []
        conflicting = {name for group in conflicts for name in group}
        shown, tags = [], {}
        for row in self.rows:
            status = catalog_status(row)
            if not matches(Situação=status):
                continue
            if self.employee:
                if not matches(Unidade=row["unidade"], Cargo=row["cargo"]):
                    continue
                values = (row["nome"], format_cpf(row["cpf"]),
                          row["unidade"] + (" (EXCLUIDO)" if row["unidade_excluida"] else ""),
                          row["cargo"] + (" (EXCLUIDO)" if row["cargo_excluido"] else ""),
                          STATUS_TEXT[status])
            elif self.resource == "medicos":
                values = (row["nome"], f'#{row["id"]}', STATUS_TEXT[status])
            else:
                values = (row["nome"], STATUS_TEXT[status])
            haystack = (*values, row.get("cpf", ""), row.get("matricula") or "")
            if query and query not in search_key(" ".join(str(v) for v in haystack)):
                continue
            shown.append((row["id"], values))
            if row["nome"] in conflicting and status != "Excluído":
                tags[row["id"]] = "attention"
            elif status != "Ativo":
                tags[row["id"]] = "muted"
        self.table_view.populate(shown, tags)
        self.sync_actions()
        self.sync_save()
        text = (f"{len(shown)} registro(s) • Selecione uma linha e clique em Editar selecionado, "
                "ou dê duplo clique.")
        if conflicts:
            pairs = "; ".join(" e ".join(f'"{n}"' for n in group) for group in conflicts)
            text += (f"\nAtenção: unidades com nomes equivalentes: {pairs}. Nada foi unificado: "
                     "transfira os funcionários e inative ou renomeie uma delas.")
        self.status.configure(text=text, text_color=C["danger"] if conflicts else C["muted"])

    def row(self, record_id):
        return next((r for r in self.rows if r["id"] == record_id), None)

    # -- formulário ---------------------------------------------------------
    def ensure_form(self):
        if self.form is not None:
            return False
        form = self.form = Frame(self.editor.body, fg_color=C["surface"], border_width=1,
                                 border_color=C["border"])
        form.grid(row=0, column=0, sticky="ew")
        form.grid_columnconfigure(1, weight=1)
        if self.employee:
            form.grid_columnconfigure(3, weight=1)
        self.heading = Label(form, text="Novo cadastro", font=FONTS["heading"])
        self.heading.grid(row=0, column=0, columnspan=2, padx=14, pady=(12, 8), sticky="w")
        required_hint(form).grid(row=0, column=2 if self.employee else 1,
                                 columnspan=2 if self.employee else 1, sticky="e", padx=14)
        self.name = self._entry("Nome do médico" if self.resource == "medicos" else "Nome", 1, 0,
                                required=True)
        if self.employee:
            self.cpf = self._entry("CPF", 1, 2, required=True, cpf=True)
            self.registration = self._entry("Matrícula (opcional)", 2, 0)
            self.unit = self._combo("Unidade", 2, 2)
            self.role = self._combo("Cargo", 3, 0)
            self.maps = {"unidade_id": {}, "cargo_id": {}}
        self.active = ctk.CTkCheckBox(form, text="Ativo", fg_color=C["primary"],
                                      hover_color=C["primary_hover"], text_color=C["text"])
        self.active.grid(row=4, column=0, columnspan=2, sticky="w", padx=14, pady=8)
        self.form_status = Label(form, text="", wraplength=700 if self.employee else 440,
                                 justify="left")
        self.form_status.grid(row=5, column=0, columnspan=4, sticky="w", padx=14, pady=(0, 10))
        self.save_hint = Label(form, text="", text_color=C["muted"], justify="left",
                               wraplength=700 if self.employee else 440)

        footer = self.editor.footer
        self.save_button = ActionButton(footer, "Salvar", self.save, icon="save")
        self.save_button.pack(side="left", padx=(0, 8))
        self.new_button = ActionButton(footer, "Limpar progresso", self.clear_progress,
                                       kind="neutral", icon="clear_filter")
        self.new_button.pack(side="left", padx=(0, 8))
        self.delete_button = ActionButton(footer, "Excluir", self.delete_selected, kind="danger",
                                          icon="delete", state="disabled")
        self.delete_button.pack(side="left")
        self.back_button = ActionButton(footer, "Voltar à lista", self.close_editor,
                                        kind="neutral", icon="back")
        self.back_button.pack(side="right", padx=(8, 0))
        self.reload_button = ActionButton(form, "Carregar versão atual", self.reload_current,
                                          kind="aux", icon="refresh")
        fields = [self.name, self.active]
        if self.employee:
            fields += [self.cpf, self.registration, self.unit, self.role]
        watch(self.sync_save, *fields)
        self.clear()
        return True

    def _entry(self, label, row, column, required=False, cpf=False):
        field_label(self.form, label, required).grid(row=row, column=column, padx=(14, 6), pady=6,
                                                     sticky="w")
        field = (CPFEntry if cpf else ctk.CTkEntry)(self.form, height=34,
                                                    border_color=C["border"])
        field.grid(row=row, column=column + 1, padx=(0, 14), pady=6, sticky="ew")
        return field

    def _combo(self, label, row, column):
        field_label(self.form, label, True).grid(row=row, column=column, padx=(14, 6), pady=6,
                                                 sticky="w")
        field = FullClickComboBox(self.form, values=[""], state="readonly", height=34,
                                  border_color=C["border"])
        field.grid(row=row, column=column + 1, padx=(0, 14), pady=6, sticky="ew")
        return field

    # -- estado do botão Salvar ----------------------------------------------
    def save_blocker(self):
        """None quando há o que gravar com segurança; senão, o motivo ("" não é exibido)."""
        if self.busy:
            return ""
        # Após resposta perdida o reenvio fica disponível: a chave de idempotência
        # (ou a versão do registro) impede a duplicidade.
        editing = self.selected is not None and not self.unknown
        if editing and not self.is_dirty():
            return ""
        row = self.row(self.selected) if editing else None
        if row is not None and row["versao"] > self.version:
            return "O registro mudou no servidor. Carregue a versão atual para salvar."
        try:
            self._form_data()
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
            self.save_hint.grid(row=7, column=0, columnspan=4, sticky="w", padx=14, pady=(0, 10))
        else:
            self.save_hint.grid_remove()
        if self.editor.winfo_viewable():
            self.editor.fit_content()

    def chosen(self, key):
        field = self.unit if key == "unidade_id" else self.role
        return self.maps[key].get(field.get())

    def fill_choices(self, unit_id=None, role_id=None):
        current_row = self.row(self.selected)
        for field, rows, key, current in ((self.unit, self.units, "unidade_id", unit_id),
                                          (self.role, self.roles, "cargo_id", role_id)):
            original = current_row[key] if current_row else None
            options = {}
            for item in rows:
                if (item["ativo"] and not item["excluido"]) or item["id"] in (original, current):
                    suffix = " (EXCLUIDO)" if item["excluido"] else "" if item["ativo"] else " (inativo)"
                    options[f'{item["nome"]} [#{item["id"]}]{suffix}'] = item["id"]
            self.maps[key] = options
            field.configure(values=list(options) or [""])
            field.set(next((label for label, value in options.items() if value == current), ""))

    @staticmethod
    def _set_entry(field, value):
        field.delete(0, "end")
        field.insert(0, value or "")

    def _message(self, text, danger=False, reload=False):
        if self.form is None:
            return
        self.form_status.configure(text=text, text_color=C["danger"] if danger else C["primary"])
        if reload and self.selected is not None:
            self.reload_button.grid(row=6, column=0, columnspan=2, sticky="w", padx=14,
                                    pady=(0, 12))
        else:
            self.reload_button.grid_remove()
        if self.editor.winfo_viewable():
            self.editor.fit_content()

    def _set_busy(self, busy):
        self.busy = busy
        if self.form is None:
            return
        state = "disabled" if busy else "normal"
        fields = [self.name, self.active] + ([self.cpf, self.registration] if self.employee else [])
        for widget in fields:
            widget.configure(state=state)
        if self.employee:
            for combo in (self.unit, self.role):
                combo.configure(state="disabled" if busy else "readonly")
        for button in (self.new_button, self.reload_button):
            button.configure(state=state)
        self.delete_button.configure(
            state="disabled" if busy or self.selected is None else "normal")
        self.sync_save()

    # -- rascunhos ----------------------------------------------------------
    def typed(self):
        values = {"nome": self.name.get(), "ativo": bool(self.active.get())}
        if self.employee:
            values.update(cpf=self.cpf.get(), matricula=self.registration.get(),
                          unidade_id=self.chosen("unidade_id"), cargo_id=self.chosen("cargo_id"))
        return values

    def is_dirty(self):
        return self.form is not None and self.baseline is not None and self.typed() != self.baseline

    def has_draft_in_form(self):
        return self.form is not None and (self.unknown or self.is_dirty())

    def has_unsaved(self):
        """Há algo que o encerramento da sessão descartaria."""
        dialog = self.import_dialog
        return bool(self.busy or self.drafts or self.has_draft_in_form()
                    or (dialog is not None and dialog.winfo_exists() and dialog.has_unsaved()))

    def export_drafts(self) -> dict:
        """Para preservar o preenchimento quando a sessão expira."""
        drafts = dict(self.drafts)
        if self.form is not None and (self.busy or self.has_draft_in_form()):
            drafts.pop(self.selected, None)
            drafts[self.selected] = {
                "values": self.typed(), "baseline": self.baseline, "version": self.version,
                "unknown": self.unknown or (self.busy and self.is_dirty())}
        return drafts

    def import_drafts(self, drafts: dict):
        self.drafts.update(drafts)
        self.sync_actions()

    def _stash(self):
        if self.form is None:
            return
        self.drafts.pop(self.selected, None)
        if self.has_draft_in_form():
            self.drafts[self.selected] = {
                "values": self.typed(), "baseline": self.baseline, "version": self.version,
                "unknown": self.unknown}

    def show_record(self, record_id):
        """Troca o formulário para o registro, preservando o que não foi salvo."""
        self._stash()
        self.ensure_form()
        row = self.row(record_id)
        draft = self.drafts.pop(record_id, None)
        if draft is None:
            if row is None:
                self.clear()
            else:
                self.load_record(row)
        else:
            self._restore(record_id, row, draft)
        self.editor.open()
        self.editor.fit_content()

    def _restore(self, record_id, row, draft):
        self.selected, self.version = record_id, draft["version"]
        values = draft["values"]
        self.heading.configure(text="Novo cadastro" if record_id is None else "Editar cadastro")
        self.delete_button.configure(state="disabled" if record_id is None else "normal")
        self._set_entry(self.name, values["nome"])
        self.active.select() if values["ativo"] else self.active.deselect()
        if self.employee:
            self._set_entry(self.cpf, values["cpf"])
            self._set_entry(self.registration, values["matricula"])
            self.fill_choices(values["unidade_id"], values["cargo_id"])
        self.baseline, self.unknown = draft["baseline"], draft["unknown"]
        if self.unknown:
            self._message("Rascunho retomado. O último envio ficou sem resposta: confira a lista "
                          "ou salve novamente sem alterar os campos.", danger=True)
        elif record_id is not None and (row is None or row["versao"] != draft["version"]):
            self._message("Rascunho retomado, mas o registro mudou no servidor desde então.",
                          danger=True, reload=True)
        else:
            self._message("Rascunho desta sessão retomado.")
        self.sync_save()

    def resume(self):
        if self.busy or self.has_draft_in_form():
            self.editor.open()
        elif self.drafts:
            key = next(reversed(self.drafts))
            if self.revision is None or self.loading:
                # Primeiro a situação atual do servidor, depois o rascunho.
                self.refresh(then=lambda: self.show_record(key))
            else:
                self.show_record(key)

    def close_editor(self):
        if self.editor.winfo_exists():
            self.editor.hide()

    def clear(self):
        """Formulário de um novo cadastro, em branco."""
        if self.busy:
            return
        self.selected = self.version = None
        self.unknown = False
        for item in self.table.selection():
            self.table.selection_remove(item)
        self.heading.configure(text="Novo cadastro")
        self.delete_button.configure(state="disabled")
        self._set_entry(self.name, "")
        self.active.select()
        if self.employee:
            self._set_entry(self.cpf, "")
            self._set_entry(self.registration, "")
            self.fill_choices()
        self.baseline = self.typed()
        self._message("")
        self.name.focus_set()
        self.sync_actions()
        self.sync_save()

    def clear_progress(self):
        """Descarta o preenchimento; só pergunta quando há algo a perder."""
        if self.busy:
            return
        if self.unknown:
            question = ("O último envio ficou sem resposta e pode ter sido gravado. Descartar o "
                        "preenchimento não cancela esse envio. Confira a lista depois.")
        else:
            question = "Descartar as alterações não salvas deste formulário?"
        if self.has_draft_in_form() and not dialogs.discard(self._dialog_parent(), question):
            return
        if not self.winfo_exists():
            return
        row = self.row(self.selected)
        self.clear() if row is None else self.load_record(row)

    def load_record(self, row):
        self.ensure_form()
        self.drafts.pop(row["id"], None)
        self.selected, self.version = row["id"], row["versao"]
        self.unknown = False
        self.heading.configure(text="Editar cadastro")
        self.delete_button.configure(state="normal")
        self._set_entry(self.name, row["nome"])
        self.active.select() if row["ativo"] else self.active.deselect()
        if self.employee:
            self._set_entry(self.cpf, format_cpf(row["cpf"]))
            self._set_entry(self.registration, row["matricula"])
            self.fill_choices(row["unidade_id"], row["cargo_id"])
        self.baseline = self.typed()
        self._message("")
        self.sync_actions()
        self.sync_save()

    def open_new(self):
        if self.busy:
            self.editor.open()
        else:
            self.show_record(None)

    def select(self, _event=None):
        selection = self.table.selection()
        if not selection:
            return
        row = self.row(int(selection[0]))
        if row is None:
            return
        if row.get("excluido"):
            dialogs.notify(self, "warning", "Cadastro excluído",
                           "Este cadastro está excluído e foi mantido apenas para preservar o "
                           "histórico.")
            return
        if self.busy:
            self.editor.open()
        else:
            self.show_record(row["id"])

    def reload_current(self):
        record_id = self.selected
        if record_id is None or self.busy:
            return

        def show():
            row = self.row(record_id)
            if row is None or row.get("excluido"):
                self.clear()
                self._message("O registro foi excluído por outra pessoa.", danger=True)
            else:
                self.load_record(row)
                self._message("Versão atual carregada. Refaça a alteração desejada.")

        self.refresh(then=show)

    # -- gravação -----------------------------------------------------------
    def _form_data(self):
        data = {"nome": self.name.get(), "ativo": bool(self.active.get())}
        clean_name(data["nome"])
        if self.employee:
            normalize_cpf(self.cpf.get())
            unit, role = self.chosen("unidade_id"), self.chosen("cargo_id")
            if unit is None or role is None:
                raise ValueError("Selecione uma unidade e um cargo ativos.")
            data.update(cpf=self.cpf.get().strip(), matricula=self.registration.get(),
                        unidade_id=unit, cargo_id=role)
        return data

    def save(self, *, allow_homonym=False):
        if self.busy:
            return
        try:
            data = self._form_data()
        except ValueError as exc:
            self._message(str(exc), danger=True)
            return
        record_id = self.selected
        if record_id is not None and not self.unknown and not self.is_dirty():
            self._message("Nenhuma alteração para salvar.")
            return
        if self.resource == "medicos":
            data["permitir_homonimo"] = allow_homonym
        if record_id is not None:
            data["versao"] = self.version
        slot = (self.resource, "salvar", record_id)
        # Um novo cadastro com conteúdo diferente, após resposta perdida, seria outra
        # operação: só segue com confirmação explícita.
        if (record_id is None and self.unknown and self.intents.differs(slot, data)
                and not dialogs.confirm(
                    self._dialog_parent(), "Envio anterior sem resposta",
                    "O envio anterior pode ter sido gravado. Confira a lista antes. Enviar este "
                    "conteúdo alterado criará outro cadastro.", yes="Enviar como novo",
                    no="Conferir antes", danger=True)):
            return
        key = self.intents.key(slot, data)
        resource, api = self.resource, self.api
        created = record_id is None

        def operation():
            if record_id is None:
                return api.create_record(resource, data, idempotency_key=key)
            return api.update_record(resource, record_id, data, idempotency_key=key)

        def success(record):
            self.intents.finish(slot)
            self.drafts.pop(record_id, None)
            self.selected, self.version = record["id"], record["versao"]
            self.unknown = False

            def saved():
                self.save_button.loading(None)
                self._set_busy(False)
                row = self.row(record["id"])
                # Sem recarga a lista é anterior à gravação: vale o que foi enviado.
                if row is not None and row["versao"] >= record["versao"]:
                    self.load_record(row)
                else:  # a lista não pôde ser recarregada: mantém o que foi enviado
                    self.heading.configure(text="Editar cadastro")
                    self.delete_button.configure(state="normal")
                    self.baseline = self.typed()
                    self.sync_save()
                self._message("Cadastro salvo no servidor.")
                self.after_idle(lambda: self._after_saved(created, record["id"]))

            self.refresh(then=saved)

        self._set_busy(True)
        self.save_button.loading("Salvando...")
        self._message("Salvando...")
        self.runner.submit(operation, success, lambda exc: self._failed(exc, slot), owner=self)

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
        # Fechar o diálogo mantém o registro salvo aberto: nada é recriado nem perdido.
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

    def delete_selected(self):
        if self.selected is None or self.busy:
            return
        record_id, version = self.selected, self.version
        if not self.employee:
            question = ("Excluir este cadastro? Se houver vínculos, será marcado como Excluído e "
                        "ficará indisponível para novos vínculos.")
            if dialogs.confirm(self.editor, "Excluir cadastro", question, yes="Excluir",
                               danger=True, yes_icon="delete"):
                self._delete(record_id, version)
            return

        def checked(counts):
            self._set_busy(False)
            if any(counts.values()):
                self._message(
                    f"Este funcionário possui {counts['atestados']} atestado(s), {counts['cats']} CAT(s) "
                    f"e {counts['anexos']} anexo(s) e não pode ser excluído. Desmarque Ativo e salve "
                    "para inativá-lo, preservando o histórico.", danger=True)
                return
            self.after_idle(confirm)

        def confirm():
            if dialogs.confirm(
                    self.editor, "Excluir funcionário",
                    "Excluir definitivamente este funcionário sem histórico vinculado?",
                    yes="Excluir", danger=True, yes_icon="delete"):
                self._delete(record_id, version)

        self._set_busy(True)
        self._message("Verificando vínculos...")
        self.runner.submit(lambda api=self.api: api.employee_dependencies(record_id), checked,
                           lambda exc: self._failed(exc, None), owner=self)

    def _delete(self, record_id, version):
        slot = (self.resource, "excluir", record_id)
        key = self.intents.key(slot, version)
        resource = self.resource

        def success(result):
            self.intents.finish(slot)
            self.drafts.pop(record_id, None)
            self._set_busy(False)
            self.clear()
            self.editor.hide(keep=False)
            text = ("Cadastro marcado como Excluído; vínculos preservados."
                    if result.get("resultado") == "mantido" else "Cadastro excluído.")
            self.refresh(then=lambda: self.status.configure(text=text, text_color=C["primary"]))

        self._set_busy(True)
        self._message("Excluindo...")
        self.runner.submit(
            lambda api=self.api: api.delete_record(resource, record_id, version, idempotency_key=key),
            success, lambda exc: self._failed(exc, slot), owner=self)

    def _auth_error(self, exc):
        if isinstance(exc, (SessionExpiredError, PinChangeRequiredError)):
            if self.on_auth_error:
                self.on_auth_error(exc)
            return True
        return False

    def _failed(self, exc, slot):
        if slot is not None:
            self.intents.finish(slot, exc)
        self._set_busy(False)
        self.save_button.loading(None)
        if self._auth_error(exc):
            return
        saving = slot is not None and slot[1] == "salvar"
        if saving:
            self.unknown = unknown_outcome(exc)
        self.sync_actions()
        self.sync_save()
        code = exc.code if isinstance(exc, ApiError) else None
        if code == "conflito_versao":
            self._message(
                "Outra pessoa alterou este registro. Nada foi gravado e seus dados digitados foram "
                "mantidos. Clique em Carregar versão atual para conferir e refazer a alteração.",
                danger=True, reload=True)
            self.refresh()
            self.after_idle(self._conflict_dialog)
            return
        if code == "medico_homonimo":
            self._message(exc.message, danger=True)
            candidates = exc.details.get("candidatos", [])
            self.after_idle(lambda: self._resolve_homonym(candidates))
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
        if code == "nao_encontrado":
            self.refresh()

    def _failure_dialog(self, kind, title, message):
        if self.winfo_exists():
            dialogs.notify(self._dialog_parent(), kind, title, message)

    def _conflict_dialog(self):
        if not self.winfo_exists():
            return
        choice = dialogs.show(
            self._dialog_parent(), "warning", "Conflito de edição",
            "Outra pessoa alterou este registro. Nada foi gravado.",
            [("Manter meus dados", "keep", "neutral"),
             ("Carregar versão atual", "reload", "aux", "refresh")], cancel="keep")
        if choice == "reload" and self.winfo_exists():
            self.reload_current()

    def _resolve_homonym(self, candidates):
        choice = self.choose_homonym(candidates)
        if choice is None or not self.winfo_exists():
            return
        if choice is True:
            self.save(allow_homonym=True)
            return

        def show():
            if self.row(choice["id"]) is not None:
                # O nome digitado era o do cadastro escolhido: não há rascunho a manter.
                self.load_record(self.row(choice["id"]))

        self.refresh(then=show)

    def choose_homonym(self, rows):
        """Retorna o cadastro escolhido, True (outro profissional) ou None."""
        window = ctk.CTkToplevel(self)
        window.title("Gaúcha | Nome já cadastrado")
        window.geometry("520x300")
        window.transient(self.winfo_toplevel())
        Label(window, text="Já existe médico com este nome. Escolha um cadastro ou confirme outro "
                           "profissional.", wraplength=460, justify="left").pack(padx=12, pady=12)
        labels = {f'{r["nome"]} [#{r["id"]}]' + ("" if r.get("ativo", True) else " (INATIVO)"): r
                  for r in rows}
        combo = FullClickComboBox(window, values=list(labels) or [""], state="readonly", width=450)
        combo.pack(padx=12, pady=8)
        combo.set(next(iter(labels), ""))
        result = []

        def choose(value):
            result.append(value)
            window.destroy()

        ActionButton(window, "Usar cadastro existente", lambda: choose(labels.get(combo.get())),
                     kind="edit", icon="edit").pack(pady=4)
        ActionButton(window, "É outro profissional", lambda: choose(True),
                     kind="warning", icon="new").pack(pady=4)
        ActionButton(window, "Cancelar", window.destroy, kind="cancel", icon="cancel").pack(pady=4)
        window.bind("<Escape>", lambda _: window.destroy())
        previous = self.grab_current()
        window.update_idletasks()
        window.lift()
        if not window.winfo_viewable():
            window.wait_visibility()
        window.grab_set()
        self.wait_window(window)
        if previous is not None and previous.winfo_exists():
            previous.grab_set()
        return result[0] if result else None
