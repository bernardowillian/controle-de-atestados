import sys
from app.paths import database_path, development_dir, data_dir, is_production
from app.services.startup_log import log_path

def test_production_is_separate_from_source_and_homologation(tmp_path,monkeypatch):
    monkeypatch.setenv("LOCALAPPDATA",str(tmp_path))
    monkeypatch.setattr(sys,"frozen",False,raising=False)
    monkeypatch.setattr(sys,"argv",["main.py"])
    assert not is_production()
    dev=development_dir()
    assert database_path()==dev/"dados"/"controle.db"
    monkeypatch.setattr(sys,"platform","win32")
    monkeypatch.setattr(sys,"frozen",True)
    monkeypatch.setattr(sys,"argv",["GauchaControle.exe"])
    assert is_production()
    assert data_dir()==dev.with_name("Producao")
    assert database_path()==data_dir()/"dados"/"controle.db"
    assert log_path()==data_dir()/"logs"/"inicializacao.log"
    assert not data_dir().exists()
    monkeypatch.setattr(sys,"argv",["GauchaControle.exe","--homologacao"])
    assert not is_production()
    assert database_path()==dev/"dados"/"controle.db"
