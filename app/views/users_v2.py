"""Gerenciamento de usuários no cliente v2 (toda gravação via API)."""
from __future__ import annotations

import uuid
import hmac
import secrets

import customtkinter as ctk

from app.client.errors import (
    ApiError,
    PinChangeRequiredError,
    ServerTimeoutError,
    ServerUnavailableError,
    SessionExpiredError,
    TlsError,
)
from app.theme import COLORS as C, FONT
from app.views.account_v2 import friendly_error
from app.views.native_widgets import (
    Button as NativeButton,
    Frame as NativeFrame,
    Label as NativeLabel,
)
from app.views.report_widgets import DataTable


class UsersView(NativeFrame):
    def __init__(
        self,
        master,
        api,
        runner,
        user: dict,
        *,
        on_auth_error=None,
        intents=None,
    ):
        super().__init__(master, fg_color=C["background"])
        self.api = api
        self.runner = runner
        self.user = user
        self.on_auth_error = on_auth_error
        self.busy = False
        self._users: dict[int, dict] = {}
        self._selected_id: int | None = None
        self._select_after_refresh: int | None = None
        self._action_buttons = []
        self._intent_secret, self._retained_idempotency = intents or (secrets.token_bytes(32), {})
        self._active_intent: tuple | None = None
        self.grid_columnconfigure(0, weight=1)

        NativeLabel(
            self,
            text="Gerenciamento de usuários",
            font=(FONT, 22, "bold"),
            text_color=C["text"],
        ).grid(row=0, column=0, sticky="w", padx=12, pady=(8, 2))
        NativeLabel(
            self,
            text=(
                "Contas individuais com login único e PIN de 6 dígitos. "
                "Qualquer usuário autenticado pode criar, editar, desativar e redefinir PIN; "
                "operações sensíveis exigem a confirmação do seu próprio PIN. "
                "Contas não são excluídas e nenhum PIN é exibido."
            ),
            wraplength=760,
            justify="left",
            text_color=C["muted"],
        ).grid(row=1, column=0, sticky="w", padx=12, pady=(0, 8))

        self.status_label = NativeLabel(
            self, text="", wraplength=760, justify="left", text_color=C["muted"]
        )
        self.status_label.grid(row=2, column=0, sticky="w", padx=12, pady=(0, 6))

        self.table = DataTable(
            self,
            [
                "ID",
                "Nome",
                "Login",
                "Situação",
                "Trocar PIN",
                "Criado em",
                "Atualizado em",
            ],
            [55, 190, 140, 90, 90, 150, 150],
            height=7,
        )
        self.table.grid(row=3, column=0, sticky="ew", padx=12, pady=4)
        self.table.tree.bind("<<TreeviewSelect>>", self._on_select, add="+")

        self.refresh_button = NativeButton(
            self,
            text="Atualizar lista",
            fg_color=C["primary"],
            command=self.refresh,
        )
        self.refresh_button.grid(row=4, column=0, sticky="w", padx=12, pady=(2, 10))

        confirmation = NativeFrame(
            self,
            fg_color=C["surface"],
            border_width=1,
            border_color=C["border"],
        )
        confirmation.grid(row=5, column=0, sticky="ew", padx=12, pady=(0, 10))
        NativeLabel(
            confirmation,
            text="Confirmação do responsável",
            font=(FONT, 15, "bold"),
        ).pack(anchor="w", padx=14, pady=(10, 2))
        NativeLabel(
            confirmation,
            text=(
                "Informe seu PIN atual para autorizar criação, edição, desativação "
                "e redefinição de PIN. Ele não é armazenado no cliente."
            ),
            wraplength=700,
            justify="left",
            text_color=C["muted"],
        ).pack(anchor="w", padx=14, pady=(0, 4))
        self.confirm_pin = ctk.CTkEntry(
            confirmation,
            placeholder_text="Seu PIN atual (6 dígitos) *",
            show="*",
            width=300,
            height=34,
        )
        self.confirm_pin.pack(anchor="w", padx=14, pady=(2, 10))

        create = NativeFrame(
            self, fg_color=C["surface"], border_width=1, border_color=C["border"]
        )
        create.grid(row=6, column=0, sticky="ew", padx=12, pady=(0, 10))
        NativeLabel(create, text="Nova conta", font=(FONT, 15, "bold")).pack(
            anchor="w", padx=14, pady=(10, 4)
        )
        self.create_nome = ctk.CTkEntry(
            create, placeholder_text="Nome completo *", width=320, height=34
        )
        self.create_nome.pack(anchor="w", padx=14, pady=3)
        self.create_login = ctk.CTkEntry(
            create, placeholder_text="Login único *", width=320, height=34
        )
        self.create_login.pack(anchor="w", padx=14, pady=3)
        self.create_pin = ctk.CTkEntry(
            create, placeholder_text="PIN da nova conta (6 dígitos) *", show="*",
            width=320, height=34,
        )
        self.create_pin.pack(anchor="w", padx=14, pady=3)
        self.create_pin_confirm = ctk.CTkEntry(
            create, placeholder_text="Confirmar PIN da nova conta *", show="*",
            width=320, height=34,
        )
        self.create_pin_confirm.pack(anchor="w", padx=14, pady=3)
        self.create_button = NativeButton(
            create,
            text="Criar conta",
            fg_color=C["primary"],
            command=self.create_account,
        )
        self.create_button.pack(anchor="w", padx=14, pady=(6, 12))
        self._action_buttons.append(self.create_button)

        selected = NativeFrame(
            self, fg_color=C["surface"], border_width=1, border_color=C["border"]
        )
        selected.grid(row=7, column=0, sticky="ew", padx=12, pady=(0, 10))
        NativeLabel(selected, text="Conta selecionada", font=(FONT, 15, "bold")).pack(
            anchor="w", padx=14, pady=(10, 2)
        )
        self.selected_label = NativeLabel(
            selected,
            text="Selecione uma conta na tabela.",
            text_color=C["muted"],
        )
        self.selected_label.pack(anchor="w", padx=14, pady=(0, 4))
        self.edit_nome = ctk.CTkEntry(
            selected, placeholder_text="Nome completo", width=320, height=34
        )
        self.edit_nome.pack(anchor="w", padx=14, pady=3)
        self.edit_login = ctk.CTkEntry(
            selected, placeholder_text="Login único", width=320, height=34
        )
        self.edit_login.pack(anchor="w", padx=14, pady=3)
        self.edit_ativo = ctk.CTkCheckBox(
            selected,
            text="Conta ativa",
            onvalue=True,
            offvalue=False,
        )
        self.edit_ativo.pack(anchor="w", padx=14, pady=3)
        edit_actions = NativeFrame(selected, fg_color="transparent")
        edit_actions.pack(anchor="w", padx=14, pady=(6, 12))
        self.save_button = NativeButton(
            edit_actions,
            text="Salvar alteração",
            fg_color=C["primary"],
            command=self.save_selected,
        )
        self.save_button.pack(side="left", padx=(0, 8))
        self.deactivate_button = NativeButton(
            edit_actions,
            text="Desativar conta selecionada",
            fg_color=C["danger"],
            command=self.deactivate_selected,
        )
        self.deactivate_button.pack(side="left", padx=(0, 8))
        self._action_buttons.extend((self.save_button, self.deactivate_button))

        reset = NativeFrame(
            self, fg_color=C["surface"], border_width=1, border_color=C["border"]
        )
        reset.grid(row=8, column=0, sticky="ew", padx=12, pady=(0, 12))
        NativeLabel(reset, text="Redefinir PIN da conta selecionada", font=(FONT, 15, "bold")).pack(
            anchor="w", padx=14, pady=(10, 2)
        )
        NativeLabel(
            reset,
            text=(
                "A conta deverá trocar o PIN no próximo acesso e todas as sessões "
                "abertas dessa conta serão revogadas."
            ),
            wraplength=700,
            justify="left",
            text_color=C["muted"],
        ).pack(anchor="w", padx=14, pady=(0, 4))
        self.reset_pin = ctk.CTkEntry(
            reset, placeholder_text="Novo PIN (6 dígitos) *", show="*", width=320, height=34
        )
        self.reset_pin.pack(anchor="w", padx=14, pady=3)
        self.reset_pin_confirm = ctk.CTkEntry(
            reset, placeholder_text="Confirmar novo PIN *", show="*", width=320, height=34
        )
        self.reset_pin_confirm.pack(anchor="w", padx=14, pady=3)
        self.reset_button = NativeButton(
            reset,
            text="Redefinir PIN",
            fg_color=C["accent"],
            text_color=C["text"],
            command=self.reset_selected_pin,
        )
        self.reset_button.pack(anchor="w", padx=14, pady=(6, 12))
        self._action_buttons.append(self.reset_button)

        self.refresh()

    # -- estado e mensagens -------------------------------------------------
    def _alive(self) -> bool:
        try:
            return bool(self.winfo_exists())
        except Exception:
            return False

    def _set_status(self, text: str, danger: bool = False) -> None:
        if not self._alive():
            return
        self.status_label.configure(
            text=text, text_color=C["danger"] if danger else C["primary"]
        )

    def _set_buttons_enabled(self, enabled: bool) -> None:
        state = "normal" if enabled else "disabled"
        for button in self._action_buttons:
            try:
                button.configure(state=state)
            except Exception:
                pass

    def _clear_secrets(self) -> None:
        for field in (
            self.confirm_pin,
            self.create_pin,
            self.create_pin_confirm,
            self.reset_pin,
            self.reset_pin_confirm,
        ):
            try:
                field.delete(0, "end")
            except Exception:
                pass

    def _handle_auth(self, exc: BaseException) -> bool:
        if isinstance(exc, (SessionExpiredError, PinChangeRequiredError)):
            self._clear_secrets()
            if self.on_auth_error:
                self.on_auth_error(exc)
            return True
        return False

    @staticmethod
    def _ambiguous_failure(exc: BaseException) -> bool:
        # Resultado desconhecido: o servidor pode ter aplicado a mutação antes
        # de a comunicação cair. Mantém a mesma chave para a nova tentativa.
        if isinstance(exc, (ServerTimeoutError, ServerUnavailableError, TlsError)):
            return True
        if isinstance(exc, ApiError):
            return exc.status_code >= 500
        return False

    def _key_for(self, action: str, target_id: int | None, fingerprint: tuple) -> str:
        fingerprint = hmac.digest(self._intent_secret, repr(fingerprint).encode(), "sha256")
        slot = (action, target_id)
        retained = self._retained_idempotency.get(slot)
        if retained is not None and retained[0] == fingerprint:
            key = retained[1]
        else:
            key = uuid.uuid4().hex
            self._retained_idempotency[slot] = (fingerprint, key)
        self._active_intent = slot
        return key

    def _finish_error(self, exc: BaseException) -> None:
        if not self._alive():
            return
        self.busy = False
        self._set_buttons_enabled(True)
        self._clear_secrets()
        ambiguous = self._ambiguous_failure(exc)
        if self._active_intent is not None and not ambiguous:
            self._retained_idempotency.pop(self._active_intent, None)
        self._active_intent = None
        if self._handle_auth(exc):
            return
        self._set_status(friendly_error(exc), danger=True)

    def _run(self, operation, on_success) -> None:
        if self.busy:
            return
        self.busy = True
        self._set_buttons_enabled(False)
        self._set_status("Processando...")

        def success(result):
            if not self._alive():
                return
            self.busy = False
            self._set_buttons_enabled(True)
            self._clear_secrets()
            if self._active_intent is not None:
                self._retained_idempotency.pop(self._active_intent, None)
            self._active_intent = None
            on_success(result)

        self.runner.submit(operation, success, self._finish_error, owner=self)

    # -- lista --------------------------------------------------------------
    def refresh(self) -> None:
        if self.busy:
            return
        self._active_intent = None
        self.busy = True
        self._set_buttons_enabled(False)
        if self._alive():
            self._set_status("Carregando usuários...")

        def success(users):
            if not self._alive():
                return
            self.busy = False
            self._set_buttons_enabled(True)
            self._users = {int(user["id"]): user for user in users}
            self.table.populate(
                (
                    user["id"],
                    (
                        user["id"],
                        user["nome"],
                        user["login"],
                        "Ativo" if user["ativo"] else "Inativo",
                        "Sim" if user["trocar_pin"] else "Não",
                        user.get("criado_em", ""),
                        user.get("atualizado_em", ""),
                    ),
                )
                for user in users
            )
            self._set_status(f"{len(users)} conta(s) carregada(s).")
            target = self._select_after_refresh
            self._select_after_refresh = None
            if target is not None and str(target) in self.table.tree.get_children():
                self.table.tree.selection_set(str(target))
                self.table.tree.see(str(target))
                self._load_selected()
            elif self._selected_id is not None:
                self._selected_id = None
                self.selected_label.configure(text="Selecione uma conta na tabela.")

        self.runner.submit(lambda api=self.api: api.list_users(), success, self._finish_error, owner=self)

    def _on_select(self, _event=None) -> None:
        selection = self.table.tree.selection()
        if not selection:
            return
        try:
            self._selected_id = int(selection[0])
        except (TypeError, ValueError):
            self._selected_id = None
            return
        self._load_selected()

    def _load_selected(self) -> None:
        user = self._users.get(self._selected_id)
        if user is None:
            return
        self.selected_label.configure(
            text=f"Conta id {user['id']}: {user['nome']} ({user['login']})"
        )
        self.edit_nome.delete(0, "end")
        self.edit_nome.insert(0, user["nome"])
        self.edit_login.delete(0, "end")
        self.edit_login.insert(0, user["login"])
        if bool(user["ativo"]):
            self.edit_ativo.select()
        else:
            self.edit_ativo.deselect()

    def select_user(self, user_id: int) -> None:
        """Seleciona programaticamente uma conta já carregada."""
        if str(user_id) not in self.table.tree.get_children():
            return
        self.table.tree.selection_set(str(user_id))
        self._on_select()

    # -- operações ----------------------------------------------------------
    def _confirmation(self) -> str:
        pin = self.confirm_pin.get()
        if not pin:
            self._set_status("Informe seu PIN atual para confirmar a operação.", danger=True)
            return ""
        return pin

    def create_account(self) -> None:
        if self.busy:
            return
        nome = self.create_nome.get().strip()
        login = self.create_login.get().strip()
        pin = self.create_pin.get()
        confirm_new = self.create_pin_confirm.get()
        confirmation = self._confirmation()
        if not confirmation:
            return
        if not nome or not login or not pin:
            self._set_status("Preencha nome, login e PIN da nova conta.", danger=True)
            return
        if pin != confirm_new:
            self._set_status("Os PINs da nova conta não coincidem.", danger=True)
            return

        def success(user):
            for field in (self.create_nome, self.create_login):
                field.delete(0, "end")
            self._select_after_refresh = int(user["id"])
            self._set_status(
                f"Conta criada: id {user['id']} • login {user['login']}.", danger=False
            )
            self.refresh()

        key = self._key_for(
            "create", None, (nome, login, pin, confirmation)
        )
        self._run(
            lambda api=self.api: api.create_user(
                nome, login, pin, confirmation, idempotency_key=key
            ),
            success,
        )

    def save_selected(self) -> None:
        if self.busy:
            return
        if self._selected_id is None:
            self._set_status("Selecione uma conta na tabela.", danger=True)
            return
        confirmation = self._confirmation()
        if not confirmation:
            return
        nome = self.edit_nome.get().strip()
        login = self.edit_login.get().strip()
        ativo = bool(self.edit_ativo.get())
        if not nome or not login:
            self._set_status("Informe nome e login válidos.", danger=True)
            return
        target_id = self._selected_id

        def success(user):
            self._select_after_refresh = int(user["id"])
            self._set_status(f"Conta id {user['id']} atualizada.", danger=False)
            self.refresh()

        key = self._key_for(
            "update", target_id, (target_id, nome, login, ativo, confirmation)
        )
        self._run(
            lambda api=self.api: api.update_user(
                target_id,
                confirmation,
                nome=nome,
                login=login,
                ativo=ativo,
                idempotency_key=key,
            ),
            success,
        )

    def deactivate_selected(self) -> None:
        if self.busy:
            return
        if self._selected_id is None:
            self._set_status("Selecione uma conta na tabela.", danger=True)
            return
        confirmation = self._confirmation()
        if not confirmation:
            return
        target_id = self._selected_id

        def success(user):
            self._select_after_refresh = int(user["id"])
            self._set_status(f"Conta id {user['id']} desativada.", danger=False)
            self.refresh()

        key = self._key_for(
            "deactivate", target_id, (target_id, confirmation)
        )
        self._run(
            lambda api=self.api: api.deactivate_user(
                target_id, confirmation, idempotency_key=key
            ),
            success,
        )

    def reset_selected_pin(self) -> None:
        if self.busy:
            return
        if self._selected_id is None:
            self._set_status("Selecione uma conta na tabela.", danger=True)
            return
        confirmation = self._confirmation()
        if not confirmation:
            return
        novo = self.reset_pin.get()
        confirm_new = self.reset_pin_confirm.get()
        if not novo:
            self._set_status("Informe o novo PIN.", danger=True)
            return
        if novo != confirm_new:
            self._set_status("Os PINs informados não coincidem.", danger=True)
            return
        target_id = self._selected_id

        def success(user):
            self._select_after_refresh = int(user["id"])
            self._set_status(
                f"PIN da conta id {user['id']} redefinido; troca obrigatória no próximo acesso.",
                danger=False,
            )
            self.refresh()

        key = self._key_for(
            "reset", target_id, (target_id, novo, confirmation)
        )
        self._run(
            lambda api=self.api: api.reset_pin(
                target_id, novo, confirmation, idempotency_key=key
            ),
            success,
        )
