from app.services import startup_log

def test_first_log_write_when_private_file_does_not_create(tmp_path, monkeypatch):
    # On Windows private_file is intentionally a no-op; opening in append
    # mode must create the log before there is a size to inspect.
    monkeypatch.setattr(startup_log, "private_file", lambda *a, **kw: None)
    database = tmp_path / "dados" / "controle.db"
    log = startup_log.log_path(database)
    assert not log.exists()
    startup_log.log_event("primeiro_evento", database=database)
    startup_log.log_event("segundo_evento", database=database)
    lines = log.read_text(encoding="utf-8").splitlines()
    assert len(lines) == 2
    assert lines[0].endswith(" | primeiro_evento")
    assert lines[1].endswith(" | segundo_evento")
