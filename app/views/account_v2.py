"""Troca obrigatória/voluntária do próprio PIN no cliente v2."""
from __future__ import annotations

import customtkinter as ctk
from app.theme import COLORS as C, FONT
from app.views.ui import ActionButton
from app.views.native_widgets import (
    Frame as NativeFrame,
    Label as NativeLabel,
)
from app.client.errors import (
    ApiError,
    PinChangeRequiredError,
    ServerTimeoutError,
    ServerUnavailableError,
    SessionExpiredError,
    TlsError,
    EnvironmentMismatchError,
    IncompatibleServerError,
)


def friendly_error(exc: BaseException) -> str:
    if isinstance(exc, SessionExpiredError):
        return "Sessão expirada. Entre novamente."
    if isinstance(exc, PinChangeRequiredError):
        return "É necessário alterar o PIN antes de continuar."
    if isinstance(exc, ServerUnavailableError):
        return "Servidor indisponível. Verifique a conexão e tente novamente."
    if isinstance(exc, ServerTimeoutError):
        return "Tempo limite excedido ao comunicar com o servidor."
    if isinstance(exc, TlsError):
        return "Certificado TLS do servidor não confiável."
    if isinstance(exc, (IncompatibleServerError, EnvironmentMismatchError)):
        return str(exc)
    if isinstance(exc, ApiError):
        if exc.status_code == 429:
            extra = f" Aguarde {exc.retry_after}s." if exc.retry_after else ""
            return f"{exc.message}{extra}"
        return exc.message
    if isinstance(exc, ValueError):
        return str(exc)
    return "Não foi possível concluir a operação."


class AccountView(NativeFrame):
    def __init__(
        self,
        master,
        api,
        runner,
        user: dict,
        *,
        mandatory: bool = False,
        on_changed=None,
        on_auth_error=None,
    ):
        super().__init__(master, fg_color=C["background"])
        self.api = api
        self.runner = runner
        self.user = user
        self.mandatory = mandatory
        self.on_changed = on_changed
        self.on_auth_error = on_auth_error
        self.busy = False
        self.grid_columnconfigure(0, weight=1)
        NativeLabel(
            self,
            text=f"Conta: {user.get('nome', '')} ({user.get('usuario', '')})",
            font=(FONT, 17, "bold"),
        ).grid(row=0, column=0, sticky="w", pady=(0, 8))
        self.notice = NativeLabel(
            self,
            text="",
            wraplength=680,
            justify="left",
            text_color=C["danger"],
        )
        self.notice.grid(row=1, column=0, sticky="w", pady=(0, 8))
        form = NativeFrame(self, fg_color=C["surface"], border_width=1, border_color=C["border"])
        form.grid(row=2, column=0, sticky="ew")
        NativeLabel(form, text="Alterar PIN", font=(FONT, 15, "bold")).pack(
            anchor="w", padx=16, pady=(14, 6)
        )
        NativeLabel(
            form,
            text="O PIN tem exatamente 6 dígitos numéricos. A alteração encerra as demais sessões desta conta.",
            wraplength=620,
            justify="left",
            text_color=C["muted"],
        ).pack(anchor="w", padx=16, pady=(0, 8))
        self.current_pin = ctk.CTkEntry(
            form, placeholder_text="PIN atual *", show="*", width=330, height=35
        )
        self.current_pin.pack(anchor="w", padx=16, pady=4)
        self.new_pin = ctk.CTkEntry(
            form, placeholder_text="Novo PIN (6 dígitos) *", show="*", width=330, height=35
        )
        self.new_pin.pack(anchor="w", padx=16, pady=4)
        self.confirm_pin = ctk.CTkEntry(
            form, placeholder_text="Confirmar novo PIN *", show="*", width=330, height=35
        )
        self.confirm_pin.pack(anchor="w", padx=16, pady=4)
        self.change_button = ActionButton(form, "Alterar PIN", self.submit, icon="key")
        self.change_button.pack(anchor="w", padx=16, pady=(8, 14))
        self.info = NativeLabel(
            self, text="", wraplength=680, justify="left", text_color=C["danger"]
        )
        self.info.grid(row=3, column=0, sticky="w", pady=(10, 0))
        self.update_mandatory(mandatory)

    def update_mandatory(self, mandatory: bool) -> None:
        self.mandatory = mandatory
        self.notice.configure(
            text=(
                "Troca obrigatória de PIN: as demais operações ficam indisponíveis até concluir esta alteração."
                if mandatory
                else ""
            )
        )

    def _set_fields_state(self, state: str) -> None:
        for field in (self.current_pin, self.new_pin, self.confirm_pin):
            field.configure(state=state)
        self.change_button.configure(
            state=state, text="Alterando..." if state == "disabled" else "Alterar PIN"
        )

    def _clear_secrets(self) -> None:
        for field in (self.current_pin, self.new_pin, self.confirm_pin):
            field.delete(0, "end")

    def submit(self) -> None:
        if self.busy:
            return
        atual = self.current_pin.get()
        novo = self.new_pin.get()
        confirm = self.confirm_pin.get()
        if not atual or not novo or not confirm:
            self.info.configure(text="Preencha o PIN atual, o novo PIN e a confirmação.", text_color=C["danger"])
            return
        if novo != confirm:
            self.info.configure(text="Os PINs informados não coincidem.", text_color=C["danger"])
            return
        self.busy = True
        self._set_fields_state("disabled")
        self.info.configure(text="Alterando PIN...", text_color=C["muted"])
        self.runner.submit(
            lambda api=self.api: api.change_pin(atual, novo),
            self._success,
            self._failure,
            owner=self,
        )

    def _success(self, _result) -> None:
        if not self.winfo_exists():
            return
        self.busy = False
        self._set_fields_state("normal")
        self._clear_secrets()
        self.user["trocar_pin"] = False
        self.update_mandatory(False)
        self.info.configure(text="PIN alterado com sucesso.", text_color=C["primary"])
        if self.on_changed:
            self.on_changed()

    def _failure(self, exc: BaseException) -> None:
        if not self.winfo_exists():
            return
        self.busy = False
        self._set_fields_state("normal")
        if isinstance(exc, (SessionExpiredError, PinChangeRequiredError)):
            if self.on_auth_error:
                self.on_auth_error(exc)
                return
        self._clear_secrets()
        self.info.configure(text=friendly_error(exc), text_color=C["danger"])
