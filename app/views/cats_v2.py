"""Controle interno de CAT no cliente 2.0. Não transmite ao eSocial."""
from __future__ import annotations

import customtkinter as ctk

from app.services.afastamento import (CAT_SITUACAO, MOTIVOS, STATUS_CAT, TIPOS, TIPOS_CAT,
                                      format_date, matching_cat_records, parse_date)
from app.services.text_rules import search_key
from app.theme import COLORS as C
from app.views.atestados_v2 import readonly_text, set_text
from app.views.documents_base import CAT_BADGES, CAT_MARKS, DocumentView
from app.views.form_fields import FullClickComboBox, field_label, set_required
from app.views.native_widgets import Label
from app.views.record_selector import RecordSelector
from app.views.ui import ActionButton


def duration_text(target):
    if target["afastamento"]:
        return f'{target["dias"]} dia(s)'
    return f'{target["minutos"]} min' if target["minutos"] else "Sem afastamento"


def target_label(target):
    return f'{target["nome"]} — {format_date(target["inicio"])} — {MOTIVOS[target["motivo"]]}'


class CatsView(DocumentView):
    resource = "cats"
    title = "Controle de CAT"
    new_label = "Nova CAT"
    heading_new, heading_edit = "Nova CAT", "Editar CAT"
    description = ("Controle interno • qualquer atestado pode ser vinculado; avalie a necessidade "
                   "da CAT. Não transmite ao eSocial.")
    search_hint = "Pesquisar CAT por nome, unidade, número ou situação"
    filter_labels = ["Unidade", "Cargo", "Tipo", "Situação"]
    columns = [("nome", "Funcionário", 170, 3), ("atestado", "Início do atestado", 90, 0),
               ("unidade", "Unidade", 120, 1), ("motivo", "Motivo", 160, 1), ("tipo", "Tipo", 110, 1),
               ("status", "Situação", 90, 0), ("numero", "Número", 110, 1),
               ("emissao", "Emissão", 95, 0)]

    def load_data(self, api):
        return {"main": api.list_documents("cats"), "atestados": api.cat_targets()}

    def apply_lookups(self):
        for label, key in (("Unidade", "unidade_historica"), ("Cargo", "cargo_historico")):
            self.filters.options(label, sorted({search_key(r[key]) for r in self.rows}))
        self.filters.options("Tipo", TIPOS_CAT.values())
        self.filters.options("Situação", STATUS_CAT.values())
        if self.form is not None:
            self._describe()

    def row_values(self, r):
        return (r["nome"], format_date(r["inicio"]), r["unidade_historica"], MOTIVOS[r["motivo"]],
                TIPOS_CAT[r["tipo"]], STATUS_CAT[r["status"]], r["numero"] or "",
                format_date(r["data_emissao"]) if r["data_emissao"] else "")

    def row_matches(self, r, matches):
        return matches(Unidade=r["unidade_historica"], Cargo=r["cargo_historico"],
                       Tipo=TIPOS_CAT[r["tipo"]], Situação=STATUS_CAT[r["status"]])

    def build_form(self, form):
        self.atestado_id = None
        self.selector = None
        self._origin_sequence = 0

        source = self.section(self.left, "Atestado de origem")
        field_label(source, "Atestado", True).grid(row=0, column=0, sticky="w", padx=(0, 8), pady=2)
        self.target_button = ActionButton(source, "Selecionar atestado...", self.pick_target,
                                          kind="neutral", icon="search", anchor="w")
        self.target_button.grid(row=0, column=1, sticky="ew", pady=2)
        self.detail = Label(source, text="", text_color=C["muted"], wraplength=440,
                            justify="left")
        self.detail.grid(row=1, column=1, sticky="w")

        data = self.section(self.left, "Dados da CAT")
        self.kind = self._combo(data, "Tipo de CAT", 0, list(TIPOS_CAT.values()))
        self.state_field = self._combo(data, "Situação", 1, list(STATUS_CAT.values()))
        self.number_label, self.number = self._entry(data, "Número", 2)
        self.issued_label, self.issued = self._entry(data, "Emissão (DD/MM/AAAA)", 3)

        notes = self.section(self.right, "Observações")
        notes.grid_columnconfigure(0, weight=1)
        Label(notes, text="Observação do atestado de origem (somente leitura)",
              text_color=C["muted"]).grid(row=0, column=0, columnspan=2, sticky="w")
        self.origin_notes = readonly_text(notes, 48)
        self.origin_notes.grid(row=1, column=0, columnspan=2, sticky="ew", pady=(0, 4))
        Label(notes, text="Observação complementar da CAT").grid(row=2, column=0, columnspan=2,
                                                                sticky="w")
        self.notes = ctk.CTkTextbox(notes, height=56, fg_color=C["notes_background"],
                                    text_color=C["text"], border_width=1,
                                    border_color=C["notes_border"])
        self.notes.grid(row=3, column=0, columnspan=2, sticky="ew")
        self.add_attachments(self.right, show_origin=True, height=4)
        for field in (self.number, self.issued, self.notes):
            field.bind("<KeyRelease>", lambda _: self.sync_save())
            field.bind("<<Paste>>", lambda _: self.after_idle(self.sync_save), add="+")

    def _combo(self, parent, label, row, values):
        field_label(parent, label, True).grid(row=row, column=0, sticky="w", padx=(0, 8), pady=2)
        field = FullClickComboBox(parent, values=values, state="readonly", height=30,
                                  border_color=C["border"], command=lambda _: self._status_changed())
        field.grid(row=row, column=1, sticky="ew", pady=2)
        return field

    def _entry(self, parent, label, row):
        caption = field_label(parent, label)
        caption.grid(row=row, column=0, sticky="w", padx=(0, 8), pady=2)
        field = ctk.CTkEntry(parent, height=30, border_color=C["border"])
        field.grid(row=row, column=1, sticky="ew", pady=2)
        return caption, field

    def form_widgets(self):
        return [self.target_button, self.kind, self.state_field, self.number, self.issued,
                self.notes]

    def _targets(self):
        return self.lookups.get("atestados", {}).get("itens", [])

    def _target(self):
        return next((r for r in self._targets() if r["id"] == self.atestado_id), None)

    def _describe(self):
        target = self._target()
        label, text = "Selecionar atestado...", ""
        if target:
            label = target_label(target)
            text = (f'{target["unidade_historica"]} | {target["cargo_historico"]}\n'
                    f'{TIPOS[target["tipo"]]} • {duration_text(target)}')
        elif self.atestado_id is not None:
            text = "Atestado indisponível. Selecione novamente."
        self.target_button.configure(text=label)
        self.detail.configure(text=text)

    def pick_target(self):
        if self.selected is not None or self.busy:
            return

        def load(api):
            return api.cat_targets()["itens"]

        def chosen(target):
            rows = self._targets()
            current = next((r for r in rows if r["id"] == target["id"]), None)
            if current is None:
                rows.append(target)
            else:
                rows[rows.index(current)] = target
            self.atestado_id = target["id"]
            self._describe()
            self._load_origin()
            self.sync_save()
            self._fit()

        self.selector = RecordSelector(
            self, title="Selecionar atestado", table_id="seletor_atestados",
            columns=[("nome", "Funcionário", 190, 3), ("unidade", "Unidade", 120, 1),
                     ("inicio", "Início", 92, 0), ("tipo", "Tipo", 130, 1),
                     ("motivo", "Motivo", 140, 1), ("duracao", "Duração", 90, 0),
                     ("cat", "CAT", 130, 0)],
            rows=self._targets(), load=load, selected=self.atestado_id, badges=CAT_BADGES,
            row_values=lambda r: (r["nome"], r["unidade_historica"], format_date(r["inicio"]),
                                  TIPOS[r["tipo"]], MOTIVOS[r["motivo"]], duration_text(r),
                                  CAT_MARKS[r["cat_situacao"]]),
            search=matching_cat_records,
            filters=[("Unidade", lambda r: search_key(r["unidade_historica"])),
                     ("Tipo", lambda r: TIPOS[r["tipo"]]),
                     ("CAT", lambda r: CAT_SITUACAO[r["cat_situacao"]])],
            search_hint="Pesquisar por funcionário, CPF, unidade ou data", on_confirm=chosen)

    # -- observação e documentos do atestado --------------------------------------
    def _show_origin(self, origin):
        if origin is None:
            set_text(self.origin_notes, "")
            self.panel.set_shared([], None)
            return
        set_text(self.origin_notes, origin["observacoes"] or "Sem observação no atestado.")
        self.panel.set_shared(origin["anexos"], origin["id"])

    def show_details(self, record):
        self._origin_sequence += 1
        self._show_origin(record["atestado"])

    def _load_origin(self):
        """CAT nova: traz o que já existe no atestado, sem copiar nada."""
        self._origin_sequence += 1
        sequence, atestado_id = self._origin_sequence, self.atestado_id
        self._show_origin(None)
        if atestado_id is None:
            return
        set_text(self.origin_notes, "Carregando...")

        def success(record):
            if sequence == self._origin_sequence:
                self._show_origin({"id": atestado_id, "observacoes": record["observacoes"],
                                   "anexos": record["anexos"]})

        def failure(exc):
            if self._auth_error(exc) or sequence != self._origin_sequence:
                return
            set_text(self.origin_notes, "Não foi possível consultar o atestado. " + str(exc))

        self.runner.submit(lambda api=self.api: api.document("atestados", atestado_id), success,
                           failure, owner=self)

    def _status_changed(self):
        self.after_fill()
        self.sync_save()

    def after_fill(self):
        if self.form is None or self.busy:
            return
        issued = self.state_field.get() == STATUS_CAT["emitida"]
        set_required(self.number_label, "Número", issued)
        set_required(self.issued_label, "Emissão (DD/MM/AAAA)", issued)
        for field in (self.number, self.issued):
            field.configure(state="normal")
            if not issued:
                field.delete(0, "end")
                field.configure(state="disabled")
        self.target_button.configure(state="disabled" if self.selected is not None else "normal")

    def blank_values(self):
        return {"atestado_id": None, "tipo": "inicial", "status": "pendente", "numero": "",
                "emissao": "", "observacoes": ""}

    def record_values(self, r):
        return {"atestado_id": r["atestado_id"], "tipo": r["tipo"], "status": r["status"],
                "numero": r["numero"] or "",
                "emissao": format_date(r["data_emissao"]) if r["data_emissao"] else "",
                "observacoes": r["observacoes"] or ""}

    def typed(self):
        return {"atestado_id": self.atestado_id,
                "tipo": next(k for k, v in TIPOS_CAT.items() if v == self.kind.get()),
                "status": next(k for k, v in STATUS_CAT.items() if v == self.state_field.get()),
                "numero": self.number.get(), "emissao": self.issued.get(),
                "observacoes": self.notes.get("1.0", "end-1c")}

    def fill(self, values):
        self.atestado_id = values["atestado_id"]
        self.kind.set(TIPOS_CAT[values["tipo"]])
        self.state_field.set(STATUS_CAT[values["status"]])
        for field, key in ((self.number, "numero"), (self.issued, "emissao")):
            field.configure(state="normal")
            field.delete(0, "end")
            field.insert(0, values[key])
        self.notes.configure(state="normal")
        self.notes.delete("1.0", "end")
        self.notes.insert("1.0", values["observacoes"])
        self._describe()
        if self.selected is None:
            self._load_origin()
        self.after_fill()

    def payload(self):
        typed = self.typed()
        if self.atestado_id is None:
            raise ValueError("Selecione um atestado.")
        issued = None
        number = ""
        if typed["status"] == "emitida":
            number = typed["numero"].strip()
            if not number:
                raise ValueError("Informe o número da CAT.")
            issued = parse_date(typed["emissao"]).isoformat()
        return {"atestado_id": self.atestado_id, "tipo": typed["tipo"], "status": typed["status"],
                "numero": number, "data_emissao": issued, "observacoes": typed["observacoes"]}
