import tkinter as tk
import pytest
from app.views.native_widgets import Frame,Label,Button
from app.theme import COLORS as C

def test_native_controls():
    try:
        root=tk.Tk()
    except tk.TclError as exc:
        if "display" in str(exc).lower():
            pytest.skip("Sem sessão gráfica")
        raise
    try:
        panel=Frame(root,fg_color=C["surface"])
        panel.pack()
        group=Frame(panel,fg_color="transparent")
        group.pack()
        label=Label(group,text="Nome *",text_color=C["danger"])
        label.pack()
        assert label.cget("bg")==C["surface"]
        assert label.cget("text_color")==C["danger"]
        label.configure(text="Nome",text_color=C["text"])
        assert label.cget("text")=="Nome"
        called=[]
        button=Button(group,text="Salvar",command=lambda:called.append(True),state="disabled")
        button.pack()
        root.update_idletasks()
        button.invoke()
        assert not called
        button.configure(state="normal",fg_color=C["accent"],text_color=C["text"])
        button.invoke()
        assert called==[True]
        assert button.cget("fg_color")==C["accent"]
        button.configure(text="Anexos do registro (100)")
        assert button.cget("text")=="Anexos do registro (100)"
    finally:
        root.destroy()
