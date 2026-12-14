import os
import sys
import pytest
ctk=pytest.importorskip("customtkinter")
from app.views.form_fields import CPFEntry,field_label,set_required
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
