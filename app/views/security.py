"""Login local e telas de segurança, auditoria e backup."""
from datetime import datetime
from time import perf_counter
from pathlib import Path
import customtkinter as ctk
from app.views.native_widgets import Frame as NativeFrame, Label as NativeLabel, Button as NativeButton
from tkinter import messagebox, filedialog, StringVar
from app.theme import COLORS as C, FONT
from app.services.auth import account_exists, create_account, authenticate, change_password, change_username
from app.services.session import actor
from app.services.audit import event, recent
from app.services.startup_log import log_event
from app.paths import is_production
from app.views.report_widgets import DataTable

def login(root,path):
    """Show authentication in the actual main window, not a secondary dialog."""
    started=perf_counter()
    first = not account_exists(path)
    root.title("Gaúcha | Primeiro acesso" if first else "Gaúcha | Acesso ao sistema")
    root.minsize(400,340)
    root.resizable(False,False)
    width,height = (480,450) if first else (480,390)
    x = max(0,(root.winfo_screenwidth()-width)//2)
    y = max(0,(root.winfo_screenheight()-height)//2)
    root.geometry(f"{width}x{height}+{x}+{y}")
    panel = NativeFrame(root,fg_color=C["background"],corner_radius=0)
    panel.pack(fill="both",expand=True)
    root.login_panel = panel
    done = StringVar(master=root,value="pending")
    result = []
    NativeLabel(panel,text="Gaúcha",font=(FONT,32,"bold"),text_color=C["primary"]).pack(pady=(20,4))
    NativeLabel(panel,text="Crie sua conta local" if first else "Controle de Atestados",
                 font=(FONT,18,"bold")).pack(pady=(0,10))
    user = ctk.CTkEntry(panel,placeholder_text="Usuário *",width=320,height=36)
    user.pack(pady=5)
    password = ctk.CTkEntry(panel,placeholder_text="Senha (6 dígitos) *" if first else "Senha *",show="*",width=320,height=36)
    password.pack(pady=5)
    confirmation = None
    if first:
        confirmation = ctk.CTkEntry(panel,placeholder_text="Confirme a senha *",show="*",width=320,height=36)
        confirmation.pack(pady=5)
    info = NativeLabel(panel,text="* Campos obrigatórios. Acesso autorizado." if is_production() else "* Campos obrigatórios. Somente dados fictícios nesta versão.",wraplength=340,text_color=C["danger"])
    info.pack(pady=8)

    def cancel():
        done.set("cancelled")

    def submit(_=None):
        if done.get()!="pending":
            return
        started=perf_counter()
        try:
            if not account_exists(path):
                if confirmation is None or password.get()!=confirmation.get():
                    raise ValueError("As senhas não coincidem.")
                create_account(path,user.get(),password.get())
            name = authenticate(path,user.get(),password.get())
            if not name:
                event(path,"login_falhou")
                log_event("login_recusado",database=path)
                raise ValueError("Usuário ou senha incorretos.")
            token = actor.set(name)
            try:
                event(path,"login")
            finally:
                actor.reset(token)
            result.append(name)
            log_event(f"login_autorizado | {round((perf_counter()-started)*1000)}ms",database=path)
            done.set("accepted")
        except ValueError as exc:
            info.configure(text=str(exc))
        except Exception as exc:
            log_event("falha_login",exc,database=path)
            info.configure(text="Falha no acesso local. Consulte o log de inicialização.")

    panel.user_field = user
    panel.password_field = password
    panel.confirmation_field = confirmation
    panel.info_label = info
    panel.login_state = done
    panel.submit = submit
    panel.cancel = cancel
    NativeButton(panel,text="Criar conta e entrar" if first else "Entrar",command=submit,
                  width=320,height=36,fg_color=C["primary"]).pack(pady=8)
    NativeButton(panel,text="Cancelar",command=cancel,fg_color=C["muted"]).pack(pady=4)
    binding = root.bind("<Return>",submit,add="+")
    root.protocol("WM_DELETE_WINDOW",cancel)
    root.deiconify()
    root.update_idletasks()
    root.lift()
    user.focus_set()
    log_event(f"janela_login_exibida | {round((perf_counter()-started)*1000)}ms",database=path)
    try:
        if done.get()=="pending":
            root.wait_variable(done)
    finally:
        root.unbind("<Return>",binding)
        panel.destroy()
        del root.login_panel
    return result[0] if result else None

class SecurityView(NativeFrame):
    def __init__(self,master,path):
        super().__init__(master,fg_color=C["background"])
        self.path = path
        self.grid_columnconfigure(0,weight=1)
        form = NativeFrame(self,fg_color=C["surface"])
        form.grid(row=0,column=0,sticky="ew",pady=(0,12))
        self.account_label=NativeLabel(form,text=f"Conta local: {actor.get()}",font=(FONT,17,"bold"))
        self.account_label.pack(anchor="w",padx=14,pady=8)
        NativeLabel(form,text="Alterar nome da conta",font=(FONT,14,"bold")).pack(anchor="w",padx=14,pady=(4,0))
        self.new_username=ctk.CTkEntry(form,placeholder_text="Novo nome da conta *",width=330,height=35)
        self.new_username.pack(anchor="w",padx=14,pady=4)
        self.rename_password=ctk.CTkEntry(form,placeholder_text="Senha atual *",show="*",width=330,height=35)
        self.rename_password.pack(anchor="w",padx=14,pady=4)
        NativeButton(form,text="Alterar nome",fg_color=C["primary"],command=self.rename).pack(anchor="w",padx=14,pady=8)
        NativeLabel(form,text="Alterar senha",font=(FONT,14,"bold")).pack(anchor="w",padx=14,pady=(6,0))
        self.fields = []
        for label in ("Senha atual *","Nova senha (6 dígitos) *","Confirmar nova senha *"):
            field = ctk.CTkEntry(form,placeholder_text=label,show="*",width=330,height=35)
            field.pack(anchor="w",padx=14,pady=4)
            self.fields.append(field)
        NativeButton(form,text="Alterar senha",fg_color=C["primary"],command=self.change).pack(anchor="w",padx=14,pady=10)
        NativeLabel(self,text="Auditoria local • últimos 300 eventos (horário UTC)",font=(FONT,16,"bold")).grid(row=1,column=0,sticky="w")
        self.table = DataTable(self,["Data/hora UTC","Usuário","Ação","Entidade","Registro"],[155,150,170,130,80],height=12)
        self.table.grid(row=2,column=0,sticky="ew",pady=8)
        NativeButton(self,text="Atualizar auditoria",command=self.refresh,fg_color=C["primary"]).grid(row=3,column=0,sticky="w")
        NativeButton(self,text="Verificar integridade do banco",command=self.diagnostics,fg_color=C["primary"]).grid(row=4,column=0,sticky="w",pady=8)
        self.diagnostic_label = NativeLabel(self,text="",wraplength=650,justify="left",anchor="w")
        self.diagnostic_label.grid(row=5,column=0,sticky="ew",pady=(0,10))
        self.refresh()

    def diagnostics(self):
        try:
            from app.services.diagnostics import diagnose
            info = diagnose(self.path)
            ok = info["integrity"] and info["foreign_keys"] and info["invalid_attachments"]==0
            self.diagnostic_label.configure(text=(
                f'Banco: {"OK" if info["integrity"] else "Falha"} | Vínculos: {"OK" if info["foreign_keys"] else "Falha"}\n'
                f'Anexos: {info["attachments"]} | Inconsistentes: {info["invalid_attachments"]}\n'
                f'Banco: {info["database_bytes"]/1048576:.2f} MiB | Espaço livre: {info["free_bytes"]/1073741824:.2f} GiB\n'
                f'{info["permissions"]}\nBanco operacional sem criptografia própria.'),
                text_color=C["primary"] if ok else C["danger"])
        except Exception:
            self.diagnostic_label.configure(text="Não foi possível verificar o banco local.",text_color=C["danger"])

    def refresh(self):
        self.table.populate((r["id"],(r["criado_em"],r["ator"],r["acao"],r["entidade"],r["registro_id"] or "")) for r in recent(self.path))

    def rename(self):
        try:
            name=change_username(self.path,actor.get(),self.rename_password.get(),self.new_username.get())
        except ValueError as exc:
            messagebox.showwarning("Segurança",str(exc),parent=self)
            return
        except Exception:
            messagebox.showerror("Segurança","Não foi possível alterar o nome.",parent=self)
            return
        actor.set(name)
        self.account_label.configure(text=f"Conta local: {name}")
        self.new_username.delete(0,"end")
        self.rename_password.delete(0,"end")
        try:
            event(self.path,"usuario_alterado")
            self.refresh()
        except Exception:
            messagebox.showwarning("Segurança","Nome alterado, mas não foi possível atualizar a auditoria.",parent=self)
            return
        messagebox.showinfo("Segurança","Nome da conta alterado. Use o novo nome no próximo acesso.",parent=self)

    def change(self):
        old,new,confirmation = (f.get() for f in self.fields)
        try:
            if new!=confirmation:
                raise ValueError("As novas senhas não coincidem.")
            change_password(self.path,actor.get(),old,new)
            event(self.path,"senha_alterada")
        except ValueError as exc:
            messagebox.showwarning("Segurança",str(exc),parent=self)
            return
        except Exception:
            messagebox.showerror("Segurança","Falha na alteração da senha.",parent=self)
            return
        for field in self.fields:
            field.delete(0,"end")
        self.refresh()
        messagebox.showinfo("Segurança","Senha alterada.",parent=self)

class BackupView(NativeFrame):
    def __init__(self,master,path):
        super().__init__(master,fg_color=C["surface"])
        self.path = path
        self.on_restored = None
        self.grid_columnconfigure(0,weight=1)
        NativeLabel(self,text="Backup de dados",font=(FONT,18,"bold")).pack(anchor="w",padx=16,pady=(16,6))
        NativeLabel(self,text="A senha é opcional (mín. 6 caracteres se preenchida). Deixe os dois campos em branco para criar sem senha. Sem senha, o arquivo não é criptografado. Inclui todos os cadastros, atestados, CATs, CIDs, auditoria e anexos. A conta de acesso não é incluída. Prefira senha e guarde a cópia fora deste computador. Backups grandes podem levar mais tempo e precisam de espaço temporário no disco.",
                     wraplength=610,justify="left").pack(anchor="w",padx=16,pady=6)
        self.password = ctk.CTkEntry(self,placeholder_text="Senha do backup (opcional)",show="*",width=340,height=35)
        self.password.pack(anchor="w",padx=16,pady=5)
        self.confirmation = ctk.CTkEntry(self,placeholder_text="Confirmar senha (se informada)",show="*",width=340,height=35)
        self.confirmation.pack(anchor="w",padx=16,pady=5)
        NativeButton(self,text="Criar backup",fg_color=C["primary"],command=self.create).pack(anchor="w",padx=16,pady=8)
        NativeLabel(self,text="Restauração substitui os registros e o histórico de auditoria pelo conteúdo da cópia. Uma cópia do estado anterior é criada automaticamente, com a mesma proteção do arquivo restaurado.",
                     wraplength=610,justify="left",text_color=C["danger"]).pack(anchor="w",padx=16,pady=8)
        NativeButton(self,text="Verificar backup sem restaurar",fg_color=C["primary"],command=self.verify).pack(anchor="w",padx=16,pady=8)
        NativeButton(self,text="Restaurar backup",fg_color=C["accent"],text_color=C["text"],command=self.restore).pack(anchor="w",padx=16,pady=(0,16))

    def clear(self):
        for f in (self.password,self.confirmation):
            f.delete(0,"end")

    def create(self):
        password = self.password.get()
        if password!=self.confirmation.get():
            messagebox.showwarning("Backup","As senhas não coincidem.",parent=self)
            return
        dest = filedialog.asksaveasfilename(parent=self,defaultextension=".sstbackup",
                  initialfile=f"gaucha-{datetime.now():%Y%m%d-%H%M%S}.sstbackup",
                  filetypes=[("Backup do sistema","*.sstbackup")])
        if not dest:
            return
        try:
            from app.services.backups import create_backup
            create_backup(self.path,dest,password)
        except ValueError as exc:
            messagebox.showwarning("Backup",str(exc),parent=self)
            return
        except Exception:
            messagebox.showerror("Backup","Falha na criação da cópia. Confira o espaço livre nos discos e as permissões.",parent=self)
            return
        self.clear()
        messagebox.showinfo("Backup","Cópia criada. Guarde em local autorizado fora deste computador.",parent=self)

    def verify(self):
        source = filedialog.askopenfilename(parent=self,filetypes=[("Backup do sistema","*.sstbackup")])
        if not source:
            return
        try:
            from app.services.backups import verify_backup
            info = verify_backup(self.path,source,self.password.get())
        except ValueError as exc:
            messagebox.showwarning("Backup",str(exc),parent=self)
            return
        except Exception:
            messagebox.showerror("Backup","Falha na verificação do arquivo. Confira o espaço livre no disco e as permissões.",parent=self)
            return
        self.clear()
        messagebox.showinfo("Backup",f'Backup compatível e íntegro. Anexos: {info["attachments"]}. Nenhum registro foi restaurado.',parent=self)

    def restore(self):
        source = filedialog.askopenfilename(parent=self,filetypes=[("Backup do sistema","*.sstbackup")])
        if not source or not messagebox.askyesno("Restaurar backup","Substituir os dados atuais? O progresso dos formulários abertos será limpo. Uma cópia anterior será criada com a mesma proteção do backup escolhido.",parent=self):
            return
        try:
            from app.services.backups import restore_backup
            previous = restore_backup(self.path,source,self.password.get())
        except ValueError as exc:
            messagebox.showwarning("Backup",str(exc),parent=self)
            return
        except Exception:
            messagebox.showerror("Backup","Não foi possível restaurar. Verifique a integridade, o espaço livre no disco e as permissões.",parent=self)
            return
        if self.on_restored:
            self.on_restored()
        self.clear()
        messagebox.showinfo("Backup",f"Dados restaurados.\nCópia anterior: {previous}",parent=self)
