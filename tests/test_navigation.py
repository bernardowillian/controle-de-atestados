"""Testes gráficos da navegação. Requerem uma sessão gráfica disponível."""
import pytest

ctk = pytest.importorskip("customtkinter")
from tkinter import TclError
import sys as _sys
from pathlib import Path as _Path
_sys.path.insert(0, str(_Path(__file__).resolve().parent))
import legacy_main_window as main_window

@pytest.fixture
def window(tmp_path, monkeypatch):
    monkeypatch.setattr(main_window, "database_path", lambda: tmp_path / "teste.db")
    monkeypatch.setattr(main_window, "login", lambda *_: "operador teste")
    try:
        app = main_window.MainWindow()
    except TclError as exc:
        if "display" in str(exc).lower():
            pytest.skip("Sessão gráfica indisponível.")
        raise
    try:
        app.update_idletasks()
        yield app
    finally:
        app.destroy()

def test_toggle_sidebar_preserves_content(window):
    original = tuple(window.content.winfo_children())
    assert window.sidebar_visible
    assert window.sidebar.winfo_manager() == "grid"
    window.toggle_sidebar()
    window.update_idletasks()
    assert not window.sidebar_visible
    assert window.sidebar.winfo_manager() == ""
    assert window.menu_toggle.cget("text") == "Mostrar menu"
    assert tuple(window.content.winfo_children()) == original
    window.toggle_sidebar()
    assert window.sidebar_visible
    assert window.sidebar.winfo_manager() == "grid"
    assert window.sidebar.grid_info()["rowspan"] == 2
    assert window.menu_toggle.cget("text") == "Recolher menu"
    assert tuple(window.content.winfo_children()) == original

def test_fullscreen_controls(window, monkeypatch):
    # Verify commands without depending on the window manager's asynchronous response.
    calls = []
    monkeypatch.setattr(window, "attributes", lambda *args: calls.append(args))
    original = tuple(window.content.winfo_children())
    assert window.toggle_fullscreen() == "break"
    assert window.fullscreen
    assert calls[-1] == ("-fullscreen", True)
    assert window.fullscreen_toggle.cget("text") == "Sair da tela cheia (F11)"
    assert window.exit_fullscreen() == "break"
    assert not window.fullscreen
    assert calls[-1] == ("-fullscreen", False)
    assert window.exit_fullscreen() is None
    assert window.sidebar_visible
    assert tuple(window.content.winfo_children()) == original


def test_draft_survives_navigation(window):
    window.navigate("Unidades")
    view=window.draft_views["Unidades"]
    view.open_new()
    view.name.insert(0,"Unidade ainda não salva")
    view.editor.hide()
    window.navigate("Cargos")
    window.navigate("Unidades")
    assert window.draft_views["Unidades"] is view
    assert view.name.get()=="Unidade ainda não salva"

def test_continue_edits_instead_of_creating_duplicate(window,monkeypatch):
    from app.views import cadastros
    from app.services.cadastros import list_catalog
    monkeypatch.setattr(cadastros,"saved_card",lambda *_:True)
    window.navigate("Unidades")
    view=window.draft_views["Unidades"]
    view.open_new()
    view.name.insert(0,"São José")
    view.save()
    assert view.selected is not None
    assert view.name.get()=="SAO JOSE"
    key=view.selected
    view.name.delete(0,"end")
    view.name.insert(0,"Outra unidade")
    view.save()
    assert len(list_catalog(window.path,"unidades"))==1
    assert list_catalog(window.path,"unidades")[0]["id"]==key
    monkeypatch.setattr(cadastros,"saved_card",lambda *_:False)
    view.save()
    assert view.selected is None and view.name.get()==""


def test_history_filters_and_search(window):
    from datetime import date
    from app.services.cadastros import save_catalog,save_employee
    from app.services.atestados import save_record
    p=window.path
    u=save_catalog(p,"unidades","São José")
    v=save_catalog(p,"unidades","Outra unidade")
    save_catalog(p,"unidades","Sem atestados")
    c=save_catalog(p,"cargos","Cargo")
    f=save_employee(p,"Pessoa fictícia","00000000191",u,c)
    d=date(2025,1,2)
    a=save_record(p,f,d,d,"medico","doenca_comum")
    save_employee(p,"Pessoa fictícia","00000000191",v,c,employee_id=f)
    b=save_record(p,f,date(2025,1,3),date(2025,1,3),"medico","doenca_comum")
    window.navigate("Atestados")
    view=window.draft_views["Atestados"]
    view.show_history()
    assert set(view.table.get_children())=={str(a),str(b)}
    assert "SEM ATESTADOS" in view.filters.fields["Unidade"].cget("values")
    view.filters.fields["Unidade"].set("SAO JOSE")
    view.render_rows()
    assert view.table.get_children()==(str(a),)
    view.search.insert(0,"não corresponde")
    view.render_rows()
    assert not view.table.get_children()
    view.search.delete(0,"end")
    view.filters.reset()
    assert set(view.table.get_children())=={str(a),str(b)}


@pytest.mark.parametrize("module",["Funcionários","Unidades","Cargos","Médicos","Atestados","Controle de CAT"])
def test_list_first_editor(window,module):
    window.navigate(module)
    view=window.draft_views[module]
    assert not view.editor.winfo_viewable()
    assert view.search.winfo_manager()=="grid"
    assert view.form is None
    view.open_new()
    assert view.form.winfo_toplevel()==view.editor
    window.update_idletasks()
    assert view.editor.winfo_viewable()
    assert view.editor.grab_current()==view.editor
    view.editor.hide()
    assert not view.editor.winfo_viewable()
    assert view.editor.retained
    assert view.editor.grab_current()!=view.editor
    view.editor.open()
    assert view.editor.winfo_viewable()
    view.editor.hide(keep=False)

def test_select_then_edit_modal(window):
    from app.services.cadastros import save_catalog
    key=save_catalog(window.path,"unidades","São José")
    window.navigate("Unidades")
    view=window.draft_views["Unidades"]
    view.table.selection_set(str(key))
    window.update()
    assert not view.editor.winfo_viewable()
    view.select()
    assert view.editor.winfo_viewable()
    assert view.name.get()=="SAO JOSE"
    view.name.delete(0,"end")
    view.name.insert(0,"Rascunho")
    view.editor.hide()
    view.editor.open()
    assert view.name.get()=="Rascunho"
    view.editor.hide(keep=False)

def test_atestado_form_without_employee_filters(window):
    window.navigate("Atestados")
    view=window.draft_views["Atestados"]
    assert not hasattr(view,"employee_filters")
    assert "Unidade" in view.filters.fields
    assert "Cargo" in view.filters.fields
    view.ensure_form()
    assert view.employee_search.winfo_manager()=="grid"

def test_modal_destroy_on_restore(window):
    window.navigate("Unidades")
    view=window.draft_views["Unidades"]
    view.open_new()
    view.editor.hide()
    editor=view.editor
    window.discard_drafts()
    assert not editor.winfo_exists()


def test_cat_modal_without_record_filters(window):
    window.navigate("Controle de CAT")
    view=window.draft_views["Controle de CAT"]
    assert not hasattr(view,"record_filters")
    assert "Unidade" in view.filters.fields and "Cargo" in view.filters.fields
    view.ensure_form()
    assert view.query.winfo_manager()=="grid"


def test_unchanged_page_does_not_reload(window,monkeypatch):
    window.navigate("Unidades")
    view=window.draft_views["Unidades"]
    calls=[]
    original=view.resume
    def refresh():
        calls.append(True)
        original()
    monkeypatch.setattr(view,"resume",refresh)
    window.navigate("Cargos")
    window.navigate("Unidades")
    assert not calls
    from app.services.cadastros import save_catalog
    key=save_catalog(window.path,"unidades","Nova unidade")
    window.navigate("Unidades")
    assert calls==[True]
    assert str(key) in view.table.get_children()
    assert view.form is None

def test_loading_overlay_is_removed(window):
    window.request_navigation("Atestados")
    window.update()
    assert "Atestados" in window.draft_views
    assert not window._navigation_busy
    assert not window._navigation_pending
    assert not window.loading.winfo_manager()
    assert window.draft_views["Atestados"].form is None

def test_restore_invalidates_page_revisions(window):
    window.navigate("Médicos")
    assert "Médicos" in window.view_revisions
    window.discard_drafts()
    assert not window.view_revisions
    assert not window.draft_views


def test_dashboard_reused_and_updated(window):
    from app.services.cadastros import save_catalog,save_employee
    panel=window.draft_views["Visão geral"]
    assert panel.labels["funcionarios"].cget("text")=="0"
    window.navigate("Unidades")
    window.navigate("Visão geral")
    assert window.draft_views["Visão geral"] is panel
    u=save_catalog(window.path,"unidades","Unidade")
    c=save_catalog(window.path,"cargos","Cargo")
    save_employee(window.path,"Pessoa fictícia","00000000191",u,c)
    window.navigate("Visão geral")
    assert panel.labels["funcionarios"].cget("text")=="1"
    assert not window.loading.winfo_manager()


def test_calendar_draw_and_month_switch(window):
    from datetime import date
    from app.services.cadastros import save_catalog,save_employee
    from app.services.atestados import save_record
    panel=window.draft_views["Visão geral"]
    u=save_catalog(window.path,"unidades","Unidade")
    c=save_catalog(window.path,"cargos","Cargo")
    f=save_employee(window.path,"Pessoa fictícia","00000000191",u,c)
    a=save_record(window.path,f,date(2026,12,29),date(2027,1,3),"medico","doenca_comum")
    panel.calendar.month=date(2026,12,1)
    panel.refresh()
    window.update_idletasks()
    panel.calendar.draw()
    assert any(r["id"]==a for r in panel.calendar.hits.values())
    panel.calendar.shift(1)
    assert panel.calendar.month==date(2027,1,1)
    assert any(r["id"]==a for r in panel.calendar.hits.values())
    panel.calendar.today()
    assert panel.calendar.month==date.today().replace(day=1)


def test_native_scroll_and_lazy_editor(window):
    from app.views.fast_scroll import FastScrollFrame
    assert isinstance(window.content,FastScrollFrame)
    window.navigate("Unidades")
    view=window.draft_views["Unidades"]
    assert view.form is None and view.editor._body is None
    view.open_new()
    assert isinstance(view.editor.body,FastScrollFrame)
    assert view.form.winfo_toplevel()==view.editor
    view.editor.hide()
    window.navigate("Cargos")
    assert window.draft_views["Cargos"].editor._body is None
    window.navigate("Unidades")
    assert view.editor.retained


def test_attachment_image_viewer_returns_to_parent(window):
    from datetime import date
    from io import BytesIO
    from PIL import Image
    from app.services.cadastros import save_catalog,save_employee
    from app.services.atestados import save_record
    from app.services.anexos import add_attachment_bytes,attachment_data
    from app.views.anexos import AttachmentsDialog
    from app.views.image_preview import ImagePreview
    p=window.path
    u=save_catalog(p,"unidades","Unidade")
    c=save_catalog(p,"cargos","Cargo")
    person=save_employee(p,"Pessoa ficticia","00000000191",u,c)
    day=date(2025,1,2)
    record=save_record(p,person,day,day,"medico","doenca_comum")
    with BytesIO() as stream:
        Image.new("RGB",(120,80),"green").save(stream,format="PNG")
        data=stream.getvalue()
    key=add_attachment_bytes(p,record,"imagem.png",data)
    dialog=AttachmentsDialog(window,p,record)
    try:
        dialog.table.tree.selection_set(str(key))
        dialog.preview()
        viewer=next(w for w in dialog.winfo_children() if isinstance(w,ImagePreview))
        assert viewer.grab_current()==viewer
        viewer.set_zoom(1)
        assert viewer.photo.width()==120
        viewer.close()
        assert dialog.grab_current()==dialog
        assert attachment_data(p,record,key)[1]==data
    finally:
        dialog.destroy()
