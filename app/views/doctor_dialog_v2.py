"""Cadastro rápido de médico a partir do atestado, sem sair do formulário."""
from __future__ import annotations

import customtkinter as ctk

from app.client.errors import PinChangeRequiredError, SessionExpiredError
from app.theme import COLORS as C, FONTS
from app.views import dialogs
from app.views.account_v2 import friendly_error
from app.views.form_fields import field_label
from app.views.native_widgets import Frame, Label
from app.views.ui import ActionButton, entry, watch


class DoctorDialog(ctk.CTkToplevel):
    def __init__(self, parent, on_saved):
        super().__init__(parent, fg_color=C["background"])
        self.parent, self.on_saved = parent, on_saved
        self.saving = False
        self.previous_grab = self.grab_current()
        self.title("Gaúcha | Cadastrar médico")
        self.resizable(False, False)
        self.transient(parent.editor)
        self.protocol("WM_DELETE_WINDOW", self.close)
        self.bind("<Escape>", lambda _: self.close())
        Label(self, text="Cadastrar médico", font=FONTS["heading"]).pack(anchor="w", padx=16, pady=(14, 6))
        field_label(self, "Nome do médico", True).pack(anchor="w", padx=16)
        self.name = entry(self, width=420)
        self.name.pack(fill="x", padx=16, pady=(2, 6))
        self.message = Label(self, text="", wraplength=420, justify="left", text_color=C["danger"])
        self.message.pack(anchor="w", padx=16)
        actions = Frame(self)
        actions.pack(fill="x", padx=16, pady=(6, 14))
        self.save_button = ActionButton(actions, "Salvar", self.save, icon="save", state="disabled")
        self.save_button.pack(side="left")
        ActionButton(actions, "Cancelar", self.close, kind="cancel", icon="cancel").pack(side="right")
        watch(self.sync_save, self.name)
        self.name.bind("<Return>", lambda _: self.save())
        self.update_idletasks()
        self.lift()
        if not self.winfo_viewable():
            self.wait_visibility()
        self.grab_set()
        self.name.focus_set()

    def sync_save(self):
        self.save_button.configure(
            state="normal" if self.name.get().strip() and not self.saving else "disabled")

    def close(self):
        if not self.saving:
            self.destroy()

    def destroy(self):
        previous = self.previous_grab
        super().destroy()
        try:
            if previous is not None and previous.winfo_exists() and previous.winfo_viewable():
                previous.grab_set()
        except Exception:
            pass

    def save(self, allow_homonym=False):
        name = self.name.get().strip()
        if self.saving or not name:
            return
        data = {"nome": name, "ativo": True, "permitir_homonimo": allow_homonym}
        slot = ("medicos", "salvar", "atestado")
        key = self.parent.intents.key(slot, data)
        self.saving = True
        self.sync_save()

        def success(record):
            self.parent.intents.finish(slot)
            self.destroy()
            self.on_saved(record)

        def failure(exc):
            self.parent.intents.finish(slot, exc)
            self.saving = False
            self.sync_save()
            if isinstance(exc, (SessionExpiredError, PinChangeRequiredError)):
                self.parent.on_auth_error(exc)
                return
            if getattr(exc, "code", None) == "medico_homonimo":
                if dialogs.confirm(self, "Nome já cadastrado",
                                   "Já existe médico com este nome. Para usar o cadastro existente, "
                                   "cancele e escolha na lista de médicos.",
                                   yes="É outro profissional", no="Cancelar"):
                    self.save(allow_homonym=True)
                return
            self.message.configure(text=friendly_error(exc))

        self.parent.runner.submit(
            lambda api=self.parent.api: api.create_record("medicos", data, idempotency_key=key),
            success, failure, owner=self)
