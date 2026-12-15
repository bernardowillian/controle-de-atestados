from time import perf_counter
from app.services.startup_log import log_event
import sqlite3
import customtkinter as ctk
from app.views.native_widgets import Frame as NativeFrame, Label as NativeLabel, Button as NativeButton
from tkinter import messagebox, Listbox, StringVar, ttk
from app.theme import COLORS as C, FONT
from app.services.text_rules import search_key
from app.views.form_fields import field_label, set_required, required_hint, FullClickComboBox
from app.views.progress import saved_card
from app.views.filters import FilterBar, catalog_options
from app.views.editor_modal import EditorModal, list_actions
from app.views.anexos import AttachmentsDialog
from app.services.anexos import list_attachments
from app.services.cats import list_cats, save_cat, TIPOS_CAT, STATUS_CAT, matching_cat_records, cat_record_label
from app.services.atestados import list_records, format_date, parse_date, MOTIVOS
from app.views.report_widgets import DataTable

class CatsView(NativeFrame):
    def __init__(self,master,path):
        super().__init__(master,fg_color=C["background"])
        self.path = path
        self.selected = None
        self.grid_columnconfigure(0,weight=1)
        self.records = []
        self.form = None
        NativeLabel(self,text="Controle interno • qualquer atestado pode ser vinculado; avalie a necessidade da CAT. Não transmite ao eSocial.",
                     text_color=C["muted"],anchor="w").grid(row=0,column=0,sticky="ew",pady=(0,6))
        self.editor=EditorModal(self,"Controle de CAT",1050,670)
        search_panel=NativeFrame(self,fg_color="transparent")
        search_panel.grid(row=2,column=0,sticky="ew",pady=5)
        search_panel.grid_columnconfigure(0,weight=1)
        self.search = ctk.CTkEntry(search_panel,placeholder_text="Pesquisar CAT por nome, unidade, número ou situação")
        self.search.grid(row=0,column=0,sticky="ew")
        self.filters=FilterBar(search_panel,["Unidade","Cargo","Tipo","Situação"],self.render)
        self.filters.grid(row=1,column=0,sticky="ew")
        self.search.bind("<KeyRelease>",lambda _:self.render())
        self.table = DataTable(self,["Funcionário","Atestado","Unidade","Motivo","Tipo","Situação","Número","Emissão"],
                               [175,90,130,180,145,100,160,105],height=16)
        self.table.grid(row=3,column=0,sticky="ew")
        list_actions(self,self.table.tree,self.editor,"+ Nova CAT",self.open_new,self.select,row=1)
        self.refresh()

    def ensure_form(self):
        if self.form is not None:
            return False
        started=perf_counter()
        self.records=list_records(self.path)
        form = self.form = NativeFrame(self.editor.body,fg_color=C["surface"])
        form.grid(row=0,column=0,sticky="ew",pady=(0,10))
        form.grid_columnconfigure(1,weight=1)
        form.grid_columnconfigure(3,weight=1)
        self.heading = NativeLabel(form,text="Nova CAT",font=(FONT,17,"bold"))
        self.heading.grid(row=0,column=0,columnspan=4,sticky="w",padx=12,pady=8)
        required_hint(form).grid(row=0,column=2,columnspan=2,sticky="e",padx=12)
        self.query = self.field("Buscar atestado",1,0)
        self.query_var = StringVar(master=self)
        self.query.configure(textvariable=self.query_var)
        self.query.bind("<Return>", self.choose_unique_result)
        field_label(form,"Atestado",True).grid(row=2,column=0,sticky="w",padx=12)
        self.record = FullClickComboBox(form,values=[""],state="readonly",command=self.record_changed)
        self.record.grid(row=2,column=1,sticky="ew",padx=12,pady=4)
        self.detail = NativeLabel(form,text="",text_color=C["muted"],wraplength=310,justify="left")
        self.detail.grid(row=3,column=0,columnspan=2,sticky="w",padx=12)
        results = NativeFrame(form,fg_color=C["surface"])
        results.grid(row=1,column=2,rowspan=3,columnspan=2,sticky="nsew",padx=12,pady=4)
        results.grid_columnconfigure(0,weight=1)
        self.result_caption = NativeLabel(results,text="",text_color=C["muted"],anchor="w")
        self.result_caption.grid(row=0,column=0,columnspan=2,sticky="ew")
        self.result_list = Listbox(results,height=3,width=1,exportselection=False,
            font=(FONT,10),bg=C["surface"],fg=C["text"],
            selectbackground=C["primary"],selectforeground="#FFFFFF",
            highlightthickness=1,highlightbackground=C["border"],relief="flat")
        self.result_list.grid(row=1,column=0,sticky="ew")
        y = ttk.Scrollbar(results,orient="vertical",command=self.result_list.yview)
        x = ttk.Scrollbar(results,orient="horizontal",command=self.result_list.xview)
        y.grid(row=1,column=1,sticky="ns")
        x.grid(row=2,column=0,sticky="ew")
        self.result_list.configure(yscrollcommand=y.set,xscrollcommand=x.set)
        self.result_list.bind("<<ListboxSelect>>",self.choose_result)
        self.result_labels = []
        self.kind = self.combo("Tipo de CAT",4,0,list(TIPOS_CAT.values()))
        self.status = self.combo("Situação",4,2,list(STATUS_CAT.values()),self.status_changed)
        self.number = self.field("Número",5,0)
        self.issued = self.field("Emissão (DD/MM/AAAA)",5,2)
        field_label(form,"Observações (opcional)").grid(row=6,column=0,columnspan=4,sticky="w",padx=12)
        self.notes=ctk.CTkTextbox(form,height=80,fg_color=C["notes_background"],
                                  border_width=1,border_color=C["notes_border"],text_color=C["text"])
        self.notes.grid(row=7,column=0,columnspan=4,sticky="ew",padx=12,pady=(4,8))
        buttons = NativeFrame(form,fg_color="transparent")
        buttons.grid(row=8,column=0,columnspan=4,sticky="w",padx=12,pady=10)
        NativeButton(buttons,text="Salvar CAT",command=self.save,fg_color=C["primary"],hover_color=C["primary_hover"]).pack(side="left",padx=(0,8))
        NativeButton(buttons,text="Novo / limpar",command=self.clear,fg_color=C["accent"],text_color=C["text"]).pack(side="left")
        NativeButton(buttons,text="Salvar e anexar",command=lambda:self.save(True),fg_color=C["primary"]).pack(side="left",padx=8)
        self.attachment_button=NativeButton(form,text="Anexos do registro",command=self.manage_attachments,
                                             fg_color=C["primary"],state="disabled")
        self.attachment_button.grid(row=9,column=0,columnspan=4,sticky="w",padx=12,pady=(0,10))
        self.query_trace = self.query_var.trace_add("write",lambda *_:self.filter_records())
        self.clear()
        log_event(f'formulario_cats | {round((perf_counter()-started)*1000)}ms',database=self.path)
        return True

    def destroy(self):
        if hasattr(self,"query_trace"):
            self.query_var.trace_remove("write",self.query_trace)
        super().destroy()

    def field(self,label,row,col):
        caption = field_label(self.form,label)
        caption.grid(row=row,column=col,sticky="w",padx=12,pady=4)
        widget = ctk.CTkEntry(self.form)
        widget.required_label = caption
        widget.grid(row=row,column=col+1,sticky="ew",padx=12,pady=4)
        return widget

    def combo(self,label,row,col,values,command=None):
        field_label(self.form,label,True).grid(row=row,column=col,sticky="w",padx=12,pady=4)
        widget = FullClickComboBox(self.form,values=values,state="readonly",command=command)
        widget.grid(row=row,column=col+1,sticky="ew",padx=12,pady=4)
        return widget

    @staticmethod
    def set_entry(field,value):
        field.configure(state="normal")
        field.delete(0,"end")
        field.insert(0,value or "")

    def filter_records(self):
        matches = matching_cat_records(self.records,self.query_var.get())
        self.record_map = {cat_record_label(r):r for r in matches}
        self.result_labels = list(self.record_map)
        current = self.record.get()
        values=self.result_labels or [""]
        if list(self.record.cget("values"))!=values:
            self.record.configure(values=values)
        self.record.set(current if current in self.record_map else "")
        self.result_list.configure(state="normal")
        self.result_list.delete(0,"end")
        if self.result_labels:
            self.result_list.insert("end",*self.result_labels)
        self.result_caption.configure(text=f"{len(matches)} resultado(s) • clique para selecionar"
                                      if matches else "Nenhum atestado encontrado")
        self.record_changed()
        if self.selected is not None:
            self.result_list.configure(state="disabled")

    def choose_result(self,_event=None):
        if self.selected is not None:
            return
        selection = self.result_list.curselection()
        if selection and selection[0] < len(self.result_labels):
            self.record.set(self.result_labels[selection[0]])
            self.record_changed()

    def choose_unique_result(self,_event=None):
        if self.selected is None and len(self.result_labels)==1:
            self.record.set(self.result_labels[0])
            self.record_changed()
        return "break"

    def record_changed(self,_=None):
        label = self.record.get()
        r = self.record_map.get(label)
        self.result_list.configure(state="normal")
        self.result_list.selection_clear(0,"end")
        if r:
            index = self.result_labels.index(label)
            self.result_list.selection_set(index)
            self.result_list.see(index)
        if self.selected is not None:
            self.result_list.configure(state="disabled")
        self.detail.configure(text=f'{r["unidade_historica"]} | {r["cargo_historico"]}' if r else
                              "Selecione um atestado nos resultados à direita." if self.result_labels else
                              "Cadastre um atestado ou ajuste a busca.")

    def status_changed(self,_=None):
        issued = self.status.get()=="Emitida"
        set_required(self.number.required_label,"Número",issued)
        set_required(self.issued.required_label,"Emissão (DD/MM/AAAA)",issued)
        for field in (self.number,self.issued):
            if not issued:
                self.set_entry(field,"")
            field.configure(state="normal" if issued else "disabled")

    def clear(self):
        self.selected = None
        for key in self.table.tree.selection():
            self.table.tree.selection_remove(key)
        self.heading.configure(text="Nova CAT")
        self.notes.delete("1.0","end")
        self.update_attachment_button()
        self.record.configure(state="readonly")
        self.record.set("")
        self.set_entry(self.query,"")
        self.filter_records()
        self.kind.set("Inicial")
        self.status.set("Pendente")
        self.status_changed()

    def refresh(self):
        self.rows = list_cats(self.path)
        self.filters.options("Unidade",catalog_options(self.path,"unidades",self.rows,"unidade_historica"))
        self.filters.options("Cargo",catalog_options(self.path,"cargos",self.rows,"cargo_historico"))
        self.filters.options("Tipo",TIPOS_CAT.values())
        self.filters.options("Situação",STATUS_CAT.values())
        self.render()

    def render(self):
        matches=self.filters.matcher()
        q = search_key(self.search.get())
        rows=[]
        for r in self.rows:
            if not matches(Unidade=r["unidade_historica"],Cargo=r["cargo_historico"],Tipo=TIPOS_CAT[r["tipo"]],Situação=STATUS_CAT[r["status"]]):
                continue
            values = (r["nome"],f'#{r["atestado_id"]}',r["unidade_historica"],MOTIVOS[r["motivo"]],
                      TIPOS_CAT[r["tipo"]],STATUS_CAT[r["status"]],r["numero"] or "",
                      format_date(r["data_emissao"]) if r["data_emissao"] else "")
            if not q or q in search_key(" ".join(values)):
                rows.append((r["id"],values))
        self.table.populate(rows)

    def open_new(self):
        if self.editor.allow_replace():
            if not self.ensure_form():
                self.records=list_records(self.path)
                self.clear()
            self.editor.open()

    def select(self,_=None):
        selection = self.table.tree.selection()
        if not selection:
            return
        r = next((r for r in self.rows if str(r["id"])==selection[0]),None)
        if not r:
            return
        if self.editor.allow_replace():
            self.load_record(r)
            self.editor.open()

    def load_record(self,r):
        if not self.ensure_form():
            self.records=list_records(self.path)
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
        self.notes.delete("1.0","end")
        self.notes.insert("1.0",r["observacoes"] or "")
        self.update_attachment_button()

    def update_attachment_button(self):
        count=len(list_attachments(self.path,self.selected,owner="cat")) if self.selected is not None else 0
        self.attachment_button.configure(text=f"Anexos do registro ({count})" if self.selected is not None else "Anexos do registro",
                                         state="normal" if self.selected is not None else "disabled")

    def manage_attachments(self):
        if self.selected is not None:
            dialog=AttachmentsDialog(self.form,self.path,self.selected,owner="cat")
            self.editor.wait_child(dialog)
            self.update_attachment_button()

    def save(self,open_attachments=False):
        try:
            r = self.record_map.get(self.record.get())
            if not r:
                raise ValueError("Selecione um atestado.")
            kind = next(k for k,v in TIPOS_CAT.items() if v==self.kind.get())
            status = next(k for k,v in STATUS_CAT.items() if v==self.status.get())
            issued = parse_date(self.issued.get()) if status=="emitida" else None
            key = save_cat(self.path,r["id"],kind,status,self.number.get() if issued else "",issued,self.selected,notes=self.notes.get("1.0","end-1c"))
        except (ValueError,StopIteration) as exc:
            messagebox.showwarning("CAT",str(exc) or "Confira os campos.",parent=self.form)
            return
        except sqlite3.Error:
            messagebox.showerror("CAT","Não foi possível salvar o registro local.",parent=self.form)
            return
        self.refresh()
        self.load_record(next(r for r in self.rows if r["id"]==key))
        if open_attachments:
            self.manage_attachments()
        if not saved_card(self.form,"CAT salva com sucesso.","Continuar mantém o registro aberto para edição. Limpar progresso volta à lista."):
            self.clear()
            self.editor.hide(keep=False)

    def resume(self):
        if self.form is None:
            self.refresh()
            return
        current=self.record_map.get(self.record.get())
        key=current["id"] if current else None
        self.records=list_records(self.path)
        if self.selected is not None and not any(r["id"]==self.selected for r in list_cats(self.path)):
            self.clear()
            self.editor.hide(keep=False)
            self.refresh()
            return
        self.filter_records()
        if key is not None:
            label=next((k for k,r in self.record_map.items() if r["id"]==key),None)
            if label is None:
                self.set_entry(self.query,"")
                self.filter_records()
                if self.selected is not None:
                    self.query.configure(state="disabled")
                label=next((k for k,r in self.record_map.items() if r["id"]==key),None)
            if label:
                self.record.set(label)
                self.record_changed()
        self.refresh()
