"""Limpeza opcional de dados locais: só arquivos conhecidos, só com confirmação."""
import os

import pytest

from app.client import local_cleanup as cleanup


@pytest.fixture
def v1(monkeypatch, tmp_path):
    monkeypatch.setenv("LOCALAPPDATA", str(tmp_path))
    monkeypatch.setattr(cleanup, "v1_installed", lambda: False)
    root = cleanup.v1_root()
    for name in ("dados/controle.db", "dados/controle.db-wal", "logs/inicializacao.log",
                 "backups/antes.sstbackup", "dados/planilha-do-rh.xlsx", "laudo.pdf"):
        (root / name).parent.mkdir(parents=True, exist_ok=True)
        (root / name).write_text("ficticio", encoding="utf-8")
    return root


def left(root):
    return sorted(p.relative_to(root).as_posix() for p in root.rglob("*") if p.is_file())


@pytest.mark.parametrize("answers", [[False], [True, False]])
def test_nothing_is_removed_without_both_confirmations(v1, answers):
    before = left(v1)
    assert cleanup.run_dialog("v1", ask=lambda _: answers.pop(0), tell=pytest.fail) == 0
    assert left(v1) == before and not answers


def test_confirmed_cleanup_keeps_backups_documents_and_unknown_files(v1):
    asked = []
    cleanup.run_dialog("v1", ask=lambda text: asked.append(text) or True, tell=pytest.fail)
    assert left(v1) == ["backups/antes.sstbackup", "dados/planilha-do-rh.xlsx", "laudo.pdf"]
    assert "controle.db" in asked[0] and "anexados" in asked[1]


def test_refused_while_v1_is_installed(v1, monkeypatch):
    monkeypatch.setattr(cleanup, "v1_installed", lambda: True)
    before, told = left(v1), []
    assert cleanup.run_dialog("v1", ask=pytest.fail, tell=told.append) == 1
    assert left(v1) == before and told


@pytest.mark.skipif(os.name == "nt", reason="criar link simbólico no Windows exige privilégio")
def test_links_are_not_followed(v1, tmp_path):
    outside = tmp_path / "fora"
    outside.mkdir()
    (outside / "controle.db").write_text("alheio", encoding="utf-8")
    for path in (v1 / "dados").iterdir():
        path.unlink()
    (v1 / "dados").rmdir()
    (v1 / "dados").symlink_to(outside, target_is_directory=True)
    cleanup.run_dialog("v1", ask=lambda _: True, tell=pytest.fail)
    assert (outside / "controle.db").is_file() and (v1 / "dados").is_symlink()


def test_v2_cleanup_is_limited_to_its_environment(monkeypatch, tmp_path):
    monkeypatch.setenv("LOCALAPPDATA", str(tmp_path))
    mine = cleanup.client_root("desenvolvimento")
    other = cleanup.client_root("producao")
    for root in (mine, other):
        (root / "temporarios" / "doc-x").mkdir(parents=True)
        (root / "temporarios" / "doc-x" / "anexo.pdf").write_bytes(b"%PDF-")
        (root / "cliente.json").write_text("{}", encoding="utf-8")
    cleanup.run_dialog("v2", ask=lambda _: True, tell=pytest.fail)
    assert not mine.exists() and left(other) == ["cliente.json", "temporarios/doc-x/anexo.pdf"]
