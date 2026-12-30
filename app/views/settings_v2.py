"""Configurações: Geral, Preferências, Catálogo CID-10 e Sobre o sistema.

Só preferências individuais e o catálogo são alteráveis; o restante é consulta.
Nada de caminhos, segredos, chaves ou configuração de infraestrutura.
"""
from __future__ import annotations

import base64
from pathlib import Path
from tkinter import filedialog

from app.client.errors import PinChangeRequiredError, SessionExpiredError
from app import __version__
from app.client.intents import unknown_outcome
from app.services import preference_rules
from app.theme import APP_NAME, COLORS as C, FONTS
from app.views import dialogs
from app.views.account_v2 import friendly_error
from app.views.cid_preview import CidPreview, prepare
from app.views.form_fields import FullClickComboBox, field_label
from app.views.native_widgets import Frame, Label
from app.views.page import ScrollPage, Section, roomy, wrap
from app.views.ui import ActionButton, entry
from app.services import operational_time

# Abaixo do limite de 2 MiB do corpo, já contado o base64.
MAX_UPLOAD = 1_400_000


def local_time(value):
    """O servidor grava em UTC."""
    from datetime import datetime, timezone
    parsed = datetime.strptime(value, "%Y-%m-%d %H:%M:%S").replace(tzinfo=timezone.utc)
    return parsed.astimezone(operational_time.ZONE).strftime("%d/%m/%Y %H:%M")


class CidSection(Frame):
    """Situação do catálogo, prévia e confirmação da importação, consulta."""

    def __init__(self, master, view):
        super().__init__(master, fg_color=C["background"])
        self.view = view
        self.api, self.runner, self.intents = view.api, view.runner, view.intents
        self.on_auth_error = view.on_auth_error
        self.status_data = None
        self.data = None        # arquivo escolhido: corpo da requisição
        self.signature = None   # prévia conferida
        self.busy = False
        self.cid_dialog = None
        self.grid_columnconfigure(0, weight=1)
        self.grid_rowconfigure(2, weight=1)

        self.card = card = Frame(self, fg_color=C["surface"], border_width=1,
                                 border_color=C["border"])
        card.grid(row=0, column=0, sticky="ew", pady=(0, 8))
        card.grid_columnconfigure((1, 3), weight=1)
        self.values = {}
        for index, (key, title) in enumerate((
                ("importados", "Códigos oficiais importados"), ("manuais", "Códigos manuais"),
                ("situacao", "Situação do catálogo"), ("fonte", "Fonte e versão"),
                ("data", "Última importação"), ("arquivo", "Arquivo importado"))):
            Label(card, text=title, text_color=C["muted"]).grid(
                row=index // 2, column=index % 2 * 2, sticky="w", padx=(12, 8), pady=3)
            value = Label(card, text="—", font=FONTS["body_bold"], wraplength=300,
                          justify="left")
            value.grid(row=index // 2, column=index % 2 * 2 + 1, sticky="w", pady=3)
            self.values[key] = value
        bar = Frame(card)
        bar.grid(row=3, column=0, columnspan=4, sticky="ew", padx=12, pady=(4, 8))
        self.consult_button = ActionButton(bar, "Consultar dicionário", self.consult, kind="edit",
                                           icon="book")
        self.consult_button.pack(side="left")
        self.refresh_button = ActionButton(bar, "Atualizar", self.refresh, kind="aux",
                                           icon="refresh")
        self.refresh_button.pack(side="right")
        self.permission = Label(bar, text="", text_color=C["muted"])
        self.permission.pack(side="left", padx=(12, 0))

        source = Frame(self, fg_color=C["surface"], border_width=1, border_color=C["border"])
        source.grid(row=1, column=0, sticky="ew", pady=(0, 8))
        source.grid_columnconfigure((1, 3), weight=1)
        self.intro = Label(source, text="Importar o ZIP do DATASUS (CID10CSV.zip), com as tabelas "
                                        "de categorias e subcategorias. Nada é gravado antes da "
                                        "confirmação.",
                           text_color=C["muted"], wraplength=820, justify="left")
        self.intro.grid(row=0, column=0, columnspan=4, sticky="w", padx=12, pady=(8, 4))
        self.choose_button = ActionButton(source, "Selecionar arquivo", self.choose,
                                          icon="attach")
        self.choose_button.grid(row=1, column=0, sticky="w", padx=12, pady=3)
        self.filename = Label(source, text="Nenhum arquivo selecionado", text_color=C["muted"])
        self.filename.grid(row=1, column=1, columnspan=3, sticky="w", padx=(0, 12))
        field_label(source, "Fonte (se conhecida)").grid(row=2, column=0, sticky="w", padx=12)
        self.source = entry(source)
        self.source.grid(row=2, column=1, sticky="ew", padx=(0, 12), pady=3)
        field_label(source, "Versão ou data (se conhecida)").grid(row=2, column=2, sticky="w",
                                                                  padx=(0, 8))
        self.version = entry(source)
        self.version.grid(row=2, column=3, sticky="ew", padx=(0, 12), pady=3)
        actions = Frame(source)
        actions.grid(row=3, column=0, columnspan=4, sticky="w", padx=12, pady=(4, 8))
        self.preview_button = ActionButton(actions, "Gerar prévia", self.preview, kind="edit",
                                           icon="search")
        self.preview_button.pack(side="left", padx=(0, 8))
        self.apply_button = ActionButton(actions, "Confirmar importação", self.apply,
                                         icon="import")
        self.apply_button.pack(side="left", padx=(0, 8))
        self.discard_button = ActionButton(actions, "Descartar seleção", self.discard,
                                           kind="neutral", icon="clear_filter")
        self.discard_button.pack(side="left")

        result = Frame(self)
        result.grid(row=2, column=0, sticky="nsew")
        result.grid_columnconfigure(0, weight=1)
        result.grid_rowconfigure(1, weight=1)
        self.message = Label(result, text="", wraplength=900, justify="left")
        self.message.grid(row=0, column=0, sticky="w", pady=(0, 4))
        self.records = CidPreview(result)
        self.records.grid(row=1, column=0, sticky="nsew")
        self.table = self.records.table
        self.source.bind("<KeyRelease>", lambda _: self.sync())
        self.sync()
        self.refresh()

    # -- situação --------------------------------------------------------------
    def refresh(self):
        def success(data):
            self.status_data = data
            self.view.revision = data["revisao"]
            last = data["ultima_importacao"]
            total = data["importados"] + data["manuais"]
            state = ("Vazio" if not total else "Somente códigos manuais"
                     if not data["importados"] else f"Disponível ({total} códigos)")
            texts = {
                "importados": data["importados"], "manuais": data["manuais"], "situacao": state,
                "fonte": " • ".join(filter(None, (last and last["fonte"], last and last["versao"])))
                         or ("Não informada" if last or data["importados"] else "—"),
                "data": local_time(last["criado_em"]) if last else (
                    "Sem registro (carga anterior)" if data["importados"] else "Nunca"),
                "arquivo": last["arquivo"] if last else "—",
            }
            for key, value in texts.items():
                self.values[key].configure(text=str(value))
            self.permission.configure(
                text="Importação pela tela: " +
                     ("habilitada" if data["importacao_habilitada"] else "desabilitada"))
            if not data["importacao_habilitada"]:
                self.say("A importação está desativada neste servidor. A administração técnica "
                         "pode habilitá-la (SST_CID_IMPORT_ENABLED=1) ou carregar o arquivo pela "
                         "linha de comando. A consulta continua disponível.")
            self.sync()

        self.runner.submit(lambda api=self.api: api.cid_status(), success, self._failed, owner=self)

    def enabled(self):
        return bool(self.status_data and self.status_data["importacao_habilitada"])

    def sync(self):
        free = self.enabled() and not self.busy
        self.choose_button.configure(state="normal" if free else "disabled")
        for field in (self.source, self.version):
            field.configure(state="normal" if free else "disabled")
        self.preview_button.configure(state="normal" if free and self.data else "disabled")
        self.apply_button.configure(state="normal" if free and self.signature else "disabled")
        self.discard_button.configure(state="normal" if self.data and not self.busy else "disabled")

    def reviewing(self, active):
        """Com a prévia aberta, a altura vai para os registros; o resumo do catálogo volta depois."""
        for widget in (self.card, self.intro):
            widget.grid_remove() if active else widget.grid()

    def say(self, text, danger=False):
        self.message.configure(text=text, text_color=C["danger"] if danger else C["primary"])

    def consult(self):
        from app.views.cid_v2 import CidDialog
        if self.cid_dialog is None or not self.cid_dialog.winfo_exists():
            self.cid_dialog = CidDialog(self)
        self.cid_dialog.lift()

    def has_unsaved(self):
        dialog = self.cid_dialog
        return bool(self.busy or (dialog is not None and dialog.winfo_exists()
                                  and dialog.has_unsaved()))

    # -- importação --------------------------------------------------------------
    def choose(self):
        path = filedialog.askopenfilename(parent=self.winfo_toplevel(),
                                          filetypes=[("Tabela CID-10 (ZIP)", "*.zip")])
        if path and self.winfo_exists():
            self.set_file(path)

    def set_file(self, path):
        path = Path(path)
        self.discard("substituida")
        try:
            if path.stat().st_size > MAX_UPLOAD:
                raise ValueError("O arquivo excede 1,3 MiB. Use a linha de comando no servidor.")
            raw = path.read_bytes()
        except (OSError, ValueError) as exc:
            self.say(str(exc) if isinstance(exc, ValueError)
                     else "Não foi possível ler o arquivo.", danger=True)
            return
        self.data = {"arquivo": path.name, "conteudo": base64.b64encode(raw).decode("ascii")}
        self.filename.configure(text=f"{path.name} • {len(raw) / 1024:.0f} KiB")
        self.say("Arquivo selecionado. Gere a prévia.")
        self.sync()

    def discard(self, state="descartada"):
        had_preview = self.signature is not None
        self.data = self.signature = None
        self.filename.configure(text="Nenhum arquivo selecionado")
        self.records.clear(state if had_preview else "sem_previa")
        self.reviewing(False)
        self.say("")
        self.sync()

    def _body(self):
        return {**self.data, "fonte": self.source.get().strip(),
                "versao": self.version.get().strip()}

    def preview(self):
        if not self.data or self.busy:
            return
        body = self._body()
        self.busy, self.signature = True, None
        self.sync()
        self.say("Analisando o arquivo...")
        self.records.clear("processando")
        self.reviewing(False)

        def success(report):
            self.busy = False
            self.show_preview(report)

        def failure(exc):
            self.records.clear("falha")
            self._failed(exc)

        # A preparação para a pesquisa também fica fora da thread da interface.
        self.runner.submit(lambda api=self.api: prepare(api.preview_cid_import(body)), success,
                           failure, owner=self)

    def show_preview(self, report):
        self.reviewing(True)
        self.records.show(report["registros"])
        self.signature = report["assinatura"]
        self.summary = (
            f'Linhas: {report["linhas"]} • válidos: {report["validos"]} • inválidos: '
            f'{report["invalidos"]} • duplicados no arquivo: {report["duplicados"]} • novos: '
            f'{report["novos"]} • já existentes: {report["existentes"]} • descrições divergentes: '
            f'{report["divergentes"]} • conflitos com manuais (mantidos): '
            f'{report["conflitos_manuais"]} • ausentes no arquivo (mantidos): '
            f'{report["ausentes_no_arquivo"]} • codificação: {report["codificacao"]}')
        self.say("Prévia (nada foi gravado). " + self.summary)
        self.sync()

    def apply(self):
        if not self.signature or self.busy:
            return
        if not dialogs.confirm(
                self, "Confirmar importação do CID",
                self.summary + ".\n\nAtestados já registrados mantêm a descrição original. "
                               "Deseja importar?", yes="Importar", yes_icon="import"):
            return
        body = {**self._body(), "assinatura": self.signature}
        slot = ("cid", "importar", None)
        key = self.intents.key(slot, [body["arquivo"], body["conteudo"], body["assinatura"],
                                      body["fonte"], body["versao"]])
        self.busy = True
        self.sync()
        self.say("Importando... não feche o aplicativo.")

        def success(result):
            self.intents.finish(slot)
            self.busy = False
            self.discard("importada")
            text = (f'Importação concluída: {result["total"]} códigos válidos, '
                    f'{result["novos"]} novos, {result["atualizados"]} atualizados, '
                    f'{result["manuais_preservados"]} manuais preservados, '
                    f'{result["invalidos"]} linhas inválidas, {result["duplicados"]} duplicadas.')
            self.say(text)
            self.refresh()
            self.after_idle(lambda: self.winfo_exists() and dialogs.notify(
                self, "success", "Importação do CID concluída", text))

        def failure(exc):
            self.intents.finish(slot, exc)
            if getattr(exc, "code", None) == "previa_desatualizada":
                self.signature = None
                self.records.clear("expirada")
                self.reviewing(False)
            self._failed(exc)

        self.runner.submit(lambda api=self.api: api.apply_cid_import(body, idempotency_key=key),
                           success, failure, owner=self)

    def _failed(self, exc):
        self.busy = False
        self.sync()
        if isinstance(exc, (SessionExpiredError, PinChangeRequiredError)):
            if self.on_auth_error:
                self.on_auth_error(exc)
            return
        text = friendly_error(exc)
        if unknown_outcome(exc):
            text += (" O resultado é desconhecido: confirme novamente sem trocar o arquivo; o "
                     "servidor não repetirá a importação.")
        self.say(text, danger=True)


def _rows(section, items):
    """Pares rótulo/valor somente para consulta. Devolve os rótulos de valor."""
    body = section.body
    body.grid_columnconfigure(0, weight=0)
    body.grid_columnconfigure(1, weight=1)
    values = {}
    for row, (key, title, value) in enumerate(items):
        Label(body, text=title, text_color=C["muted"]).grid(
            row=row, column=0, sticky="nw", padx=(0, 24), pady=5)
        values[key] = wrap(Label(body, text=value, font=FONTS["body_bold"], anchor="w",
                                 justify="left"))
        values[key].grid(row=row, column=1, sticky="ew", pady=5)
    return values


class _Page(Frame):
    """Aba de rolagem única, usada pelas abas que não têm tabela própria."""

    def __init__(self, master, view):
        super().__init__(master, fg_color=C["background"])
        self.view = view
        self.api, self.runner = view.api, view.runner
        self.grid_columnconfigure(0, weight=1)
        self.grid_rowconfigure(0, weight=1)
        self.scroller = ScrollPage(self)
        self.scroller.grid(row=0, column=0, sticky="nsew")
        self.body = self.scroller.body

    def failed(self, exc):
        if isinstance(exc, (SessionExpiredError, PinChangeRequiredError)):
            if self.view.on_auth_error:
                self.view.on_auth_error(exc)
            return None
        return friendly_error(exc)

    def has_unsaved(self):
        return False

    def refresh(self):
        pass


class GeneralSection(_Page):
    def __init__(self, master, view):
        super().__init__(master, view)
        section = Section(self.body, "Informações gerais")
        section.grid(row=0, column=0, sticky="ew")
        self.values = _rows(section, (
            ("empresa", "Empresa", "Gaúcha Alimentação Coletiva"),
            ("departamento", "Departamento", "Segurança do Trabalho"),
            ("fuso", "Fuso horário operacional", "Horário de Brasília"),
            ("conexao", "Situação da conexão", "Verificando..."),
            ("https", "Segurança HTTPS", "Não confirmada"),
            ("ambiente", "Ambiente de execução", "Consultando...")))
        self._tick = None
        self.follow()
        self.refresh()

    def follow(self):
        """Acompanha o indicador da janela; só afirma o que foi confirmado."""
        window = self.view.window
        state, text = getattr(window, "_connection_state", ("checking", "Verificando..."))
        connected = state == "connected"
        self.values["conexao"].configure(
            text=("● " if connected else "▲ ") + text,
            text_color=C["primary"] if connected else C["danger"])
        secure = self.api.config.server_url.startswith("https://")
        if not secure:
            https = "▲ Sem HTTPS (somente testes locais)"
        elif connected:
            https = "● HTTPS com certificado validado"
        elif state == "tls":
            https = "▲ Certificado não confiável"
        else:
            https = "Não confirmada"
        self.values["https"].configure(text=https)
        self._tick = self.after(1000, self.follow)

    def refresh(self):
        def success(data):
            self.values["ambiente"].configure(text=ENVIRONMENTS.get(data["ambiente"], "—"))

        def failure(exc):
            if self.failed(exc):
                self.values["ambiente"].configure(text="Não disponível")

        self.runner.submit(lambda api=self.api: api.system_info(), success, failure, owner=self)

    def destroy(self):
        if self._tick is not None:
            self.after_cancel(self._tick)
            self._tick = None
        super().destroy()


class PreferencesSection(_Page):
    MENU = {"Expandido": False, "Recolhido": True}

    def __init__(self, master, view):
        super().__init__(master, view)
        section = Section(self.body, "Preferências desta conta",
                          subtitle="Valem a partir do próximo acesso, para o seu usuário.")
        section.grid(row=0, column=0, sticky="ew")
        body = section.body
        body.grid_columnconfigure(0, weight=0)
        body.grid_columnconfigure(1, weight=1)
        field_label(body, "Menu lateral ao iniciar").grid(row=0, column=0, sticky="w",
                                                          padx=(0, 16), pady=7)
        self.menu = FullClickComboBox(body, values=list(self.MENU), state="readonly", width=260,
                                      command=lambda _: self.sync())
        self.menu.grid(row=0, column=1, sticky="w", pady=7)
        field_label(body, "Tela inicial após entrar").grid(row=1, column=0, sticky="w",
                                                           padx=(0, 16), pady=7)
        self.screen = FullClickComboBox(body, values=list(preference_rules.SCREENS.values()),
                                        state="readonly", width=260,
                                        command=lambda _: self.sync())
        self.screen.grid(row=1, column=1, sticky="w", pady=7)
        bar = Frame(body)
        bar.grid(row=2, column=0, columnspan=2, sticky="w", pady=(14, 0))
        self.save_button = ActionButton(bar, "Salvar preferências", self.save, icon="save")
        self.save_button.pack(side="left", padx=(0, 10))
        self.default_button = ActionButton(bar, "Restaurar padrões", self.restore, kind="aux",
                                           icon="refresh")
        self.default_button.pack(side="left")
        roomy(self.save_button, self.default_button)
        self.message = wrap(Label(body, text="", anchor="w", justify="left"))
        self.message.grid(row=3, column=0, columnspan=2, sticky="ew", pady=(10, 0))
        self.saved = None
        self.busy = False
        self.fill(getattr(view.window, "preferences", preference_rules.DEFAULTS))
        self.saved = None
        self.sync()
        self.refresh()

    def chosen(self) -> dict:
        by_title = {title: key for key, title in preference_rules.SCREENS.items()}
        return {"menu_recolhido": self.MENU[self.menu.get()],
                "tela_inicial": by_title[self.screen.get()]}

    def fill(self, data):
        data = preference_rules.normalize(data)
        self.menu.set("Recolhido" if data["menu_recolhido"] else "Expandido")
        self.screen.set(preference_rules.SCREENS[data["tela_inicial"]])

    def has_unsaved(self):
        return self.busy or (self.saved is not None and self.chosen() != self.saved)

    def sync(self):
        ready = not self.busy and self.saved is not None
        self.save_button.configure(
            state="normal" if ready and self.chosen() != self.saved else "disabled")
        self.default_button.configure(state="normal" if ready else "disabled")

    def say(self, text, danger=False):
        self.message.configure(text=text, text_color=C["danger"] if danger else C["primary"])

    def refresh(self):
        if self.busy or (self.saved is not None and self.chosen() != self.saved):
            return  # não apaga uma escolha ainda não salva

        def success(data):
            self.fill(data)
            self.saved = self.chosen()
            self.sync()

        def failure(exc):
            text = self.failed(exc)
            if text:
                self.say(f"Não foi possível carregar as preferências. {text}", True)

        self.runner.submit(lambda api=self.api: api.preferences(), success, failure, owner=self)

    def save(self, data=None, done="Preferências salvas."):
        if self.busy or self.saved is None:
            return
        data = data or self.chosen()
        self.busy = True
        self.sync()

        def success(result):
            self.busy = False
            self.fill(result)
            self.saved = self.chosen()
            if self.view.window is not None:
                self.view.window.preferences = preference_rules.normalize(result)
            self.say(done)
            self.sync()

        def failure(exc):
            self.busy = False
            self.sync()
            text = self.failed(exc)
            if text:
                self.say(f"Não foi possível salvar. {text}", True)

        self.runner.submit(lambda api=self.api: api.save_preferences(data), success, failure,
                           owner=self)

    def restore(self):
        self.save(dict(preference_rules.DEFAULTS), "Padrões restaurados.")


class AboutSection(_Page):
    def __init__(self, master, view):
        super().__init__(master, view)
        section = Section(self.body, "Sobre o sistema")
        section.grid(row=0, column=0, sticky="ew")
        self.values = _rows(section, (
            ("nome", "Aplicativo", APP_NAME),
            ("instituicao", "Instituição", "Gaúcha Alimentação Coletiva • Segurança do Trabalho"),
            ("cliente", "Versão deste aplicativo", __version__),
            ("servidor", "Versão do servidor", "Consultando..."),
            ("ambiente", "Ambiente", "Consultando..."),
            ("compatibilidade", "Compatibilidade", "Consultando..."),
            ("desenvolvimento", "Desenvolvimento", "Bernardo Willian"),
            ("distribuicao", "Distribuição", "Uso interno")))
        self.refresh()

    def refresh(self):
        def success(data):
            version = data["versao"]
            compatible = version.split(".")[:2] == __version__.split(".")[:2]
            self.values["servidor"].configure(text=version)
            self.values["ambiente"].configure(text=ENVIRONMENTS.get(data["ambiente"], "—"))
            self.values["compatibilidade"].configure(
                text="● Compatível com o servidor" if compatible
                else "▲ Versões diferentes: avise a administração técnica",
                text_color=C["primary"] if compatible else C["danger"])

        def failure(exc):
            if self.failed(exc):
                for key in ("servidor", "ambiente", "compatibilidade"):
                    self.values[key].configure(text="Não disponível")

        self.runner.submit(lambda api=self.api: api.system_info(), success, failure, owner=self)


ENVIRONMENTS = {"desenvolvimento": "Desenvolvimento", "homologacao": "Homologação",
                "producao": "Produção"}
CID_TAB = "Catálogo CID-10"
SECTIONS = (("Geral", GeneralSection, "settings"), ("Preferências", PreferencesSection, "users"),
            (CID_TAB, CidSection, "book"), ("Sobre o sistema", AboutSection, "overview"))


class SettingsView(Frame):
    def __init__(self, master, api, runner, intents, *, on_auth_error=None, window=None):
        super().__init__(master, fg_color=C["background"])
        self.api, self.runner, self.intents = api, runner, intents
        self.on_auth_error = on_auth_error
        self.window = window
        self.revision = None
        self.active = None
        self.grid_columnconfigure(0, weight=1)
        self.grid_rowconfigure(1, weight=1)
        tabs = Frame(self)
        tabs.grid(row=0, column=0, sticky="w", pady=(0, 14))
        self.section_buttons, self.sections = {}, {}
        for name, _factory, icon_name in SECTIONS:
            button = ActionButton(tabs, name, lambda n=name: self.show(n), kind="neutral",
                                  icon=icon_name)
            button.pack(side="left", padx=(0, 8))
            self.section_buttons[name] = button
        self.show(SECTIONS[0][0])

    def _section(self, name):
        if name not in self.sections:
            factory = {n: f for n, f, _ in SECTIONS}[name]
            self.sections[name] = factory(self, self)
        return self.sections[name]

    def show(self, name):
        for other in self.sections.values():
            other.grid_remove()
        self.active = name
        for other, button in self.section_buttons.items():
            button.set_style("edit" if other == name else "neutral")
        self._section(name).grid(row=1, column=0, sticky="nsew")

    @property
    def cid(self):
        section = self._section(CID_TAB)
        if self.active != CID_TAB:
            section.grid_remove()
        return section

    # -- contrato comum dos módulos ------------------------------------------
    def refresh(self):
        for section in self.sections.values():
            section.refresh()

    def check_revision(self, value):
        section = self.sections.get(CID_TAB)
        if section is None:
            return
        if self.revision is not None and value != self.revision and not section.busy:
            section.refresh()

    def has_unsaved(self):
        preferences = self.sections.get("Preferências")
        section = self.sections.get(CID_TAB)
        return bool((preferences and preferences.has_unsaved())
                    or (section and section.has_unsaved()))

    def export_drafts(self):
        return {}

    def import_drafts(self, drafts):
        pass
