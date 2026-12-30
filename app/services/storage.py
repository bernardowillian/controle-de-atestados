"""Permissões locais POSIX. No Windows a proteção depende de ACLs do perfil."""
import os
import stat
from pathlib import Path

def private_directory(path):
    """Only call for application-owned directories, never arbitrary export folders."""
    path = Path(path)
    path.mkdir(parents=True,exist_ok=True,mode=0o700)
    if os.name != "posix":
        return
    flags = os.O_RDONLY | os.O_DIRECTORY | os.O_NOFOLLOW
    fd = os.open(path,flags)
    try:
        info = os.fstat(fd)
        if info.st_uid != os.getuid():
            raise PermissionError("Pasta de dados pertence a outro usuário.")
        os.fchmod(fd,0o700)
    finally:
        os.close(fd)

def private_file(path,create=False):
    """Create database files with private mode, or restrict existing owned files.

    Nunca abre um arquivo que já existe: no Linux, qualquer close() num descritor do
    banco descarta todos os bloqueios POSIX que o processo tem sobre ele, inclusive os
    do SQLite em outra thread, e um segundo processo poderia apagar o WAL em uso.
    """
    path = Path(path)
    if os.name != "posix":
        return
    if create:
        try:
            os.mknod(path,stat.S_IFREG | 0o600)  # cria sem abrir
        except FileExistsError:
            pass
    info = os.lstat(path)
    if not stat.S_ISREG(info.st_mode) or info.st_uid != os.getuid() or info.st_nlink != 1:
        raise PermissionError("Arquivo interno não é um arquivo regular exclusivo do usuário.")
    if stat.S_IMODE(info.st_mode) != 0o600:
        os.chmod(path,0o600)

def prepare_storage(path):
    path = Path(path)
    # Restrict only the dedicated data directory, not a user's home or test root.
    if path.parent.name == "dados":
        private_directory(path.parent)
    for name in (path.name,"seguranca.db"):
        for suffix in ("","-wal","-shm","-journal"):
            candidate = path.parent / (name+suffix)
            if candidate.exists() or candidate.is_symlink():
                private_file(candidate)

def storage_permissions(path):
    path = Path(path)
    if os.name != "posix":
        return "Não verificadas: revisar ACLs e criptografia do dispositivo no Windows."
    candidates = [path.parent,path,path.parent/"seguranca.db"]
    for name in (path.name,"seguranca.db"):
        candidates.extend(path.parent/(name+s) for s in ("-wal","-shm","-journal"))
    for candidate in candidates:
        if candidate.is_symlink():
            return "Atenção: link simbólico em armazenamento interno."
        if not candidate.exists():
            continue
        info = candidate.stat()
        if info.st_uid != os.getuid() or stat.S_IMODE(info.st_mode)&0o077:
            return "Atenção: existem permissões de grupo ou outros usuários."
    return "Permissões POSIX restritas ao proprietário; não equivale a criptografia."
