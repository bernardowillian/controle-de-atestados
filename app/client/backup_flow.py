"""Um backup do começo ao fim, fora da thread da interface.

solicitar -> aguardar a geração -> transferir para um arquivo parcial no destino ->
conferir tamanho e SHA-256 -> dar o nome definitivo -> confirmar ao servidor.

Nada aqui toca em widgets: a tela lê `stage`, `done` e `total` periodicamente.
A conferência garante que o arquivo recebido é o gerado; a autenticação
criptográfica completa só acontece na recuperação, com a chave privada.
"""
from __future__ import annotations

import errno
import hashlib
import os
import secrets
import sys
import subprocess
import threading
import uuid
from pathlib import Path

from app.client.errors import (ApiError, ClientError, ServerTimeoutError,
                               ServerUnavailableError, TransferCancelled)

POLL_SECONDS = 0.4
MAX_POLL_FAILURES = 5
BUSY_ATTEMPTS = 8


def _busy(exc) -> bool:
    """O banco do servidor ficou ocupado por um instante (disco lento): vale insistir."""
    return isinstance(exc, ApiError) and exc.code == "banco_indisponivel"


class BackupFailed(ClientError):
    """Mensagem pronta para o operador; `partial` indica resto no destino."""

    def __init__(self, message: str, *, partial: Path | None = None):
        super().__init__(message)
        self.partial = partial


def _destination_error(exc: OSError) -> str:
    if exc.errno == errno.ENOSPC:
        return "Não há espaço suficiente no destino. Libere espaço ou use outro dispositivo."
    if exc.errno in (errno.EACCES, errno.EPERM, errno.EROFS):
        return "Sem permissão para gravar no destino escolhido."
    if exc.errno in (errno.ENOENT, errno.ENODEV, errno.ENXIO, errno.EIO):
        return "O destino não está acessível. Verifique se o pendrive continua conectado."
    return "Não foi possível gravar o arquivo no destino escolhido."


def check_destination(destination: Path) -> None:
    """Antes de pedir o backup: nunca sobrescrever uma cópia existente."""
    if destination.suffix.lower() != ".sstbackup":
        raise BackupFailed("O arquivo precisa terminar em .sstbackup.")
    if destination.exists() or destination.is_symlink():
        raise BackupFailed("Já existe um arquivo com este nome. Escolha outro nome: cópias "
                           "anteriores nunca são sobrescritas.")
    if not destination.parent.is_dir():
        raise BackupFailed("A pasta escolhida não está acessível.")


class BackupJob:
    def __init__(self, api, destination):
        self.api = api
        self.destination = Path(destination)
        self.cancel = threading.Event()
        self.stage, self.done, self.total = "preparando", 0, 0
        self.operation: str | None = None
        self.result: dict | None = None

    def _check_cancelled(self):
        if self.cancel.is_set():
            raise TransferCancelled("Backup cancelado.")

    def run(self) -> dict:
        check_destination(self.destination)
        partial = self.destination.with_name(
            f"{self.destination.name}.{secrets.token_hex(4)}.parte")
        try:
            # Criar o parcial antes de pedir a geração denuncia destino sem permissão.
            handle = open(partial, "xb")
        except OSError as exc:
            raise BackupFailed(_destination_error(exc)) from exc
        try:
            with handle:
                status = self._generate()
                size, digest = self._transfer(handle, status)
            self._verify(partial, status, size, digest)
            self._check_cancelled()
            self._promote(partial)
        except BaseException as exc:
            left = self._discard(partial)
            self._abort()
            if isinstance(exc, BackupFailed):
                exc.partial = left
                raise
            if isinstance(exc, OSError):
                raise BackupFailed(_destination_error(exc), partial=left) from exc
            if left is not None:
                exc.partial = left
            raise
        return self._finish(status)

    def _request(self) -> dict:
        key = uuid.uuid4().hex
        # Resposta perdida ou banco ocupado: a mesma intenção não gera um segundo backup.
        return self._insist(lambda: self.api.request_backup(idempotency_key=key))

    def _insist(self, call):
        for attempt in range(1, BUSY_ATTEMPTS + 1):
            try:
                return call()
            except (ServerTimeoutError, ServerUnavailableError):
                if attempt > 1:
                    raise
            except ApiError as exc:
                if not _busy(exc) or attempt == BUSY_ATTEMPTS:
                    raise
            self.cancel.wait(POLL_SECONDS)
            self._check_cancelled()

    def _generate(self) -> dict:
        status = self._request()
        self.operation = status["operacao"]
        failures = 0
        while True:
            self._check_cancelled()
            try:
                status = self.api.backup_status(self.operation)
                failures = 0
            except (ServerTimeoutError, ServerUnavailableError, ApiError) as exc:
                if isinstance(exc, ApiError) and not _busy(exc):
                    raise
                failures += 1
                if failures >= (BUSY_ATTEMPTS if _busy(exc) else MAX_POLL_FAILURES):
                    raise
            else:
                state = status["estado"]
                if state in ("gerado", "transferindo"):
                    return status
                if state not in ("solicitado", "preparando"):
                    raise BackupFailed(_server_failure(status.get("erro")))
                self.stage = status.get("etapa", "preparando")
                self.done, self.total = status.get("processado", 0), status.get("total", 0)
            self.cancel.wait(POLL_SECONDS)

    def _transfer(self, handle, status) -> tuple[int, str]:
        self.stage, self.done, self.total = "transferindo", 0, status["tamanho"]
        digest = hashlib.sha256()

        def write(chunk):
            handle.write(chunk)
            digest.update(chunk)
            self.done += len(chunk)

        for attempt in range(1, BUSY_ATTEMPTS + 1):
            try:
                self.api.download_backup(self.operation, write, cancel=self.cancel)
                break
            except ApiError as exc:
                # Recusa antes do primeiro byte: nada foi gravado e pode repetir.
                if not _busy(exc) or self.done or attempt == BUSY_ATTEMPTS:
                    raise
            self.cancel.wait(POLL_SECONDS)
            self._check_cancelled()
        handle.flush()
        os.fsync(handle.fileno())
        return self.done, digest.hexdigest()

    def _verify(self, partial: Path, status, size: int, digest: str) -> None:
        self.stage, self.done, self.total = "verificando", 0, status["tamanho"]
        if size != status["tamanho"] or digest != status["sha256"]:
            raise BackupFailed("O arquivo chegou incompleto ou alterado. Gere o backup novamente.")
        # Releitura do que ficou gravado no destino.
        reread = hashlib.sha256()
        with open(partial, "rb") as stream:
            while chunk := stream.read(1024 * 1024):
                self._check_cancelled()
                reread.update(chunk)
                self.done += len(chunk)
        if reread.hexdigest() != status["sha256"]:
            raise BackupFailed("A gravação no destino não confere. Verifique o dispositivo.")

    def _promote(self, partial: Path) -> None:
        if self.destination.exists():
            raise BackupFailed("Surgiu um arquivo com o mesmo nome. Nada foi sobrescrito.")
        os.rename(partial, self.destination)
        if os.name == "posix":
            try:
                fd = os.open(self.destination.parent, os.O_RDONLY)
                try:
                    os.fsync(fd)
                finally:
                    os.close(fd)
            except OSError as exc:
                # Alguns sistemas de arquivos removíveis não aceitam fsync de pasta.
                if exc.errno not in (errno.EINVAL, errno.ENOTSUP):
                    raise

    def _discard(self, partial: Path) -> Path | None:
        """Devolve o caminho do resto quando ele não pôde ser removido."""
        try:
            partial.unlink()
        except FileNotFoundError:
            # Com o dispositivo ausente o arquivo "some" sem ter sido apagado.
            return None if partial.parent.is_dir() else partial
        except OSError:
            return partial
        return None

    def _abort(self) -> None:
        if self.operation:
            try:
                self.api.cancel_backup(self.operation)
            except ClientError:
                pass  # o servidor libera a operação ao expirar

    def _finish(self, status) -> dict:
        self.stage = "registrando"
        self.result = {"caminho": str(self.destination), "tamanho": status["tamanho"],
                       "sha256": status["sha256"], "operacao": self.operation,
                       "registrado": False}
        for attempt in range(3):
            try:
                self.api.confirm_backup(self.operation, status["sha256"], status["tamanho"])
                self.result["registrado"] = True
                break
            except (ServerTimeoutError, ServerUnavailableError):
                if attempt < 2:
                    threading.Event().wait(1)
            except ApiError as exc:
                if exc.status_code < 500:
                    break
                if attempt < 2:
                    threading.Event().wait(1)
            except ClientError:
                break  # sessão encerrada: a cópia salva continua válida
        self.stage = "concluido"
        return self.result


def _server_failure(code) -> str:
    return {
        "espaco_insuficiente": "Não há espaço suficiente no servidor para gerar o backup.",
        "banco_inconsistente": "O servidor encontrou inconsistência nos dados e não gerou o "
                               "backup. Avise a administração técnica.",
        "interrompido": "O servidor foi reiniciado durante a geração. Tente novamente.",
    }.get(code, "O servidor não conseguiu gerar o backup. Tente novamente.")


def open_folder(path) -> None:
    """Abre a pasta do arquivo sem interpretar o caminho em um shell."""
    folder = str(Path(path).parent)
    if sys.platform == "win32":
        os.startfile(folder)  # noqa: S606 - caminho de pasta, sem comando
    else:
        subprocess.Popen(["open" if sys.platform == "darwin" else "xdg-open", folder],
                         stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)
