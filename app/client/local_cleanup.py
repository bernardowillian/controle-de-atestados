"""Limpeza opcional de dados locais, sempre a pedido e com confirmação.

Só apaga arquivos de nome conhecido nas pastas do próprio sistema. Tudo o que não
reconhece (cópias de backup, documentos exportados, qualquer outra coisa) permanece.
O banco central e os outros usuários do computador nunca são alcançados.
"""
from __future__ import annotations

import os
import sys
from pathlib import Path

from app.client.opener import cleanup as cleanup_temporary
from app.paths import build_info, client_root

V1_APP_ID = "{4F08A76E-6775-4A5B-9EE4-25EA34AB1E52}"
_SQLITE = ("", "-wal", "-shm", "-journal")
V1_FILES = tuple(f"dados/{name}{suffix}" for name in ("controle.db", "seguranca.db")
                 for suffix in _SQLITE) + ("logs/inicializacao.log",)
V2_FILES = ("cliente.json", "ca.pem", "logs/inicializacao.log")


def v1_root() -> Path:
    base = Path(os.environ.get("LOCALAPPDATA") or Path.home() / ".local" / "share")
    return base / "SSTControl" / "Producao"


def v1_installed() -> bool:
    if sys.platform != "win32":
        return False
    import winreg
    key = rf"Software\Microsoft\Windows\CurrentVersion\Uninstall\{V1_APP_ID}_is1"
    for hive, view in ((winreg.HKEY_CURRENT_USER, 0),
                       (winreg.HKEY_LOCAL_MACHINE, winreg.KEY_WOW64_64KEY),
                       (winreg.HKEY_LOCAL_MACHINE, winreg.KEY_WOW64_32KEY)):
        try:
            winreg.CloseKey(winreg.OpenKey(hive, key, 0, winreg.KEY_READ | view))
            return True
        except OSError:
            continue
    return False


def _is_link(path: Path) -> bool:
    junction = getattr(os.path, "isjunction", None)
    return path.is_symlink() or bool(junction and junction(path))


def known_files(root: Path, names) -> list[Path]:
    """Arquivos conhecidos que existem. Link em qualquer nível é ignorado, nunca seguido."""
    found = []
    for name in names:
        parts = Path(name).parts
        levels = [root.joinpath(*parts[:size]) for size in range(len(parts) + 1)]
        if not any(_is_link(level) for level in levels) and levels[-1].is_file():
            found.append(levels[-1])
    return found


def remove(root: Path, files) -> list[Path]:
    """Apaga os arquivos listados e as pastas que ficarem vazias; devolve o que falhou."""
    failed = []
    for path in files:
        try:
            path.unlink(missing_ok=True)
        except OSError:
            failed.append(path)
    for folder in (root / "dados", root / "logs", root / "temporarios", root):
        try:
            if not _is_link(folder):
                folder.rmdir()  # só se estiver vazia
        except OSError:
            pass
    return failed


def run_dialog(version: str, *, ask=None, tell=None) -> int:
    """`version`: "v1" ou "v2". `ask` e `tell` são substituídos nos testes."""
    if ask is None:
        import tkinter as tk
        from tkinter import messagebox
        window = tk.Tk()
        window.withdraw()
        title = "Gaúcha – limpeza de dados locais"
        ask = lambda text: messagebox.askyesno(title, text, default=messagebox.NO,
                                               icon=messagebox.WARNING, parent=window)
        tell = lambda text: messagebox.showinfo(title, text, parent=window)
    info = build_info()
    environment = info["ambiente"] if info else "desenvolvimento"
    if version == "v1":
        if v1_installed():
            tell("A versão 1 ainda está instalada. Desinstale-a antes de limpar os dados.")
            return 1
        root, names = v1_root(), V1_FILES
    else:
        root, names = client_root(environment), V2_FILES
    files = known_files(root, names)
    temporary = version == "v2" and (root / "temporarios").is_dir()
    if not files and not temporary:
        return 0
    listed = "\n".join(str(path) for path in files) or str(root / "temporarios")
    if not ask(f"Apagar os dados locais abaixo? Outros arquivos e cópias de backup "
               f"permanecem.\n\n{listed}"):
        return 0
    if version == "v1" and not ask(
            "O banco local da versão 1 contém cadastros, atestados e documentos anexados. "
            "Ele NÃO é migrado para a versão 2 e não poderá ser recuperado sem um backup.\n\n"
            "Confirma a exclusão definitiva?"):
        return 0
    if temporary:
        cleanup_temporary(environment, min_age=0)
    failed = remove(root, files)
    if failed:
        tell("Não foi possível apagar:\n" + "\n".join(str(path) for path in failed))
        return 1
    return 0
