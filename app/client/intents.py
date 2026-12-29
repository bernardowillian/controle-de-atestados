"""Uma chave de idempotência por intenção de operação.

A chave é mantida enquanto o resultado for desconhecido (perda de resposta) e o
conteúdo não mudar; é descartada após uma resposta definitiva. Só o HMAC do
conteúdo fica em memória.
"""
from __future__ import annotations

import hmac
import json
import secrets
import uuid

from app.client.errors import ApiError, ServerTimeoutError, ServerUnavailableError, TlsError


def unknown_outcome(exc: BaseException) -> bool:
    """O servidor pode ter aplicado a mutação antes de a comunicação cair."""
    if isinstance(exc, (ServerTimeoutError, ServerUnavailableError, TlsError)):
        return True
    return isinstance(exc, ApiError) and exc.status_code >= 500


class Intents:
    def __init__(self, secret: bytes | None = None, store: dict | None = None):
        self._secret = secret or secrets.token_bytes(32)
        self._store = store if store is not None else {}

    def _digest(self, content) -> bytes:
        return hmac.digest(
            self._secret, json.dumps(content, sort_keys=True, default=str).encode(), "sha256")

    def differs(self, slot: tuple, content) -> bool:
        """Há um envio de resultado desconhecido com conteúdo diferente deste."""
        retained = self._store.get(slot)
        return retained is not None and retained[0] != self._digest(content)

    def repeats(self, slot: tuple, content) -> bool:
        """Este é o mesmo conteúdo de um envio ainda sem resposta definitiva."""
        retained = self._store.get(slot)
        return retained is not None and retained[0] == self._digest(content)

    def key(self, slot: tuple, content) -> str:
        digest = self._digest(content)
        retained = self._store.get(slot)
        if retained is None or retained[0] != digest:
            retained = self._store[slot] = (digest, uuid.uuid4().hex)
        return retained[1]

    def finish(self, slot: tuple, error: BaseException | None = None) -> None:
        # Recusa do PIN de confirmação não diz nada sobre um envio anterior.
        if getattr(error, "code", None) in ("confirmacao_invalida", "tentativas_excessivas"):
            return
        if error is None or not unknown_outcome(error):
            self._store.pop(slot, None)
