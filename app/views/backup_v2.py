"""Módulo Backup: situação do último backup, geração para o pendrive e histórico."""
from __future__ import annotations

import threading
from pathlib import Path
from tkinter import filedialog, ttk

from app.client.backup_flow import BackupFailed, BackupJob, check_destination, open_folder
from app.client.errors import PinChangeRequiredError, SessionExpiredError, TransferCancelled
from app.services import operational_time
from app.theme import COLORS as C, FONTS
from app.views.account_v2 import friendly_error
from app.views.native_widgets import Frame, Label, pixels
from app.views.page import MetricGrid, ScrollPage, Section, roomy, wrap
from app.views.ui import ActionButton, SmartTable

SITUATIONS = {
    "nunca": ("▲ Nenhum backup foi concluído até agora.", "danger"),
    "em_dia": ("● Backup em dia: há uma cópia concluída hoje.", "primary"),
    "pendente": ("○ Backup pendente: nenhuma cópia concluída hoje.", "text"),
    "atrasado": ("▲ Backup atrasado: a última cópia tem mais de três dias.", "danger"),
}
SHORT = {"nunca": "Sem backup", "em_dia": "Em dia", "pendente": "Pendente", "atrasado": "Atrasado"}
STATES = {
    "solicitado": "○ Solicitado", "preparando": "○ Em preparação", "gerado": "○ Gerado",
    "transferindo": "○ Em transferência", "concluido": "● Concluído", "falhou": "× Falhou",
    "cancelado": "× Cancelado", "expirado": "× Não confirmado",
}
STAGES = {
    "preparando": "Preparando a cópia no servidor...",
    "criptografando": "Criptografando...",
    "transferindo": "Transferindo para o destino...",
    "verificando": "Verificando o arquivo salvo...",
    "registrando": "Registrando a conclusão...",
    "concluido": "Concluindo...",
}
TICK_MS = 100


def size_text(size) -> str:
    if size is None:
        return "—"
    for unit, factor in (("GB", 1024 ** 3), ("MB", 1024 ** 2), ("KB", 1024)):
        if size >= factor:
            return f"{size / factor:.1f} {unit}".replace(".", ",")
    return f"{size} bytes"


def time_text(instant) -> str:
    return operational_time.now(instant).strftime("%d/%m/%Y %H:%M") if instant else "—"


def suggested_name() -> str:
    return f"Gaucha_Atestados_{operational_time.now():%Y-%m-%d_%H-%M-%S}.sstbackup"


class BackupView(Frame):
    def __init__(self, master, api, runner, intents, *, on_auth_error=None, user_id=None,
                 pending=None):
        super().__init__(master, fg_color=C["background"])
        self.api, self.runner = api, runner
        self.on_auth_error = on_auth_error
        self.revision = None
        self.job: BackupJob | None = None
        self.result = None
        # Cópias salvas e ainda não registradas, por conta. Fica na janela (só em memória)
        # para sobreviver ao retorno ao login quando a sessão expira no meio do backup.
        self.user_id = user_id
        self.pending = {} if pending is None else pending
        self.page_number = 1
        self.total_pages = 1
        self._thread = None
        self._outcome = None
        self._tick = None
        self._loading = False
        self.grid_columnconfigure(0, weight=1)
        self.grid_rowconfigure(0, weight=1)
        self.scroller = ScrollPage(self)
        self.scroller.grid(row=0, column=0, sticky="nsew")
        body = self.scroller.body
        gap = pixels(self, 22)

        self.status_section = Section(body, "Último backup concluído")
        self.status_section.grid(row=0, column=0, sticky="ew", pady=(pixels(self, 4), 0))
        self.situation = wrap(Label(self.status_section.body, text="Consultando...",
                                    font=FONTS["body_bold"], anchor="w", justify="left"))
        self.situation.grid(row=0, column=0, sticky="ew", pady=(0, pixels(self, 14)))
        self.indicators = MetricGrid(self.status_section.body, min_width=170)
        self.indicators.grid(row=1, column=0, sticky="ew")

        self.main = Section(body, "Cópia de segurança",
                            subtitle="Conecte o pendrive e escolha nele onde salvar.")
        self.main.grid(row=1, column=0, sticky="ew", pady=(gap, 0))
        area = self.main.body
        actions = Frame(area)
        actions.grid(row=0, column=0, sticky="ew")
        self.start_button = ActionButton(actions, "Gerar e salvar backup", self.choose, icon="save")
        self.cancel_button = ActionButton(actions, "Cancelar backup", self.cancel, kind="cancel",
                                          icon="cancel")
        roomy(self.start_button, self.cancel_button)
        self.start_button.pack(side="left")
        self.hint = wrap(Label(area, text="Faça uma cópia ao final do expediente. Guarde cerca de "
                                          "30 dias; os arquivos antigos são apagados manualmente.",
                               text_color=C["muted"], font=FONTS["small"], anchor="w",
                               justify="left"))
        self.hint.grid(row=1, column=0, sticky="ew", pady=(pixels(self, 14), 0))
        self.progress_box = Frame(area)
        self.progress_box.grid_columnconfigure(0, weight=1)
        self.stage_label = Label(self.progress_box, text="", anchor="w")
        self.stage_label.grid(row=0, column=0, sticky="ew", pady=(0, pixels(self, 6)))
        self.bar = ttk.Progressbar(self.progress_box, maximum=1000)
        self.bar.grid(row=1, column=0, sticky="ew")
        self.message = wrap(Label(area, text="", anchor="w", justify="left"))

        self.done_box = Frame(area, fg_color=C["background"])
        self.done_box.grid_columnconfigure(0, weight=1)
        pad = pixels(self, 14)
        self.done_title = wrap(Label(self.done_box, text="", font=FONTS["heading"],
                                     fg_color=C["background"], anchor="w", justify="left"))
        self.done_title.grid(row=0, column=0, sticky="ew", padx=pad, pady=(pad, 0))
        self.done_detail = wrap(Label(self.done_box, text="", fg_color=C["background"],
                                      anchor="w", justify="left"))
        self.done_detail.grid(row=1, column=0, sticky="ew", padx=pad, pady=(pixels(self, 8), 0))
        buttons = Frame(self.done_box)
        buttons.grid(row=2, column=0, sticky="ew", padx=pad, pady=pad)
        self.open_button = ActionButton(buttons, "Abrir pasta", self.open_folder, kind="edit",
                                        icon="attach")
        self.register_button = ActionButton(buttons, "Registrar novamente", self.register,
                                            kind="warning", icon="refresh")
        self.close_button = ActionButton(buttons, "Concluir", self.dismiss, kind="neutral",
                                         icon="check")
        roomy(self.open_button, self.register_button, self.close_button)
        for button in (self.open_button, self.register_button, self.close_button):
            button.pack(side="left", padx=(0, pixels(self, 10)))

        self.history_section = Section(body, "Histórico")
        self.history_section.grid(row=2, column=0, sticky="ew", pady=(gap, gap))
        area = self.history_section.body
        self.table = SmartTable(area, [("quando", "Data e horário", 150, 1),
                                       ("usuario", "Usuário", 180, 2),
                                       ("tamanho", "Tamanho", 90, 0),
                                       ("situacao", "Situação", 140, 1)],
                                height=8, empty="Nenhum backup realizado até agora.")
        self.table.grid(row=0, column=0, sticky="ew")
        pager = Frame(area)
        pager.grid(row=1, column=0, sticky="ew", pady=(pixels(self, 10), 0))
        pager.grid_columnconfigure(0, weight=1)
        self.page_label = Label(pager, text="", text_color=C["muted"])
        self.page_label.grid(row=0, column=0, sticky="w")
        self.previous_button = ActionButton(pager, "Anterior", lambda: self.turn(-1),
                                            kind="neutral")
        self.previous_button.grid(row=0, column=1, padx=(0, 8))
        self.next_button = ActionButton(pager, "Próxima", lambda: self.turn(1), kind="neutral")
        self.next_button.grid(row=0, column=2)
        kept = self.pending.get(user_id)
        if kept and not kept["registrado"]:
            self.result = kept
            self._show_done()
        self.refresh()

    # -- histórico -------------------------------------------------------------
    def turn(self, step):
        self.page_number = max(1, min(self.total_pages, self.page_number + step))
        self.refresh()

    def refresh(self, *, automatic=False):
        if self._loading:
            return
        self._loading = True
        page = self.page_number
        self.runner.submit(
            lambda api=self.api: api.backup_history(page, automatic=automatic),
            self._show_history, self._history_failed, owner=self)

    def _history_failed(self, exc):
        self._loading = False
        if isinstance(exc, (SessionExpiredError, PinChangeRequiredError)):
            self._auth(exc)
            return
        self.situation.configure(text=f"▲ Histórico não atualizado. {friendly_error(exc)}",
                                 text_color=C["danger"])

    def _show_history(self, data):
        self._loading = False
        text, color = SITUATIONS[data["situacao"]]
        running = next((i for i in data["itens"]
                        if i["estado"] in ("solicitado", "preparando", "gerado", "transferindo")),
                       None)
        if running and not self.busy:
            text += f" Há um backup em andamento ({running['usuario']})."
        self.situation.configure(text=text, text_color=C[color])
        last = data["ultimo"]
        self.indicators.show([
            ("Data e horário", time_text(last and last["concluido_em"])),
            ("Responsável", last["usuario"] if last else "—"),
            ("Tamanho", size_text(last and last["tamanho"])),
            ("Situação", SHORT[data["situacao"]]),
        ])
        self.table.populate(
            (str(n), (time_text(item["concluido_em"] or item["criado_em"]), item["usuario"],
                      size_text(item["tamanho"]), STATES[item["estado"]]))
            for n, item in enumerate(data["itens"]))
        self.total_pages = max(1, -(-data["total"] // data["por_pagina"]))
        self.page_label.configure(
            text=f"Página {self.page_number} de {self.total_pages} • {data['total']} registro(s)")
        self.previous_button.configure(state="normal" if self.page_number > 1 else "disabled")
        self.next_button.configure(
            state="normal" if self.page_number < self.total_pages else "disabled")

    # -- geração ---------------------------------------------------------------
    @property
    def busy(self) -> bool:
        return self._thread is not None

    def choose(self):
        if self.busy:
            return
        # A janela nativa vem antes de qualquer trabalho no servidor.
        path = filedialog.asksaveasfilename(
            parent=self.winfo_toplevel(), title="Salvar backup", initialfile=suggested_name(),
            defaultextension=".sstbackup", filetypes=[("Backup Gaúcha", "*.sstbackup")],
            confirmoverwrite=False)
        if path and self.winfo_exists():
            self.start(path)

    def start(self, path):
        self.dismiss()
        try:
            check_destination(Path(path))
        except BackupFailed as exc:
            self._say(str(exc), "danger")
            return
        job = self.job = BackupJob(self.api, path)
        operation = self.api.for_current_session(job.run)
        outcome = self._outcome = []

        def work():
            try:
                outcome.append((True, operation()))
            except BaseException as exc:  # entregue à thread da interface
                outcome.append((False, exc))

        self._thread = threading.Thread(target=work, name="sst-backup", daemon=True)
        self._thread.start()
        self.start_button.configure(state="disabled")
        self.cancel_button.configure(state="normal")
        self.cancel_button.pack(side="left", padx=(pixels(self, 14), 0))
        self.hint.grid_remove()
        self.progress_box.grid(row=2, column=0, sticky="ew", pady=(pixels(self, 14), 0))
        self._follow()

    def _follow(self):
        self._tick = None
        if self._outcome:
            self._finished(*self._outcome[0])
            return
        job = self.job
        stage = STAGES.get(job.stage, "Preparando a cópia no servidor...")
        if job.total and job.stage in ("criptografando", "transferindo", "verificando"):
            ratio = min(1.0, job.done / job.total)
            if str(self.bar.cget("mode")) != "determinate":
                self.bar.stop()
                self.bar.configure(mode="determinate")
            self.bar.configure(value=int(ratio * 1000))
            stage += f" {int(ratio * 100)}%"
        elif str(self.bar.cget("mode")) != "indeterminate":
            self.bar.configure(mode="indeterminate")
            self.bar.start(12)
        if job.cancel.is_set():
            stage = "Cancelando..."
        self.stage_label.configure(text=stage)
        self._tick = self.after(TICK_MS, self._follow)

    def cancel(self):
        if self.job is not None and self.busy:
            self.job.cancel.set()
            self.cancel_button.configure(state="disabled")

    def _idle(self):
        self._thread = None
        self.bar.stop()
        self.progress_box.grid_remove()
        self.cancel_button.pack_forget()
        self.start_button.configure(state="normal")
        self.hint.grid()

    def _finished(self, ok, value):
        self._idle()
        if ok:
            self.result = value
            self._show_done()
        elif isinstance(value, TransferCancelled):
            self._say("Backup cancelado. Nenhum arquivo novo foi salvo." + self._leftover(value),
                      "text")
        elif isinstance(value, (SessionExpiredError, PinChangeRequiredError)):
            self._auth(value)
            return
        else:
            text = str(value) if isinstance(value, BackupFailed) else friendly_error(value)
            self._say(f"O backup não foi concluído. {text}" + self._leftover(value), "danger")
        self.page_number = 1
        self.refresh()

    @staticmethod
    def _leftover(exc) -> str:
        partial = getattr(exc, "partial", None)
        return (f" Um arquivo incompleto pode ter ficado em {partial}: apague-o."
                if partial else "")

    def _say(self, text, color):
        self.message.configure(text=text, text_color=C[color])
        self.message.grid(row=3, column=0, sticky="ew", pady=(pixels(self, 14), 0))

    def _show_done(self):
        result = self.result
        registered = result["registrado"]
        self.done_title.configure(
            text="● Backup concluído" if registered else "▲ Arquivo salvo, mas ainda não registrado",
            text_color=C["primary"] if registered else C["danger"])
        extra = ("" if registered else "\nA cópia é válida. Registre a conclusão quando a conexão "
                                       "voltar; não é preciso gerar outro backup.")
        self.done_detail.configure(
            text=f"Arquivo: {result['caminho']}\nTamanho: {size_text(result['tamanho'])}\n"
                 "Verificação: tamanho e SHA-256 conferidos no destino.\n"
                 f"Ejete o dispositivo com segurança antes de retirá-lo.{extra}")
        if registered:
            self.register_button.pack_forget()
        else:
            self.register_button.pack(side="left", padx=(0, pixels(self, 10)),
                                      before=self.close_button)
        self.done_box.grid(row=4, column=0, sticky="ew", pady=(pixels(self, 14), 0))

    def register(self):
        result = self.result
        if not result or result["registrado"]:
            return
        self.register_button.loading("Registrando...")

        def success(_data):
            self.register_button.loading(None)
            result["registrado"] = True
            self.pending.pop(self.user_id, None)
            self._show_done()
            self.refresh()

        def failure(exc):
            self.register_button.loading(None)
            if isinstance(exc, (SessionExpiredError, PinChangeRequiredError)):
                self._auth(exc)
                return
            self._say(f"Ainda não foi possível registrar. {friendly_error(exc)}", "danger")

        self.runner.submit(
            lambda api=self.api: api.confirm_backup(result["operacao"], result["sha256"],
                                                    result["tamanho"]),
            success, failure, owner=self)

    def open_folder(self):
        if not self.result:
            return
        try:
            open_folder(self.result["caminho"])
        except OSError:
            self._say("Não foi possível abrir a pasta. O arquivo está no caminho indicado.",
                      "danger")

    def dismiss(self):
        self.result = None
        self.pending.pop(self.user_id, None)
        self.done_box.grid_remove()
        self.message.grid_remove()

    def _auth(self, exc):
        if self.on_auth_error:
            self.on_auth_error(exc)

    def destroy(self):
        if self.job is not None:
            self.job.cancel.set()
        result = self.result or (self.job.result if self.busy else None)
        if result and not result["registrado"]:
            self.pending[self.user_id] = result  # a mesma conta ainda pode registrar
        if self._tick is not None:
            self.after_cancel(self._tick)
            self._tick = None
        super().destroy()

    # -- contrato comum dos módulos --------------------------------------------
    def check_revision(self, _value):
        if not self.busy:
            self.refresh(automatic=True)

    def has_unsaved(self):
        return self.busy

    def export_drafts(self):
        return {}

    def import_drafts(self, drafts):
        pass
