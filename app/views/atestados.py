"""Interface do controle de atestados e consulta de histórico."""
import sqlite3
from datetime import date
import customtkinter as ctk
from tkinter import ttk, messagebox
from app.services.cadastros import list_employees, format_cpf
from app.services.atestados import (TIPOS, MOTIVOS, period, format_date,
                                    list_records, save_record, OverlapError)
from app.theme import COLORS as C, FONT

class AtestadosView(ctk.CTkFrame):
    def __init__(self, master, path):
        super().__init__(master, fg_color=C["background"])
        self.path = path
        self.selected = None
        self.employees = list_employees(path)
        self.rows = []
        self.grid_columnconfigure(0, weight=1)
        self.form = ctk.CTkFrame(self, fg_color=C["surface"], border_width=1, border_color=C["border"])
        self.form.grid(row=0, column=0, sticky="ew", pady=(0, 12))
        self.form.grid_columnconfigure(1, weight=1)
        self.form.grid_columnconfigure(3, weight=1)
        self.heading = ctk.CTkLabel(self.form, text="Novo atestado", font=(FONT, 17, "bold"))
        self.heading.grid(row=0, column=0, columnspan=4, sticky="w", padx=12, pady=(12,6))
        self.employee_search = self.entry("Buscar funcionário", 1, 0)
        self.employee_search.bind("<KeyRelease>", lambda _: self.filter_employees())
        self.employee = self.combo("Funcionário", 1, 2, [""], self.employee_changed)
        self.lot = ctk.CTkLabel(self.form, text="", text_color=C["muted"], wraplength=600, justify="left")
        self.lot.grid(row=2, column=0, columnspan=4, sticky="w", padx=12)
        self.kind = self.combo("Tipo", 3, 0, list(TIPOS.values()), self.kind_changed)
        self.reason = self.combo("Motivo", 3, 2, list(MOTIVOS.values()))
        self.absence = ctk.CTkCheckBox(self.form, text="Gera afastamento em dias", command=self.mode_changed,
                                        fg_color=C["primary"], hover_color=C["primary_hover"])
        self.absence.grid(row=4, column=0, columnspan=4, sticky="w", padx=12, pady=6)
        self.start = self.entry("Início (DD/MM/AAAA)", 5, 0)
        self.mode = self.combo("Calcular por", 5, 2, ["Quantidade de dias", "Data de término"], self.mode_changed)
        self.value = self.entry("Dias ou término", 6, 0)
        self.minutes = self.entry("Minutos (opcional)", 6, 2)
        self.start.bind("<KeyRelease>", lambda _: self.preview())
        self.value.bind("<KeyRelease>", lambda _: self.preview())
        self.calculation = ctk.CTkLabel(self.form, text="", text_color=C["primary"], wraplength=620, justify="left")
        self.calculation.grid(row=7, column=0, columnspan=4, sticky="w", padx=12, pady=4)
        ctk.CTkLabel(self.form, text="Observações (evite diagnósticos desnecessários)").grid(row=8, column=0, columnspan=4, sticky="w", padx=12)
        self.notes = ctk.CTkTextbox(self.form, height=65)
        self.notes.grid(row=9, column=0, columnspan=4, sticky="ew", padx=12, pady=4)
        actions = ctk.CTkFrame(self.form, fg_color="transparent")
        actions.grid(row=10, column=0, columnspan=4, sticky="w", padx=12, pady=(4,12))
        ctk.CTkButton(actions, text="Salvar atestado", command=self.save, fg_color=C["primary"], hover_color=C["primary_hover"]).pack(side="left", padx=(0,8))
        ctk.CTkButton(actions, text="Novo / limpar", command=self.clear, fg_color=C["accent"], hover_color=C["accent_hover"], text_color=C["text"]).pack(side="left")
        self.search = ctk.CTkEntry(self, placeholder_text="Buscar histórico: nome, CPF, unidade, cargo, tipo, motivo ou situação")
        self.search.grid(row=1, column=0, sticky="ew", pady=4)
        self.search.bind("<KeyRelease>", lambda _: self.render_rows())
        self.info = ctk.CTkLabel(self, text="", text_color=C["muted"])
        self.info.grid(row=2, column=0, sticky="w")
        area = ctk.CTkFrame(self, fg_color=C["surface"])
        area.grid(row=3, column=0, sticky="ew")
        area.grid_columnconfigure(0, weight=1)
        columns = ("nome","cpf","unidade","cargo","inicio","termino","dias","tipo","motivo","situacao")
        self.table = ttk.Treeview(area, columns=columns, show="headings", selectmode="browse", height=9)
        titles = ("Funcionário","CPF","Unidade","Cargo","Início","Término","Dias","Tipo","Motivo","Situação")
        widths = (170,125,140,130,105,105,60,180,190,120)
        for key, title, width in zip(columns, titles, widths):
            self.table.heading(key, text=title)
            self.table.column(key, width=width, minwidth=60, stretch=False)
        self.table.grid(row=0, column=0, sticky="ew")
        y = ttk.Scrollbar(area, orient="vertical", command=self.table.yview)
        x = ttk.Scrollbar(area, orient="horizontal", command=self.table.xview)
        y.grid(row=0, column=1, sticky="ns")
        x.grid(row=1, column=0, sticky="ew")
        self.table.configure(yscrollcommand=y.set, xscrollcommand=x.set)
        self.table.bind("<<TreeviewSelect>>", self.select)
        self.refresh()
        self.clear()

    def entry(self, label, row, col):
        ctk.CTkLabel(self.form, text=label).grid(row=row, column=col, padx=(12,6), pady=4, sticky="w")
        field = ctk.CTkEntry(self.form, height=33)
        field.grid(row=row, column=col+1, padx=(0,12), pady=4, sticky="ew")
        return field

    def combo(self, label, row, col, values, command=None):
        ctk.CTkLabel(self.form, text=label).grid(row=row, column=col, padx=(12,6), pady=4, sticky="w")
        field = ctk.CTkComboBox(self.form, values=values, command=command, state="readonly", height=33)
        field.grid(row=row, column=col+1, padx=(0,12), pady=4, sticky="ew")
        return field

    @staticmethod
    def set_entry(field, value):
        field.configure(state="normal")
        field.delete(0, "end")
        field.insert(0, str(value) if value is not None else "")

    @staticmethod
    def employee_label(emp):
        return f'{emp["nome"]} | {format_cpf(emp["cpf"])}' + (" (inativo)" if not emp["ativo"] else "")

    def filter_employees(self):
        q = self.employee_search.get().strip().casefold()
        self.employee_map = {self.employee_label(e): e for e in self.employees
                             if not q or q in (self.employee_label(e) + " " + e["cpf"]).casefold()}
        current = self.employee.get()
        self.employee.configure(values=list(self.employee_map) or [""])
        self.employee.set(current if current in self.employee_map else "")
        self.employee_changed()

    def employee_changed(self, _=None):
        if self.selected is not None:
            return
        emp = self.employee_map.get(self.employee.get())
        self.lot.configure(text=f'Unidade: {emp["unidade"]}  |  Cargo: {emp["cargo"]}' if emp else "Cadastre ou selecione um funcionário.")

    def kind_changed(self, _=None):
        if self.kind.get() == TIPOS["comparecimento"]:
            self.absence.deselect()
            self.absence.configure(state="disabled")
        else:
            self.absence.configure(state="normal")
        self.mode_changed()

    def mode_changed(self, _=None):
        absence = bool(self.absence.get())
        self.mode.configure(state="readonly" if absence else "disabled")
        self.value.configure(state="normal" if absence else "disabled")
        self.minutes.configure(state="disabled" if absence else "normal")
        self.preview()

    def read_period(self):
        mode = "dias" if self.mode.get() == "Quantidade de dias" else "termino"
        return period(self.start.get(), self.value.get(), mode, bool(self.absence.get()))

    def preview(self):
        try:
            _, end, days, ret = self.read_period()
            text = (f"Término: {end:%d/%m/%Y}  |  {days} dia(s) corrido(s)  |  Retorno previsto: {ret:%d/%m/%Y}"
                    if ret else "Sem afastamento em dias • duração opcional em minutos")
        except ValueError as exc:
            text = str(exc)
        self.calculation.configure(text=text)

    def clear(self):
        self.selected = None
        for item in self.table.selection():
            self.table.selection_remove(item)
        self.heading.configure(text="Novo atestado")
        self.employee.configure(state="readonly")
        self.set_entry(self.employee_search, "")
        self.employee.set("")
        self.filter_employees()
        self.kind.set(TIPOS["medico"])
        self.reason.set(MOTIVOS["doenca_comum"])
        self.absence.configure(state="normal")
        self.absence.select()
        self.mode.set("Quantidade de dias")
        self.set_entry(self.start, date.today().strftime("%d/%m/%Y"))
        self.set_entry(self.value, "1")
        self.set_entry(self.minutes, "")
        self.notes.delete("1.0","end")
        self.mode_changed()

    def refresh(self):
        self.rows = list_records(self.path)
        self.render_rows()

    def render_rows(self):
        q = self.search.get().strip().casefold()
        children = self.table.get_children()
        if children:
            self.table.delete(*children)
        n = 0
        for r in self.rows:
            values = (r["nome"], format_cpf(r["cpf"]), r["unidade_historica"], r["cargo_historico"],
                      format_date(r["inicio"]), format_date(r["termino"]), r["dias"],
                      TIPOS[r["tipo"]], MOTIVOS[r["motivo"]], r["situacao"])
            if q and q not in " ".join(map(str, (*values, r["cpf"]))).casefold():
                continue
            self.table.insert("", "end", iid=str(r["id"]), values=values)
            n += 1
        self.info.configure(text=f"{n} documento(s) • Selecione uma linha para editar. Use a barra horizontal para ver todas as colunas.")

    def select(self, _):
        sel = self.table.selection()
        if not sel:
            return
        row = next((r for r in self.rows if str(r["id"]) == sel[0]), None)
        if row is None:
            return
        self.selected = row["id"]
        self.heading.configure(text=f'Editar atestado #{row["id"]}')
        self.set_entry(self.employee_search, "")
        self.filter_employees()
        label = next((k for k,e in self.employee_map.items() if e["id"] == row["funcionario_id"]), "")
        self.employee.set(label)
        self.employee.configure(state="disabled")
        self.employee_search.configure(state="disabled")
        self.lot.configure(text=f'Unidade no registro: {row["unidade_historica"]}  |  Cargo: {row["cargo_historico"]}')
        self.kind.set(TIPOS[row["tipo"]])
        self.reason.set(MOTIVOS[row["motivo"]])
        self.absence.configure(state="normal")
        self.absence.select() if row["afastamento"] else self.absence.deselect()
        self.mode.set("Quantidade de dias")
        self.set_entry(self.start, format_date(row["inicio"]))
        self.set_entry(self.value, row["dias"] or 1)
        self.set_entry(self.minutes, row["minutos"])
        self.notes.delete("1.0","end")
        self.notes.insert("1.0", row["observacoes"] or "")
        self.kind_changed()

    def save(self):
        try:
            emp = self.employee_map.get(self.employee.get())
            if not emp:
                raise ValueError("Selecione um funcionário.")
            start, end, _, _ = self.read_period()
            absence = bool(self.absence.get())
            raw_minutes = self.minutes.get().strip()
            if not absence and raw_minutes and (not raw_minutes.isascii() or not raw_minutes.isdecimal() or len(raw_minutes) > 4):
                raise ValueError("Informe a duração em minutos inteiros entre 1 e 1440.")
            minutes = int(raw_minutes) if not absence and raw_minutes else None
            kind = next(k for k,v in TIPOS.items() if v == self.kind.get())
            reason = next(k for k,v in MOTIVOS.items() if v == self.reason.get())
            args = (self.path, emp["id"], start, end, kind, reason, absence, minutes,
                    self.notes.get("1.0","end-1c"), self.selected)
            try:
                save_record(*args)
            except OverlapError as exc:
                if not messagebox.askyesno("Período sobreposto", str(exc) + ".\nDeseja registrar mesmo assim? Os dias coincidentes não serão duplicados no painel.", parent=self):
                    return
                save_record(*args, allow_overlap=True)
        except (ValueError, StopIteration) as exc:
            messagebox.showwarning("Atestado", str(exc) or "Confira os campos do documento.", parent=self)
            return
        except sqlite3.Error:
            messagebox.showerror("Atestado", "Não foi possível salvar o documento no banco local.", parent=self)
            return
        self.refresh()
        self.clear()
        messagebox.showinfo("Atestado", "Documento salvo com sucesso.", parent=self)
