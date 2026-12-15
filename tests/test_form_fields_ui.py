import os
import sys
import pytest
ctk=pytest.importorskip("customtkinter")
from app.views.form_fields import CPFEntry,field_label,set_required,FullClickComboBox
from app.theme import COLORS as C

@pytest.mark.skipif(sys.platform.startswith("linux") and not os.environ.get("DISPLAY"),reason="Sem sessão gráfica")
def test_cpf_and_required_label():
    root=ctk.CTk()
    try:
        field=CPFEntry(root)
        field.pack()
        field.insert(0,"00000000191")
        root.update_idletasks()
        assert field.get()=="000.000.001-91"
        field.delete(0,"end")
        root.update_idletasks()
        assert field.get()==""
        field.insert(0,"000000001912")
        root.update_idletasks()
        assert field.get()==""
        label=field_label(root,"CPF",True)
        assert label.cget("text")=="CPF *"
        assert label.cget("text_color")==C["danger"]
        set_required(label,"CPF",False)
        assert label.cget("text")=="CPF"
    finally:
        root.destroy()


@pytest.mark.skipif(sys.platform.startswith("linux") and not os.environ.get("DISPLAY"),reason="Sem sessão gráfica")
def test_combobox_full_click_and_disabled(monkeypatch):
    root=ctk.CTk()
    try:
        selected=[]
        field=FullClickComboBox(root,values=["A","B"],state="readonly",command=selected.append)
        field.pack(padx=12,pady=12)
        root.update()
        opened=[]
        monkeypatch.setattr(field,"_open_dropdown_menu",lambda:opened.append(True))
        # Text area and both sides of the background canvas.
        field._entry.event_generate("<Button-1>",x=8,y=8)
        root.update()
        assert len(opened)==1
        field._canvas.event_generate("<Motion>",x=2,y=8)
        field._canvas.event_generate("<Button-1>",x=2,y=8)
        root.update()
        assert len(opened)==2
        x=field._canvas.winfo_width()-8
        y=field._canvas.winfo_height()//2
        field._canvas.event_generate("<Motion>",x=x,y=y)
        field._canvas.event_generate("<Button-1>",x=x,y=y)
        root.update()
        assert len(opened)==3
        field._dropdown_callback("B")
        assert field.get()=="B" and selected==["B"]
        field.configure(state="disabled")
        field._entry.event_generate("<Button-1>",x=8,y=8)
        field._canvas.event_generate("<Button-1>",x=x,y=y)
        root.update()
        assert len(opened)==3
        field.configure(state="readonly",values=[])
        field._entry.event_generate("<Button-1>",x=8,y=8)
        root.update()
        assert len(opened)==3
        field.configure(state="normal",values=["A","B"])
        field._entry.event_generate("<Button-1>",x=8,y=8)
        root.update()
        assert len(opened)==3  # Editable entry still behaves as text input.
        field.configure(state="readonly")
        field._entry.event_generate("<Button-1>",x=8,y=8)
        root.update()
        assert len(opened)==4
    finally:
        root.destroy()


@pytest.mark.skipif(sys.platform.startswith("linux") and not os.environ.get("DISPLAY"),reason="Sem sessão gráfica")
def test_menu_rebuilt_only_when_opened(monkeypatch):
    root=ctk.CTk()
    try:
        field=FullClickComboBox(root,values=["A"],state="readonly")
        field.pack()
        root.update_idletasks()
        field.configure(values=["B","C"])
        assert field.cget("values")==["B","C"]
        assert field._dropdown_menu.cget("values")==["A"]
        monkeypatch.setattr(field._dropdown_menu,"open",lambda *_:None)
        field._open_dropdown_menu()
        assert field._dropdown_menu.cget("values")==["B","C"]
        field._dropdown_callback("C")
        assert field.get()=="C"
    finally:
        root.destroy()
