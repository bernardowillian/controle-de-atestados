"""Abertura pelo aplicativo padrão: caminhos, recusas e cópias temporárias (Entrega 6)."""
import os
import subprocess
import time
from pathlib import Path

import pytest

from app.client import opener
from app.services.errors import RuleError

PDF = b"%PDF-1.4\n%%EOF\n"


@pytest.fixture
def launched(monkeypatch, tmp_path):
    """Substitui o lançador do sistema (Windows ou xdg-open) e guarda o que recebeu."""
    calls, outcome = [], {"code": 0}
    monkeypatch.setenv("LOCALAPPDATA", str(tmp_path / "perfil"))

    class Process:
        def __init__(self, arguments, **options):
            assert not options.get("shell")
            calls.append(arguments[-1])

        def wait(self, timeout):
            if outcome["code"] is None:
                raise subprocess.TimeoutExpired("xdg-open", timeout)
            return outcome["code"]

    monkeypatch.setattr(opener.subprocess, "Popen", Process)
    monkeypatch.setattr(os, "startfile", calls.append, raising=False)
    return calls, outcome


def test_path_with_spaces_accents_and_shell_characters(launched, tmp_path):
    target = tmp_path / "Relatório de atestados & CAT (março) $1.pdf"
    target.write_bytes(PDF)
    opener.open_path(target)
    assert launched[0] == [str(target)]


@pytest.mark.parametrize("name", ["programa.exe", "script.bat", "atalho.lnk", "sem_extensao"])
def test_other_types_are_never_opened(launched, tmp_path, name):
    (tmp_path / name).write_bytes(b"x")
    with pytest.raises(opener.OpenFailed):
        opener.open_path(tmp_path / name)
    assert not launched[0]


def test_missing_file(launched, tmp_path):
    with pytest.raises(opener.OpenFailed, match="não está mais disponível"):
        opener.open_path(tmp_path / "sumiu.pdf")


def test_copy_has_neutral_name_and_private_permissions(launched):
    target = opener.open_copy("LAUDO João CID.PDF", PDF, "homologacao")
    assert target.name == "anexo.pdf" and target.read_bytes() == PDF
    assert target.parent.parent == opener.temporary_root("homologacao")
    if os.name == "posix":
        assert target.stat().st_mode & 0o077 == 0
        assert target.parent.stat().st_mode & 0o077 == 0


def test_content_must_match_extension(launched):
    with pytest.raises(RuleError):
        opener.open_copy("falso.pdf", b"MZ conteudo", None)
    assert not launched[0]


def test_failure_to_open_removes_the_copy(launched, monkeypatch):
    calls, outcome = launched
    outcome["code"] = 3
    if os.name == "nt":
        error = OSError()
        error.winerror = 1155
        monkeypatch.setattr(os, "startfile", lambda _: (_ for _ in ()).throw(error),
                            raising=False)
    with pytest.raises(opener.OpenFailed, match="Nenhum aplicativo"):
        opener.open_copy("laudo.pdf", PDF, None)
    assert not list(opener.temporary_root(None).iterdir())


def test_viewer_that_stays_open_counts_as_opened(launched):
    launched[1]["code"] = None
    assert opener.open_copy("laudo.pdf", PDF, None).is_file()


def test_cleanup_keeps_recent_and_unknown_content(launched):
    recent = opener.open_copy("a.pdf", PDF, None)
    old = opener.open_copy("b.pdf", PDF, None)
    strange = opener.open_copy("c.pdf", PDF, None)
    (strange.parent / "do-usuario.txt").write_text("x", encoding="utf-8")
    past = time.time() - opener.MIN_AGE_SECONDS - 60
    for folder in (old.parent, strange.parent):
        os.utime(folder, (past, past))
    opener.cleanup(None)
    assert recent.is_file() and not old.parent.exists()
    assert (strange.parent / "do-usuario.txt").is_file() and not strange.exists()
