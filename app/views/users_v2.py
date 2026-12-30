"""Gerenciamento de usuários no cliente 2.0: lista e modais, toda gravação via API.

O responsável por cada operação é sempre o usuário da sessão, identificado pelo
servidor. Criar conta, mudar login ou situação e redefinir ou alterar PIN pedem o
PIN atual; mudar só o nome, não. PINs digitados vivem apenas nos campos e são
apagados após o uso.
"""
from __future__ import annotations

from datetime import datetime, timezone

import customtkinter as ctk

from app.client.errors import PinChangeRequiredError, SessionExpiredError
from app.client.intents import Intents, unknown_outcome
from app.services.text_rules import search_key
from app.theme import COLORS as C, FONTS
from app.views import dialogs
from app.views.account_v2 import friendly_error
from app.views.form_fields import field_label, required_hint
from app.views.native_widgets import Frame, Label
from app.views.ui import STATUS_TEXT, ActionButton, FormModal, SmartTable, entry, watch
from app.services import operational_time

COLUMNS = [("nome", "Nome", 180, 3), ("login", "Login", 130, 2), ("situacao", "Situação", 100, 0),
           ("troca", "Troca de PIN", 105, 0), ("criado", "Criada em", 125, 0),
           ("atualizado", "Atualizada em", 125, 0)]
CREATE_SLOT = ("usuarios", "criar", None)


def local_time(value):
    """Datas do SQLite (UTC) no formato e fuso locais."""
    try:
        stamp = datetime.strptime(value, "%Y-%m-%d %H:%M:%S").replace(tzinfo=timezone.utc)
    except (TypeError, ValueError):
        return value or ""
    return stamp.astimezone(operational_time.ZONE).strftime("%d/%m/%Y %H:%M")


class _AccountDialog(FormModal):
    """Base dos modais de conta: ocupado, mensagens e erros de sessão."""

    def __init__(self, view, title, width=440):
        super().__init__(view, title, width, on_close=self.request_close)
        self.view = view
        self.api, self.runner, self.intents = view.api, view.runner, view.intents
        self.busy = False
        self.fields: list = []
        self.actions: list = []
        self.form = Frame(self.body, fg_color=C["surface"], border_width=1, border_color=C["border"])
        self.form.grid(row=0, column=0, sticky="ew")
        self.form.grid_columnconfigure(0, weight=1)
        self.message = None
        self._row = 0

    def _add(self, widget, pady=(0, 2)):
        widget.grid(row=self._row, column=0, sticky="ew", padx=14, pady=pady)
        self._row += 1
        return widget

    def _input(self, label, secret=False):
        self._add(field_label(self.form, label, True), (8, 2))
        field = self._add(entry(self.form, show="•" if secret else ""))
        self.fields.append(field)
        return field

    def _footer(self, save_text, save_command, save_icon="save"):
        self.message = self._add(Label(self.form, text="", wraplength=390, justify="left"), (8, 10))
        self.save_button = ActionButton(self.footer, save_text, save_command, icon=save_icon)
        self.save_button.pack(side="left")
        self.cancel_button = ActionButton(self.footer, "Cancelar", self.request_close,
                                          kind="cancel", icon="cancel")
        self.cancel_button.pack(side="right")
        self.actions += [self.save_button, self.cancel_button]
        self.bind("<Return>", self._submit_key, add="+")
        self._save_command = save_command

    def _submit_key(self, event):
        if event.widget.winfo_class() == "Entry":
            self._save_command()

    def say(self, text, danger=False):
        self.message.configure(text=text, text_color=C["danger"] if danger else C["primary"])
        if self.winfo_viewable():
            self.fit_content()

    def set_busy(self, busy, text="Salvando..."):
        self.busy = busy
        state = "disabled" if busy else "normal"
        for widget in self.fields + self.actions:
            widget.configure(state=state)
        self.save_button.loading(text if busy else None)

    def show(self):
        self.open()
        self.fields[0].focus_set()

    def has_unsaved(self):
        return self.busy

    def request_close(self):
        if self.busy:
            self.say("Aguarde a resposta do servidor.", danger=True)
            return
        self.destroy()

    def destroy(self):
        for field in getattr(self, "secrets", ()):
            if field.winfo_exists():
                field.delete(0, "end")
        super().destroy()

    def clear_secrets(self):
        for field in getattr(self, "secrets", ()):
            field.delete(0, "end")

    def failed(self, exc, slot=None, unknown_hint=""):
        if slot is not None:
            self.intents.finish(slot, exc)
        self.set_busy(False)
        self.clear_secrets()
        if isinstance(exc, (SessionExpiredError, PinChangeRequiredError)):
            self.view.auth_error(exc)
            return
        text = friendly_error(exc)
        if unknown_outcome(exc):
            text += " " + unknown_hint
        self.say(text, danger=True)


class UserDialog(_AccountDialog):
    """Nova conta (`account=None`) ou edição."""

    def __init__(self, view, account=None):
        super().__init__(view, "Novo usuário" if account is None else "Editar usuário")
        self.account = account
        self.secrets = []
        self.heading = self._add(Label(self.form, text="", font=FONTS["heading"]), (12, 0))
        self._add(required_hint(self.form), (0, 0))
        self.nome = self._input("Nome completo")
        self.login = self._input("Login")
        self.active = None
        if account is None:
            self.heading.configure(text="Novo usuário")
            self.pin = self._input("PIN inicial (6 dígitos)", secret=True)
            self.pin_confirm = self._input("Confirmar PIN inicial", secret=True)
            self.secrets = [self.pin, self.pin_confirm]
            self._add(Label(self.form, text="Situação: ● Ativa (contas novas são criadas ativas).",
                            text_color=C["muted"]), (10, 0))
            self._footer("Salvar", self.save)
        else:
            self.heading.configure(text="Editar usuário")
            self.active = ctk.CTkCheckBox(self.form, text="Conta ativa", fg_color=C["primary"],
                                          hover_color=C["primary_hover"], text_color=C["text"])
            self._add(self.active, (10, 0))
            self.fields.append(self.active)
            own = account["id"] == view.user_id
            self.pin_button = ActionButton(
                self.form, "Alterar meu PIN" if own else "Redefinir PIN", self.open_pin,
                kind="warning", icon="key")
            self._add(self.pin_button, (12, 0))
            self.pin_button.grid_configure(sticky="w")
            self.actions.append(self.pin_button)
            self._footer("Salvar", self.save)
        watched = [self.nome, self.login, *self.secrets]
        if self.active is not None:
            watched.append(self.active)
        watch(self.sync_save, *watched)
        self._fill()

    def _fill(self):
        for field in (self.nome, self.login):
            field.delete(0, "end")
        self.clear_secrets()
        if self.account is not None:
            self.nome.insert(0, self.account["nome"])
            self.login.insert(0, self.account["login"])
            self.active.select() if self.account["ativo"] else self.active.deselect()
        self.baseline = self._values()
        self.sync_save()

    def sync_save(self):
        """Salvar só com dados obrigatórios válidos e, na edição, alguma alteração."""
        values = self._values()
        ready = not self.busy and bool(values["nome"] and values["login"])
        if self.account is None:
            pin = self.pin.get()
            ready = ready and len(pin) == 6 and pin.isdigit() and pin == self.pin_confirm.get()
        else:
            ready = ready and values != getattr(self, "baseline", values)
        self.save_button.configure(state="normal" if ready else "disabled")

    def set_busy(self, busy, text="Salvando..."):
        super().set_busy(busy, text)
        self.sync_save()

    def _values(self):
        values = {"nome": self.nome.get().strip(), "login": self.login.get().strip()}
        if self.active is not None:
            values["ativo"] = bool(self.active.get())
        return values

    def has_unsaved(self):
        return self.busy or self._values() != self.baseline or any(f.get() for f in self.secrets)

    def request_close(self):
        if not self.busy and self.has_unsaved() and not dialogs.discard(
                self, "Descartar o preenchimento deste usuário?"):
            return
        if self.winfo_exists():
            super().request_close()

    def open_pin(self):
        if not self.busy:
            self.view.open_pin(self.account, parent=self)

    def save(self):
        if self.busy:
            return
        values = self._values()
        if not values["nome"] or not values["login"]:
            self.say("Informe nome e login.", danger=True)
            return
        if self.account is None:
            self._create(values)
        else:
            self._update(values)

    def _create(self, values):
        pin, again = self.pin.get(), self.pin_confirm.get()
        if not pin:
            self.say("Informe o PIN inicial da nova conta.", danger=True)
            return
        if pin != again:
            self.say("Os PINs da nova conta não coincidem.", danger=True)
            return
        confirmation = self._ask_pin()
        if confirmation is None:
            return
        key = self.intents.key(CREATE_SLOT, [values["nome"], values["login"], pin])
        api = self.api
        self.set_busy(True)
        self.say("Salvando...")
        self.runner.submit(
            lambda: api.create_user(values["nome"], values["login"], pin, confirmation,
                                    idempotency_key=key),
            lambda account: self._saved(account, CREATE_SLOT, created=True),
            lambda exc: self.failed(
                exc, CREATE_SLOT, "Repita informando o mesmo PIN: a conta não será criada duas "
                                  "vezes."),
            owner=self)

    def _ask_pin(self):
        """PIN de confirmação, pedido só na hora do envio e nunca guardado na tela."""
        confirmation = dialogs.ask_pin(self)
        if confirmation is None or not self.winfo_exists() or self.busy:
            return None
        return confirmation

    def _update(self, values):
        changes = {k: v for k, v in values.items() if v != self.baseline[k]}
        if not changes:
            self.say("Nenhuma alteração para salvar.")
            return
        target = self.account["id"]
        own = target == self.view.user_id
        if changes.get("ativo") is False and not dialogs.confirm(
                self, "Desativar usuário",
                f"Desativar a conta {self.account['login']}? As sessões abertas serão encerradas."
                + (" Esta é a sua conta: você voltará para a tela de acesso." if own else ""),
                yes="Desativar", danger=True):
            return
        confirmation = None
        if "login" in changes or "ativo" in changes:
            confirmation = self._ask_pin()
            if confirmation is None:
                return
        slot = ("usuarios", "editar", target)
        key = self.intents.key(slot, changes)
        api = self.api
        self.set_busy(True)
        self.say("Salvando...")
        self.runner.submit(
            lambda: api.update_user(target, confirmacao_pin=confirmation, idempotency_key=key,
                                    **changes),
            lambda account: self._saved(account, slot, created=False),
            lambda exc: self.failed(
                exc, slot, "Salve novamente sem alterar os campos ou confira a lista."),
            owner=self)

    def _saved(self, account, slot, *, created):
        self.intents.finish(slot)
        self.set_busy(False)
        self.clear_secrets()
        view = self.view
        own = account["id"] == view.user_id
        view.note(f"Conta {account['login']} {'criada' if created else 'atualizada'}.",
                  select=account["id"])
        if own and view.on_self_changed:
            view.on_self_changed(account)
        if own and not account["ativo"]:
            self.destroy()
            view.refresh()
            return
        self.account = None if created else account
        self._fill()
        self.say("Cadastro salvo no servidor.")
        view.refresh()
        self.after_idle(lambda: self._after_saved(created))

    def _after_saved(self, created):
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
        choice = dialogs.show(self, "success", title, message, buttons, cancel="stay", focus="again")
        if not self.winfo_exists():
            return
        # Em nova conta o formulário já está em branco: nada pode ser enviado de novo.
        if choice == "close" or (created and choice == "stay"):
            self.destroy()


class PinDialog(_AccountDialog):
    """Alteração do próprio PIN ou redefinição do PIN de outra conta."""

    def __init__(self, view, account):
        self.own = account["id"] == view.user_id
        super().__init__(view, "Alterar meu PIN" if self.own else "Redefinir PIN")
        self.account = account
        self._add(Label(self.form, text=f"{account['nome']} ({account['login']})",
                        font=FONTS["heading"], wraplength=390, justify="left"), (12, 2))
        self._add(Label(
            self.form, wraplength=390, justify="left", text_color=C["muted"],
            text="O PIN tem 6 dígitos. A alteração encerra as demais sessões desta conta."
            if self.own else
            "A conta deverá trocar o PIN no próximo acesso e todas as suas sessões serão "
            "encerradas."), (0, 0))
        if self.own:
            self.current = self._input("PIN atual", secret=True)
        self.new = self._input("Novo PIN (6 dígitos)", secret=True)
        self.again = self._input("Confirmar novo PIN", secret=True)
        if not self.own:
            self.current = self._input("Seu PIN atual (confirmação)", secret=True)
        self.secrets = [self.current, self.new, self.again]
        self._footer("Alterar PIN" if self.own else "Redefinir PIN", self.save, "key")

    def save(self):
        if self.busy:
            return
        current, new, again = self.current.get(), self.new.get(), self.again.get()
        if not (current and new and again):
            self.say("Preencha todos os campos de PIN.", danger=True)
            return
        if new != again:
            self.say("Os PINs informados não coincidem.", danger=True)
            return
        api, target = self.api, self.account["id"]
        if self.own:
            slot = None
            operation = lambda: api.change_pin(current, new)  # noqa: E731
            hint = "O PIN pode ter sido alterado: se o atual for recusado, use o novo."
            done = "Seu PIN foi alterado. As demais sessões foram encerradas."
        else:
            slot = ("usuarios", "pin", target)
            key = self.intents.key(slot, [new])
            operation = lambda: api.reset_pin(target, new, current, idempotency_key=key)  # noqa: E731
            hint = "Repita informando os mesmos PINs: a redefinição não será aplicada duas vezes."
            done = (f"PIN de {self.account['login']} redefinido; troca obrigatória no próximo "
                    "acesso.")

        def success(_result):
            if slot is not None:
                self.intents.finish(slot)
            view = self.view
            view.note(done, select=target)
            parent = self.parent_dialog
            self.destroy()
            view.refresh()
            view.after_idle(lambda: dialogs.notify(
                parent if parent is not None and parent.winfo_exists() else view,
                "success", "PIN atualizado", done))

        self.set_busy(True, "Enviando...")
        self.say("Enviando...")
        self.runner.submit(operation, success, lambda exc: self.failed(exc, slot, hint), owner=self)

    parent_dialog = None

    def destroy(self):
        parent = self.parent_dialog
        super().destroy()
        if parent is not None and parent.winfo_exists() and parent.winfo_viewable():
            parent.grab_set()


class UsersView(Frame):
    def __init__(self, master, api, runner, user: dict, *, on_auth_error=None, intents=None,
                 on_self_changed=None):
        super().__init__(master, fg_color=C["background"])
        self.api, self.runner, self.user = api, runner, user
        self.on_auth_error, self.on_self_changed = on_auth_error, on_self_changed
        self.intents = Intents(*intents) if intents else Intents()
        self.busy = False
        self._users: dict[int, dict] = {}
        self._select_after_refresh = None
        self._note = ""
        self.dialog = self.pin_dialog = None
        self.grid_columnconfigure(0, weight=1)
        self.grid_rowconfigure(3, weight=1)

        Label(self, text="Contas individuais de acesso. Contas não são excluídas, apenas "
                         "desativadas, e nenhum PIN é exibido.", text_color=C["muted"],
              wraplength=760, justify="left").grid(row=0, column=0, sticky="w", pady=(0, 8))
        bar = Frame(self)
        bar.grid(row=1, column=0, sticky="ew", pady=(0, 8))
        self.new_button = ActionButton(bar, "Novo usuário", self.open_new, icon="new")
        self.new_button.pack(side="left", padx=(0, 8))
        self.edit_button = ActionButton(bar, "Editar selecionado", self.open_edit, kind="edit",
                                        icon="edit", state="disabled")
        self.edit_button.pack(side="left")
        self.refresh_button = ActionButton(bar, "Atualizar lista", self.refresh, kind="aux",
                                           icon="refresh")
        self.refresh_button.pack(side="right")
        self.search = entry(self, placeholder_text="Pesquisar por nome ou login")
        self.search.grid(row=2, column=0, sticky="ew", pady=(0, 8))
        self.search.bind("<KeyRelease>", lambda _: self.render())
        self.table = SmartTable(self, COLUMNS, empty="Nenhum usuário encontrado.",
                                table_id="usuarios")
        self.table.grid(row=3, column=0, sticky="nsew")
        self.status_label = Label(self, text="", wraplength=760, justify="left",
                                  text_color=C["muted"])
        self.status_label.grid(row=4, column=0, sticky="w", pady=(6, 0))
        tree = self.table.tree
        tree.bind("<<TreeviewSelect>>", self._sync, add="+")
        tree.bind("<ButtonRelease-1>", self._clicked, add="+")
        tree.bind("<Return>", lambda _: self.open_edit() or "break", add="+")
        self.refresh()

    @property
    def user_id(self):
        return self.user.get("id_usuario")

    def auth_error(self, exc):
        if self.on_auth_error:
            self.on_auth_error(exc)

    def has_unsaved(self):
        return any(d is not None and d.winfo_exists() and d.has_unsaved()
                   for d in (self.dialog, self.pin_dialog))

    def _set_status(self, text, danger=False):
        self.status_label.configure(text=text, text_color=C["danger"] if danger else C["muted"])

    def note(self, text, *, select=None):
        """Mensagem e seleção a aplicar na próxima carga."""
        self._note, self._select_after_refresh = text, select
        self.status_label.configure(text=text, text_color=C["primary"])

    # -- lista --------------------------------------------------------------
    def refresh(self):
        if self.busy:
            return
        self.busy = True
        self.refresh_button.loading("Carregando...")
        if not self._note:
            self._set_status("Carregando usuários...")

        def success(users):
            self.busy = False
            self.refresh_button.loading(None)
            self._users = {int(u["id"]): u for u in users}
            self.render()
            if self._note:
                self.status_label.configure(text=self._note, text_color=C["primary"])
                self._note = ""
            else:
                self._set_status(f"{len(users)} conta(s).")
            target, self._select_after_refresh = self._select_after_refresh, None
            if target is not None:
                self.select_user(target)

        def failure(exc):
            self.busy = False
            self.refresh_button.loading(None)
            if isinstance(exc, (SessionExpiredError, PinChangeRequiredError)):
                self.auth_error(exc)
                return
            self._set_status(friendly_error(exc), danger=True)

        self.runner.submit(lambda api=self.api: api.list_users(), success, failure, owner=self)

    def render(self):
        query = search_key(self.search.get())
        rows, tags = [], {}
        for ident, u in self._users.items():
            if query and query not in search_key(f"{u['nome']} {u['login']}"):
                continue
            rows.append((ident, (
                u["nome"], u["login"], STATUS_TEXT["Ativo" if u["ativo"] else "Inativo"],
                "Pendente" if u["trocar_pin"] else "—", local_time(u.get("criado_em")),
                local_time(u.get("atualizado_em")))))
            if not u["ativo"]:
                tags[ident] = "muted"
        self.table.populate(rows, tags)
        self._sync()

    def _sync(self, _event=None):
        self.edit_button.configure(state="normal" if self.table.tree.selection() else "disabled")

    def select_user(self, user_id):
        if self.table.tree.exists(str(user_id)):
            self.table.tree.selection_set(str(user_id))
            self.table.tree.see(str(user_id))
            self._sync()

    def _clicked(self, event):
        tree = self.table.tree
        key = tree.identify_row(event.y)
        if key and tree.identify_region(event.x, event.y) == "cell":
            tree.selection_set(key)
            self.open_edit()

    # -- modais -------------------------------------------------------------
    def _open_dialog(self, account):
        if self.dialog is not None and self.dialog.winfo_exists():
            self.dialog.lift()
            return self.dialog
        self.dialog = UserDialog(self, account)
        self.dialog.show()
        return self.dialog

    def open_new(self):
        return self._open_dialog(None)

    def open_edit(self):
        selection = self.table.tree.selection()
        account = self._users.get(int(selection[0])) if selection else None
        return self._open_dialog(account) if account else None

    def open_pin(self, account, parent=None):
        if self.pin_dialog is not None and self.pin_dialog.winfo_exists():
            self.pin_dialog.lift()
            return self.pin_dialog
        self.pin_dialog = PinDialog(self, account)
        self.pin_dialog.parent_dialog = parent
        self.pin_dialog.show()
        return self.pin_dialog
