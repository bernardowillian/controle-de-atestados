"""Documentos anexados dentro do formulário de atestado e de CAT.

A seleção fica em memória até o Salvar: nada é enviado antes disso. Cada arquivo tem sua
própria chave de idempotência, mantida enquanto o resultado for desconhecido. "Baixar"
grava no destino escolhido; abrir no aplicativo padrão usa uma cópia temporária
(`app/client/opener.py`).
"""
from __future__ import annotations

import hashlib
import os
import tempfile
from datetime import datetime
from pathlib import Path
from tkinter import filedialog
from uuid import uuid4

from app.client.errors import PinChangeRequiredError, SessionExpiredError, TransferCancelled
from app.client.intents import unknown_outcome
from app.client.opener import OpenFailed, open_copy
from app.services.anexo_rules import check_file, check_size
from app.services.errors import RuleError
from app.theme import COLORS as C, FONTS
from app.views import dialogs
from app.views.account_v2 import friendly_error
from app.views.native_widgets import Frame, Label, pixels
from app.views.ui import ActionButton, SmartTable

SAVED, PENDING, SENDING = "No servidor", "Aguardando envio", "Enviando"
FAILED, UNKNOWN, REMOVING = "Falhou", "Resultado desconhecido", "Será removido ao salvar"


def size_text(size):
    return f"{size / 1024:.1f} KiB" if size is not None else "Indisponível"


def kind_text(name):
    return Path(name).suffix.lstrip(".").upper()


def save_copy(destination: Path, data: bytes):
    """Grava por arquivo temporário no próprio destino e troca de uma vez."""
    fd, temporary = tempfile.mkstemp(prefix=".sst-", dir=destination.parent)
    try:
        with os.fdopen(fd, "wb") as stream:
            stream.write(data)
            stream.flush()
            os.fsync(stream.fileno())
        os.replace(temporary, destination)
    finally:
        if os.path.exists(temporary):
            os.unlink(temporary)


def pending_item(name, data, source=None, stat=None):
    return {"name": name, "data": data, "sha256": hashlib.sha256(data).hexdigest(),
            "source": source, "stat": stat, "state": PENDING, "key": uuid4().hex}


class AttachmentsPanel(Frame):
    """`view`: a tela dona do formulário. `show_origin`: coluna de origem (CAT)."""

    def __init__(self, master, view, *, show_origin=False, height=3):
        super().__init__(master, fg_color="transparent")
        self.view, self.show_origin = view, show_origin
        self.items: list = []    # do próprio registro, já no servidor
        self.shared: list = []   # do atestado de origem (somente na CAT)
        self.shared_id = None
        self.pending: list = []
        self.removed: set = set()
        self.cancel_event = None
        self.progress = (0, 0)
        self.locked = False
        self.downloading = False
        self.grid_columnconfigure(0, weight=1)
        columns = [("arquivo", "Arquivo", 130, 1), ("tipo", "Tipo", 50, 0),
                   ("tamanho", "Tamanho", 80, 0), ("estado", "Estado", 165, 0)]
        if show_origin:
            columns.insert(1, ("origem", "Origem", 80, 0))
        # Sem ajuste por conteúdo: nome longo de arquivo não empurra "Estado" para fora.
        self.table = SmartTable(self, columns, height=height, measure=False,
                                empty="Nenhum documento. Anexar é opcional.",
                                table_id="anexos_cat" if show_origin else "anexos_atestado")
        self.table.grid(row=0, column=0, sticky="nsew")
        tree = self.table.tree
        bar = Frame(self)
        bar.grid(row=1, column=0, sticky="ew", pady=(4, 0))
        self.buttons = {}
        for index, (key, text, command, kind, symbol, tip) in enumerate((
                ("add", "Adicionar", self.add, "create", "new", "Adicionar um ou mais arquivos"),
                ("paste", "Colar", self.paste, "create", "import",
                 "Anexar a imagem copiada"),
                ("view", "Visualizar", self.preview, "edit", "book",
                 "Ver a imagem ou abrir o PDF no aplicativo padrão"),
                ("save", "Baixar", self.save_to_pc, "edit", "save", "Salvar uma cópia no PC"),
                ("remove", "Remover", self.toggle_remove, "danger", "delete",
                 "Retirar da seleção, ou remover do servidor ao salvar"),
                ("cancel", "Cancelar envio", self.cancel, "cancel", "cancel",
                 "Interromper o envio em andamento"))):
            button = ActionButton(bar, text, command, kind=kind, icon=symbol, tooltip=tip)
            button.configure(padx=pixels(self, 6), pady=2)
            button.pack(side="left", padx=(0, 4))
            self.buttons[key] = button
        self.buttons["cancel"].pack_forget()
        self.message = Label(self, text="PDF, JPG ou PNG, até 10 MiB cada.", text_color=C["muted"],
                             wraplength=520, justify="left", font=FONTS["small"])
        self.message.grid(row=2, column=0, sticky="w", pady=(2, 0))
        tree.bind("<<TreeviewSelect>>", lambda _: self.sync(), add="+")
        tree.bind("<Double-1>", self._double_click, add="+")
        tree.bind("<Return>", lambda _: self.preview() or "break", add="+")
        tree.bind("<Delete>", lambda _: self.toggle_remove(), add="+")
        tree.bind("<Control-v>", self.paste, add="+")
        self.sync()

    # -- estado ---------------------------------------------------------------
    def signature(self):
        """Entra na comparação de "há alterações"."""
        return (tuple(p["sha256"] for p in self.pending), tuple(sorted(self.removed)))

    def has_changes(self):
        return bool(self.pending or self.removed)

    def reset(self, items=(), shared=(), shared_id=None):
        self.items, self.shared, self.shared_id = list(items), list(shared), shared_id
        self.pending, self.removed = [], set()
        self._say("PDF, JPG ou PNG, até 10 MiB cada.", muted=True)
        self.render()

    def set_saved(self, items):
        self.items = list(items)
        self.removed &= {a["id"] for a in self.items}
        self.render()

    def set_shared(self, items, shared_id):
        self.shared, self.shared_id = list(items), shared_id
        self.render()

    def export(self):
        pending = [dict(p, state=UNKNOWN if p["state"] == SENDING else p["state"])
                   for p in self.pending]
        return {"pending": pending, "removed": set(self.removed), "items": list(self.items),
                "shared": list(self.shared), "shared_id": self.shared_id}

    def restore(self, data):
        self.items, self.shared = list(data["items"]), list(data["shared"])
        self.shared_id = data["shared_id"]
        self.pending = [dict(p) for p in data["pending"]]
        self.removed = set(data["removed"])
        self.render()

    def set_locked(self, locked):
        self.locked = locked
        if not locked:
            self.cancel_event = None
        self.render()

    # -- lista ------------------------------------------------------------------
    def render(self):
        rows, tags = [], {}

        def add(key, name, origin, size, state):
            values = [name, kind_text(name), size_text(size), state]
            if self.show_origin:
                values.insert(1, origin)
            rows.append((key, values))

        for item in self.shared:
            add(f"s{item['id']}", item["nome_original"], "Atestado", item["tamanho"], SAVED)
        for item in self.items:
            key = f"a{item['id']}"
            removing = item["id"] in self.removed
            add(key, item["nome_original"], "CAT", item["tamanho"], REMOVING if removing else SAVED)
            if removing:
                tags[key] = "attention"
        for index, item in enumerate(self.pending):
            key, state = f"q{index}", item["state"]
            if state == SENDING:
                done, total = self.progress
                state = f"{SENDING} {done * 100 // max(1, total)}%"
            add(key, item["name"], "CAT", len(item["data"]), state)
            tags[key] = "attention" if item["state"] in (FAILED, UNKNOWN) else "muted"
        self.table.populate(rows, tags)
        self.sync()

    def _selection(self):
        """(origem, registro): "shared", "saved" ou "pending"."""
        keys = self.table.tree.selection()
        if not keys:
            return None, None
        key = keys[0]
        if key[0] == "q":
            index = int(key[1:])
            return ("pending", self.pending[index]) if index < len(self.pending) else (None, None)
        rows = self.shared if key[0] == "s" else self.items
        row = next((a for a in rows if a["id"] == int(key[1:])), None)
        return (("shared" if key[0] == "s" else "saved"), row) if row else (None, None)

    def sync(self):
        origin, row = self._selection()
        free = not self.locked and not self.downloading
        states = {
            "add": free, "paste": free,
            "view": free and row is not None,
            "save": free and origin in ("saved", "shared"),
            "remove": free and origin in ("saved", "pending"),
        }
        for key, enabled in states.items():
            self.buttons[key].configure(state="normal" if enabled else "disabled")
        self.buttons["remove"].configure(
            text="Manter" if origin == "saved" and row["id"] in self.removed else "Remover")
        # Durante o envio, "Cancelar envio" toma o lugar das ações (todas desabilitadas):
        # os seis botões não caberiam na linha e uma segunda linha criaria rolagem.
        sending = self.cancel_event is not None
        if sending != bool(self.buttons["cancel"].winfo_manager()):
            for button in self.buttons.values():
                button.pack_forget()
            for key, button in self.buttons.items():
                if (key == "cancel") == sending:
                    button.pack(side="left", padx=(0, 4))
            if sending and not self.downloading:  # o download tem mensagem própria
                self._say("Enviando os documentos pendentes...")

    def _say(self, text, danger=False, muted=False):
        self.message.configure(
            text=text, text_color=C["muted"] if muted else C["danger"] if danger else C["primary"])

    # -- seleção de arquivos ------------------------------------------------------
    def add(self):
        sources = filedialog.askopenfilenames(
            parent=self.winfo_toplevel(),
            filetypes=[("Documentos e imagens", "*.pdf *.jpg *.jpeg *.png"),
                       ("PDF", "*.pdf"), ("Imagens", "*.jpg *.jpeg *.png")])
        if sources and self.winfo_exists():
            self.add_files(sources)

    def add_files(self, sources):
        problems = []
        for source in sources:
            path = Path(source)
            try:
                stat = path.stat()
                check_size(stat.st_size)
                data = path.read_bytes()
                check_file(path.name, data)
            except RuleError as exc:
                problems.append(f"{path.name}: {exc}")
                continue
            except OSError:
                problems.append(f"{path.name}: não foi possível ler o arquivo.")
                continue
            problem = self.enqueue(path.name, data, path, (stat.st_size, stat.st_mtime_ns))
            if problem:
                problems.append(f"{path.name}: {problem}")
        if problems:
            self._say("\n".join(problems), danger=True)

    def paste(self, _event=None):
        if self.locked:
            return "break"
        from app.services.clipboard import clipboard_png
        try:
            data = clipboard_png()
        except ValueError as exc:
            self._say(str(exc), danger=True)
            return "break"
        problem = self.enqueue(f"IMAGEM-{datetime.now():%Y%m%d-%H%M%S}-{uuid4().hex[:6]}.png", data)
        if problem:
            self._say(problem, danger=True)
        return "break"

    def enqueue(self, name, data, source=None, stat=None):
        """Devolve o motivo da recusa, ou "" quando o arquivo passa a aguardar o salvamento."""
        if self.locked:
            return "Aguarde o salvamento terminar."
        item = pending_item(name, data, source, stat)
        digest = item["sha256"]
        if any(p["sha256"] == digest for p in self.pending):
            return "já está na seleção."
        if any(a["sha256"] == digest for a in self.shared):
            return "já está disponível pelo atestado de origem."
        if any(a["sha256"] == digest and a["id"] not in self.removed for a in self.items):
            return "já está anexado ao registro."
        self.pending.append(item)
        self._say("Será enviado quando você clicar em Salvar.")
        self.render()
        self.view.attachments_edited()
        return ""

    def changed_sources(self):
        """Arquivos movidos, alterados ou excluídos depois de selecionados."""
        changed = []
        for item in self.pending:
            if item["source"] is None:
                continue
            try:
                stat = Path(item["source"]).stat()
                same = (stat.st_size, stat.st_mtime_ns) == item["stat"]
            except OSError:
                same = False
            if not same:
                changed.append(item["name"])
        return changed

    def toggle_remove(self):
        origin, row = self._selection()
        if self.locked or origin not in ("saved", "pending"):
            return
        if origin == "pending":
            if row["state"] == UNKNOWN and not dialogs.confirm(
                    self, "Envio sem resposta", "Este arquivo pode ter sido gravado. Retirar da "
                    "seleção não o remove do servidor.", yes="Retirar", no="Manter"):
                return
            self.pending.remove(row)
        elif row["id"] in self.removed:
            self.removed.discard(row["id"])
        else:
            warning = self.view.removal_warning()
            if warning and not dialogs.confirm(
                    self, "Documento compartilhado",
                    f"{row['nome_original']}: {warning}", yes="Marcar para remover",
                    no="Manter", danger=True, yes_icon="delete"):
                return
            self.removed.add(row["id"])
            self._say("Será removido do servidor quando você clicar em Salvar.")
        self.render()
        self.view.attachments_edited()

    def cancel(self):
        if self.cancel_event is not None:
            self.cancel_event.set()
            self._say("Cancelando...")

    # -- consulta -----------------------------------------------------------------
    def _double_click(self, event):
        tree = self.table.tree
        key = tree.identify_row(event.y)
        if key and tree.identify_region(event.x, event.y) == "cell":
            tree.selection_set(key)
            self.preview()
        return "break"

    def _owner(self, origin):
        if origin == "shared":
            return "atestados", self.shared_id
        return self.view.resource, self.view.selected

    def _download(self, origin, row, purpose, done):
        import threading
        self.downloading, self.cancel_event = True, threading.Event()
        cancel, (resource, record_id) = self.cancel_event, self._owner(origin)
        self._say("Baixando...")
        self.sync()

        def finish():
            self.downloading, self.cancel_event = False, None
            self.sync()

        def success(data):
            finish()
            done(data)

        def failure(exc):
            finish()
            if isinstance(exc, TransferCancelled):
                self._say("Download cancelado.")
            elif isinstance(exc, (SessionExpiredError, PinChangeRequiredError)):
                if self.view.on_auth_error:
                    self.view.on_auth_error(exc)
            else:
                text = friendly_error(exc)
                if unknown_outcome(exc):
                    text += " Tente novamente."
                self._say(text, danger=True)

        self.view.runner.submit(
            lambda api=self.view.api: api.download_attachment(
                resource, record_id, row["id"], purpose=purpose, cancel=cancel),
            success, failure, owner=self)

    def preview(self):
        origin, row = self._selection()
        if row is None or self.locked or self.downloading:
            return
        name = row["name"] if origin == "pending" else row["nome_original"]
        if Path(name).suffix.lower() == ".pdf":
            if origin == "pending":
                self.open_externally(name, row["data"])
            else:
                self._download(origin, row, "visualizar",
                               lambda data: self.open_externally(name, data))
            return

        def show(data):
            from app.views.image_preview import ImagePreview, decode_image
            try:
                image = decode_image(data)
            except ValueError as exc:
                self._say(str(exc), danger=True)
                return
            self._say("")
            self.viewer = ImagePreview(
                self, name, image, on_open=lambda: self.open_externally(name, data))

        if origin == "pending":
            show(row["data"])
        else:
            self._download(origin, row, "visualizar", show)

    def open_externally(self, name, data):
        environment = self.view.api.config.ambiente

        def success(_path):
            self._say("Aberto no aplicativo padrão. É uma cópia temporária: alterações nela "
                      "não são gravadas no sistema.")

        def failure(exc):
            expected = isinstance(exc, (OpenFailed, RuleError))
            self._say(str(exc) if expected else "Não foi possível abrir o arquivo.", danger=True)

        self._say("Abrindo...")
        self.view.runner.submit(lambda: open_copy(name, data, environment), success, failure,
                                owner=self)

    def save_to_pc(self):
        origin, row = self._selection()
        if origin not in ("saved", "shared") or self.downloading:
            return
        suffix = Path(row["nome_original"]).suffix.lower()
        destination = filedialog.asksaveasfilename(
            parent=self.winfo_toplevel(), initialfile=Path(row["nome_original"]).name,
            defaultextension=suffix, filetypes=[("Arquivo original", "*" + suffix)])
        if destination and self.winfo_exists():
            self.save_attachment(origin, row, Path(destination))

    def save_attachment(self, origin, row, destination):
        if destination.suffix.lower() != Path(row["nome_original"]).suffix.lower():
            self._say("Mantenha a extensão original do arquivo.", danger=True)
            return

        def write(data):
            try:
                save_copy(destination, data)
            except OSError:
                self._say("Falha ao salvar a cópia.", danger=True)
                return
            self._say("Arquivo salvo no PC. O anexo original permanece no sistema.")

        self._download(origin, row, "salvar", write)
