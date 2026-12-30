"""Peças comuns da Visão Geral e dos Relatórios: filtros, abertura de registro e diálogos."""
from __future__ import annotations

from calendar import monthrange
from datetime import date, datetime, timedelta
from tkinter import font as tkfont

import customtkinter as ctk

from app.services.afastamento import matching_employees
from app.services.relatorio_modelos import format_value
from app.services.rules import format_cpf
from app.services.text_rules import search_key
from app.theme import COLORS as C, FONTS
from app.views import dialogs
from app.views.filters import ALL
from app.views.form_fields import FullClickComboBox
from app.views.native_widgets import Frame, Label, pixels
from app.views.page import FIELD_GAP, LABEL_GAP, Flow, roomy
from app.views.record_selector import RecordSelector
from app.views.ui import ActionButton, SmartTable, Tooltip, entry
from app.services import operational_time

EVERYONE = "Todos os funcionários"
CONTROL = 38  # altura lógica dos campos destas telas


def br(value: str) -> str:
    return f"{value[8:10]}/{value[5:7]}/{value[:4]}" if value else ""


def parse_br(text: str, label: str) -> date:
    try:
        return datetime.strptime(text.strip(), "%d/%m/%Y").date()
    except ValueError:
        raise ValueError(f"{label}: informe uma data válida no formato DD/MM/AAAA.") from None


def month_bounds(day: date) -> tuple[date, date]:
    return day.replace(day=1), day.replace(day=monthrange(day.year, day.month)[1])


class ManagementFilters(Frame):
    """Período com atalhos, unidade, cargo e funcionário.

    `on_change()` é chamado quando o operador muda algum valor; datas digitadas valem ao
    confirmar (Enter ou o botão da tela). O padrão é o mês corrente da data do servidor.
    Os campos se reorganizam conforme a largura; `actions` recebe o botão de restaurar.
    """

    def __init__(self, view, on_change, *, today: date | None = None, master=None, actions=None):
        super().__init__(master or view)
        self.view, self.on_change = view, on_change
        self.today = today or operational_time.today()
        self.employee_id = None
        self.employee_label = ""
        self.employees: list = []
        self.selector = None
        self.custom = False
        self.grid_columnconfigure(0, weight=1)
        gap, small = pixels(self, FIELD_GAP), pixels(self, LABEL_GAP)

        period = self.period_row = Flow(self, 340, max_columns=2, gap=28)
        period.grid(row=0, column=0, sticky="ew")
        shortcuts = Frame(period)
        Label(shortcuts, text="Atalhos de período", text_color=C["muted"]).pack(
            anchor="w", pady=(0, small))
        line = Frame(shortcuts)
        line.pack(anchor="w")
        self.current_button = ActionButton(line, "Mês atual", lambda: self.shortcut(0),
                                           kind="neutral")
        self.current_button.pack(side="left", padx=(0, gap))
        self.previous_button = ActionButton(line, "Mês anterior", lambda: self.shortcut(1),
                                            kind="neutral")
        self.previous_button.pack(side="left")
        roomy(self.current_button, self.previous_button)
        dates = Frame(period)
        fields_ = []
        for column, text in enumerate(("Data inicial", "Data final")):
            dates.grid_columnconfigure(column, weight=1, uniform="data")
            box = Frame(dates)
            box.grid(row=0, column=column, sticky="ew", padx=(0 if column == 0 else gap, 0))
            Label(box, text=text, text_color=C["muted"]).pack(anchor="w", pady=(0, small))
            field = entry(box, width=120, height=CONTROL, placeholder_text="DD/MM/AAAA")
            field.pack(fill="x")
            fields_.append(field)
        self.start, self.end = fields_
        period.set_items([shortcuts, dates])
        for field in fields_:
            field.bind("<KeyRelease>", self._typed, add="+")
            field.bind("<Return>", lambda _: self.on_change() or "break", add="+")

        Frame(self, fg_color=C["border"], height=1).grid(
            row=1, column=0, sticky="ew", pady=pixels(self, 16))

        fields = self.fields_row = Flow(self, 270, max_columns=3)
        fields.grid(row=2, column=0, sticky="ew")
        self.combos = {}
        boxes = []
        for key, label in (("unidade", "Unidade"), ("cargo", "Cargo")):
            box = Frame(fields)
            Label(box, text=label, text_color=C["muted"]).pack(anchor="w", pady=(0, small))
            combo = FullClickComboBox(box, values=[ALL], state="readonly", width=120,
                                      height=CONTROL, command=lambda _: self.on_change())
            combo.set(ALL)
            combo.pack(fill="x")
            self.combos[key] = combo
            boxes.append(box)
        box = Frame(fields)
        Label(box, text="Funcionário", text_color=C["muted"]).pack(anchor="w", pady=(0, small))
        line = Frame(box)
        line.pack(fill="x")
        line.grid_columnconfigure(0, weight=1)
        self.employee_button = ActionButton(line, EVERYONE, self.pick_employee, kind="neutral",
                                            icon="search")
        self.employee_button.configure(anchor="w", width=1)
        self.employee_button.grid(row=0, column=0, sticky="ew")
        self.clear_employee_button = ActionButton(line, "", self.clear_employee, kind="neutral",
                                                  icon="cancel", tooltip="Limpar funcionário")
        self.clear_employee_button.grid(row=0, column=1, padx=(8, 0), sticky="ns")
        roomy(self.employee_button)
        self.employee_tip = Tooltip(self.employee_button, "")
        self.employee_tip.enabled = False
        self.employee_button.bind("<Configure>", lambda _: self._fit_employee(), add="+")
        boxes.append(box)
        fields.set_items(boxes)

        if actions is None:
            actions = Frame(self)
            actions.grid(row=3, column=0, sticky="ew", pady=(gap, 0))
        self.actions = actions
        self.restore_button = ActionButton(actions, "Restaurar filtros", self.restore,
                                           kind="neutral", icon="clear_filter")
        self.restore_button.pack(side="left")
        roomy(self.restore_button)
        self.set_period(*month_bounds(self.today))
        self.clear_employee_button.configure(state="disabled")

    # -- período ---------------------------------------------------------------
    def set_period(self, start: date, end: date):
        for field, value in ((self.start, start), (self.end, end)):
            field.delete(0, "end")
            field.insert(0, f"{value:%d/%m/%Y}")
        self._mark_shortcut()

    def shortcut(self, months_back: int):
        day = self.today
        if months_back:
            day = day.replace(day=1) - timedelta(days=1)
        self.set_period(*month_bounds(day))
        self.on_change()

    def _typed(self, event):
        if event.keysym not in ("Return", "Tab"):
            self._mark_shortcut()

    def _mark_shortcut(self):
        """O atalho correspondente ao período digitado fica destacado; nenhum = personalizado."""
        typed = (self.start.get(), self.end.get())
        previous = self.today.replace(day=1) - timedelta(days=1)
        chosen = False
        for button, day in ((self.current_button, self.today), (self.previous_button, previous)):
            active = typed == tuple(f"{d:%d/%m/%Y}" for d in month_bounds(day))
            chosen |= active
            button.set_style("edit" if active else "neutral")
        self.custom = not chosen

    def set_today(self, today: date):
        """Virada do dia no servidor: quem estava no mês atual ou anterior continua nele."""
        if today == self.today:
            return
        current = str(self.current_button.kind) == "edit"
        previous = str(self.previous_button.kind) == "edit"
        self.today = today
        if current:
            self.set_period(*month_bounds(today))
        elif previous:
            self.set_period(*month_bounds(today.replace(day=1) - timedelta(days=1)))
        else:
            self._mark_shortcut()

    def period(self) -> tuple[date, date]:
        start = parse_br(self.start.get(), "Data inicial")
        end = parse_br(self.end.get(), "Data final")
        if end < start:
            raise ValueError("A data final não pode ser anterior à inicial.")
        return start, end

    # -- dimensões ---------------------------------------------------------------
    def set_options(self, options: dict):
        for key, name in (("unidade", "unidades"), ("cargo", "cargos")):
            combo = self.combos[key]
            choices = [ALL, *options.get(name, [])]
            current = combo.get()
            if list(combo.cget("values")) != choices:
                combo.configure(values=choices)
            if current not in choices:
                combo.set(ALL)

    def combo_value(self, key: str) -> str:
        value = self.combos[key].get()
        return "" if value == ALL else value

    def dimensions(self) -> dict:
        return {"unidade": self.combo_value("unidade"), "cargo": self.combo_value("cargo"),
                "funcionario_id": self.employee_id}

    def values(self) -> dict:
        start, end = self.period()
        return {"inicio": start.isoformat(), "fim": end.isoformat(), **self.dimensions()}

    def restore(self, notify=True):
        for combo in self.combos.values():
            combo.set(ALL)
        self._set_employee(None)
        self.set_period(*month_bounds(self.today))
        if notify:
            self.on_change()

    # -- funcionário -------------------------------------------------------------
    def pick_employee(self):
        def load(api):
            return api.list_records("funcionarios")["itens"]

        def chosen(employee):
            if all(e["id"] != employee["id"] for e in self.employees):
                self.employees.append(employee)
            self._set_employee(employee)
            self.on_change()

        self.selector = RecordSelector(
            self.view, title="Selecionar funcionário", table_id="seletor_funcionarios",
            columns=[("nome", "Nome", 220, 3), ("cpf", "CPF", 118, 0),
                     ("unidade", "Unidade", 130, 1), ("cargo", "Cargo", 120, 1),
                     ("situacao", "Situação", 100, 0)],
            rows=self.employees, load=load, selected=self.employee_id,
            row_values=lambda e: (e["nome"], format_cpf(e["cpf"]), e["unidade"], e["cargo"],
                                  "● Ativo" if e["ativo"] else "○ Inativo"),
            search=matching_employees,
            filters=[("Unidade", lambda e: search_key(e["unidade"])),
                     ("Cargo", lambda e: search_key(e["cargo"]))],
            search_hint="Pesquisar por nome ou CPF", on_confirm=chosen)

    def _set_employee(self, employee):
        self.employee_id = employee["id"] if employee else None
        self.employee_label = employee["nome"] if employee else ""
        self._fit_employee()
        self.clear_employee_button.configure(state="normal" if employee else "disabled")

    def _fit_employee(self):
        """Nome longo termina em reticências; o nome inteiro fica na dica do botão."""
        button = self.employee_button
        name = self.employee_label or EVERYONE
        room = button.winfo_width() - pixels(self, 64)  # ícone e margens
        truncated = False
        if room > 0:
            font = tkfont.Font(root=self, font=button.tk.call(button, "cget", "-font"))
            if font.measure(name) > room:
                while name and font.measure(name + "...") > room:
                    name = name[:-1]
                name += "..."
                truncated = True
        self.employee_tip.text, self.employee_tip.enabled = self.employee_label, truncated
        if button.cget("text") != name:
            button.configure(text=name)

    def clear_employee(self):
        self._set_employee(None)
        self.on_change()


def open_record(view, references: list):
    """Abre o registro de origem; havendo vários, pergunta qual."""
    if not references or view.on_open_record is None:
        return
    if len(references) == 1:
        view.on_open_record(references[0]["recurso"], references[0]["id"])
        return
    RecordChooser(view, references)


class RecordChooser(ctk.CTkToplevel):
    def __init__(self, view, references):
        super().__init__(view, fg_color=C["background"])
        self.view, self.references = view, references
        self.previous_grab = self.grab_current()
        self.title("Gaúcha | Registros de origem")
        self.transient(view.winfo_toplevel())
        self.bind("<Escape>", lambda _: self.destroy())
        self.grid_columnconfigure(0, weight=1)
        self.grid_rowconfigure(1, weight=1)
        Label(self, text="Registros que compõem a linha", font=FONTS["heading"]).grid(
            row=0, column=0, sticky="w", padx=14, pady=(10, 4))
        self.table = SmartTable(self, [("registro", "Registro", 420, 1)], height=8)
        self.table.grid(row=1, column=0, sticky="nsew", padx=14)
        self.table.populate((str(i), (r["rotulo"],)) for i, r in enumerate(references))
        self.table.tree.selection_set("0")
        self.table.tree.focus("0")
        self.table.tree.bind("<Return>", lambda _: self.confirm() or "break")
        self.table.tree.bind("<Double-1>", lambda _: self.confirm() or "break")
        actions = Frame(self)
        actions.grid(row=2, column=0, sticky="ew", padx=14, pady=(6, 12))
        self.open_button = ActionButton(actions, "Abrir registro", self.confirm, kind="edit",
                                        icon="search")
        self.open_button.pack(side="left")
        ActionButton(actions, "Fechar", self.destroy, kind="neutral",
                     icon="cancel").pack(side="right")
        present(self, view, 520, 360)
        self.table.tree.focus_set()

    def confirm(self):
        selection = self.table.tree.selection()
        if not selection:
            return
        chosen = self.references[int(selection[0])]
        view = self.view
        self.destroy()
        view.on_open_record(chosen["recurso"], chosen["id"])

    def destroy(self):
        restore_grab(self, super().destroy)


class ListDialog(ctk.CTkToplevel):
    """Lista de registros com totais; abre o registro de origem sem perder os filtros.

    `columns`: (id, título, largura mínima, peso). `rows`: (chave, valores, referências).
    """

    def __init__(self, view, title, columns, rows, *, table_id, note="", summary="",
                 width=1200, height=560):
        super().__init__(view, fg_color=C["background"])
        self.view = view
        self.previous_grab = self.grab_current()
        self.title("Gaúcha | " + title)
        self.transient(view.winfo_toplevel())
        self.bind("<Escape>", lambda _: self.destroy())
        self.grid_columnconfigure(0, weight=1)
        self.grid_rowconfigure(2, weight=1)
        Label(self, text=title, font=FONTS["heading"]).grid(
            row=0, column=0, sticky="w", padx=14, pady=(10, 2))
        self.summary = Label(self, text=summary, wraplength=width - 60, justify="left")
        self.summary.grid(row=1, column=0, sticky="w", padx=14, pady=(0, 4))
        self.table_view = SmartTable(self, columns, height=10, table_id=table_id,
                                     empty="Nenhum registro compõe este valor.")
        self.table_view.grid(row=2, column=0, sticky="nsew", padx=14)
        self.table = self.table_view.tree
        self.note = Label(self, text=note, text_color=C["muted"], wraplength=width - 60,
                          justify="left")
        self.note.grid(row=3, column=0, sticky="w", padx=14, pady=(4, 0))
        actions = Frame(self)
        actions.grid(row=4, column=0, sticky="ew", padx=14, pady=(6, 12))
        self.references = {str(key): refs for key, _values, refs in rows}
        self.open_button = None
        if any(self.references.values()):
            self.open_button = ActionButton(actions, "Abrir registro", self.open_selected,
                                            kind="edit", icon="search", state="disabled")
            self.open_button.pack(side="left")
            self.table.bind("<<TreeviewSelect>>", self._sync, add="+")
            self.table.bind("<Return>", lambda _: self.open_selected() or "break", add="+")
            self.table.bind("<Double-1>", self._double_click, add="+")
        self.close_button = ActionButton(actions, "Fechar", self.destroy, kind="neutral",
                                         icon="cancel")
        self.close_button.pack(side="right")
        self.table_view.populate((key, values) for key, values, _refs in rows)
        present(self, view, width, height)
        self.table.focus_set()
        children = self.table.get_children()
        if children:
            self.table.focus(children[0])
            self.table.selection_set(children[0])

    def _sync(self, _event=None):
        chosen = self.table.selection()
        self.open_button.configure(
            state="normal" if chosen and self.references.get(chosen[0]) else "disabled")

    def _double_click(self, event):
        key = self.table.identify_row(event.y)
        if key and self.table.identify_region(event.x, event.y) == "cell":
            self.table.selection_set(key)
            self.open_selected()
        return "break"

    def open_selected(self):
        chosen = self.table.selection()
        references = self.references.get(chosen[0]) if chosen else None
        if not references:
            return
        view = self.view
        self.destroy()
        open_record(view, references)

    def destroy(self):
        restore_grab(self, super().destroy)


def present(window, view, width, height):
    """Centraliza, limita à tela e torna modal."""
    width = min(pixels(window, width), window.winfo_screenwidth() - 40)
    height = min(pixels(window, height), window.winfo_screenheight() - 90)
    dialogs.center_over(view, window, width, height)
    window.minsize(min(pixels(window, 480), width), min(pixels(window, 300), height))
    window.update_idletasks()
    window.lift()
    if not window.winfo_viewable():
        window.wait_visibility()
    window.grab_set()


def restore_grab(window, destroy):
    previous = window.previous_grab
    destroy()
    try:
        if previous is not None and previous.winfo_exists() and previous.winfo_viewable():
            previous.grab_set()
    except Exception:
        pass


def table_columns(definition) -> list:
    """(id, título, formato) vindos do servidor ou do modelo -> colunas do SmartTable."""
    widths = {"date": (100, 0), "int": (90, 0), "minutes": (110, 0), "text": (110, 1)}
    result = []
    for key, title, kind, *extra in definition:
        width, weight = extra if extra else widths[kind]
        if not extra and key == "funcionario":
            width, weight = 200, 3
        result.append((key, title, width, weight))
    return result


def cell(row: dict, key: str, kind: str) -> str:
    return format_value(kind, row.get(key))
