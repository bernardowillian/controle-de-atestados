"""CID lookup and physician forms, usable both independently and in an atestado."""
import sqlite3
import webbrowser
from tkinter import StringVar, messagebox, filedialog
import customtkinter as ctk
from app.theme import COLORS as C, FONT
from app.services.cid import SOURCE_URL, catalog_count, import_catalog, search_cid
from app.services.medicos import UFS, list_doctors, save_doctor, doctor_label
from app.services.text_rules import search_key
from app.views.form_fields import field_label, required_hint
from app.views.report_widgets import DataTable
from app.views.progress import saved_card

def modal(master,title,width,height):
    win=ctk.CTkToplevel(master)
    win.title(title)
    win.transient(master.winfo_toplevel())
    win.configure(fg_color=C["background"])
    root=master.winfo_toplevel()
    x=max(0,root.winfo_rootx()+(root.winfo_width()-width)//2)
    y=max(0,root.winfo_rooty()+(root.winfo_height()-height)//2)
    win.geometry(f"{width}x{height}+{x}+{y}")
    return win

def wait_modal(master,win):
    win.update_idletasks()
    win.lift()
    previous=master.grab_current()
    if not win.winfo_viewable():
        win.wait_visibility()
    win.grab_set()
    try:
        master.wait_window(win)
    finally:
        if previous is not None and previous.winfo_exists():
            previous.grab_set()

def choose_cid(master,path):
    """Return the selected catalog row, or None on cancel."""
    win=modal(master,"Gaúcha | Dicionário CID-10",800,500)
    win.minsize(580,380)
    win.grid_columnconfigure(0,weight=1)
    win.grid_rowconfigure(3,weight=1)
    result=[]
    ctk.CTkLabel(win,text="Dicionário CID-10",font=(FONT,20,"bold")).grid(row=0,column=0,sticky="w",padx=16,pady=(12,0))
    ctk.CTkLabel(win,text="DATASUS • versão 2008 • selecione somente o CID informado no documento; não atribua diagnóstico.",
                 wraplength=740,justify="left").grid(row=1,column=0,sticky="w",padx=16,pady=4)
    query=StringVar(master=win)
    field=ctk.CTkEntry(win,textvariable=query,placeholder_text="Pesquisar código ou condição")
    field.grid(row=2,column=0,sticky="ew",padx=16,pady=4)
    table=DataTable(win,["CID","Descrição"],[100,640],height=12)
    table.grid(row=3,column=0,sticky="nsew",padx=16,pady=4)
    detail=ctk.CTkLabel(win,text="",wraplength=730,justify="left",anchor="w")
    detail.grid(row=4,column=0,sticky="ew",padx=16)
    footer=ctk.CTkFrame(win,fg_color="transparent")
    footer.grid(row=5,column=0,sticky="ew",padx=16,pady=10)
    rows={}
    def refresh():
        found,total=search_cid(path,query.get())
        rows.clear()
        rows.update((r["codigo"],r) for r in found)
        table.populate((r["codigo"],(r["codigo"],r["descricao"])) for r in found)
        count=catalog_count(path)
        detail.configure(text=(f"{total} resultado(s) • exibindo até 200 de {count} códigos" if count else
            "Dicionário ainda não importado. Baixe o ZIP oficial e clique em Importar tabela."))
    def selected(_=None):
        keys=table.tree.selection()
        if keys and keys[0] in rows:
            row=rows[keys[0]]
            detail.configure(text=f'{row["codigo"]} — {row["descricao"]}')
    def confirm(_=None):
        keys=table.tree.selection()
        if not keys or keys[0] not in rows:
            messagebox.showwarning("CID","Selecione uma linha da tabela.",parent=win)
            return
        result.append(rows[keys[0]])
        win.destroy()
    def import_zip():
        src=filedialog.askopenfilename(parent=win,title="Selecione CID10CSV.zip do DATASUS",filetypes=[("Arquivo ZIP","*.zip")])
        if not src:
            return
        try:
            count=import_catalog(path,src)
        except (ValueError,OSError,sqlite3.Error) as exc:
            messagebox.showwarning("CID",str(exc),parent=win)
            return
        refresh()
        messagebox.showinfo("CID",f"{count} códigos importados. Consulta disponível offline.",parent=win)
    ctk.CTkButton(footer,text="Selecionar CID",command=confirm,fg_color=C["primary"]).pack(side="left",padx=(0,6))
    ctk.CTkButton(footer,text="Importar tabela",command=import_zip,fg_color=C["primary"]).pack(side="left",padx=6)
    ctk.CTkButton(footer,text="Baixar tabela",command=lambda:webbrowser.open(SOURCE_URL),fg_color=C["muted"]).pack(side="left",padx=6)
    ctk.CTkButton(footer,text="Cancelar",command=win.destroy,fg_color=C["muted"]).pack(side="right")
    table.tree.bind("<<TreeviewSelect>>",selected)
    table.tree.bind("<Double-1>",confirm)
    # StringVar also catches clipboard edits, without requiring a key event.
    trace=query.trace_add("write",lambda *_:refresh())
    refresh()
    try:
        wait_modal(master,win)
    finally:
        query.trace_remove("write",trace)
    return result[0] if result else None

class DoctorForm(ctk.CTkFrame):
    def __init__(self,master,path,on_saved=None):
        super().__init__(master,fg_color=C["surface"])
        self.path,self.on_saved=path,on_saved
        self.selected=None
        self.grid_columnconfigure(1,weight=1)
        required_hint(self).grid(row=0,column=0,columnspan=2,sticky="w",padx=12,pady=6)
        self.fields={}
        for i,(key,label,required) in enumerate((("nome","Nome do médico",True),("crm","CRM",True),
                 ("uf","UF do CRM",True),("especialidade","Especialidade (opcional)",False)),1):
            field_label(self,label,required).grid(row=i,column=0,sticky="w",padx=12,pady=5)
            widget=ctk.CTkComboBox(self,values=UFS,state="readonly") if key=="uf" else ctk.CTkEntry(self)
            widget.grid(row=i,column=1,sticky="ew",padx=12,pady=5)
            self.fields[key]=widget
        self.active=ctk.CTkCheckBox(self,text="Ativo",fg_color=C["primary"])
        self.active.grid(row=5,column=0,columnspan=2,sticky="w",padx=12,pady=6)
        actions=ctk.CTkFrame(self,fg_color="transparent")
        actions.grid(row=6,column=0,columnspan=2,sticky="w",padx=12,pady=8)
        ctk.CTkButton(actions,text="Salvar médico",command=self.save,fg_color=C["primary"]).pack(side="left",padx=(0,6))
        ctk.CTkButton(actions,text="Novo / limpar",command=self.clear,fg_color=C["accent"],text_color=C["text"]).pack(side="left")
        self.clear()

    def clear(self):
        self.selected=None
        for key,widget in self.fields.items():
            if key=="uf":
                widget.set("MG")
            else:
                widget.delete(0,"end")
        self.active.select()

    def load(self,row):
        self.selected=row["id"]
        for key,widget in self.fields.items():
            if key=="uf":
                widget.set(row[key])
            else:
                widget.delete(0,"end")
                widget.insert(0,row[key] or "")
        self.active.select() if row["ativo"] else self.active.deselect()

    def save(self):
        try:
            key=save_doctor(self.path,*(self.fields[k].get() for k in ("nome","crm","uf","especialidade")),
                            bool(self.active.get()),self.selected)
        except (ValueError,sqlite3.Error) as exc:
            messagebox.showwarning("Médicos",str(exc),parent=self)
            return
        row=next(r for r in list_doctors(self.path) if r["id"]==key)
        self.load(row)
        if self.on_saved is not None:
            self.on_saved(row)

class DoctorsView(ctk.CTkFrame):
    def __init__(self,master,path):
        super().__init__(master,fg_color=C["background"])
        self.path=path
        self.grid_columnconfigure(0,weight=1)
        self.form=DoctorForm(self,path,self.saved)
        self.form.grid(row=0,column=0,sticky="ew",pady=(0,8))
        self.search=ctk.CTkEntry(self,placeholder_text="Buscar nome, CRM, UF ou especialidade")
        self.search.grid(row=1,column=0,sticky="ew",pady=4)
        self.search.bind("<KeyRelease>",lambda _:self.refresh())
        self.table=DataTable(self,["Nome","CRM","UF","Especialidade","Situação"],[235,110,65,170,100],height=10)
        self.table.grid(row=2,column=0,sticky="ew")
        self.table.tree.bind("<<TreeviewSelect>>",self.select)
        self.refresh()

    def refresh(self):
        q=search_key(self.search.get())
        self.rows=list_doctors(self.path)
        self.table.populate((r["id"],(r["nome"],r["crm"],r["uf"],r["especialidade"] or "",
             "Ativo" if r["ativo"] else "Inativo")) for r in self.rows if not q or q in
             search_key(doctor_label(r)+" "+(r["especialidade"] or "")))

    def select(self,_=None):
        keys=self.table.tree.selection()
        if keys:
            row=next((r for r in self.rows if str(r["id"])==keys[0]),None)
            if row:
                self.form.load(row)

    def saved(self,row):
        self.refresh()
        if not saved_card(self,"Médico cadastrado com sucesso."):
            self.form.clear()

    def resume(self):
        self.refresh()

def new_doctor(master,path):
    win=modal(master,"Gaúcha | Cadastrar médico",540,390)
    result=[]
    def saved(row):
        result[:] = [row]
        # Both choices preserve the parent form; clear only this modal if selected.
        if saved_card(win,"Médico cadastrado com sucesso.",
                      "Continuar retorna ao atestado com o médico selecionado. Limpar progresso permite cadastrar outro médico."):
            win.destroy()
        else:
            form.clear()
    form=DoctorForm(win,path,saved)
    form.pack(fill="both",expand=True,padx=12,pady=12)
    win.protocol("WM_DELETE_WINDOW",win.destroy)
    wait_modal(master,win)
    return result[-1] if result else None
