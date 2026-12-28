import os
import stat
import pytest
from app.database.connection import initialize,connect
from app.services.storage import prepare_storage,private_file
from app.services.diagnostics import diagnose
from app.services.backups import create_backup,verify_backup
from app.services.cadastros import save_catalog

@pytest.fixture
def path(tmp_path):
    p=tmp_path/"dados"/"controle.db"
    initialize(p)
    return p

@pytest.mark.skipif(os.name!="posix",reason="Permissões POSIX")
def test_private_storage(path):
    path.chmod(0o644)
    path.parent.chmod(0o755)
    prepare_storage(path)
    assert stat.S_IMODE(path.stat().st_mode)==0o600
    assert stat.S_IMODE(path.parent.stat().st_mode)==0o700
    assert "restritas" in diagnose(path)["permissions"]

@pytest.mark.skipif(os.name!="posix",reason="Permissões POSIX")
def test_refuse_symlink(tmp_path):
    target=tmp_path/"target"
    target.write_text("teste")
    target.chmod(0o644)
    link=tmp_path/"link"
    link.symlink_to(target)
    with pytest.raises(OSError):
        private_file(link)
    assert stat.S_IMODE(target.stat().st_mode)==0o644

def test_diagnostics(path):
    info=diagnose(path)
    assert info["version"]==11
    assert info["integrity"] and info["foreign_keys"]
    assert info["invalid_attachments"]==0
    assert info["database_bytes"]>0

@pytest.mark.parametrize("password",["","Ab12xy"])
def test_verify_backup_without_restoring(path,tmp_path,password):
    dest=tmp_path/"copia.sstbackup"
    save_catalog(path,"unidades","Original")
    create_backup(path,dest,password)
    save_catalog(path,"unidades","Posterior")
    info=verify_backup(path,dest,password)
    assert info["version"]==11
    with connect(path) as db:
        assert db.execute("SELECT count(*) FROM unidades").fetchone()[0]==2
    if password:
        with pytest.raises(ValueError):
            verify_backup(path,dest,"incorrect")
    raw=bytearray(dest.read_bytes())
    raw[-1]^=1
    dest.write_bytes(raw)
    with pytest.raises(ValueError):
        verify_backup(path,dest,password)
