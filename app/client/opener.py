"""Abertura de documentos pelo aplicativo padrão do sistema, sem shell.

Só os tipos que o sistema produz ou aceita são abertos. Anexos vão para uma cópia
temporária de nome neutro, numa pasta do usuário; a limpeza poupa o que é recente ou está
travado por outro programa.
"""
from __future__ import annotations

import os
import shutil
import subprocess
import sys
import tempfile
import time
from pathlib import Path

from app.client.errors import ClientError
from app.paths import client_root
from app.services.anexo_rules import check_file
from app.services.storage import private_directory

OPENABLE = (".pdf", ".jpg", ".jpeg", ".png", ".xlsx")
PREFIX = "doc-"
# O aplicativo externo precisa de tempo para ler a cópia antes de ela poder sair.
MIN_AGE_SECONDS = 10 * 60
NO_APPLICATION = ("Nenhum aplicativo está associado a este tipo de arquivo. Instale um leitor "
                  "ou salve uma cópia.")


class OpenFailed(ClientError):
    """Mensagem pronta para o operador."""


def temporary_root(environment: str | None) -> Path:
    return client_root(environment or "desenvolvimento") / "temporarios"


def open_path(path) -> None:
    """Pode esperar o lançador por alguns segundos: chame fora da thread da interface."""
    path = Path(path).absolute()  # absoluto: o nome nunca é lido como opção de linha
    if path.suffix.lower() not in OPENABLE:
        raise OpenFailed("Este tipo de arquivo não é aberto pelo sistema.")
    if not path.is_file():
        raise OpenFailed("O arquivo não está mais disponível.")
    try:
        with open(path, "rb"):
            pass
    except OSError as exc:
        raise OpenFailed("Sem permissão para ler o arquivo.") from exc
    if sys.platform == "win32":
        try:
            os.startfile(str(path))  # noqa: S606 - extensão conferida acima
        except OSError as exc:
            if getattr(exc, "winerror", None) == 1155:
                raise OpenFailed(NO_APPLICATION) from exc
            raise OpenFailed("O Windows não conseguiu abrir o arquivo.") from exc
        return
    command = "open" if sys.platform == "darwin" else "xdg-open"
    try:
        process = subprocess.Popen([command, str(path)], stdout=subprocess.DEVNULL,
                                   stderr=subprocess.DEVNULL, start_new_session=True)
    except OSError as exc:
        raise OpenFailed("Não há como abrir arquivos neste computador. Salve uma cópia.") from exc
    try:
        code = process.wait(timeout=5)
    except subprocess.TimeoutExpired:
        return  # o próprio visualizador ficou em primeiro plano
    if code == 3:  # xdg-open: ferramenta necessária não encontrada
        raise OpenFailed(NO_APPLICATION)
    if code:
        raise OpenFailed("O sistema não conseguiu abrir o arquivo.")


def open_copy(name: str, data: bytes, environment: str | None) -> Path:
    """Grava uma cópia temporária restrita, abre e devolve o caminho."""
    suffix = Path(name).suffix.lower()
    check_file(name, data)  # extensão permitida e conteúdo compatível
    try:
        root = temporary_root(environment)
        private_directory(root)
        cleanup(environment)
        folder = Path(tempfile.mkdtemp(prefix=PREFIX, dir=root))  # 0700
        target = folder / f"anexo{suffix}"  # nome neutro: nada clínico em "recentes"
        fd = os.open(target, os.O_WRONLY | os.O_CREAT | os.O_EXCL, 0o600)
        with os.fdopen(fd, "wb") as stream:
            stream.write(data)
    except OSError as exc:
        raise OpenFailed("Não foi possível preparar a cópia temporária. Salve uma cópia.") from exc
    try:
        open_path(target)
    except OpenFailed:
        shutil.rmtree(folder, ignore_errors=True)
        raise
    return target


def cleanup(environment: str | None, *, min_age: float = MIN_AGE_SECONDS) -> None:
    """Remove só as pastas criadas aqui; links e conteúdo inesperado ficam como estão."""
    limit = time.time() - min_age
    try:
        folders = list(temporary_root(environment).glob(PREFIX + "*"))
    except OSError:
        return
    for folder in folders:
        try:
            if folder.is_symlink() or not folder.is_dir() or folder.stat().st_mtime > limit:
                continue
            for suffix in OPENABLE:
                (folder / f"anexo{suffix}").unlink(missing_ok=True)
            folder.rmdir()  # falha se houver outra coisa dentro
        except OSError:
            continue  # em uso (Windows) ou sem permissão: tenta na próxima vez
