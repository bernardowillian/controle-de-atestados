"""List-first editor with a reusable, scrollable modal and session draft."""
import customtkinter as ctk
from app.views.native_widgets import Frame as NativeFrame, Label as NativeLabel, Button as NativeButton
from tkinter import messagebox
from time import perf_counter
from app.views.fast_scroll import FastScrollFrame
from app.services.startup_log import log_event
from app.theme import COLORS as C

class EditorModal(ctk.CTkToplevel):
    def __init__(self,master,title,width=950,height=680):
        super().__init__(master)
        self.withdraw()
        self.transient(master.winfo_toplevel())
        self.title("Gaúcha | "+title)
        self.configure(fg_color=C["background"])
        self.preferred_size=(width,height)
        self.retained=False
        self.on_state=lambda:None
        self.protocol("WM_DELETE_WINDOW",self.hide)
        self.grid_columnconfigure(0,weight=1)
        self.grid_rowconfigure(0,weight=1)
        self._body=None

    @property
    def body(self):
        if self._body is not None:
            return self._body
        self._body=FastScrollFrame(self,fg_color=C["background"])
        self._body.grid(row=0,column=0,sticky="nsew",padx=8,pady=8)
        self._body.grid_columnconfigure(0,weight=1)
        footer=NativeFrame(self,fg_color="transparent")
        footer.grid(row=1,column=0,sticky="ew",padx=12,pady=(0,10))
        NativeLabel(footer,text="Voltar mantém o formulário nesta sessão.",text_color=C["muted"]).pack(side="left")
        NativeButton(footer,text="Voltar à lista",command=self.hide,fg_color=C["primary"]).pack(side="right")
        for sequence in ("<MouseWheel>","<Button-4>","<Button-5>"):
            self.bind(sequence,self._body.wheel,add="+")
        return self._body

    def open(self):
        if self.winfo_viewable():
            self.lift()
            return
        started=perf_counter()
        w,h=self.preferred_size
        w=min(w,max(320,self.winfo_screenwidth()-64))
        h=min(h,max(280,self.winfo_screenheight()-120))
        root=self.master.winfo_toplevel()
        x=max(0, min(root.winfo_rootx()+(root.winfo_width()-w)//2,self.winfo_screenwidth()-w))
        y=max(0, min(root.winfo_rooty()+(root.winfo_height()-h)//2,self.winfo_screenheight()-h-40))
        self.geometry(f"{w}x{h}+{x}+{y}")
        self.minsize(min(620,w),min(350,h))
        before=perf_counter()
        self.update_idletasks()
        log_event(f"modal_layout_oculto | {round((perf_counter()-before)*1000)}ms",database=getattr(self.master,"path",None))
        before=perf_counter()
        self.deiconify()
        self.lift()
        self.update_idletasks()
        if not self.winfo_viewable():
            self.wait_visibility()
        log_event(f"modal_mapeamento | {round((perf_counter()-before)*1000)}ms",database=getattr(self.master,"path",None))
        self.grab_set()
        self.focus_set()
        self.body._parent_canvas.yview_moveto(0)
        self.retained=True
        self.on_state()
        log_event(f"modal_exibido | {round((perf_counter()-started)*1000)}ms",database=getattr(self.master,"path",None))

    def hide(self,keep=True):
        if self.grab_current()==self:
            self.grab_release()
        self.withdraw()
        self.retained=keep
        self.on_state()

    def allow_replace(self):
        return not self.retained or messagebox.askyesno(
            "Substituir formulário","Há um formulário mantido nesta sessão. Descartar seu preenchimento e abrir outro?",
            parent=self.master)

    def wait_child(self,child):
        """Child attachments take the grab; restore it when the child closes."""
        try:
            self.wait_window(child)
        finally:
            if self.winfo_exists() and self.winfo_viewable():
                self.grab_set()
                self.lift()

def list_actions(master,tree,editor,new_label,on_new,on_edit,row=0):
    bar=NativeFrame(master,fg_color="transparent")
    bar.grid(row=row,column=0,sticky="ew",pady=(0,8))
    NativeButton(bar,text=new_label,command=on_new,fg_color=C["primary"]).pack(side="left",padx=(0,8))
    edit=NativeButton(bar,text="Editar selecionado",command=on_edit,state="disabled",fg_color=C["primary"])
    edit.pack(side="left",padx=(0,8))
    resume=NativeButton(bar,text="Retomar formulário",command=editor.open,state="disabled",fg_color=C["muted"])
    resume.pack(side="left")
    def sync(_=None):
        edit.configure(state="normal" if tree.selection() else "disabled")
        resume.configure(state="normal" if editor.retained else "disabled")
    def double(event):
        key=tree.identify_row(event.y)
        if key and tree.identify_region(event.x,event.y)=="cell":
            tree.selection_set(key)
            on_edit()
        return "break"
    editor.on_state=sync
    tree.bind("<<TreeviewSelect>>",sync)
    tree.bind("<Double-1>",double)
    def enter(_):
        if tree.selection():
            on_edit()
        return "break"
    tree.bind("<Return>",enter)
    sync()
    return bar
