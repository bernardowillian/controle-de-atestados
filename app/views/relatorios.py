from datetime import date
import sqlite3
import customtkinter as ctk
from app.views.native_widgets import Frame as NativeFrame, Label as NativeLabel, Button as NativeButton
from tkinter import filedialog, messagebox
from app.theme import COLORS as C
from app.views.form_fields import field_label, required_hint, FullClickComboBox
from app.services.text_rules import search_key
from app.views.filters import catalog_options
from app.services.atestados import list_records, parse_date, TIPOS, MOTIVOS
from app.services.relatorios import report, table_data, export_excel, export_pdf
from app.views.report_widgets import DataTable
from app.services.audit import event

CAT_FILTERS = {"Todas":"","Pendentes":"pendente","Emitidas":"emitida",
               "Sem registro":"sem_registro","Não se aplica":"nao_aplicavel"}

class RelatoriosView(NativeFrame):
    def __init__(self,master,path):
        super().__init__(master,fg_color=C["background"])
        self.path = path
        self.grid_columnconfigure(0,weight=1)
        self.form = NativeFrame(self,fg_color=C["surface"])
        self.form.grid(row=0,column=0,sticky="ew",pady=(0,10))
        self.form.grid_columnconfigure(1,weight=1)
        self.form.grid_columnconfigure(3,weight=1)
        today = date.today()
        rows = list_records(path)
        self.start = self.entry("De (DD/MM/AAAA)",0,0,today.replace(day=1).strftime("%d/%m/%Y"),required=True)
        self.end = self.entry("Até (DD/MM/AAAA)",0,2,today.strftime("%d/%m/%Y"),required=True)
        self.query = self.entry("Nome ou CPF",1,0)
        self.unit = self.combo("Unidade",1,2,["Todas"]+catalog_options(path,"unidades",rows,"unidade_historica"))
        self.role = self.combo("Cargo",2,0,["Todos"]+catalog_options(path,"cargos",rows,"cargo_historico"))
        self.kind = self.combo("Tipo",2,2,["Todos"]+list(TIPOS.values()))
        self.reason = self.combo("Motivo",3,0,["Todos"]+list(MOTIVOS.values()))
        self.cat = self.combo("CAT",3,2,list(CAT_FILTERS))
        actions = NativeFrame(self.form,fg_color="transparent")
        actions.grid(row=4,column=0,columnspan=4,sticky="w",padx=12,pady=10)
        NativeButton(actions,text="Consultar",command=self.refresh,fg_color=C["primary"]).pack(side="left",padx=(0,8))
        NativeButton(actions,text="Exportar Excel",command=lambda:self.export("xlsx"),fg_color=C["primary"]).pack(side="left",padx=(0,8))
        NativeButton(actions,text="Exportar PDF",command=lambda:self.export("pdf"),fg_color=C["accent"],text_color=C["text"]).pack(side="left")
        NativeButton(actions,text="Limpar filtros",command=self.reset_filters,fg_color=C["muted"]).pack(side="left",padx=8)
        self.cpf = ctk.CTkCheckBox(self.form,text="Incluir CPF nos arquivos exportados (opcional)",fg_color=C["primary"])
        self.cpf.grid(row=5,column=0,columnspan=4,sticky="w",padx=12,pady=(0,12))
        required_hint(self.form).grid(row=6,column=0,columnspan=4,sticky="w",padx=12,pady=(0,8))
        self.info = NativeLabel(self,text="",text_color=C["text"],wraplength=680,justify="left")
        self.info.grid(row=1,column=0,sticky="w",pady=(0,8))
        self.table = DataTable(self,["Funcionário","Unidade","Cargo","Início","Término","Dias no período","Tipo","Motivo","CAT"],
                               [180,130,130,105,105,110,170,180,220],height=12)
        self.table.grid(row=2,column=0,sticky="ew")
        self.refresh()

    def entry(self,label,row,col,value="",required=False):
        field_label(self.form,label,required).grid(row=row,column=col,sticky="w",padx=10,pady=5)
        widget = ctk.CTkEntry(self.form)
        widget.insert(0,value)
        widget.grid(row=row,column=col+1,sticky="ew",padx=10,pady=5)
        return widget

    def combo(self,label,row,col,values):
        NativeLabel(self.form,text=label).grid(row=row,column=col,sticky="w",padx=10,pady=5)
        widget = FullClickComboBox(self.form,values=values,state="readonly")
        widget.set(values[0])
        widget.grid(row=row,column=col+1,sticky="ew",padx=10,pady=5)
        return widget

    def reset_filters(self):
        self.query.delete(0,"end")
        for field in (self.unit,self.role,self.kind,self.reason,self.cat):
            field.set(field.cget("values")[0])
        self.refresh()

    def refresh(self):
        try:
            data = report(self.path,parse_date(self.start.get()),parse_date(self.end.get()),self.query.get(),
                "" if self.unit.get()=="Todas" else self.unit.get(),
                "" if self.role.get()=="Todos" else self.role.get(),
                next((k for k,v in TIPOS.items() if v==self.kind.get()),""),
                next((k for k,v in MOTIVOS.items() if v==self.reason.get()),""),
                CAT_FILTERS[self.cat.get()])
        except (ValueError,sqlite3.Error) as exc:
            self.table.populate([])
            self.info.configure(text="Consulta inválida. Confira o período e tente novamente.",text_color=C["danger"])
            messagebox.showwarning("Relatórios",str(exc) if isinstance(exc,ValueError) else "Falha na consulta local.",parent=self)
            return None
        self.info.configure(text=f'{data["documentos"]} documento(s) | {data["funcionarios"]} funcionário(s) | '
                            f'{data["dias"]} dias distintos | CATs vinculadas: {data["cats_pendentes"]} pendente(s), '
                            f'{data["cats_emitidas"]} emitida(s).\nDias por linha podem se sobrepor; o total elimina duplicidade.',
                            text_color=C["text"])
        _,values = table_data(data)
        self.table.populate((r["id"],v) for r,v in zip(data["rows"],values))
        return data

    def export(self,ext):
        data = self.refresh()
        if data is None:
            return
        destination = filedialog.asksaveasfilename(parent=self,defaultextension="."+ext,
            initialfile="relatorio_atestados."+ext,filetypes=[("Excel" if ext=="xlsx" else "PDF","*."+ext)])
        if not destination:
            return
        try:
            (export_excel if ext=="xlsx" else export_pdf)(data,destination,bool(self.cpf.get()))
        except Exception:
            messagebox.showerror("Relatórios","Não foi possível exportar. Verifique as dependências, permissões e se o arquivo está fechado.",parent=self)
            return
        try:
            event(self.path,"exportacao_"+ext,"relatorios")
        except Exception:
            messagebox.showwarning("Relatórios","Arquivo exportado, mas o evento de auditoria não foi registrado.",parent=self)
            return
        messagebox.showinfo("Relatórios","Arquivo exportado. Mantenha-o em local autorizado.",parent=self)
