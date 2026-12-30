"""Tela de login remota: mesma identidade visual, sem banco local."""
from __future__ import annotations


import customtkinter as ctk
from app.theme import APP_NAME, COLORS as C, FONT
from app.views.ui import ActionButton
from app.views.native_widgets import (
    Frame as NativeFrame,
    Label as NativeLabel,
)


class LoginView(NativeFrame):
    def __init__(self, root, on_submit, on_cancel, on_check_connection,
                 environment="desenvolvimento"):
        super().__init__(root, fg_color=C["background"], corner_radius=0)
        self.root = root
        self.on_submit = on_submit
        self.on_cancel = on_cancel
        self.on_check_connection = on_check_connection
        self.busy = False
        self.login_state = "pending"
        self.login_result = []
        self.grid_columnconfigure(0, weight=1)
        NativeLabel(
            self, text="Gaúcha", font=(FONT, 32, "bold"), text_color=C["primary"]
        ).pack(pady=(20, 4))
        NativeLabel(
            self, text="Controle de Atestados", font=(FONT, 18, "bold")
        ).pack(pady=(0, 10))
        # Rótulos fixos: o texto de ajuda do campo some quando ele recebe o foco.
        NativeLabel(self, text="Usuário *").pack()
        self.user_field = ctk.CTkEntry(self, width=320, height=36)
        self.user_field.pack(pady=5)
        NativeLabel(self, text="PIN (6 dígitos) *").pack()
        self.password_field = ctk.CTkEntry(self, show="*", width=320, height=36)
        self.password_field.pack(pady=5)
        self.submit_button = ActionButton(self, "Entrar", self.submit, icon="check")
        self.submit_button.pack(pady=(10, 4), ipadx=110)
        self.connection_label = NativeLabel(
            self, text="Conexão: verificando servidor...", text_color=C["muted"]
        )
        self.connection_label.pack(pady=(2, 2))
        self.info_label = NativeLabel(
            self,
            text="* Campos obrigatórios." + {
                "producao": " Acesso autorizado.",
                "homologacao": " HOMOLOGAÇÃO: use somente dados fictícios.",
            }.get(environment, " Use somente dados fictícios neste ambiente."),
            wraplength=360,
            text_color=C["danger"],
        )
        self.info_label.pack(pady=4)
        self.cancel_button = ActionButton(self, "Cancelar", self.cancel, kind="cancel",
                                          icon="cancel")
        self.cancel_button.pack(pady=4)
        self._return_binding = root.bind("<Return>", self._on_return, add="+")
        self._window_close_handler = None

    def _on_return(self, _event=None):
        self.submit()
        return "break"

    def set_connection(self, state: str, text: str) -> None:
        colors = {
            "connected": C["primary"],
            "checking": C["muted"],
            "offline": C["danger"],
            "tls": C["danger"],
        }
        self.connection_label.configure(
            text=text, text_color=colors.get(state, C["muted"])
        )

    def set_message(self, text: str, danger: bool = False) -> None:
        self.info_label.configure(
            text=text, text_color=C["danger"] if danger else C["muted"]
        )

    def begin_request(self) -> None:
        self.busy = True
        self.login_state = "busy"
        self.user_field.configure(state="disabled")
        self.password_field.configure(state="disabled")
        self.submit_button.configure(state="disabled", text="Entrando...")
        self.set_message("Autenticando no servidor...", danger=False)

    def finish_request(self) -> None:
        self.busy = False
        self.login_state = "pending"
        self.user_field.configure(state="normal")
        self.password_field.configure(state="normal")
        self.submit_button.configure(state="normal", text="Entrar")

    def show_error(self, message: str) -> None:
        self.finish_request()
        # Preserva o usuário (não sensível); limpa o PIN digitado.
        self.password_field.delete(0, "end")
        self.set_message(message, danger=True)
        try:
            self.password_field.focus_set()
        except Exception:
            pass

    def mark_accepted(self) -> None:
        self.busy = False
        self.login_state = "accepted"
        self.login_result.append(True)
        self.user_field.configure(state="disabled")
        self.password_field.configure(state="disabled")
        self.submit_button.configure(state="disabled", text="Entrar")

    def submit(self, _event=None):
        if self.busy or self.login_state == "accepted":
            return
        username = self.user_field.get().strip()
        pin = self.password_field.get()
        if not username or not pin:
            self.set_message("Informe usuário e PIN.", danger=True)
            return
        self.begin_request()
        self.on_submit(username, pin)

    def check_connection(self) -> None:
        self.on_check_connection()

    def cancel(self) -> None:
        if self.busy:
            self.login_state = "cancelled"
        self.on_cancel()

    def destroy(self):
        try:
            if self._return_binding:
                self.root.unbind("<Return>", self._return_binding)
        except Exception:
            pass
        super().destroy()
