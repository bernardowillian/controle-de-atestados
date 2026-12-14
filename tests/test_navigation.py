"""Testes gráficos da navegação. Requerem uma sessão gráfica disponível."""
import pytest

ctk = pytest.importorskip("customtkinter")
from tkinter import TclError
from app.views import main_window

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
    view.name.insert(0,"Unidade ainda não salva")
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
