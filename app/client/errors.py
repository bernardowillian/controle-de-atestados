"""Erros do cliente HTTP sem detalhes internos ou credenciais."""
from __future__ import annotations


class ClientError(Exception):
    pass


class ClientConfigError(ClientError):
    pass


class ClientClosedError(ClientError):
    pass


class ServerUnavailableError(ClientError):
    pass


class ServerTimeoutError(ClientError):
    pass


class TlsError(ClientError):
    pass


class IncompatibleServerError(ClientError):
    """Versão incompatível, ou o endereço não é o servidor do sistema."""


class EnvironmentMismatchError(ClientError):
    """O servidor pertence a outro ambiente; nenhuma credencial é enviada."""


class AuthenticationError(ClientError):
    pass


class SessionExpiredError(ClientError):
    pass


class PinChangeRequiredError(ClientError):
    pass


class ApiError(ClientError):
    def __init__(self, status_code: int, code: str, message: str, retry_after: int | None = None,
                 details: dict | None = None):
        super().__init__(message)
        self.status_code = status_code
        self.code = code
        self.message = message
        self.retry_after = retry_after
        self.details = details or {}


class TransferCancelled(ClientError):
    """O operador cancelou o envio ou o download."""
