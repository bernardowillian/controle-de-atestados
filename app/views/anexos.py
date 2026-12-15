"""Gerenciamento de anexos vinculados a um atestado salvo."""
from pathlib import Path
from datetime import datetime
from uuid import uuid4
import sqlite3
import customtkinter as ctk
from app.views.native_widgets import Frame as NativeFrame, Label as NativeLabel, Button as NativeButton
from tkinter import filedialog, messagebox
from app.theme import COLORS as C, FONT
from app.paths import is_production
from app.services.anexos import list_attachments, add_attachment, add_attachment_bytes, save_attachment_copy, remove_attachment, attachment_data
from app.services.clipboard import clipboard_png
from app.views.report_widgets import DataTable

class AttachmentsDialog(ctk.CTkToplevel):
    def __init__(self, master, path, record_id, *, owner="atestado"):
        super().__init__(master)
        self.path,self.record_id = path,record_id
        self.owner=owner
        label="da CAT" if owner=="cat" else "do atestado"
        self.title(f"Gaúcha | Anexos {label} #{record_id}")
        self.geometry("830x460")
        self.minsize(720,350)
        self.transient(master.winfo_toplevel())
        self.grid_columnconfigure(0,weight=1)
        self.grid_rowconfigure(2,weight=1)
        NativeLabel(self,text=f"Anexos {label} #{record_id}",font=(FONT,20,"bold")).grid(row=0,column=0,sticky="w",padx=16,pady=(14,4))
        NativeLabel(self,text="PDF, JPG, JPEG ou PNG • até 10 MiB por arquivo • sem limite total imposto pelo sistema.\nCopie uma imagem e pressione Ctrl+V ou clique em Colar imagem. Duplo clique para visualizar.\nOs arquivos ficam no banco local, sem criptografia própria." + ("" if is_production() else "\nSomente dados fictícios."),
                     justify="left",wraplength=690,text_color=C["muted"]).grid(row=1,column=0,sticky="w",padx=16,pady=(0,8))
        self.table = DataTable(self,["Arquivo","Tamanho","Incluído (UTC)"],[340,100,160],height=9)
        self.table.grid(row=2,column=0,sticky="nsew",padx=16)
        buttons = NativeFrame(self,fg_color="transparent")
        buttons.grid(row=3,column=0,sticky="ew",padx=16,pady=12)
        for index,(label,command,color) in enumerate((
            ("Visualizar",self.preview,C["primary"]),
            ("Adicionar arquivos",self.add,C["primary"]),
            ("Colar imagem (Ctrl+V)",self.paste,C["primary"]),
            ("Salvar no PC",self.copy,C["primary"]),
            ("Remover",self.remove,C["danger"]),
            ("Concluir",self.destroy,C["primary"]))):
            NativeButton(buttons,text=label,command=command,fg_color=color,width=130 if command==self.paste else 105).grid(row=index//3,column=index%3,sticky="w",padx=(0,6),pady=3)
        self.table.tree.bind("<Double-1>",self.double_click)
        self.table.tree.bind("<Return>",lambda _:self.preview())
        self.bind("<Control-v>",self.paste,add="+")
        self.bind("<Control-V>",self.paste,add="+")
        self.refresh()
        self.lift()
        self.update_idletasks()
        if not self.winfo_viewable():
            self.wait_visibility()
        self.grab_set()
        self.table.tree.focus_set()

    def refresh(self):
        self.rows = list_attachments(self.path,self.record_id,owner=self.owner)
        self.table.populate((r["id"],(r["nome_original"],
            f'{r["tamanho"]/1024:.1f} KiB' if r["tamanho"] is not None else "Indisponível",
            r["criado_em"] or "")) for r in self.rows)

    def selected(self):
        keys = self.table.tree.selection()
        if not keys:
            messagebox.showwarning("Anexos","Selecione um arquivo na lista.",parent=self)
            return None
        return next((r for r in self.rows if str(r["id"])==keys[0]),None)

    def double_click(self,event):
        key=self.table.tree.identify_row(event.y)
        if key and self.table.tree.identify_region(event.x,event.y)=="cell":
            self.table.tree.selection_set(key)
            self.preview()
        return "break"

    def preview(self):
        row=self.selected()
        if not row:
            return
        if Path(row["nome_original"]).suffix.lower()==".pdf":
            messagebox.showinfo("Anexos","A visualização interna é para imagens JPG e PNG. Use Salvar no PC para consultar o PDF.",parent=self)
            return
        try:
            from app.views.image_preview import decode_image,ImagePreview
            name,data=attachment_data(self.path,self.record_id,row["id"],owner=self.owner)
            image=decode_image(data)
            ImagePreview(self,name,image)
        except (ValueError,OSError,sqlite3.Error) as exc:
            messagebox.showwarning("Anexos",str(exc) if isinstance(exc,ValueError) else "Não foi possível visualizar a imagem.",parent=self)

    def add(self):
        sources = filedialog.askopenfilenames(parent=self,filetypes=[("Documentos e imagens","*.pdf *.jpg *.jpeg *.png"),("PDF","*.pdf"),("Imagens","*.jpg *.jpeg *.png")])
        for source in sources:
            try:
                add_attachment(self.path,self.record_id,source,owner=self.owner)
            except ValueError as exc:
                messagebox.showwarning("Anexos",str(exc),parent=self)
            except (OSError,sqlite3.Error):
                messagebox.showerror("Anexos","Não foi possível copiar o arquivo.",parent=self)
        self.refresh()

    def paste(self,_event=None):
        try:
            data=clipboard_png()
            name=f"IMAGEM-{datetime.now():%Y%m%d-%H%M%S}-{uuid4().hex[:6]}.png"
            key=add_attachment_bytes(self.path,self.record_id,name,data,owner=self.owner)
            self.refresh()
            self.table.tree.selection_set(str(key))
            self.table.tree.see(str(key))
        except ValueError as exc:
            messagebox.showwarning("Anexos",str(exc),parent=self)
        except (OSError,sqlite3.Error):
            messagebox.showerror("Anexos","Não foi possível colar a imagem.",parent=self)
        return "break"

    def copy(self):
        row = self.selected()
        if not row:
            return
        suffix = Path(row["nome_original"]).suffix.lower()
        destination = filedialog.asksaveasfilename(parent=self,initialfile=Path(row["nome_original"]).name,
            defaultextension=suffix,filetypes=[("Arquivo original","*"+suffix)])
        if not destination:
            return
        try:
            save_attachment_copy(self.path,self.record_id,row["id"],destination,owner=self.owner)
        except ValueError as exc:
            messagebox.showwarning("Anexos",str(exc),parent=self)
        except (OSError,sqlite3.Error):
            messagebox.showerror("Anexos","Falha ao salvar a cópia.",parent=self)
        else:
            messagebox.showinfo("Anexos","Arquivo salvo no PC. O anexo original permanece no sistema.",parent=self)

    def remove(self):
        row = self.selected()
        if not row or not messagebox.askyesno("Remover anexo",
            "Remover este documento do registro? Cópias existentes em backups não serão apagadas.",parent=self):
            return
        try:
            remove_attachment(self.path,self.record_id,row["id"],owner=self.owner)
        except (ValueError,sqlite3.Error):
            messagebox.showerror("Anexos","Não foi possível remover o arquivo.",parent=self)
        self.refresh()
