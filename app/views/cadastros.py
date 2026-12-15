from time import perf_counter
from app.services.startup_log import log_event
"""Telas de cadastro, edição, busca e inativação."""
import sqlite3
import customtkinter as ctk
from app.views.native_widgets import Frame as NativeFrame, Label as NativeLabel, Button as NativeButton
from tkinter import ttk, messagebox
from app.services.cadastros import (list_catalog, save_catalog, list_employees,
                                    save_employee, format_cpf, catalog_status, delete_catalog, delete_employee, employee_dependencies)
from app.theme import COLORS as C, FONT
from app.services.text_rules import search_key
from app.views.form_fields import CPFEntry, field_label, required_hint, FullClickComboBox
from app.views.progress import saved_card
from app.views.filters import FilterBar, catalog_options
from app.views.editor_modal import EditorModal, list_actions

class CadastroView(NativeFrame):
    def __init__(self, master, path, kind):
        super().__init__(master, fg_color=C["background"])
        self.path, self.kind = path, kind
        self.employee = kind == "funcionarios"
        self.selected = None
        self.form = None
        self.rows = []
        self.grid_columnconfigure(0, weight=1)
        search_panel=NativeFrame(self,fg_color="transparent")
        search_panel.grid(row=1,column=0,sticky="ew",pady=(0,10))
        search_panel.grid_columnconfigure(0,weight=1)
        self.search = ctk.CTkEntry(search_panel, placeholder_text="Buscar por nome, CPF, unidade ou cargo" if self.employee else "Buscar por nome", height=36)
        self.search.grid(row=0,column=0,sticky="ew")
        self.filters=FilterBar(search_panel,["Unidade","Cargo","Situação"] if self.employee else ["Situação"],self.render_rows)
        self.filters.grid(row=1,column=0,sticky="ew")
        self.search.bind("<KeyRelease>", lambda _: self.render_rows())
        self.editor=EditorModal(self,{"funcionarios":"Funcionário","unidades":"Unidade","cargos":"Cargo"}[kind],850,500)
        self.status = NativeLabel(self, text="", text_color=C["muted"], wraplength=600, justify="left")
        self.status.grid(row=2, column=0, sticky="w")
        area = NativeFrame(self, fg_color=C["surface"])
        area.grid(row=3, column=0, sticky="ew", pady=(4, 10))
        area.grid_columnconfigure(0, weight=1)
        columns = ("nome", "cpf", "unidade", "cargo", "ativo") if self.employee else ("nome", "ativo")
        self.table = ttk.Treeview(area, columns=columns, show="headings", selectmode="browse", height=16)
        labels = {"nome":"Nome", "cpf":"CPF", "unidade":"Unidade", "cargo":"Cargo", "ativo":"Situação"}
        widths = {"nome":200, "cpf":125, "unidade":130, "cargo":130, "ativo":80}
        for key in columns:
            self.table.heading(key, text=labels[key])
            self.table.column(key, width=widths[key], minwidth=65, stretch=True)
        self.table.grid(row=0, column=0, sticky="ew")
        scroll = ttk.Scrollbar(area, orient="vertical", command=self.table.yview)
        scroll.grid(row=0, column=1, sticky="ns")
        self.table.configure(yscrollcommand=scroll.set)
        horizontal = ttk.Scrollbar(area, orient="horizontal", command=self.table.xview)
        horizontal.grid(row=1, column=0, sticky="ew")
        self.table.configure(xscrollcommand=horizontal.set)
        action_bar=list_actions(self,self.table,self.editor,{"funcionarios":"+ Novo funcionário","unidades":"+ Nova unidade","cargos":"+ Novo cargo"}[kind],self.open_new,self.select)
        if self.employee:
            NativeButton(action_bar,text="Importar planilha",command=self.import_employees,fg_color=C["primary"]).pack(side="left",padx=8)
        self.refresh()

    def import_employees(self):
        from app.views.employee_import import EmployeeImportDialog
        EmployeeImportDialog(self,self.path,self.refresh)

    def ensure_form(self):
        if self.form is not None:
            return False
        started=perf_counter()
        self.form = NativeFrame(self.editor.body, fg_color=C["surface"], border_width=1, border_color=C["border"])
        self.form.grid(row=0, column=0, sticky="ew", pady=(0, 12))
        self.form.grid_columnconfigure(1, weight=1)
        self.form.grid_columnconfigure(3, weight=1)
        self.heading = NativeLabel(self.form, text="Novo cadastro", font=(FONT, 17, "bold"), text_color=C["text"])
        self.heading.grid(row=0, column=0, columnspan=4, padx=14, pady=(12, 8), sticky="w")
        required_hint(self.form).grid(row=0,column=2,columnspan=2,sticky="e",padx=14)
        self.name = self.entry("Nome", 1, 0,required=True)
        if self.employee:
            self.cpf = self.entry("CPF", 1, 2,required=True,cpf=True)
            self.registration = self.entry("Matrícula (opcional)", 2, 0)
            self.unit = self.combo("Unidade", 2, 2)
            self.role = self.combo("Cargo", 3, 0)
        self.active = ctk.CTkCheckBox(self.form, text="Ativo", fg_color=C["primary"], hover_color=C["primary_hover"])
        self.active.grid(row=4, column=0, columnspan=2, sticky="w", padx=14, pady=8)
        actions = NativeFrame(self.form, fg_color="transparent")
        actions.grid(row=5, column=0, columnspan=4, sticky="w", padx=14, pady=(6, 14))
        NativeButton(actions, text="Salvar", command=self.save, fg_color=C["primary"], hover_color=C["primary_hover"]).pack(side="left", padx=(0,8))
        NativeButton(actions, text="Novo / limpar", command=self.clear, fg_color=C["accent"], hover_color=C["accent_hover"], text_color=C["text"]).pack(side="left")
        self.delete_button=NativeButton(actions,text="Excluir cadastro",command=self.delete_selected,fg_color=C["danger"],state="disabled")
        self.delete_button.pack(side="left",padx=8)
        self.clear()
        log_event(f'formulario_cadastros | {round((perf_counter()-started)*1000)}ms',database=self.path)
        return True

    def entry(self, label, row, column, required=False, cpf=False):
        field_label(self.form,label,required).grid(row=row, column=column, padx=(14,6), pady=6, sticky="w")
        field = (CPFEntry if cpf else ctk.CTkEntry)(self.form, height=34)
        field.grid(row=row, column=column+1, padx=(0,14), pady=6, sticky="ew")
        return field

    def combo(self, label, row, column):
        field_label(self.form,label,True).grid(row=row, column=column, padx=(14,6), pady=6, sticky="w")
        field = FullClickComboBox(self.form, values=[""], state="readonly", height=34)
        field.grid(row=row, column=column+1, padx=(0,14), pady=6, sticky="ew")
        return field

    def refresh(self):
        self.rows = list_employees(self.path) if self.employee else list_catalog(self.path, self.kind)
        self.filters.options("Situação",["Ativo","Inativo"] if self.employee else ["Ativo","Inativo","Excluído"])
        if self.employee:
            self.filters.options("Unidade",catalog_options(self.path,"unidades",self.rows,"unidade"))
            self.filters.options("Cargo",catalog_options(self.path,"cargos",self.rows,"cargo"))
        self.render_rows()

    def render_rows(self):
        matches=self.filters.matcher()
        query = search_key(self.search.get())
        self.table.delete(*self.table.get_children())
        count = 0
        for row in self.rows:
            status = catalog_status(row)
            if not matches(Situação=status):
                continue
            if self.employee and not matches(Unidade=row["unidade"],Cargo=row["cargo"]):
                continue
            values = (row["nome"], format_cpf(row["cpf"]), row["unidade"]+(" (EXCLUIDO)" if row["unidade_excluida"] else ""), row["cargo"]+(" (EXCLUIDO)" if row["cargo_excluido"] else ""), status) if self.employee else (row["nome"], status)
            if query and query not in search_key(" ".join(str(v) for v in (*values, row.get("cpf",""), row.get("matricula") or ""))):
                continue
            self.table.insert("", "end", iid=str(row["id"]), values=values)
            count += 1
        self.status.configure(text=f"{count} registro(s) • Selecione uma linha e clique em Editar selecionado, ou dê duplo clique.")

    def fill_choices(self, selected=None):
        self.maps = {}
        for field, table, fk in ((self.unit, "unidades", "unidade_id"), (self.role, "cargos", "cargo_id")):
            current = selected[fk] if selected else None
            options = {f'{r["nome"]} [#{r["id"]}]' + (" (EXCLUIDO)" if r["excluido"] else " (inativo)" if not r["ativo"] else ""): r["id"]
                       for r in list_catalog(self.path, table) if r["ativo"] or (self.selected is not None and r["id"] == current)}
            self.maps[fk] = options
            field.configure(values=list(options) or [""])
            field.set(next((label for label, key in options.items() if key == current), ""))

    @staticmethod
    def set_entry(field, value):
        field.delete(0, "end")
        field.insert(0, value or "")

    def clear(self):
        self.selected = None
        for item in self.table.selection():
            self.table.selection_remove(item)
        self.heading.configure(text="Novo cadastro")
        self.delete_button.configure(state="disabled")
        self.set_entry(self.name, "")
        self.active.select()
        if self.employee:
            self.set_entry(self.cpf, "")
            self.set_entry(self.registration, "")
            self.fill_choices()
        self.name.focus_set()

    def open_new(self):
        if self.editor.allow_replace():
            if not self.ensure_form():
                self.clear()
            self.editor.open()

    def select(self, _event=None):
        selection = self.table.selection()
        if not selection:
            return
        row = next((r for r in self.rows if str(r["id"]) == selection[0]), None)
        if row is None:
            return
        if row.get("excluido"):
            messagebox.showinfo("Cadastro","Este cadastro está excluído e foi mantido apenas para preservar o histórico.",parent=self)
            return
        if self.editor.allow_replace():
            self.load_record(row)
            self.editor.open()

    def load_record(self,row):
        self.ensure_form()
        self.selected = row["id"]
        self.heading.configure(text="Editar cadastro")
        self.delete_button.configure(state="normal")
        self.set_entry(self.name, row["nome"])
        self.active.select() if row["ativo"] else self.active.deselect()
        if self.employee:
            self.set_entry(self.cpf, format_cpf(row["cpf"]))
            self.set_entry(self.registration, row["matricula"])
            self.fill_choices(row)

    def delete_selected(self):
        if self.selected is None:
            return
        key=self.selected
        try:
            if self.employee:
                counts=employee_dependencies(self.path,key)
                warning=(f"Excluir definitivamente este funcionário?\n\n"
                         f"Serão excluídos {counts['atestados']} atestado(s), {counts['cats']} CAT(s), "
                         f"{counts['anexos']} anexo(s) e todos os vínculos de CID. "
                         "Isso inclui CATs emitidas. A ação não pode ser desfeita no sistema. "
                         "A auditoria e os backups anteriores permanecem. Confira a política de retenção da empresa.")
                if not messagebox.askyesno("Excluir funcionário e histórico",warning,parent=self.form,default="no"):
                    return
                delete_employee(self.path,key)
                result="Funcionário e registros vinculados excluídos."
            else:
                if not messagebox.askyesno("Excluir cadastro","Excluir este cadastro? Se houver vínculos, será marcado como Excluído e ficará indisponível para novos vínculos.",parent=self.form,default="no"):
                    return
                retained=delete_catalog(self.path,self.kind,key)
                result="Cadastro marcado como Excluído; vínculos preservados." if retained=="retained" else "Cadastro excluído."
        except (ValueError,sqlite3.Error) as exc:
            messagebox.showwarning("Cadastro",str(exc),parent=self.form)
            return
        self.clear()
        self.refresh()
        self.editor.hide(keep=False)
        messagebox.showinfo("Cadastro",result,parent=self)

    def save(self):
        try:
            if self.employee:
                key = save_employee(self.path, self.name.get(), self.cpf.get(),
                              self.maps["unidade_id"].get(self.unit.get()),
                              self.maps["cargo_id"].get(self.role.get()),
                              self.registration.get(), bool(self.active.get()), self.selected)
            else:
                key = save_catalog(self.path, self.kind, self.name.get(), bool(self.active.get()), self.selected)
        except ValueError as exc:
            messagebox.showwarning("Cadastro", str(exc), parent=self.form)
            return
        except sqlite3.Error:
            messagebox.showerror("Cadastro", "Não foi possível salvar o registro no banco local.", parent=self.form)
            return
        self.refresh()
        self.load_record(next(r for r in self.rows if r["id"]==key))
        if not saved_card(self.form,"Cadastro salvo com sucesso.","Continuar mantém o registro aberto para edição. Limpar progresso volta à lista."):
            self.clear()
            self.editor.hide(keep=False)

    def resume(self):
        if self.employee and self.form is not None:
            current={fk:self.maps[fk].get(field.get()) for fk,field in
                     (("unidade_id",self.unit),("cargo_id",self.role))}
            self.fill_choices(current)
        self.refresh()
