"""Configurações. Nesta etapa há somente a seção do dicionário CID-10.

Novas seções entram em `SECTIONS`; o módulo não está migrado por completo.
"""
from __future__ import annotations

import base64
from pathlib import Path
from tkinter import filedialog

from app.client.errors import PinChangeRequiredError, SessionExpiredError
from app.client.intents import unknown_outcome
from app.theme import COLORS as C, FONTS
from app.views import dialogs
from app.views.account_v2 import friendly_error
from app.views.cid_preview import CidPreview, prepare
from app.views.form_fields import field_label
from app.views.native_widgets import Frame, Label
from app.views.ui import ActionButton, entry

# Abaixo do limite de 2 MiB do corpo, já contado o base64.
MAX_UPLOAD = 1_400_000


def local_time(value):
    """O servidor grava em UTC."""
    from datetime import datetime, timezone
    parsed = datetime.strptime(value, "%Y-%m-%d %H:%M:%S").replace(tzinfo=timezone.utc)
    return parsed.astimezone().strftime("%d/%m/%Y %H:%M")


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


SECTIONS = (("Dicionário CID-10", CidSection),)


class SettingsView(Frame):
    def __init__(self, master, api, runner, intents, *, on_auth_error=None):
        super().__init__(master, fg_color=C["background"])
        self.api, self.runner, self.intents = api, runner, intents
        self.on_auth_error = on_auth_error
        self.revision = None
        self.grid_columnconfigure(0, weight=1)
        self.grid_rowconfigure(2, weight=1)
        Label(self, text="Ativação parcial: somente o dicionário CID-10. As demais configurações "
                         "serão migradas em entregas futuras.", text_color=C["muted"]).grid(
            row=0, column=0, sticky="w", pady=(0, 6))
        tabs = Frame(self)
        tabs.grid(row=1, column=0, sticky="w", pady=(0, 6))
        self.section_buttons, self.sections = {}, {}
        for name, factory in SECTIONS:
            button = ActionButton(tabs, name, lambda n=name: self.show(n), kind="edit",
                                  icon="book")
            button.pack(side="left", padx=(0, 6))
            self.section_buttons[name] = button
        self.show(SECTIONS[0][0])

    def show(self, name):
        for other in self.sections.values():
            other.grid_remove()
        if name not in self.sections:
            self.sections[name] = dict(SECTIONS)[name](self, self)
        self.sections[name].grid(row=2, column=0, sticky="nsew")

    @property
    def cid(self):
        return self.sections["Dicionário CID-10"]

    # -- contrato comum dos módulos ------------------------------------------
    def refresh(self):
        self.cid.refresh()

    def check_revision(self, value):
        if self.revision is not None and value != self.revision and not self.cid.busy:
            self.refresh()

    def has_unsaved(self):
        return self.cid.has_unsaved()

    def export_drafts(self):
        return {}

    def import_drafts(self, drafts):
        pass
