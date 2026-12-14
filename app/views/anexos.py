"""Gerenciamento de anexos vinculados a um atestado salvo."""
from pathlib import Path
import sqlite3
import customtkinter as ctk
from tkinter import filedialog, messagebox
from app.theme import COLORS as C, FONT
from app.services.anexos import list_attachments, add_attachment, save_attachment_copy, remove_attachment
from app.views.report_widgets import DataTable

class AttachmentsDialog(ctk.CTkToplevel):
    def __init__(self, master, path, record_id):
        super().__init__(master)
        self.path,self.record_id = path,record_id
        self.title(f"Gaúcha | Anexos do atestado #{record_id}")
        self.geometry("750x420")
        self.minsize(560,350)
        self.transient(master.winfo_toplevel())
        self.grid_columnconfigure(0,weight=1)
        self.grid_rowconfigure(2,weight=1)
        ctk.CTkLabel(self,text=f"Anexos do atestado #{record_id}",font=(FONT,20,"bold")).grid(row=0,column=0,sticky="w",padx=16,pady=(14,4))
        ctk.CTkLabel(self,text="PDF, JPG, JPEG ou PNG • até 10 MiB por arquivo • 60 MiB no total do banco.\nSomente dados fictícios. Os arquivos ficam no banco local, sem criptografia própria.",
                     justify="left",wraplength=690,text_color=C["muted"]).grid(row=1,column=0,sticky="w",padx=16,pady=(0,8))
        self.table = DataTable(self,["Arquivo","Tamanho","Incluído (UTC)"],[340,100,160],height=9)
        self.table.grid(row=2,column=0,sticky="nsew",padx=16)
        buttons = ctk.CTkFrame(self,fg_color="transparent")
        buttons.grid(row=3,column=0,sticky="ew",padx=16,pady=12)
        for label,command,color in (
            ("Adicionar arquivos",self.add,C["primary"]),
            ("Salvar cópia",self.copy,C["primary"]),
            ("Remover",self.remove,C["danger"]),
            ("Fechar",self.destroy,C["muted"])):
            ctk.CTkButton(buttons,text=label,command=command,fg_color=color,width=110).pack(side="left",padx=(0,6))
        self.refresh()
        self.lift()
        self.grab_set()

    def refresh(self):
        self.rows = list_attachments(self.path,self.record_id)
        self.table.populate((r["id"],(r["nome_original"],
            f'{r["tamanho"]/1024:.1f} KiB' if r["tamanho"] is not None else "Indisponível",
            r["criado_em"] or "")) for r in self.rows)

    def selected(self):
        keys = self.table.tree.selection()
        if not keys:
            messagebox.showwarning("Anexos","Selecione um arquivo na lista.",parent=self)
            return None
        return next((r for r in self.rows if str(r["id"])==keys[0]),None)

    def add(self):
        sources = filedialog.askopenfilenames(parent=self,filetypes=[("Documentos e imagens","*.pdf *.jpg *.jpeg *.png"),("PDF","*.pdf"),("Imagens","*.jpg *.jpeg *.png")])
        for source in sources:
            try:
                add_attachment(self.path,self.record_id,source)
            except ValueError as exc:
                messagebox.showwarning("Anexos",str(exc),parent=self)
            except (OSError,sqlite3.Error):
                messagebox.showerror("Anexos","Não foi possível copiar o arquivo.",parent=self)
        self.refresh()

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
            save_attachment_copy(self.path,self.record_id,row["id"],destination)
        except ValueError as exc:
            messagebox.showwarning("Anexos",str(exc),parent=self)
        except (OSError,sqlite3.Error):
            messagebox.showerror("Anexos","Falha ao salvar a cópia.",parent=self)
        else:
            messagebox.showinfo("Anexos","Cópia salva. Abra-a no leitor de PDF ou de imagens do computador.",parent=self)

    def remove(self):
        row = self.selected()
        if not row or not messagebox.askyesno("Remover anexo",
            "Remover este documento do atestado? Cópias existentes em backups não serão apagadas.",parent=self):
            return
        try:
            remove_attachment(self.path,self.record_id,row["id"])
        except (ValueError,sqlite3.Error):
            messagebox.showerror("Anexos","Não foi possível remover o arquivo.",parent=self)
        self.refresh()
