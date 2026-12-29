"""Consulta ao dicionário CID do servidor e cadastro manual."""
from __future__ import annotations

import customtkinter as ctk

from app.client.errors import PinChangeRequiredError, SessionExpiredError
from app.theme import COLORS as C, FONT
from app.views import dialogs
from app.views.account_v2 import friendly_error
from app.views.form_fields import FullClickComboBox, field_label
from app.views.native_widgets import Frame, Label
from app.views.ui import ActionButton, SmartTable, entry, watch

ORIGINS = {"Importado": "importado", "Manual": "manual"}


class CidDialog(ctk.CTkToplevel):
    TABLE_ID = "cid_dicionario"

    def __init__(self, parent):
        super().__init__(parent, fg_color=C["background"])
        self.api, self.runner, self.intents = parent.api, parent.runner, parent.intents
        self.on_auth_error = parent.on_auth_error
        self.parent_grab = parent.grab_current()
        self._sequence = 0
        self._debounce = None
        self.saving = False
        self.title("Gaúcha | Dicionário CID")
        width = min(880, self.winfo_screenwidth() - 40)
        height = min(620, self.winfo_screenheight() - 90)
        dialogs.center_over(parent, self, width, height)
        self.minsize(min(720, width), min(500, height))
        self.protocol("WM_DELETE_WINDOW", self.close)
        self.bind("<Escape>", lambda _: self.close())
        self.transient(parent.winfo_toplevel())
        self.grid_columnconfigure(0, weight=1)
        self.grid_rowconfigure(3, weight=1)
        Label(self, text="Dicionário CID", font=(FONT, 20, "bold")).grid(
            row=0, column=0, sticky="w", padx=16, pady=(12, 0))
        Label(self, text="CID-10 importado / códigos manuais • registre apenas o CID do documento. "
                         "Não atribua diagnóstico.", wraplength=740, justify="left").grid(
            row=1, column=0, sticky="w", padx=16, pady=4)
        search = Frame(self, fg_color="transparent")
        search.grid(row=2, column=0, sticky="ew", padx=16, pady=4)
        search.grid_columnconfigure(0, weight=1)
        self.query = entry(search, placeholder_text="Pesquisar código ou condição")
        self.query.grid(row=0, column=0, sticky="ew", padx=(0, 6))
        self.query.bind("<KeyRelease>", lambda _: self.schedule_search())
        self.origin = FullClickComboBox(search, values=["Todas as origens", *ORIGINS],
                                        state="readonly", width=155, command=lambda _: self.search())
        self.origin.set("Todas as origens")
        self.origin.grid(row=0, column=1)
        self.table = SmartTable(self, [("codigo", "CID", 90, 0), ("descricao", "Descrição", 360, 1),
                                       ("origem", "Origem", 110, 0)],
                                height=6, empty="Nenhum código encontrado.",
                                table_id=self.TABLE_ID)
        self.table.grid(row=3, column=0, sticky="nsew", padx=16, pady=4)
        self.detail = Label(self, text="", wraplength=740, justify="left")
        self.detail.grid(row=4, column=0, sticky="w", padx=16)

        manual = Frame(self, fg_color=C["surface"], border_width=1, border_color=C["border"])
        manual.grid(row=5, column=0, sticky="ew", padx=16, pady=8)
        manual.grid_columnconfigure(1, weight=1)
        field_label(manual, "Código conforme documento", True).grid(row=0, column=0, sticky="w", padx=10, pady=4)
        self.code = ctk.CTkEntry(manual, width=140)
        self.code.grid(row=0, column=1, sticky="w", padx=10, pady=4)
        field_label(manual, "Descrição conferida na fonte", True).grid(row=1, column=0, sticky="w", padx=10, pady=4)
        self.description = ctk.CTkEntry(manual)
        self.description.grid(row=1, column=1, sticky="ew", padx=10, pady=4)
        Label(manual, text="Cadastro manual, não validado pelo catálogo oficial.",
              text_color=C["danger"]).grid(row=2, column=0, columnspan=2, sticky="w", padx=10)
        self.save_button = ActionButton(manual, "Cadastrar CID", self.save, icon="save")
        self.save_button.grid(row=2, column=1, sticky="e", padx=10, pady=(2, 6))
        watch(self.sync_save, self.code, self.description)
        self.sync_save()
        self.footer_close = ActionButton(self, "Fechar", self.close, kind="neutral", icon="cancel")
        self.footer_close.grid(row=6, column=0, sticky="e", padx=16, pady=(0, 10))
        self.update_idletasks()
        self.lift()
        if not self.winfo_viewable():
            self.wait_visibility()
        self.grab_set()
        self.search()

    def sync_save(self):
        ready = not self.saving and self.code.get().strip() and self.description.get().strip()
        self.save_button.configure(state="normal" if ready else "disabled")

    def has_unsaved(self):
        return bool(self.saving or self.code.get().strip() or self.description.get().strip())

    def close(self):
        if self.has_unsaved() and not dialogs.discard(
                self, "O código digitado ainda não foi confirmado como salvo. Fechar mesmo assim?"):
            return
        if self.winfo_exists():
            self.destroy()

    def destroy(self):
        if self._debounce is not None:
            self.after_cancel(self._debounce)
            self._debounce = None
        super().destroy()

    def schedule_search(self):
        if self._debounce is not None:
            self.after_cancel(self._debounce)
        self._debounce = self.after(250, self.search)

    def search(self):
        self._debounce = None
        self._sequence += 1
        sequence = self._sequence
        query, origin = self.query.get(), ORIGINS.get(self.origin.get(), "")
        self.detail.configure(text="Consultando...", text_color=C["muted"])

        def success(data):
            if sequence != self._sequence:
                return  # resposta de uma pesquisa já substituída
            self.show_rows(data["itens"])
            self.detail.configure(
                text=f'{data["total"]} resultado(s) • exibindo até 200 de {data["catalogo"]} códigos'
                if data["catalogo"] else
                "Dicionário vazio. Importe a tabela oficial em Configurações ou solicite à "
                "administração técnica.")

        self.runner.submit(lambda api=self.api: api.search_cid(query, origin), success,
                           lambda exc: self._failed(exc, None), owner=self)

    def show_rows(self, rows):
        self.table.populate((row["codigo"], (row["codigo"], row["descricao"], row["origem"]))
                            for row in rows)

    def save(self):
        if self.saving:
            return
        code, description = self.code.get().strip(), self.description.get().strip()
        if not code or not description:
            self.detail.configure(text="Informe o código e a descrição.", text_color=C["danger"])
            return
        slot = ("cid", "salvar", None)
        key = self.intents.key(slot, [code, description])
        self.saving = True
        self.sync_save()

        def success(saved):
            self.intents.finish(slot)
            self.saving = False
            self.code.delete(0, "end")
            self.description.delete(0, "end")
            self.query.delete(0, "end")
            self.query.insert(0, saved)
            self.origin.set("Todas as origens")
            self.search()

        self.runner.submit(
            lambda api=self.api: api.add_manual_cid(code, description, idempotency_key=key),
            success, lambda exc: self._failed(exc, slot), owner=self)

    def _failed(self, exc, slot):
        if slot is not None:
            self.intents.finish(slot, exc)
            self.saving = False
            self.sync_save()
        if isinstance(exc, (SessionExpiredError, PinChangeRequiredError)):
            if self.on_auth_error:
                self.on_auth_error(exc)
            return
        self.detail.configure(text=friendly_error(exc), text_color=C["danger"])
