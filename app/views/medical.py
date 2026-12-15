from time import perf_counter
from app.services.startup_log import log_event
"""CID lookup and physician forms, usable both independently and in an atestado."""
import sqlite3
import webbrowser
from tkinter import StringVar, messagebox, filedialog
import customtkinter as ctk
from app.views.native_widgets import Frame as NativeFrame, Label as NativeLabel, Button as NativeButton
from app.theme import COLORS as C, FONT
from app.services.cid import SOURCE_URL, ALTERNATIVE_URL, catalog_count, import_catalog, search_cid, save_manual_cid
from app.services.medicos import HomonymError, list_doctors, save_doctor, doctor_label, delete_doctor
from app.services.cadastros import catalog_status
from app.services.text_rules import search_key
from app.views.form_fields import field_label, required_hint, FullClickComboBox
from app.views.report_widgets import DataTable
from app.views.progress import saved_card
from app.views.filters import FilterBar
from app.views.editor_modal import EditorModal, list_actions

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

def choose_cid(master,path,initial=()):
    """Keep selections across searches; return all on confirmation, None on cancel."""
    win=modal(master,"Gaúcha | Dicionário CID",960,580)
    win.minsize(760,450)
    win.grid_columnconfigure(0,weight=1)
    win.grid_rowconfigure(3,weight=1)
    result=[]
    chosen={r["codigo"]:dict(r) for r in initial}
    NativeLabel(win,text="Dicionário CID",font=(FONT,20,"bold")).grid(row=0,column=0,sticky="w",padx=16,pady=(12,0))
    NativeLabel(win,text="CID-10 importado / códigos manuais • registre apenas o CID do documento. Não atribua diagnóstico.",
                 wraplength=740,justify="left").grid(row=1,column=0,sticky="w",padx=16,pady=4)
    query=StringVar(master=win)
    search_panel=NativeFrame(win,fg_color="transparent")
    search_panel.grid(row=2,column=0,sticky="ew",padx=16,pady=4)
    search_panel.grid_columnconfigure(0,weight=1)
    field=ctk.CTkEntry(search_panel,textvariable=query,placeholder_text="Pesquisar código ou condição")
    field.grid(row=0,column=0,sticky="ew",padx=(0,6))
    origin=FullClickComboBox(search_panel,values=["Todas as origens","Importado","Manual"],state="readonly",command=lambda _:refresh(),width=155)
    origin.set("Todas as origens")
    origin.grid(row=0,column=1,sticky="e")
    tables=NativeFrame(win,fg_color="transparent")
    tables.grid(row=3,column=0,sticky="nsew",padx=16,pady=4)
    tables.grid_columnconfigure(0,weight=3)
    tables.grid_columnconfigure(1,weight=2)
    tables.grid_rowconfigure(1,weight=1)
    NativeLabel(tables,text="Resultados — marque com um clique",font=(FONT,13,"bold")).grid(row=0,column=0,sticky="w")
    chosen_title=NativeLabel(tables,text="",font=(FONT,13,"bold"))
    chosen_title.grid(row=0,column=1,sticky="w",padx=8)
    table=DataTable(tables,["✓","CID","Descrição","Origem"],[55,80,340,90],height=12)
    table.grid(row=1,column=0,sticky="nsew",padx=(0,6))
    basket=DataTable(tables,["CID","Descrição"],[80,235],height=12)
    basket.grid(row=1,column=1,sticky="nsew",padx=(6,0))
    NativeLabel(tables,text="Clique no resultado para adicionar ou desmarcar.",text_color=C["muted"]).grid(row=2,column=0,sticky="w")
    NativeLabel(tables,text="Clique aqui para remover.",text_color=C["muted"]).grid(row=2,column=1,sticky="w",padx=8)
    detail=NativeLabel(win,text="",wraplength=730,justify="left",anchor="w")
    detail.grid(row=4,column=0,sticky="ew",padx=16)
    footer=NativeFrame(win,fg_color="transparent")
    footer.grid(row=5,column=0,sticky="ew",padx=16,pady=10)
    rows={}
    def redraw_basket():
        chosen_title.configure(text=f"CIDs selecionados ({len(chosen)})")
        basket.populate((code,(code,r["descricao"])) for code,r in chosen.items())
    def refresh():
        found,total=search_cid(path,query.get(),origin={"Importado":"importado","Manual":"manual"}.get(origin.get(),""))
        rows.clear()
        rows.update((r["codigo"],r) for r in found)
        table.populate((r["codigo"],("✓" if r["codigo"] in chosen else "□",r["codigo"],r["descricao"],r["origem"])) for r in found)
        redraw_basket()
        count=catalog_count(path)
        detail.configure(text=(f"{total} resultado(s) • exibindo até 200 de {count} códigos" if count else
            "Dicionário vazio. Importe a tabela ou cadastre um CID manualmente."))
    def toggle(code):
        if code not in rows:
            return
        row=rows[code]
        if code in chosen:
            del chosen[code]
        else:
            chosen[code]=dict(row)
        table.tree.set(code,"c0","✓" if code in chosen else "□")
        redraw_basket()
        detail.configure(text=f'{code} — {row["descricao"]}')

    def toggle_click(event):
        if table.tree.identify_region(event.x,event.y)=="cell":
            toggle(table.tree.identify_row(event.y))
            return "break"

    def toggle_key(_=None):
        toggle(table.tree.focus())
        return "break"

    def remove_click(event):
        if basket.tree.identify_region(event.x,event.y)=="cell":
            code=basket.tree.identify_row(event.y)
            if code in chosen:
                del chosen[code]
                if table.tree.exists(code):
                    table.tree.set(code,"c0","□")
                redraw_basket()
            return "break"

    def confirm():
        result.append(list(chosen.values()))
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
    def manual():
        dialog=modal(win,"Gaúcha | Cadastrar CID manualmente",500,360)
        field_label(dialog,"Código conforme documento",True).pack(anchor="w",padx=16,pady=(12,2))
        code=ctk.CTkEntry(dialog)
        code.pack(fill="x",padx=16)
        code.insert(0,query.get())
        field_label(dialog,"Descrição conferida na fonte",True).pack(anchor="w",padx=16,pady=(12,2))
        description=ctk.CTkTextbox(dialog,height=80)
        description.pack(fill="x",padx=16)
        NativeLabel(dialog,text="Cadastro manual, não validado pelo catálogo oficial.",wraplength=450,text_color=C["danger"]).pack(pady=8)
        def save():
            try:
                key=save_manual_cid(path,code.get(),description.get("1.0","end-1c"))
            except (ValueError,sqlite3.Error) as exc:
                messagebox.showwarning("CID",str(exc),parent=dialog)
                return
            dialog.destroy()
            origin.set("Todas as origens")
            query.set(key)
            refresh()
            if table.tree.exists(key):
                if key not in chosen:
                    toggle(key)
                table.tree.see(key)
        NativeButton(dialog,text="Salvar CID",command=save,fg_color=C["primary"]).pack(pady=4)
        NativeButton(dialog,text="Cancelar",command=dialog.destroy,fg_color=C["muted"]).pack(pady=4)
        wait_modal(win,dialog)
    NativeButton(footer,text="Cadastrar CID",command=manual,width=105,fg_color=C["primary"]).pack(side="left",padx=(0,4))
    NativeButton(footer,text="Confirmar seleção",width=145,command=confirm,fg_color=C["primary"]).pack(side="left",padx=(0,6))
    NativeButton(footer,text="Importar tabela",width=105,command=import_zip,fg_color=C["primary"]).pack(side="left",padx=6)
    NativeButton(footer,text="Fonte alternativa",width=110,command=lambda:webbrowser.open(ALTERNATIVE_URL),fg_color=C["muted"]).pack(side="left",padx=6)
    NativeButton(footer,text="Cancelar",width=80,command=win.destroy,fg_color=C["muted"]).pack(side="right")
    table.tree.bind("<ButtonRelease-1>",toggle_click)
    table.tree.bind("<space>",toggle_key)
    basket.tree.bind("<ButtonRelease-1>",remove_click)
    # StringVar also catches clipboard edits, without requiring a key event.
    trace=query.trace_add("write",lambda *_:refresh())
    refresh()
    try:
        wait_modal(master,win)
    finally:
        query.trace_remove("write",trace)
    return result[0] if result else None

class DoctorForm(NativeFrame):
    def __init__(self,master,path,on_saved=None,on_deleted=None):
        super().__init__(master,fg_color=C["surface"])
        self.path,self.on_saved=path,on_saved
        self.on_deleted=on_deleted
        self.selected=None
        self.grid_columnconfigure(1,weight=1)
        required_hint(self).grid(row=0,column=0,columnspan=2,sticky="w",padx=12,pady=6)
        field_label(self,"Nome do médico",True).grid(row=1,column=0,sticky="w",padx=12,pady=5)
        self.name=ctk.CTkEntry(self)
        self.name.grid(row=1,column=1,sticky="ew",padx=12,pady=5)
        self.active=ctk.CTkCheckBox(self,text="Ativo",fg_color=C["primary"])
        self.active.grid(row=2,column=0,columnspan=2,sticky="w",padx=12,pady=6)
        actions=NativeFrame(self,fg_color="transparent")
        actions.grid(row=3,column=0,columnspan=2,sticky="w",padx=12,pady=8)
        NativeButton(actions,text="Salvar médico",command=self.save,fg_color=C["primary"]).pack(side="left",padx=(0,6))
        NativeButton(actions,text="Novo / limpar",command=self.clear,fg_color=C["accent"],text_color=C["text"]).pack(side="left")
        self.delete_button=NativeButton(actions,text="Excluir médico",command=self.delete_selected,fg_color=C["danger"],state="disabled")
        if on_deleted is not None:
            self.delete_button.pack(side="left",padx=6)
        self.clear()

    def clear(self):
        self.selected=None
        self.delete_button.configure(state="disabled")
        self.name.delete(0,"end")
        self.active.select()

    def load(self,row):
        self.selected=row["id"]
        self.delete_button.configure(state="disabled" if row.get("excluido") else "normal")
        self.name.delete(0,"end")
        self.name.insert(0,row["nome"])
        self.active.select() if row["ativo"] else self.active.deselect()

    def delete_selected(self):
        if self.selected is None or self.on_deleted is None:
            return
        if not messagebox.askyesno("Excluir médico","Excluir este médico? Se houver atestados vinculados, ele ficará marcado como Excluído e o histórico será preservado.",parent=self,default="no"):
            return
        try:
            result=delete_doctor(self.path,self.selected)
        except (ValueError,sqlite3.Error) as exc:
            messagebox.showwarning("Médicos",str(exc),parent=self)
            return
        self.clear()
        self.on_deleted(result)

    def choose_homonym(self,rows):
        win=modal(self,"Gaúcha | Nome já cadastrado",520,300)
        NativeLabel(win,text="Já existe médico com este nome. Escolha um cadastro ou confirme outro profissional.",
                     wraplength=460,justify="left").pack(padx=12,pady=12)
        labels={doctor_label(r):r for r in rows}
        combo=FullClickComboBox(win,values=list(labels),state="readonly",width=450)
        combo.pack(padx=12,pady=8)
        combo.set(next(iter(labels)))
        result=[]
        def choose(value):
            result.append(value)
            win.destroy()
        NativeButton(win,text="Usar cadastro existente",command=lambda:choose(labels[combo.get()]),fg_color=C["primary"]).pack(pady=4)
        NativeButton(win,text="É outro profissional",command=lambda:choose(True),fg_color=C["accent"],text_color=C["text"]).pack(pady=4)
        NativeButton(win,text="Cancelar",command=win.destroy,fg_color=C["muted"]).pack(pady=4)
        wait_modal(self,win)
        return result[0] if result else None

    def save(self):
        try:
            try:
                key=save_doctor(self.path,self.name.get(),bool(self.active.get()),self.selected)
            except HomonymError as exc:
                choice=self.choose_homonym(exc.rows)
                if choice is None:
                    return
                if choice is not True:
                    self.load(choice)
                    if self.on_saved is not None:
                        self.on_saved(choice)
                    return
                key=save_doctor(self.path,self.name.get(),bool(self.active.get()),self.selected,allow_homonym=True)
        except (ValueError,sqlite3.Error) as exc:
            messagebox.showwarning("Médicos",str(exc),parent=self)
            return
        row=next(r for r in list_doctors(self.path) if r["id"]==key)
        self.load(row)
        if self.on_saved is not None:
            self.on_saved(row)

class DoctorsView(NativeFrame):
    def __init__(self,master,path):
        super().__init__(master,fg_color=C["background"])
        self.path=path
        self.grid_columnconfigure(0,weight=1)
        self.editor=EditorModal(self,"Médicos",720,420)
        self.form=None
        search_panel=NativeFrame(self,fg_color="transparent")
        search_panel.grid(row=1,column=0,sticky="ew",pady=4)
        search_panel.grid_columnconfigure(0,weight=1)
        self.search=ctk.CTkEntry(search_panel,placeholder_text="Buscar nome do médico ou identificador")
        self.search.grid(row=0,column=0,sticky="ew")
        self.filters=FilterBar(search_panel,["Situação"],self.render_rows)
        self.filters.options("Situação",["Ativo","Inativo","Excluído"])
        self.filters.grid(row=1,column=0,sticky="ew")
        self.search.bind("<KeyRelease>",lambda _:self.render_rows())
        self.table=DataTable(self,["Nome","Identificador","Situação"],[360,110,100],height=16)
        self.table.grid(row=2,column=0,sticky="ew")
        list_actions(self,self.table.tree,self.editor,"+ Novo médico",self.open_new,self.select)
        self.refresh()

    def refresh(self):
        self.rows=list_doctors(self.path)
        self.render_rows()

    def render_rows(self):
        matches=self.filters.matcher()
        q=search_key(self.search.get())
        self.table.populate((r["id"],(r["nome"],f'#{r["id"]}',
             catalog_status(r))) for r in self.rows if matches(Situação=catalog_status(r)) and (not q or q in
             search_key(doctor_label(r))))

    def ensure_form(self):
        if self.form is None:
            started=perf_counter()
            self.form=DoctorForm(self.editor.body,self.path,self.saved,self.deleted)
            self.form.grid(row=0,column=0,sticky="ew",pady=(0,8))
            log_event(f'formulario_medicos | {round((perf_counter()-started)*1000)}ms',database=self.path)

    def open_new(self):
        if self.editor.allow_replace():
            self.ensure_form()
            self.form.clear()
            self.editor.open()

    def select(self,_=None):
        keys=self.table.tree.selection()
        if keys:
            row=next((r for r in self.rows if str(r["id"])==keys[0]),None)
            if row and row.get("excluido"):
                messagebox.showinfo("Médicos","Médico excluído, mantido para preservar o histórico.",parent=self)
                return
            if row and self.editor.allow_replace():
                self.ensure_form()
                self.form.load(row)
                self.editor.open()

    def deleted(self,result):
        self.refresh()
        self.editor.hide(keep=False)
        messagebox.showinfo("Médicos","Médico marcado como Excluído; histórico preservado." if result=="retained" else "Médico excluído.",parent=self)

    def saved(self,row):
        self.refresh()
        if not saved_card(self.form,"Médico cadastrado com sucesso.","Continuar mantém o registro aberto para edição. Limpar progresso volta à lista."):
            self.form.clear()
            self.editor.hide(keep=False)

    def resume(self):
        self.refresh()

def new_doctor(master,path):
    win=modal(master,"Gaúcha | Cadastrar médico",540,250)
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
