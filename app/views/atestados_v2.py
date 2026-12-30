"""Atestados do cliente 2.0."""
from __future__ import annotations

from datetime import date
import customtkinter as ctk

from app.services.afastamento import (CAT_SITUACAO, MOTIVOS, STATUS_CAT, TIPOS, TIPOS_CAT,
                                      format_date, infer_period_mode, matching_employees,
                                      period)
from app.services.rules import format_cpf
from app.services.text_rules import search_key
from app.theme import COLORS as C, FONTS
from app.views import dialogs
from app.views.cid_picker_v2 import pick_cids
from app.views.documents_base import CAT_BADGES, CAT_MARKS, DocumentView
from app.views.doctor_dialog_v2 import DoctorDialog
from app.views.form_fields import FullClickComboBox, field_label, set_required
from app.views.native_widgets import Frame, Label
from app.views.record_selector import RecordSelector
from app.views.ui import ActionButton
from app.services import operational_time

NO_DOCTOR = "Não informado"
BY_DAYS, BY_END = "Quantidade de dias", "Data de término"


def employee_label(emp):
    return f'{emp["nome"]} | {format_cpf(emp["cpf"])}' + ("" if emp["ativo"] else " (inativo)")


def readonly_text(master, height):
    box = ctk.CTkTextbox(master, height=height, fg_color=C["background"], text_color=C["text"],
                         border_width=0, wrap="word")  # sem borda: não parece campo editável
    box.configure(state="disabled")
    return box


def set_text(box, text):
    box.configure(state="normal")
    box.delete("1.0", "end")
    box.insert("1.0", text)
    box.configure(state="disabled")


class AtestadosView(DocumentView):
    resource = "atestados"
    title = "Atestado"
    new_label = "Novo atestado"
    heading_new, heading_edit = "Novo atestado", "Editar atestado"
    description = "Atestados e declarações, com períodos, CID, médico e anexos."
    badges = CAT_BADGES
    search_hint = "Buscar histórico: nome, CPF, unidade, cargo, tipo, motivo, CID ou situação"
    filter_labels = ["Unidade", "Cargo", "Tipo", "Motivo", "Situação", "CAT"]
    columns = [("nome", "Funcionário", 160, 3), ("cpf", "CPF", 118, 0), ("unidade", "Unidade", 120, 1),
               ("cargo", "Cargo", 100, 1), ("inicio", "Início", 92, 0), ("termino", "Término", 92, 0),
               ("dias", "Dias", 50, 0), ("cat", "CAT", 130, 0), ("tipo", "Tipo", 160, 1),
               ("motivo", "Motivo", 150, 1), ("situacao", "Situação", 120, 0), ("cid", "CID", 70, 0),
               ("medico", "Médico", 150, 1)]

    # -- lista ---------------------------------------------------------------
    def load_data(self, api):
        data = {"main": api.list_documents("atestados")}
        data["funcionarios"] = api.list_records("funcionarios")
        data["medicos"] = api.list_records("medicos")
        return data

    def apply_lookups(self):
        for label, key in (("Unidade", "unidade_historica"), ("Cargo", "cargo_historico")):
            self.filters.options(label, sorted({search_key(r[key]) for r in self.rows}))
        self.filters.options("Tipo", TIPOS.values())
        self.filters.options("Motivo", MOTIVOS.values())
        self.filters.options("Situação", sorted({r["situacao"] for r in self.rows}))
        self.filters.options("CAT", CAT_SITUACAO.values())
        if self.form is not None:
            # Atualiza somente as opções; o que foi digitado é preservado.
            self._describe_employee()
            self._fill_doctors(self.doctor_id)

    def row_values(self, r):
        doctor = ""
        if r["medico_id"]:
            doctor = r["medico_nome"] + (" (EXCLUIDO)" if r["medico_excluido"] else "")
        return (r["nome"], format_cpf(r["cpf"]), r["unidade_historica"], r["cargo_historico"],
                format_date(r["inicio"]), format_date(r["termino"]), r["dias"],
                CAT_MARKS[r["cat_situacao"]], TIPOS[r["tipo"]], MOTIVOS[r["motivo"]], r["situacao"],
                ", ".join(c["codigo"] for c in r["cids"]), doctor)

    def row_matches(self, r, matches):
        return matches(Unidade=r["unidade_historica"], Cargo=r["cargo_historico"],
                       Tipo=TIPOS[r["tipo"]], Motivo=MOTIVOS[r["motivo"]], Situação=r["situacao"],
                       CAT=CAT_SITUACAO[r["cat_situacao"]])

    def search_text(self, row, values):
        return " ".join(map(str, (*values, row["cpf"],
                                  " ".join(c["descricao"] for c in row["cids"]))))

    # -- formulário -----------------------------------------------------------
    def build_form(self, form):
        self.employee_id = self.doctor_id = None
        self.cids: list = []
        self.cats: list = []
        self.selector = None
        self.doctor_map = {NO_DOCTOR: None}

        who = self.section(self.left, "Identificação")
        field_label(who, "Funcionário", True).grid(row=0, column=0, sticky="w", padx=(0, 8), pady=2)
        self.employee_button = ActionButton(who, "Selecionar funcionário...", self.pick_employee,
                                            kind="neutral", icon="search", anchor="w")
        self.employee_button.grid(row=0, column=1, sticky="ew", pady=2)
        self.employee_text = Label(who, text="", text_color=C["muted"], justify="left",
                                   wraplength=420)
        self.employee_text.grid(row=1, column=1, sticky="w")

        leave = self.section(self.left, "Informações do afastamento")
        self.kind = self._combo(leave, "Tipo", 0, list(TIPOS.values()), self._kind_changed)
        self.reason = self._combo(leave, "Motivo", 1, list(MOTIVOS.values()), self._changed)
        self.absence = ctk.CTkCheckBox(leave, text="Gera afastamento em dias",
                                       command=self._mode_changed, fg_color=C["primary"],
                                       hover_color=C["primary_hover"], text_color=C["text"])
        self.absence.grid(row=2, column=1, sticky="w", pady=3)
        self.start = self._entry(leave, "Início (DD/MM/AAAA)", 3, required=True)
        self.mode = self._combo(leave, "Calcular por", 4, [BY_DAYS, BY_END], self._mode_picked)
        self.value_label = field_label(leave, BY_DAYS, True)
        self.value_label.grid(row=5, column=0, sticky="w", padx=(0, 8), pady=2)
        self.value = ctk.CTkEntry(leave, height=30, border_color=C["border"])
        self.value.grid(row=5, column=1, sticky="ew", pady=2)
        self.minutes = self._entry(leave, "Minutos (opcional)", 6)
        self.calculation = Label(leave, text="", text_color=C["primary"], wraplength=540,
                                 justify="left", font=FONTS["small"])
        self.calculation.grid(row=7, column=0, columnspan=2, sticky="w", pady=(2, 0))

        extra = self.section(self.right, "Informações complementares")
        field_label(extra, "CID").grid(row=0, column=0, sticky="nw", padx=(0, 8), pady=2)
        self.cid_text = Label(extra, text=NO_DOCTOR, justify="left", wraplength=300, anchor="w")
        self.cid_text.grid(row=0, column=1, sticky="w", pady=2)
        self.cid_button = ActionButton(extra, "Dicionário CID", self.pick_cid, kind="edit",
                                       icon="book")
        self.cid_button.grid(row=0, column=2, sticky="e", pady=2)
        field_label(extra, "Médico").grid(row=1, column=0, sticky="w", padx=(0, 8), pady=2)
        self.doctor = FullClickComboBox(extra, values=[NO_DOCTOR], state="readonly", height=30,
                                        border_color=C["border"], command=self._doctor_picked)
        self.doctor.grid(row=1, column=1, sticky="ew", padx=(0, 6), pady=2)
        self.doctor_button = ActionButton(extra, "Cadastrar médico", self.add_doctor, icon="new")
        self.doctor_button.grid(row=1, column=2, sticky="e", pady=2)
        field_label(extra, "Observações").grid(row=2, column=0, sticky="nw", padx=(0, 8), pady=2)
        self.notes = ctk.CTkTextbox(extra, height=56, fg_color=C["notes_background"],
                                    text_color=C["text"], border_width=1,
                                    border_color=C["notes_border"])
        self.notes.grid(row=2, column=1, columnspan=2, sticky="ew", pady=2)
        self.cat_title = Label(extra, text="CAT vinculada", justify="left")
        self.cat_title.grid(row=3, column=0, sticky="nw", padx=(0, 8), pady=2)
        self.cat_notes = readonly_text(extra, 62)
        self.cat_notes.grid(row=3, column=1, columnspan=2, sticky="ew", pady=2)
        self.add_attachments(self.right)
        for field in (self.start, self.value, self.minutes):
            field.bind("<KeyRelease>", lambda _: self._changed())
            field.bind("<<Paste>>", lambda _: self.after_idle(self._changed), add="+")
        self.notes.bind("<KeyRelease>", lambda _: self.sync_save())
        self.notes.bind("<<Paste>>", lambda _: self.after_idle(self.sync_save), add="+")
        self._show_cats([])

    def _entry(self, parent, label, row, required=False):
        caption = field_label(parent, label, required)
        caption.grid(row=row, column=0, sticky="w", padx=(0, 8), pady=2)
        field = ctk.CTkEntry(parent, height=30, border_color=C["border"])
        field.grid(row=row, column=1, sticky="ew", pady=2)
        field.required_label = caption
        return field

    def _combo(self, parent, label, row, values, command):
        caption = field_label(parent, label, True)
        caption.grid(row=row, column=0, sticky="w", padx=(0, 8), pady=2)
        field = FullClickComboBox(parent, values=values, command=command, state="readonly",
                                  height=30, border_color=C["border"])
        field.grid(row=row, column=1, sticky="ew", pady=2)
        field.required_label = caption
        return field

    def form_widgets(self):
        return [self.employee_button, self.kind, self.reason, self.absence, self.start, self.mode,
                self.value, self.minutes, self.doctor, self.notes, self.cid_button,
                self.doctor_button]

    # -- funcionário ------------------------------------------------------------
    def _employees(self):
        return self.lookups.get("funcionarios", {}).get("itens", [])

    def _employee(self, employee_id):
        return next((e for e in self._employees() if e["id"] == employee_id), None)

    def _describe_employee(self):
        emp = self._employee(self.employee_id)
        record = self.row(self.selected) if self.selected is not None else None
        label, text = "Selecionar funcionário...", ""
        if record is not None:
            label = record["nome"]
            text = (f'Unidade no registro: {record["unidade_historica"]}  |  '
                    f'Cargo: {record["cargo_historico"]}')
        elif emp:
            label = emp["nome"] + ("" if emp["ativo"] else " (inativo)")
            text = (f'Unidade: {emp["unidade"]}' + (" (EXCLUIDO)" if emp["unidade_excluida"] else "")
                    + f'  |  Cargo: {emp["cargo"]}'
                    + (" (EXCLUIDO)" if emp["cargo_excluido"] else ""))
        elif self.employee_id is not None:
            text = "Este funcionário não está mais disponível. Selecione novamente."
        self.employee_button.configure(text=label)
        self.employee_text.configure(text=text)

    def pick_employee(self):
        if self.selected is not None or self.busy:
            return

        def load(api):
            return api.list_records("funcionarios")["itens"]

        def chosen(emp):
            rows = self._employees()
            if self._employee(emp["id"]) is None:
                rows.append(emp)
            else:
                rows[rows.index(self._employee(emp["id"]))] = emp
            self.employee_id = emp["id"]
            self._describe_employee()
            self.sync_save()
            self._fit()

        self.selector = RecordSelector(
            self, title="Selecionar funcionário", table_id="seletor_funcionarios",
            columns=[("nome", "Nome", 220, 3), ("cpf", "CPF", 118, 0),
                     ("unidade", "Unidade", 130, 1), ("cargo", "Cargo", 120, 1),
                     ("situacao", "Situação", 100, 0)],
            rows=self._employees(), load=load, selected=self.employee_id,
            row_values=lambda e: (e["nome"], format_cpf(e["cpf"]), e["unidade"], e["cargo"],
                                  "● Ativo" if e["ativo"] else "○ Inativo"),
            search=matching_employees,
            filters=[("Unidade", lambda e: search_key(e["unidade"])),
                     ("Cargo", lambda e: search_key(e["cargo"]))],
            search_hint="Pesquisar por nome ou CPF", on_confirm=chosen)

    # -- CAT vinculada ------------------------------------------------------------
    def show_details(self, record):
        self._show_cats(record.get("cats", []))

    def _show_cats(self, cats):
        self.cats = list(cats)
        if not cats:
            self.cat_title.grid_remove()
            self.cat_notes.grid_remove()
            return
        set_text(self.cat_notes, "\n".join(
            f'{TIPOS_CAT[c["tipo"]]} • {STATUS_CAT[c["status"]]}'
            + (f' nº {c["numero"]}' if c["numero"] else "")
            + f': {c["observacoes"] or "sem observação complementar"}' for c in cats)
            + "\n(Observação complementar: editável no Controle de CAT.)")
        self.cat_title.grid()
        self.cat_notes.grid()

    def removal_warning(self):
        return ("este documento também deixará de aparecer na CAT vinculada a este atestado."
                if self.cats else "")

    # -- período ------------------------------------------------------------------
    def _changed(self, _=None):
        self._preview()
        self.sync_save()

    def _kind_changed(self, _=None):
        if self.kind.get() == TIPOS["comparecimento"]:
            self.absence.deselect()
        self._mode_changed()

    def _mode_picked(self, _=None):
        raw = self.value.get().strip()
        if (self.mode.get() == BY_DAYS and "/" in raw) or (
                self.mode.get() == BY_END and raw and "/" not in raw):
            self.value.delete(0, "end")
        self._mode_changed()

    def _mode_changed(self):
        self.after_fill()
        self._changed()

    def after_fill(self):
        if self.form is None or self.busy:
            return
        absence = bool(self.absence.get())
        self.absence.configure(
            state="disabled" if self.kind.get() == TIPOS["comparecimento"] else "normal")
        self.mode.configure(state="readonly" if absence else "disabled")
        set_required(self.mode.required_label, "Calcular por", absence)
        self.value.configure(state="normal" if absence else "disabled")
        self.minutes.configure(state="disabled" if absence else "normal")
        # Só o que se aplica aparece; o que foi digitado continua no campo oculto.
        for widget in (self.mode.required_label, self.mode, self.value_label, self.value):
            widget.grid() if absence else widget.grid_remove()
        for widget in (self.minutes.required_label, self.minutes):
            widget.grid_remove() if absence else widget.grid()
        self.employee_button.configure(state="disabled" if self.selected is not None else "normal")

    def _period(self):
        mode = "dias" if self.mode.get() == BY_DAYS else "termino"
        absence = bool(self.absence.get())
        if absence:
            mode = infer_period_mode(self.value.get(), mode)
            if mode == "termino" and self.mode.get() == BY_DAYS:
                self.mode.set(BY_END)
        set_required(self.value_label, BY_END if mode == "termino" else BY_DAYS, absence)
        return period(self.start.get(), self.value.get(), mode, absence)

    def _preview(self):
        try:
            _, end, days, ret = self._period()
        except ValueError as exc:
            self.calculation.configure(text=str(exc), text_color=C["danger"])
            return
        self.calculation.configure(
            text=f"Término: {end:%d/%m/%Y} | {days} dia(s) corrido(s) | Retorno: {ret:%d/%m/%Y}"
            if ret else "Sem afastamento em dias • duração opcional em minutos",
            text_color=C["primary"])

    # -- CID e médico ---------------------------------------------------------------
    def _render_cids(self):
        self.cid_text.configure(text="\n".join(
            f'{r["codigo"]} — {r["descricao"]}' for r in self.cids) or NO_DOCTOR)

    def pick_cid(self):
        def chosen(rows):
            self.cids = rows
            self._render_cids()
            self.sync_save()
            self._fit()

        pick_cids(self, self.cids, chosen)

    def _fill_doctors(self, doctor_id):
        self.doctor_id = doctor_id
        rows = self.lookups.get("medicos", {}).get("itens", [])
        self.doctor_map = {NO_DOCTOR: None}
        for r in rows:
            usable = r["ativo"] and not r["excluido"]
            if usable or (r["id"] == doctor_id and self.selected is not None):
                suffix = " (EXCLUIDO)" if r["excluido"] else "" if r["ativo"] else " (INATIVO)"
                # O número só aparece quando é o que distingue homônimos.
                homonym = sum(o["nome"] == r["nome"] for o in rows) > 1
                number = f' [#{r["id"]}]' if homonym else ""
                self.doctor_map[f'{r["nome"]}{number}{suffix}'] = r["id"]
        label = next((k for k, v in self.doctor_map.items() if v == doctor_id), None)
        if label is None:  # o vínculo histórico continua mesmo sem o cadastro atual
            label = f"Médico #{doctor_id}"
            self.doctor_map[label] = doctor_id
        self.doctor.configure(values=list(self.doctor_map))
        self.doctor.set(label)

    def _doctor_picked(self, _=None):
        self.doctor_id = self.doctor_map.get(self.doctor.get())
        self.sync_save()

    def add_doctor(self):
        def saved(doctor):
            def select():
                self._fill_doctors(doctor["id"])
                self.sync_save()
            self.refresh(then=select)

        DoctorDialog(self, saved)

    # -- valores ------------------------------------------------------------------
    def blank_values(self):
        return {"funcionario_id": None, "tipo": "medico", "motivo": "doenca_comum",
                "afastamento": True, "modo": BY_DAYS, "inicio": operational_time.today().strftime("%d/%m/%Y"),
                "valor": "1", "minutos": "", "observacoes": "", "cids": [], "medico_id": None}

    def record_values(self, r):
        return {"funcionario_id": r["funcionario_id"], "tipo": r["tipo"], "motivo": r["motivo"],
                "afastamento": r["afastamento"], "modo": BY_DAYS, "inicio": format_date(r["inicio"]),
                "valor": str(r["dias"] or 1),
                "minutos": "" if r["minutos"] is None else str(r["minutos"]),
                "observacoes": r["observacoes"] or "", "cids": [dict(c) for c in r["cids"]],
                "medico_id": r["medico_id"]}

    def typed(self):
        return {"funcionario_id": self.employee_id,
                "tipo": next(k for k, v in TIPOS.items() if v == self.kind.get()),
                "motivo": next(k for k, v in MOTIVOS.items() if v == self.reason.get()),
                "afastamento": bool(self.absence.get()), "modo": self.mode.get(),
                "inicio": self.start.get(), "valor": self.value.get(),
                "minutos": self.minutes.get(), "observacoes": self.notes.get("1.0", "end-1c"),
                "cids": [dict(c) for c in self.cids], "medico_id": self.doctor_id}

    def fill(self, values):
        def set_entry(field, text):
            field.configure(state="normal")
            field.delete(0, "end")
            field.insert(0, text)

        self.employee_id = values["funcionario_id"]
        self._show_cats([])
        self.kind.set(TIPOS[values["tipo"]])
        self.reason.set(MOTIVOS[values["motivo"]])
        self.absence.configure(state="normal")
        self.absence.select() if values["afastamento"] else self.absence.deselect()
        self.mode.set(values["modo"])
        set_entry(self.start, values["inicio"])
        set_entry(self.value, values["valor"])
        set_entry(self.minutes, values["minutos"])
        self.notes.configure(state="normal")
        self.notes.delete("1.0", "end")
        self.notes.insert("1.0", values["observacoes"])
        self.cids = [dict(c) for c in values["cids"]]
        self._render_cids()
        self._describe_employee()
        self._fill_doctors(values["medico_id"])
        self.after_fill()
        self._preview()

    def payload(self):
        if self.employee_id is None:
            raise ValueError("Selecione um funcionário.")
        start, end, _, _ = self._period()
        absence = bool(self.absence.get())
        raw = self.minutes.get().strip()
        if not absence and raw and (not raw.isascii() or not raw.isdecimal() or len(raw) > 4
                                    or not 1 <= int(raw) <= 1440):
            raise ValueError("Informe a duração em minutos inteiros entre 1 e 1440.")
        typed = self.typed()
        return {"funcionario_id": self.employee_id, "inicio": start.isoformat(),
                "termino": end.isoformat(), "tipo": typed["tipo"], "motivo": typed["motivo"],
                "afastamento": absence, "minutos": int(raw) if not absence and raw else None,
                "observacoes": typed["observacoes"], "cids": [c["codigo"] for c in self.cids],
                "medico_id": self.doctor_id}

    # -- gravação e exclusão ----------------------------------------------------------
    def _resolve_overlap(self, message):
        if not self.winfo_exists():
            return
        if dialogs.confirm(
                self.editor, "Período sobreposto",
                message + ".\nDeseja registrar mesmo assim? Os dias coincidentes não serão "
                          "duplicados no painel.", yes="Registrar mesmo assim", no="Revisar"):
            self.save(allow_overlap=True)
        else:
            self._message(message + ". Nada foi gravado.", danger=True)

    def delete_selected(self):
        if self.selected is None or self.busy:
            return
        record_id, version = self.selected, self.version
        attachments = [a["id"] for a in self.panel.items]
        if not dialogs.confirm(
                self.editor, "Excluir atestado",
                f"Excluir definitivamente o atestado #{record_id}? Os {len(attachments)} anexo(s) e "
                "os vínculos de CID deste atestado também serão removidos. Cópias em backups "
                "anteriores permanecem.", yes="Excluir", danger=True, yes_icon="delete"):
            return
        slot = (self.resource, "excluir", record_id)
        key = self.intents.key(slot, [version, attachments])

        def success(_):
            self.intents.finish(slot)
            self.drafts.pop(record_id, None)
            self._set_busy(False)
            self.clear()
            self.editor.hide(keep=False)
            self.refresh(then=lambda: self.status.configure(
                text="Atestado excluído.", text_color=C["primary"]))

        def failure(exc):
            code = getattr(exc, "code", None)
            self._failed(exc, slot)
            if code == "anexos_alterados":
                self.reload_current()

        self._set_busy(True)
        self._message("Excluindo...")
        self.runner.submit(
            lambda api=self.api: api.delete_document(record_id, version, attachments,
                                                     idempotency_key=key),
            success, failure, owner=self)
