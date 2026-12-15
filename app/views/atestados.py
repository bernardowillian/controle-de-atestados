"""Interface do controle de atestados e consulta de histórico."""
import sqlite3
from datetime import date
import customtkinter as ctk
from tkinter import ttk, messagebox, Listbox, StringVar
from app.services.cadastros import list_employees, format_cpf
from app.services.atestados import (TIPOS, MOTIVOS, period, format_date,
                                    list_records, save_record, delete_record, OverlapError,
                                    matching_employees, infer_period_mode)
from app.theme import COLORS as C, FONT
from app.services.text_rules import search_key
from app.views.form_fields import field_label, set_required, required_hint, FullClickComboBox
from app.views.anexos import AttachmentsDialog
from app.services.anexos import list_attachments
from app.services.medicos import list_doctors, doctor_label
from app.views.medical import choose_cid, new_doctor
from app.views.progress import saved_card
from app.views.filters import FilterBar, catalog_options

class AtestadosView(ctk.CTkFrame):
    def __init__(self, master, path):
        super().__init__(master, fg_color=C["background"])
        self.path = path
        self.selected = None
        self.employees = list_employees(path)
        self.rows = []
        self.grid_columnconfigure(0, weight=1)
        toolbar = ctk.CTkFrame(self, fg_color="transparent")
        toolbar.grid(row=0, column=0, sticky="ew", pady=(0,10))
        self.form_button = ctk.CTkButton(toolbar, text="Formulário", command=self.show_form,
                                         fg_color=C["primary"], hover_color=C["primary_hover"])
        self.form_button.pack(side="left", padx=(0,8))
        self.history_button = ctk.CTkButton(toolbar, text="Histórico de atestados", command=self.show_history,
                                            fg_color=C["primary"], hover_color=C["primary_hover"])
        self.history_button.pack(side="left")
        self.form = ctk.CTkFrame(self, fg_color=C["surface"], border_width=1, border_color=C["border"])
        self.form.grid(row=1, column=0, sticky="ew", pady=(0, 12))
        self.form.grid_columnconfigure(1, weight=1)
        self.form.grid_columnconfigure(3, weight=1)
        self.heading = ctk.CTkLabel(self.form, text="Novo atestado", font=(FONT, 17, "bold"))
        self.heading.grid(row=0, column=0, columnspan=4, sticky="w", padx=12, pady=(12,6))
        required_hint(self.form).grid(row=0,column=2,columnspan=2,sticky="e",padx=12)
        self.employee_search = self.entry("Buscar funcionário", 1, 0)
        self.employee_query = StringVar(master=self)
        self.employee_search.configure(textvariable=self.employee_query)
        self.employee = self.combo("Funcionário", 1, 2, [""], self.employee_changed)
        self.lot = ctk.CTkLabel(self.form, text="", text_color=C["muted"], wraplength=320, justify="left")
        self.lot.grid(row=2, column=0, columnspan=2, sticky="nw", padx=12)
        self.result_frame = ctk.CTkFrame(self.form, fg_color=C["surface"])
        self.result_frame.grid(row=2, column=2, columnspan=2, sticky="ew", padx=(12,14), pady=(0,5))
        self.result_frame.grid_columnconfigure(0, weight=1)
        self.result_caption = ctk.CTkLabel(self.result_frame, text="Resultados da busca • clique para selecionar",
                                            text_color=C["muted"], anchor="w")
        self.result_caption.grid(row=0, column=0, columnspan=2, sticky="ew")
        self.result_list = Listbox(self.result_frame, height=3, exportselection=False,
                                   font=(FONT, 10), bg=C["surface"], fg=C["text"],
                                   selectbackground=C["primary"], selectforeground="#FFFFFF",
                                   highlightthickness=1, highlightbackground=C["border"], relief="flat")
        self.result_list.grid(row=1, column=0, sticky="ew")
        result_scroll = ttk.Scrollbar(self.result_frame, orient="vertical", command=self.result_list.yview)
        result_scroll.grid(row=1, column=1, sticky="ns")
        self.result_list.configure(yscrollcommand=result_scroll.set)
        self.result_list.bind("<<ListboxSelect>>", self.choose_result)
        self.employee_search.bind("<Return>", self.choose_unique_result)
        self.employee_filters=FilterBar(self.result_frame,["Unidade","Cargo"],self.filter_employees)
        self.employee_filters.grid(row=2,column=0,columnspan=2,sticky="ew",pady=4)
        self.employee_results = []
        self.update_employee_filters()
        self.kind = self.combo("Tipo", 3, 0, list(TIPOS.values()), self.kind_changed)
        self.reason = self.combo("Motivo", 3, 2, list(MOTIVOS.values()))
        self.absence = ctk.CTkCheckBox(self.form, text="Gera afastamento em dias", command=self.mode_changed,
                                        fg_color=C["primary"], hover_color=C["primary_hover"])
        self.absence.grid(row=4, column=0, columnspan=4, sticky="w", padx=12, pady=6)
        self.start = self.entry("Início (DD/MM/AAAA)", 5, 0,required=True)
        self.mode = self.combo("Calcular por", 5, 2, ["Quantidade de dias", "Data de término"], self.calculation_mode_changed)
        self.value_label = field_label(self.form,"Quantidade de dias",True)
        self.value_label.grid(row=6, column=0, padx=(12,6), pady=4, sticky="w")
        self.value = ctk.CTkEntry(self.form, height=33)
        self.value.grid(row=6, column=1, padx=(0,12), pady=4, sticky="ew")
        self.minutes = self.entry("Minutos (opcional)", 6, 2)
        self.start.bind("<KeyRelease>", lambda _: self.preview())
        self.value.bind("<KeyRelease>", lambda _: self.preview())
        self.calculation = ctk.CTkLabel(self.form, text="", text_color=C["primary"], wraplength=620, justify="left")
        self.calculation.grid(row=7, column=0, columnspan=4, sticky="w", padx=12, pady=4)
        medical = ctk.CTkFrame(self.form,fg_color=C["surface"],border_width=1,border_color=C["border"])
        medical.grid(row=8,column=0,columnspan=4,sticky="ew",padx=12,pady=8)
        medical.grid_columnconfigure(1,weight=1)
        field_label(medical,"CID (opcional)").grid(row=0,column=0,sticky="w",padx=8,pady=5)
        self.cids = []
        self.cid_label = ctk.CTkLabel(medical,text="Não informado",wraplength=400,justify="left",anchor="w")
        self.cid_label.grid(row=0,column=1,sticky="ew",padx=8)
        cid_actions=ctk.CTkFrame(medical,fg_color="transparent")
        cid_actions.grid(row=0,column=2,sticky="e",padx=8)
        ctk.CTkButton(cid_actions,text="Dicionário CID",width=125,command=self.pick_cid,fg_color=C["primary"]).pack(side="left",padx=(0,4))
        ctk.CTkButton(cid_actions,text="Remover",width=75,command=self.remove_cid,fg_color=C["muted"]).pack(side="left")
        field_label(medical,"Médico (opcional)").grid(row=1,column=0,sticky="w",padx=8,pady=5)
        self.doctor = FullClickComboBox(medical,values=["Não informado"],state="readonly")
        self.doctor.grid(row=1,column=1,sticky="ew",padx=8,pady=5)
        ctk.CTkButton(medical,text="+ Cadastrar médico",command=self.add_doctor,fg_color=C["primary"]).grid(row=1,column=2,sticky="ew",padx=8,pady=5)
        self.doctor_map = {"Não informado":None}
        self.doctor.set("Não informado")
        self.fill_doctors()
        ctk.CTkLabel(self.form, text="Observações (opcional; evite diagnósticos desnecessários)",
                     text_color=C["text"]).grid(row=9,column=0,columnspan=4,sticky="w",padx=12,pady=(4,0))
        self.notes = ctk.CTkTextbox(self.form,height=80,fg_color=C["notes_background"],
                                    text_color=C["text"],border_width=1,border_color=C["notes_border"])
        self.notes.grid(row=10,column=0,columnspan=4,sticky="ew",padx=12,pady=(4,8))
        actions = ctk.CTkFrame(self.form, fg_color="transparent")
        actions.grid(row=11, column=0, columnspan=4, sticky="w", padx=12, pady=(4,12))
        ctk.CTkButton(actions, text="Salvar atestado", command=self.save, fg_color=C["primary"], hover_color=C["primary_hover"]).pack(side="left", padx=(0,8))
        ctk.CTkButton(actions, text="Novo / limpar", command=self.clear, fg_color=C["accent"], hover_color=C["accent_hover"], text_color=C["text"]).pack(side="left")
        ctk.CTkButton(actions, text="Salvar e anexar", command=lambda: self.save(True),
                      fg_color=C["primary"], hover_color=C["primary_hover"]).pack(side="left", padx=8)
        self.delete_button=ctk.CTkButton(actions,text="Excluir atestado",command=self.delete_selected,fg_color=C["danger"],state="disabled")
        self.delete_button.pack(side="left",padx=(0,8))
        self.attachment_button = ctk.CTkButton(self.form, text="Anexos do registro", command=self.manage_attachments,
                                                fg_color=C["primary"], hover_color=C["primary_hover"], state="disabled")
        self.attachment_button.grid(row=12,column=0,columnspan=4,sticky="w",padx=12,pady=(0,12))
        self.history_search=ctk.CTkFrame(self,fg_color="transparent")
        self.history_search.grid(row=2,column=0,sticky="ew",pady=4)
        self.history_search.grid_columnconfigure(0,weight=1)
        self.search = ctk.CTkEntry(self.history_search, placeholder_text="Buscar histórico: nome, CPF, unidade, cargo, tipo, motivo ou situação")
        self.search.grid(row=0, column=0, sticky="ew", pady=4)
        self.filters=FilterBar(self.history_search,["Unidade","Cargo","Tipo","Motivo","Situação"],self.render_rows)
        self.filters.grid(row=1,column=0,sticky="ew")
        self.search.bind("<KeyRelease>", lambda _: self.render_rows())
        self.info = ctk.CTkLabel(self, text="", text_color=C["muted"])
        self.info.grid(row=3, column=0, sticky="w")
        area = ctk.CTkFrame(self, fg_color=C["surface"])
        area.grid(row=4, column=0, sticky="ew")
        self.history_area = area
        area.grid_columnconfigure(0, weight=1)
        columns = ("nome","cpf","unidade","cargo","inicio","termino","dias","tipo","motivo","situacao","cid","medico")
        self.table = ttk.Treeview(area, columns=columns, show="headings", selectmode="browse", height=13)
        titles = ("Funcionário","CPF","Unidade","Cargo","Início","Término","Dias","Tipo","Motivo","Situação","CID","Médico")
        widths = (170,125,140,130,105,105,60,180,190,120,85,230)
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
        for sequence in ("<Button-4>", "<Button-5>", "<MouseWheel>"):
            self.table.bind(sequence, self.table_wheel)
        for sequence in ("<Shift-Button-4>", "<Shift-Button-5>", "<Shift-MouseWheel>"):
            self.table.bind(sequence, lambda event: self.table_wheel(event, horizontal=True))
        self.employee_trace = self.employee_query.trace_add("write", lambda *_: self.filter_employees())
        self.refresh()
        self.clear()
        self.show_form()

    def destroy(self):
        self.employee_query.trace_remove("write", self.employee_trace)
        super().destroy()

    def scroll_to_top(self):
        # CustomTkinter 5.2.2 exposes the canvas as a private attribute.
        canvas = getattr(self.master, "_parent_canvas", None)
        if canvas is not None:
            canvas.yview_moveto(0)

    def show_form(self):
        self.history_search.grid_remove()
        self.info.grid_remove()
        self.history_area.grid_remove()
        self.form.grid()
        self.form_button.configure(fg_color=C["accent"], text_color=C["text"])
        self.history_button.configure(fg_color=C["primary"], text_color="#FFFFFF")
        self.scroll_to_top()

    def show_history(self):
        self.form.grid_remove()
        self.history_search.grid()
        self.info.grid()
        self.history_area.grid()
        self.form_button.configure(fg_color=C["primary"], text_color="#FFFFFF")
        self.history_button.configure(fg_color=C["accent"], text_color=C["text"])
        self.scroll_to_top()

    def table_wheel(self, event, horizontal=False):
        direction = -1 if getattr(event, "num", None) == 4 or getattr(event, "delta", 0) > 0 else 1
        scroll = self.table.xview_scroll if horizontal else self.table.yview_scroll
        scroll(direction, "units")
        return "break"

    def entry(self, label, row, col, required=False):
        field_label(self.form,label,required).grid(row=row, column=col, padx=(12,6), pady=4, sticky="w")
        field = ctk.CTkEntry(self.form, height=33)
        field.grid(row=row, column=col+1, padx=(0,12), pady=4, sticky="ew")
        return field

    def combo(self, label, row, col, values, command=None):
        caption = field_label(self.form,label,True)
        caption.grid(row=row, column=col, padx=(12,6), pady=4, sticky="w")
        field = FullClickComboBox(self.form, values=values, command=command, state="readonly", height=33)
        field.grid(row=row, column=col+1, padx=(0,12), pady=4, sticky="ew")
        field.required_label = caption
        return field

    @staticmethod
    def set_entry(field, value):
        field.configure(state="normal")
        field.delete(0, "end")
        field.insert(0, str(value) if value is not None else "")

    @staticmethod
    def employee_label(emp):
        return f'{emp["nome"]} | {format_cpf(emp["cpf"])}' + (" (inativo)" if not emp["ativo"] else "")

    def update_employee_filters(self):
        self.employee_filters.options("Unidade",catalog_options(self.path,"unidades",self.employees,"unidade"))
        self.employee_filters.options("Cargo",catalog_options(self.path,"cargos",self.employees,"cargo"))

    def filter_employees(self):
        self.employee_results = matching_employees(self.employees, self.employee_search.get())
        if self.selected is None:
            self.employee_results=[e for e in self.employee_results if self.employee_filters.matches(Unidade=e["unidade"],Cargo=e["cargo"])]
        self.employee_map = {self.employee_label(e): e for e in self.employee_results}
        current = self.employee.get()
        self.employee.configure(values=list(self.employee_map) or [""])
        self.employee.set(current if current in self.employee_map else "")
        self.result_list.configure(state="normal")
        self.result_list.delete(0, "end")
        for emp in self.employee_results:
            self.result_list.insert("end", self.employee_label(emp))
        self.result_caption.configure(text=f"{len(self.employee_results)} resultado(s) • clique para selecionar" if self.employee_results else "Nenhum funcionário encontrado")
        if self.selected is not None:
            self.result_list.configure(state="disabled")
        self.employee_changed()

    def choose_result(self, _event=None):
        if self.selected is not None:
            return
        selection = self.result_list.curselection()
        if selection:
            self.employee.set(self.employee_label(self.employee_results[selection[0]]))
            self.employee_changed()

    def choose_unique_result(self, _event=None):
        if self.selected is None and len(self.employee_results) == 1:
            self.employee.set(self.employee_label(self.employee_results[0]))
            self.employee_changed()
        return "break"

    def employee_changed(self, _=None):
        if self.selected is not None:
            return
        emp = self.employee_map.get(self.employee.get())
        self.result_list.selection_clear(0, "end")
        if emp:
            index = next(i for i, item in enumerate(self.employee_results) if item["id"] == emp["id"])
            self.result_list.selection_set(index)
            self.result_list.see(index)
        self.lot.configure(text=f'Unidade: {emp["unidade"]}  |  Cargo: {emp["cargo"]}' if emp else "Selecione um resultado à direita." if self.employee_results else "Cadastre um funcionário ou ajuste a busca.")

    def kind_changed(self, _=None):
        if self.kind.get() == TIPOS["comparecimento"]:
            self.absence.deselect()
            self.absence.configure(state="disabled")
        else:
            self.absence.configure(state="normal")
        self.mode_changed()

    def calculation_mode_changed(self, _=None):
        # Uma troca explícita de modo descarta entradas incompatíveis.
        raw = self.value.get().strip()
        if (self.mode.get() == "Quantidade de dias" and "/" in raw) or (self.mode.get() == "Data de término" and raw and "/" not in raw):
            self.set_entry(self.value, "")
        self.mode_changed()

    def mode_changed(self, _=None):
        absence = bool(self.absence.get())
        self.mode.configure(state="readonly" if absence else "disabled")
        set_required(self.mode.required_label,"Calcular por",absence)
        self.value.configure(state="normal" if absence else "disabled")
        self.minutes.configure(state="disabled" if absence else "normal")
        self.preview()

    def read_period(self):
        mode = "dias" if self.mode.get() == "Quantidade de dias" else "termino"
        absence = bool(self.absence.get())
        if absence:
            mode = infer_period_mode(self.value.get(), mode)
            if mode == "termino":
                self.mode.set("Data de término")
        set_required(self.value_label,"Data de término" if mode == "termino" else "Quantidade de dias",absence)
        return period(self.start.get(), self.value.get(), mode, absence)

    def preview(self):
        try:
            _, end, days, ret = self.read_period()
            text = (f"Término: {end:%d/%m/%Y}  |  {days} dia(s) corrido(s)  |  Retorno previsto: {ret:%d/%m/%Y}"
                    if ret else "Sem afastamento em dias • duração opcional em minutos")
        except ValueError as exc:
            self.calculation.configure(text=str(exc), text_color=C["danger"])
            return
        self.calculation.configure(text=text, text_color=C["primary"])

    def render_cids(self):
        self.cid_label.configure(text="\n".join(f'{r["codigo"]} — {r["descricao"]}' for r in self.cids) or "Não informado")

    def pick_cid(self):
        rows=choose_cid(self,self.path,self.cids)
        if rows is not None:
            self.cids=rows
            self.render_cids()

    def remove_cid(self):
        if not self.cids:
            return
        win=ctk.CTkToplevel(self)
        win.title("Remover CID")
        win.transient(self.winfo_toplevel())
        win.geometry("430x210")
        options={r["codigo"]:r for r in self.cids}
        combo=FullClickComboBox(win,values=list(options),state="readonly")
        combo.pack(padx=16,pady=16)
        combo.set(next(iter(options)))
        def remove():
            self.cids=[r for r in self.cids if r["codigo"]!=combo.get()]
            self.render_cids()
            win.destroy()
        ctk.CTkButton(win,text="Remover selecionado",command=remove,fg_color=C["danger"]).pack(pady=4)
        ctk.CTkButton(win,text="Cancelar",command=win.destroy).pack(pady=4)
        from app.views.medical import wait_modal
        wait_modal(self,win)

    def fill_doctors(self,doctor_id=None):
        doctors=list_doctors(self.path)
        self.doctor_map={"Não informado":None}
        self.doctor_map.update((doctor_label(r),r["id"]) for r in doctors if r["ativo"] or r["id"]==doctor_id)
        self.doctor.configure(values=list(self.doctor_map))
        self.doctor.set(next((k for k,v in self.doctor_map.items() if v==doctor_id),"Não informado"))

    def add_doctor(self):
        selected=self.doctor_map.get(self.doctor.get())
        row=new_doctor(self,self.path)
        self.fill_doctors(row["id"] if row and row["ativo"] else selected)
        if row and not row["ativo"]:
            messagebox.showwarning("Médicos","O médico cadastrado está inativo e não foi vinculado ao atestado.",parent=self)

    def resume(self):
        current=self.employee_map.get(self.employee.get())
        key=current["id"] if current else None
        doctor_id=self.doctor_map.get(self.doctor.get())
        self.employees=list_employees(self.path)
        self.update_employee_filters()
        self.filter_employees()
        if key is not None:
            label=next((k for k,e in self.employee_map.items() if e["id"]==key),None)
            if label is None:
                self.employee_filters.reset(notify=False)
                self.set_entry(self.employee_search,"")
                self.filter_employees()
                if self.selected is not None:
                    self.employee_search.configure(state="disabled")
                label=next((k for k,e in self.employee_map.items() if e["id"]==key),None)
            if label:
                self.employee.set(label)
                self.employee_changed()
        self.fill_doctors(doctor_id)
        self.refresh()

    def clear(self):
        self.selected = None
        for item in self.table.selection():
            self.table.selection_remove(item)
        self.heading.configure(text="Novo atestado")
        self.delete_button.configure(state="disabled")
        self.employee_filters.enabled(True)
        self.employee_filters.reset(notify=False)
        self.attachment_button.configure(state="disabled",text="Anexos do registro")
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
        self.cids = []
        self.render_cids()
        self.fill_doctors()
        self.mode_changed()

    def refresh(self):
        self.rows = list_records(self.path)
        self.filters.options("Unidade",catalog_options(self.path,"unidades",self.rows,"unidade_historica"))
        self.filters.options("Cargo",catalog_options(self.path,"cargos",self.rows,"cargo_historico"))
        self.filters.options("Tipo",TIPOS.values())
        self.filters.options("Motivo",MOTIVOS.values())
        self.filters.options("Situação",sorted({r["situacao"] for r in self.rows}))
        self.render_rows()

    def render_rows(self):
        q = search_key(self.search.get())
        children = self.table.get_children()
        if children:
            self.table.delete(*children)
        n = 0
        for r in self.rows:
            if not self.filters.matches(Unidade=r["unidade_historica"],Cargo=r["cargo_historico"],Tipo=TIPOS[r["tipo"]],Motivo=MOTIVOS[r["motivo"]],Situação=r["situacao"]):
                continue
            values = (r["nome"], format_cpf(r["cpf"]), r["unidade_historica"], r["cargo_historico"],
                      format_date(r["inicio"]), format_date(r["termino"]), r["dias"],
                      TIPOS[r["tipo"]], MOTIVOS[r["motivo"]], r["situacao"], ", ".join(c["codigo"] for c in r["cids"]),
                      f'{r["medico_nome"]} [#{r["medico_id"]}]' if r["medico_id"] else "")
            if q and q not in search_key(" ".join(map(str, (*values, r["cpf"], " ".join(c["descricao"] for c in r["cids"]))))):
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
        self.load_record(row)

    def load_record(self,row):
        self.selected = row["id"]
        self.delete_button.configure(state="normal")
        self.employee_filters.enabled(False)
        self.heading.configure(text=f'Editar atestado #{row["id"]}')
        self.update_attachment_button()
        self.set_entry(self.employee_search, "")
        self.filter_employees()
        label = next((k for k,e in self.employee_map.items() if e["id"] == row["funcionario_id"]), "")
        self.employee.set(label)
        self.employee.configure(state="disabled")
        self.employee_search.configure(state="disabled")
        self.result_list.configure(state="disabled")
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
        self.cids = list(row["cids"])
        self.render_cids()
        self.fill_doctors(row["medico_id"])
        self.kind_changed()
        self.show_form()

    def delete_selected(self):
        if self.selected is None:
            return
        if not messagebox.askyesno("Excluir atestado",f"Excluir definitivamente o atestado #{self.selected}? Os anexos e vínculos de CID deste atestado também serão removidos. Cópias em backups anteriores permanecem.",parent=self):
            return
        try:
            delete_record(self.path,self.selected)
        except ValueError as exc:
            messagebox.showwarning("Atestado",str(exc),parent=self)
            return
        except sqlite3.Error:
            messagebox.showerror("Atestado","Não foi possível excluir o atestado.",parent=self)
            return
        self.clear()
        self.refresh()
        self.show_history()
        messagebox.showinfo("Atestado","Atestado excluído com sucesso.",parent=self)

    def update_attachment_button(self):
        if self.selected is not None:
            count = len(list_attachments(self.path,self.selected))
            self.attachment_button.configure(state="normal",text=f"Anexos do registro ({count})")

    def manage_attachments(self):
        if self.selected is not None:
            dialog = AttachmentsDialog(self,self.path,self.selected)
            self.wait_window(dialog)
            self.update_attachment_button()

    def save(self, open_attachments=False):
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
            medical = {"cid_codes":[r["codigo"] for r in self.cids],"doctor_id":self.doctor_map.get(self.doctor.get())}
            try:
                record_id = save_record(*args,**medical)
            except OverlapError as exc:
                if not messagebox.askyesno("Período sobreposto", str(exc) + ".\nDeseja registrar mesmo assim? Os dias coincidentes não serão duplicados no painel.", parent=self):
                    return
                record_id = save_record(*args, allow_overlap=True,**medical)
        except (ValueError, StopIteration) as exc:
            messagebox.showwarning("Atestado", str(exc) or "Confira os campos do documento.", parent=self)
            return
        except sqlite3.Error:
            messagebox.showerror("Atestado", "Não foi possível salvar o documento no banco local.", parent=self)
            return
        self.refresh()
        row=next(r for r in self.rows if r["id"]==record_id)
        self.load_record(row)
        if open_attachments:
            dialog = AttachmentsDialog(self,self.path,record_id)
            self.wait_window(dialog)
            self.update_attachment_button()
        if not saved_card(self,"Atestado salvo com sucesso."):
            self.clear()
            self.show_form()
