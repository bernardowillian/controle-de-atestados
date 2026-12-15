"""Shared confirmation cards: continuing means editing the saved record."""
import customtkinter as ctk
from app.views.native_widgets import Frame as NativeFrame, Label as NativeLabel, Button as NativeButton
from app.theme import COLORS as C, FONT

def saved_card(master,title="Registro salvo com sucesso.",detail="Continuar mantém o registro aberto para edição. Limpar progresso inicia um novo registro."):
    dialog=ctk.CTkToplevel(master)
    dialog.title("Gaúcha | Registro salvo")
    dialog.resizable(False,False)
    dialog.transient(master.winfo_toplevel())
    dialog.configure(fg_color=C["background"])
    result=[True]
    def choose(keep):
        result[0]=keep
        dialog.destroy()
    card=NativeFrame(dialog,fg_color=C["surface"],border_width=1,border_color=C["border"])
    card.pack(fill="both",expand=True,padx=16,pady=16)
    NativeLabel(card,text=title,font=(FONT,17,"bold"),text_color=C["primary"],wraplength=390).pack(padx=16,pady=(18,8))
    NativeLabel(card,text=detail,wraplength=390,justify="left").pack(padx=16,pady=8)
    actions=NativeFrame(card,fg_color="transparent")
    actions.pack(padx=16,pady=(8,18))
    NativeButton(actions,text="Continuar",command=lambda:choose(True),fg_color=C["primary"]).pack(side="left",padx=4)
    NativeButton(actions,text="Limpar progresso",command=lambda:choose(False),fg_color=C["accent"],text_color=C["text"]).pack(side="left",padx=4)
    dialog.protocol("WM_DELETE_WINDOW",lambda:choose(True))
    dialog.update_idletasks()
    width=max(440,dialog.winfo_reqwidth())
    height=dialog.winfo_reqheight()
    root=master.winfo_toplevel()
    x=max(0,root.winfo_rootx()+(root.winfo_width()-width)//2)
    y=max(0,root.winfo_rooty()+(root.winfo_height()-height)//2)
    dialog.geometry(f"{width}x{height}+{x}+{y}")
    dialog.lift()
    previous=master.grab_current()
    if not dialog.winfo_viewable():
        dialog.wait_visibility()
    dialog.grab_set()
    try:
        master.wait_window(dialog)
    finally:
        if previous is not None and previous.winfo_exists():
            previous.grab_set()
    return result[0]
