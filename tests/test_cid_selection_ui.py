import os
import sys
import pytest
ctk=pytest.importorskip("customtkinter")
from app.database.connection import initialize
from app.services.cid import save_manual_cid
from app.views import medical
from app.views.native_widgets import Button
from app.views.report_widgets import DataTable

def children(widget):
    for child in widget.winfo_children():
        yield child
        yield from children(child)

@pytest.mark.skipif(sys.platform.startswith("linux") and not os.environ.get("DISPLAY"),reason="Sem sessão gráfica")
def test_cid_selection_across_searches(tmp_path,monkeypatch):
    path=tmp_path/"dados"/"controle.db"
    initialize(path)
    save_manual_cid(path,"A00","EXEMPLO UM")
    save_manual_cid(path,"B00","EXEMPLO DOIS")
    root=ctk.CTk()
    try:
        def exercise(master,win):
            win.update()
            widgets=list(children(win))
            field=next(w for w in widgets if isinstance(w,ctk.CTkEntry))
            table,basket=[w for w in widgets if isinstance(w,DataTable)]
            def mark(code):
                table.tree.focus(code)
                table.tree.focus_force()
                win.update()
                table.tree.event_generate("<space>")
                win.update()
            mark("A00")
            assert basket.tree.get_children()==("A00",)
            field.insert(0,"B00")
            win.update()
            mark("B00")
            assert basket.tree.get_children()==("A00","B00")
            button=next(w for w in widgets if isinstance(w,Button) and w.cget("text")=="Confirmar seleção")
            button.invoke()
        monkeypatch.setattr(medical,"wait_modal",exercise)
        rows=medical.choose_cid(root,path)
        assert [r["codigo"] for r in rows]==["A00","B00"]
        monkeypatch.setattr(medical,"wait_modal",lambda master,win:win.destroy())
        assert medical.choose_cid(root,path,rows) is None
    finally:
        root.destroy()
