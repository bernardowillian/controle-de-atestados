import sqlite3
import customtkinter as ctk
from tkinter import messagebox
from app.theme import COLORS as C, FONT
from app.services.cats import list_cats, save_cat, TIPOS_CAT, STATUS_CAT, MOTIVOS_CAT
from app.services.atestados import list_records, format_date, parse_date, MOTIVOS
from app.services.cadastros import format_cpf
from app.views.report_widgets import DataTable

class CatsView(ctk.CTkFrame):
    def __init__(self,master,path):
        super().__init__(master,fg_color=C["background"])
        self.path = path
        self.selected = None
        self.grid_columnconfigure(0,weight=1)
        self.records = [r for r in list_records(path) if r["motivo"] in MOTIVOS_CAT]
        ctk.CTkLabel(self,text="Controle interno • não emite nem transmite CAT ao eSocial.",
                     text_color=C["muted"],anchor="w").grid(row=0,column=0,sticky="ew",pady=(0,6))
        form = self.form = ctk.CTkFrame(self,fg_color=C["surface"])
        form.grid(row=1,column=0,sticky="ew",pady=(0,10))
        form.grid_columnconfigure(1,weight=1)
        form.grid_columnconfigure(3,weight=1)
        self.heading = ctk.CTkLabel(form,text="Nova CAT",font=(FONT,17,"bold"))
        self.heading.grid(row=0,column=0,columnspan=4,sticky="w",padx=12,pady=8)
        self.query = self.field("Buscar atestado",1,0)
        self.query.bind("<KeyRelease>",lambda _:self.filter_records())
        ctk.CTkLabel(form,text="Atestado").grid(row=2,column=0,sticky="w",padx=12)
        self.record = ctk.CTkComboBox(form,values=[""],state="readonly",command=self.record_changed)
        self.record.grid(row=2,column=1,columnspan=3,sticky="ew",padx=12,pady=4)
        self.detail = ctk.CTkLabel(form,text="",text_color=C["muted"],wraplength=600,justify="left")
        self.detail.grid(row=3,column=0,columnspan=4,sticky="w",padx=12)
        self.kind = self.combo("Tipo de CAT",4,0,list(TIPOS_CAT.values()))
        self.status = self.combo("Situação",4,2,list(STATUS_CAT.values()),self.status_changed)
        self.number = self.field("Número",5,0)
        self.issued = self.field("Emissão (DD/MM/AAAA)",5,2)
        buttons = ctk.CTkFrame(form,fg_color="transparent")
        buttons.grid(row=6,column=0,columnspan=4,sticky="w",padx=12,pady=10)
        ctk.CTkButton(buttons,text="Salvar CAT",command=self.save,fg_color=C["primary"],hover_color=C["primary_hover"]).pack(side="left",padx=(0,8))
        ctk.CTkButton(buttons,text="Novo / limpar",command=self.clear,fg_color=C["accent"],text_color=C["text"]).pack(side="left")
        self.search = ctk.CTkEntry(self,placeholder_text="Pesquisar CAT por nome, unidade, número ou situação")
        self.search.grid(row=2,column=0,sticky="ew",pady=5)
        self.search.bind("<KeyRelease>",lambda _:self.render())
        self.table = DataTable(self,["Funcionário","Atestado","Unidade","Motivo","Tipo","Situação","Número","Emissão"],
                               [175,90,130,180,145,100,160,105],height=9)
        self.table.grid(row=3,column=0,sticky="ew")
        self.table.tree.bind("<<TreeviewSelect>>",self.select)
        self.refresh()
        self.clear()

    def field(self,label,row,col):
        ctk.CTkLabel(self.form,text=label).grid(row=row,column=col,sticky="w",padx=12,pady=4)
        widget = ctk.CTkEntry(self.form)
        widget.grid(row=row,column=col+1,sticky="ew",padx=12,pady=4)
        return widget

    def combo(self,label,row,col,values,command=None):
        ctk.CTkLabel(self.form,text=label).grid(row=row,column=col,sticky="w",padx=12,pady=4)
        widget = ctk.CTkComboBox(self.form,values=values,state="readonly",command=command)
        widget.grid(row=row,column=col+1,sticky="ew",padx=12,pady=4)
        return widget

    @staticmethod
    def set_entry(field,value):
        field.configure(state="normal")
        field.delete(0,"end")
        field.insert(0,value or "")

    def filter_records(self):
        q = self.query.get().strip().casefold()
        self.record_map = {}
        for r in self.records:
            label = f'#{r["id"]} | {r["nome"]} | {format_date(r["inicio"])} | {MOTIVOS[r["motivo"]]}'
            if not q or q in (label+" "+r["cpf"]+" "+format_cpf(r["cpf"])).casefold():
                self.record_map[label] = r
        current = self.record.get()
        self.record.configure(values=list(self.record_map) or [""])
        self.record.set(current if current in self.record_map else "")
        self.record_changed()

    def record_changed(self,_=None):
        r = self.record_map.get(self.record.get())
        self.detail.configure(text=f'{r["unidade_historica"]} | {r["cargo_historico"]}' if r else
                              f"{len(self.record_map)} atestado(s) elegível(is). Abra a lista e selecione.")

    def status_changed(self,_=None):
        issued = self.status.get()=="Emitida"
        for field in (self.number,self.issued):
            if not issued:
                self.set_entry(field,"")
            field.configure(state="normal" if issued else "disabled")

    def clear(self):
        self.selected = None
        for key in self.table.tree.selection():
            self.table.tree.selection_remove(key)
        self.heading.configure(text="Nova CAT")
        self.record.configure(state="readonly")
        self.set_entry(self.query,"")
        self.record.set("")
        self.filter_records()
        self.kind.set("Inicial")
        self.status.set("Pendente")
        self.status_changed()

    def refresh(self):
        self.rows = list_cats(self.path)
        self.render()

    def render(self):
        q = self.search.get().strip().casefold()
        rows=[]
        for r in self.rows:
            values = (r["nome"],f'#{r["atestado_id"]}',r["unidade_historica"],MOTIVOS[r["motivo"]],
                      TIPOS_CAT[r["tipo"]],STATUS_CAT[r["status"]],r["numero"] or "",
                      format_date(r["data_emissao"]) if r["data_emissao"] else "")
            if not q or q in " ".join(values).casefold():
                rows.append((r["id"],values))
        self.table.populate(rows)

    def select(self,_):
        selection = self.table.tree.selection()
        if not selection:
            return
        r = next((r for r in self.rows if str(r["id"])==selection[0]),None)
        if not r:
            return
        self.selected = r["id"]
        self.heading.configure(text=f'Editar CAT #{r["id"]}')
        self.set_entry(self.query,"")
        self.filter_records()
        self.record.set(next((k for k,v in self.record_map.items() if v["id"]==r["atestado_id"]),""))
        self.record.configure(state="disabled")
        self.query.configure(state="disabled")
        self.record_changed()
        self.kind.set(TIPOS_CAT[r["tipo"]])
        self.status.set(STATUS_CAT[r["status"]])
        self.set_entry(self.number,r["numero"])
        self.set_entry(self.issued,format_date(r["data_emissao"]) if r["data_emissao"] else "")
        self.status_changed()

    def save(self):
        try:
            r = self.record_map.get(self.record.get())
            if not r:
                raise ValueError("Selecione um atestado elegível.")
            kind = next(k for k,v in TIPOS_CAT.items() if v==self.kind.get())
            status = next(k for k,v in STATUS_CAT.items() if v==self.status.get())
            issued = parse_date(self.issued.get()) if status=="emitida" else None
            save_cat(self.path,r["id"],kind,status,self.number.get() if issued else "",issued,self.selected)
        except (ValueError,StopIteration) as exc:
            messagebox.showwarning("CAT",str(exc) or "Confira os campos.",parent=self)
            return
        except sqlite3.Error:
            messagebox.showerror("CAT","Não foi possível salvar o registro local.",parent=self)
            return
        self.refresh()
        self.clear()
        messagebox.showinfo("CAT","Registro salvo.",parent=self)
