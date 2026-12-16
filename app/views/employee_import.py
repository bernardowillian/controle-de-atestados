"""Explicit local preview and confirmation; never upload spreadsheet data."""
from pathlib import Path
import tkinter as tk
from tkinter import filedialog,messagebox,ttk
import customtkinter as ctk
from app.theme import COLORS as C,FONT
from app.views.native_widgets import Frame,Label,Button
from app.views.report_widgets import DataTable
from app.services.cadastros import list_catalog
from app.services.employee_import import read_employees,preview_import,apply_import,import_counts

STATUS={"new":"Novo","existing":"Já cadastrado","duplicate":"Repetido","conflict":"Conflito","invalid":"Inválido"}

class EmployeeImportDialog(ctk.CTkToplevel):
    def __init__(self,master,path,on_imported):
        super().__init__(master)
        self.path=path
        self.on_imported=on_imported
        self.workbook=None
        self.plan=None
        self.title("Gaúcha | Importar funcionários")
        self.geometry("940x650")
        self.minsize(720,500)
        self.transient(master.winfo_toplevel())
        self.grid_columnconfigure(0,weight=1)
        self.grid_rowconfigure(5,weight=1)
        Label(self,text="Importar funcionários de planilha",font=(FONT,20,"bold")).grid(row=0,column=0,sticky="w",padx=16,pady=(12,4))
        Label(self,text="XLS ou XLSX • Nome e CPF obrigatórios. Aceita Cargo ou Descrição cargo, Unidade ou Descrição Dpto. Departamentos não reconhecidos exigem Unidade explícita. Nenhum cadastro existente será alterado ou excluído.",wraplength=700,justify="left").grid(row=1,column=0,sticky="w",padx=16)
        source=Frame(self)
        source.grid(row=2,column=0,sticky="ew",padx=16,pady=8)
        Button(source,text="Escolher planilha",command=self.choose,fg_color=C["primary"]).pack(side="left")
        self.filename=Label(source,text="Nenhum arquivo selecionado",wraplength=500)
        self.filename.pack(side="left",padx=8)
        settings=Frame(self)
        settings.grid(row=3,column=0,sticky="ew",padx=16)
        Label(settings,text="Unidade desta planilha:").pack(side="left",padx=(0,6))
        self.unit=tk.StringVar(master=self)
        self.combo=ttk.Combobox(settings,textvariable=self.unit,width=30,values=[r["nome"] for r in list_catalog(path,"unidades") if r["ativo"] and not r["excluido"]])
        self.combo.pack(side="left",fill="x",expand=True)
        self.unknown=tk.BooleanVar(master=self,value=False)
        tk.Checkbutton(settings,text="Usar NAO INFORMADO se cargo ausente",variable=self.unknown,bg=C["background"]).pack(side="left",padx=6)
        self.info=Label(self,text="Selecione o arquivo e informe a unidade correta.",wraplength=700,justify="left")
        self.info.grid(row=4,column=0,sticky="w",padx=16,pady=8)
        self.table=DataTable(self,["Linha","Nome","Unidade","Cargo","Situação","Motivo"],[55,200,145,135,110,260],height=12)
        self.table.grid(row=5,column=0,sticky="nsew",padx=16)
        footer=Frame(self)
        footer.grid(row=6,column=0,sticky="ew",padx=16,pady=12)
        Button(footer,text="Gerar prévia",command=self.preview,fg_color=C["primary"]).pack(side="left",padx=(0,8))
        self.apply_button=Button(footer,text="Importar novos",command=self.apply,fg_color=C["primary"],state="disabled")
        self.apply_button.pack(side="left")
        Button(footer,text="Fechar",command=self.destroy,fg_color=C["muted"]).pack(side="right")
        self.unit.trace_add("write",self.invalidate)
        self.unknown.trace_add("write",self.invalidate)
        self.update_idletasks()
        self.lift()
        if not self.winfo_viewable():
            self.wait_visibility()
        self.grab_set()

    def invalidate(self,*_):
        self.plan=None
        self.apply_button.configure(state="disabled")
        self.table.populate([])
        if self.workbook:
            self.info.configure(text="Gere uma nova prévia antes de importar.")

    def choose(self):
        source=filedialog.askopenfilename(parent=self,filetypes=[("Planilhas Excel","*.xls *.xlsx")])
        if not source:
            return
        try:
            workbook=read_employees(source)
        except Exception as exc:
            messagebox.showwarning("Importação",str(exc) if isinstance(exc,ValueError) else "Não foi possível ler a planilha.",parent=self)
            return
        self.workbook=workbook
        self.filename.configure(text=Path(source).name)
        self.unit.set("")
        self.combo.configure(state="disabled" if workbook.has_unit else "normal")
        self.invalidate()
        self.info.configure(text=f"{len(workbook.rows)} linhas encontradas. "+("Unidades por linha serão usadas. Departamentos reconhecidos são convertidos; os demais exigem Unidade explícita." if workbook.has_unit else "Escolha ou digite a unidade desta planilha. Para arquivos mistos, inclua a coluna Unidade."))

    def preview(self):
        if not self.workbook:
            messagebox.showwarning("Importação","Selecione uma planilha.",parent=self)
            return
        if not self.workbook.has_unit and not self.unit.get().strip():
            messagebox.showwarning("Importação","Informe a unidade desta planilha.",parent=self)
            return
        try:
            self.plan=preview_import(self.path,self.workbook,self.unit.get(),self.unknown.get())
        except Exception:
            self.invalidate()
            messagebox.showerror("Importação","Não foi possível preparar a prévia.",parent=self)
            return
        self.table.populate((i,(item.row.line,item.row.name,item.row.unit,item.row.role,STATUS[item.status],item.reason)) for i,item in enumerate(self.plan))
        count=import_counts(self.plan)
        self.info.configure(text=f"{count.get('new',0)} novos • {count.get('existing',0)} existentes • {count.get('duplicate',0)} repetidos • {count.get('conflict',0)} conflitos • {count.get('invalid',0)} inválidos. Apenas os novos serão gravados.")
        self.apply_button.configure(state="normal" if count.get("new",0) else "disabled")

    def apply(self):
        if not self.plan:
            return
        count=import_counts(self.plan)
        units=sorted({item.row.unit for item in self.plan if item.status=="new"})
        details=", ".join(units)
        if len(details)>240:
            details=details[:240]+"… (confira a prévia)"
        if not messagebox.askyesno("Importar funcionários",f"Gravar {count.get('new',0)} novos funcionários nas unidades: {details}?\n\nCadastros existentes, atestados e anexos serão preservados. Linhas com conflito ou erro serão ignoradas. Confirme somente se a prévia estiver correta.",parent=self,default="no"):
            return
        try:
            added=apply_import(self.path,self.workbook,self.plan,self.unit.get(),self.unknown.get())
        except ValueError as exc:
            self.invalidate()
            messagebox.showwarning("Importação",str(exc),parent=self)
            return
        except Exception:
            messagebox.showerror("Importação","Não foi possível concluir. Nenhuma linha foi gravada.",parent=self)
            return
        self.on_imported()
        self.preview()
        messagebox.showinfo("Importação",f"{added} funcionário(s) cadastrado(s). Os registros anteriores foram preservados.",parent=self)
