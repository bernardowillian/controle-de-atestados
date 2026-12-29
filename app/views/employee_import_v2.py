"""Importação via API: leitura local da planilha, prévia e confirmação no servidor."""
from __future__ import annotations

from pathlib import Path
import tkinter as tk
from tkinter import filedialog, ttk

import customtkinter as ctk

from app.client.errors import ApiError, PinChangeRequiredError, SessionExpiredError
from app.client.intents import unknown_outcome
from app.services.employee_sheet import MAX_IMPORT_ROWS, read_employees
from app.theme import COLORS as C, FONT
from app.views import dialogs
from app.views.account_v2 import friendly_error
from app.views.native_widgets import Frame, Label
from app.views.ui import ActionButton, SmartTable

STATUS = {"new": "Novo", "existing": "Já cadastrado", "duplicate": "Repetido",
          "conflict": "Conflito", "invalid": "Inválido", "pending": "Pendente"}
KINDS = {"unidades": "Unidade", "cargos": "Cargo"}
SLOT = ("funcionarios", "importar", None)


class EmployeeImportDialog(ctk.CTkToplevel):
    def __init__(self, parent):
        super().__init__(parent, fg_color=C["background"])
        self.parent_view = parent
        self.api, self.runner, self.intents = parent.api, parent.runner, parent.intents
        self.on_auth_error = parent.on_auth_error
        self.workbook = None
        self.plan = None
        self.busy = False
        self.applying = False
        self.imported = False
        self.catalogs = {"unidades": [], "cargos": []}
        # (tipo, nome pendente) -> None (criar) ou nome existente escolhido.
        self.decisions: dict[tuple[str, str], str | None] = {}
        self._pending_names: set[tuple[str, str]] = set()
        self.title("Gaúcha | Importar funcionários")
        width = min(1040, self.winfo_screenwidth() - 40)
        height = min(740, self.winfo_screenheight() - 80)
        self.geometry(f"{width}x{height}+20+20")
        self.minsize(min(860, width), min(600, height))
        self.transient(parent.winfo_toplevel())
        self.protocol("WM_DELETE_WINDOW", self.close)
        self.bind("<Escape>", lambda _: self.close())
        self.grid_columnconfigure(0, weight=1)
        self.grid_rowconfigure(5, weight=1)
        Label(self, text="Importar funcionários de planilha", font=(FONT, 20, "bold")).grid(
            row=0, column=0, sticky="w", padx=16, pady=(12, 4))
        Label(self, text="XLS ou XLSX • Nome e CPF obrigatórios. Aceita Cargo ou Descrição cargo, "
                         "Unidade ou Descrição Dpto. Departamentos não reconhecidos exigem Unidade "
                         "explícita. Nenhum cadastro existente será alterado ou excluído.",
              wraplength=900, justify="left").grid(row=1, column=0, sticky="w", padx=16)
        source = Frame(self)
        source.grid(row=2, column=0, sticky="ew", padx=16, pady=8)
        self.choose_button = ActionButton(source, "Escolher planilha", self.choose, kind="edit",
                                          icon="search")
        self.choose_button.pack(side="left")
        self.filename = Label(source, text="Nenhum arquivo selecionado", wraplength=500)
        self.filename.pack(side="left", padx=8)
        settings = Frame(self)
        settings.grid(row=3, column=0, sticky="ew", padx=16)
        Label(settings, text="Unidade desta planilha:").pack(side="left", padx=(0, 6))
        self.unit = tk.StringVar(master=self)
        self.combo = ttk.Combobox(settings, textvariable=self.unit, width=30)
        self.combo.pack(side="left", fill="x", expand=True)
        self.unknown = tk.BooleanVar(master=self, value=False)
        self.unknown_check = tk.Checkbutton(
            settings, text="Usar NAO INFORMADO se cargo ausente", variable=self.unknown,
            bg=C["background"])
        self.unknown_check.pack(side="left", padx=6)
        self.info = Label(self, text="Selecione o arquivo e informe a unidade correta.",
                          wraplength=700, justify="left")
        self.info.grid(row=4, column=0, sticky="w", padx=16, pady=8)
        self.table = SmartTable(
            self, [("linha", "Linha", 55, 0), ("nome", "Nome", 190, 2),
                   ("unidade", "Unidade", 140, 1), ("cargo", "Cargo", 120, 1),
                   ("situacao", "Situação", 110, 0), ("motivo", "Motivo", 320, 3)],
            height=5, empty="Gere a prévia para conferir as linhas.", table_id="importacao_previa")
        self.table.grid(row=5, column=0, sticky="nsew", padx=16)

        pending = Frame(self)
        pending.grid(row=6, column=0, sticky="ew", padx=16, pady=(8, 0))
        pending.grid_columnconfigure(0, weight=1)
        # O motivo costuma não caber na coluna: a linha selecionada o mostra por inteiro.
        self.reason = Label(pending, text="Selecione uma linha para ler o motivo completo.",
                            text_color=C["muted"], wraplength=900, justify="left")
        self.reason.grid(row=0, column=0, sticky="w", pady=(0, 6))
        self.table.tree.bind("<<TreeviewSelect>>", self._row_selected, add="+")
        Label(pending, text="Unidades e cargos inexistentes — confira a grafia antes de criar",
              font=(FONT, 13, "bold")).grid(row=1, column=0, sticky="w")
        self.pending = SmartTable(
            pending, [("tipo", "Tipo", 90, 0), ("nome", "Nome na planilha", 280, 1),
                      ("decisao", "Decisão", 280, 1)], height=3 if height >= 700 else 2,
            empty="Nenhuma pendência.", table_id="importacao_pendencias")
        self.pending.grid(row=2, column=0, sticky="ew")
        choices = Frame(pending)
        choices.grid(row=4, column=0, sticky="w", pady=4)
        self.create_button = ActionButton(choices, "Criar selecionado", self.create_selected,
                                          icon="new")
        self.create_button.pack(side="left", padx=(0, 6))
        self.create_all_button = ActionButton(choices, "Criar todos os pendentes", self.create_all,
                                              kind="warning", icon="new")
        self.create_all_button.pack(side="left", padx=(0, 12))
        self.existing = ttk.Combobox(choices, state="readonly", width=24)
        self.existing.pack(side="left", padx=(0, 6))
        self.map_button = ActionButton(choices, "Usar existente", self.map_selected, kind="edit",
                                       icon="check")
        self.map_button.pack(side="left", padx=(0, 6))
        self.undo_button = ActionButton(choices, "Desfazer", self.undo_selected, kind="aux",
                                        icon="resume")
        self.undo_button.pack(side="left")
        self.pending.tree.bind("<<TreeviewSelect>>", self._pending_selected, add="+")

        footer = Frame(self)
        footer.grid(row=7, column=0, sticky="ew", padx=16, pady=12)
        self.preview_button = ActionButton(footer, "Gerar prévia", self.preview, kind="edit",
                                           icon="search")
        self.preview_button.pack(side="left", padx=(0, 8))
        self.apply_button = ActionButton(footer, "Importar novos", self.apply, icon="import",
                                         state="disabled")
        self.apply_button.pack(side="left")
        self.close_button = ActionButton(footer, "Fechar", self.close, kind="neutral",
                                         icon="cancel")
        self.close_button.pack(side="right")
        self.unit.trace_add("write", self.invalidate)
        self.unknown.trace_add("write", self.invalidate)
        self.update_idletasks()
        self.lift()
        if not self.winfo_viewable():
            self.wait_visibility()
        self.grab_set()
        self._load_units()

    def _load_units(self):
        def success(data):
            self.combo.configure(values=[r["nome"] for r in data["itens"]
                                         if r["ativo"] and not r["excluido"]])

        self.runner.submit(lambda api=self.api: api.list_records("unidades"), success,
                           self._failed, owner=self)

    # -- estado -------------------------------------------------------------
    def _set_busy(self, busy, text=None):
        self.busy = busy
        state = "disabled" if busy else "normal"
        for button in (self.choose_button, self.preview_button, self.create_button,
                       self.create_all_button, self.map_button, self.undo_button, self.close_button):
            button.configure(state=state)
        self.unknown_check.configure(state=state)
        self.combo.configure(state="disabled" if busy or (self.workbook and self.workbook.has_unit)
                             else "normal")
        self.apply_button.configure(
            state="normal" if not busy and self.plan and self.plan["contagem"]["novos"] else "disabled")
        if text:
            self.info.configure(text=text, text_color=C["text"])

    def invalidate(self, *_):
        self.plan = None
        self.apply_button.configure(state="disabled")
        self.table.populate([])
        self._row_selected()
        if self.workbook:
            self.info.configure(text="Gere uma nova prévia antes de importar.", text_color=C["text"])

    def _row_selected(self, _event=None):
        selection = self.table.tree.selection()
        if selection and self.plan:
            row = self.plan["linhas"][int(selection[0])]
            text = f"Linha {row['linha']}: {row['motivo']}"
        else:
            text = "Selecione uma linha para ler o motivo completo."
        self.reason.configure(text=text)

    def close(self):
        if self.applying:
            self.info.configure(text="Aguarde a resposta do servidor sobre a importação.",
                                text_color=C["danger"])
            return
        if self.has_unsaved() and not dialogs.discard(
                self, "As decisões sobre unidades e cargos ainda não foram importadas. "
                      "Fechar mesmo assim?", yes="Descartar decisões", no="Voltar à importação"):
            return
        if self.winfo_exists():
            self.destroy()

    def has_unsaved(self):
        return self.applying or bool(self.decisions and not self.imported)

    def _error(self, text):
        self.info.configure(text=text, text_color=C["danger"])

    def _failed(self, exc):
        applying, self.applying = self.applying, False
        if applying:
            self.intents.finish(SLOT, exc)
        if isinstance(exc, (SessionExpiredError, PinChangeRequiredError)):
            if self.on_auth_error:
                self.on_auth_error(exc)
            return
        code = exc.code if isinstance(exc, ApiError) else None
        if code == "previa_desatualizada":
            self.invalidate()
        self._set_busy(False)
        # Vale também para erros 5xx: o lote pode ter sido gravado.
        if applying and unknown_outcome(exc):
            text = (friendly_error(exc) + " O resultado é desconhecido. Sem alterar a planilha nem "
                    "as opções, clique em Importar novos novamente: o servidor reconhece o mesmo "
                    "envio por até 24 horas e não grava duas vezes. Se fechar o aplicativo, gere "
                    "uma nova prévia: quem já foi gravado aparecerá como já cadastrado.")
            self._error(text)
            self.after_idle(lambda: dialogs.notify(self, "warning", "Resultado desconhecido", text))
        elif isinstance(exc, ApiError):
            self._error(exc.message)
        elif isinstance(exc, ValueError):
            self._error(str(exc))
        else:
            self._error(friendly_error(exc))

    # -- arquivo ------------------------------------------------------------
    def choose(self):
        if self.busy:
            return
        source = filedialog.askopenfilename(parent=self, filetypes=[("Planilhas Excel", "*.xls *.xlsx")])
        if source:
            self.load_file(source)

    def load_file(self, source):
        def read():
            try:
                workbook = read_employees(source)
            except ValueError:
                raise
            except Exception as exc:
                raise ValueError("Não foi possível ler a planilha.") from exc
            if len(workbook.rows) > MAX_IMPORT_ROWS:
                raise ValueError(f"A planilha excede {MAX_IMPORT_ROWS} linhas por lote. "
                                 "Divida o arquivo.")
            return workbook

        def success(workbook):
            self.workbook = workbook
            self.decisions.clear()
            self._pending_names.clear()
            self._render_pending()
            self.filename.configure(text=Path(source).name)
            self.unit.set("")
            self.invalidate()
            self._set_busy(False, f"{len(workbook.rows)} linhas encontradas. " + (
                "Unidades por linha serão usadas. Departamentos reconhecidos são convertidos; os "
                "demais exigem Unidade explícita." if workbook.has_unit else
                "Escolha ou digite a unidade desta planilha. Para arquivos mistos, inclua a coluna "
                "Unidade."))

        self._set_busy(True, "Lendo a planilha...")
        self.runner.submit(read, success, self._failed, owner=self)

    # -- prévia -------------------------------------------------------------
    def payload(self):
        def cell(value):
            return value[:2000]

        data = {
            "linhas": [{"linha": r.line, "nome": cell(r.name), "cpf": cell(r.cpf),
                        "unidade": cell(r.unit), "cargo": cell(r.role),
                        "matricula": cell(r.registration), "departamento": cell(r.department),
                        "erro_leitura": cell(r.error)}
                       for r in self.workbook.rows],
            "tem_unidade": self.workbook.has_unit,
            "unidade_padrao": "" if self.workbook.has_unit else self.unit.get()[:200],
            "permitir_cargo_ausente": bool(self.unknown.get()),
            "criar_unidades": [], "criar_cargos": [], "mapear_unidades": {}, "mapear_cargos": {},
        }
        for (kind, name), target in self.decisions.items():
            if target is None:
                data[f"criar_{kind}"].append(name)
            else:
                data[f"mapear_{kind}"][name] = target
        return data

    def preview(self):
        if self.busy:
            return
        if not self.workbook:
            self._error("Selecione uma planilha.")
            return
        if not self.workbook.has_unit and not self.unit.get().strip():
            self._error("Informe a unidade desta planilha.")
            return
        data = self.payload()

        def success(plan):
            if data != self.payload():
                self._set_busy(False, "As opções mudaram. Gere uma nova prévia.")
                return
            self.plan = plan
            self.catalogs = plan["cadastros"]
            for kind in KINDS:
                self._pending_names.update((kind, name) for name in plan["pendencias"][kind])
            self._render_pending()
            self.table.populate(
                ((i, (r["linha"], r["nome"], r["unidade"], r["cargo"], STATUS[r["situacao"]],
                      r["motivo"])) for i, r in enumerate(plan["linhas"])),
                {i: "attention" for i, r in enumerate(plan["linhas"])
                 if r["situacao"] in ("conflict", "invalid", "pending")})
            self._set_busy(False, self._counts(plan["contagem"]) + " Apenas os novos serão gravados.")

        self.plan = None
        self._set_busy(True, "Gerando prévia no servidor...")
        self.runner.submit(lambda api=self.api: api.preview_import(data), success, self._failed,
                           owner=self)

    @staticmethod
    def _counts(c):
        return (f"{c['novos']} novos • {c['existentes']} existentes • {c['repetidos']} repetidos • "
                f"{c['conflitos']} conflitos • {c['invalidos']} inválidos • "
                f"{c['pendentes']} pendentes.")

    # -- pendências ---------------------------------------------------------
    def _render_pending(self):
        def decision(key):
            if key not in self.decisions:
                return "Pendente — linhas não serão importadas"
            target = self.decisions[key]
            return "Criar novo" if target is None else f"Usar: {target}"

        selected = self.pending.tree.selection()
        self.pending.populate((f"{kind}|{name}", (KINDS[kind], name, decision((kind, name))))
                              for kind, name in sorted(self._pending_names))
        if selected and self.pending.tree.exists(selected[0]):
            self.pending.tree.selection_set(selected[0])

    def _selected_pending(self):
        selection = self.pending.tree.selection()
        if not selection:
            self._error("Selecione uma pendência na lista.")
            return None
        kind, name = selection[0].split("|", 1)
        return kind, name

    def _pending_selected(self, _event=None):
        selection = self.pending.tree.selection()
        if selection:
            kind = selection[0].split("|", 1)[0]
            self.existing.configure(values=self.catalogs.get(kind, []))
            self.existing.set("")

    def _decided(self):
        self.imported = False
        self._render_pending()
        self.invalidate()
        self.preview()

    def create_selected(self):
        key = self._selected_pending()
        if key and not self.busy:
            self.decisions[key] = None
            self._decided()

    def create_all(self):
        waiting = sorted(self._pending_names - set(self.decisions))
        if not waiting or self.busy:
            return
        names = ", ".join(name for _, name in waiting)
        if len(names) > 500:
            names = names[:500] + "… (confira a lista)"
        if dialogs.confirm(
                self, "Criar cadastros",
                f"Criar {len(waiting)} cadastro(s) com estas grafias?\n\n{names}", yes="Criar"):
            self.decisions.update(dict.fromkeys(waiting))
            self._decided()

    def map_selected(self):
        key = self._selected_pending()
        if key and not self.busy:
            if not self.existing.get():
                self._error("Escolha o cadastro existente que corresponde ao nome da planilha.")
                return
            self.decisions[key] = self.existing.get()
            self._decided()

    def undo_selected(self):
        key = self._selected_pending()
        if key and not self.busy:
            self.decisions.pop(key, None)
            self._decided()

    # -- confirmação --------------------------------------------------------
    def apply(self):
        if not self.plan or self.busy:
            return
        counts = self.plan["contagem"]
        units = ", ".join(sorted({r["unidade"] for r in self.plan["linhas"] if r["situacao"] == "new"}))
        if len(units) > 240:
            units = units[:240] + "… (confira a prévia)"
        ignored = sum(counts.values()) - counts["novos"]
        if not dialogs.confirm(
                self, "Importar funcionários",
                f"Gravar {counts['novos']} novos funcionários nas unidades: {units}?\n\n"
                f"{ignored} linha(s) NÃO serão importadas (existentes, repetidas, com conflito, erro "
                "ou pendência). Cadastros existentes, atestados e anexos serão preservados. O lote é "
                "gravado por inteiro ou não é gravado.", yes="Importar", yes_icon="import"):
            return
        data = dict(self.payload(), assinatura=self.plan["assinatura"])
        key = self.intents.key(SLOT, data)

        def success(result):
            self.intents.finish(SLOT)
            self.applying = False
            self.imported = True
            self.plan = None
            self._set_busy(False, (
                f"Importação concluída: {result['inseridos']} funcionário(s) cadastrado(s), "
                f"{result['unidades_criadas']} unidade(s) e {result['cargos_criados']} cargo(s) criados. "
                f"{len(result['nao_importadas'])} linha(s) não importadas, listadas acima."))
            self.parent_view.refresh()

        self.applying = True
        self._set_busy(True, "Importando. Aguarde a confirmação do servidor...")
        self.runner.submit(lambda api=self.api: api.apply_import(data, idempotency_key=key), success,
                           self._failed, owner=self)
