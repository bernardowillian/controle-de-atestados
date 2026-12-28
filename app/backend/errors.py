"""Erros padronizados da API sem exposição de detalhes internos."""
from __future__ import annotations


class ApiError(Exception):
    def __init__(self, status_code: int, code: str, message: str, headers: dict | None = None,
                 details: dict | None = None):
        super().__init__(message)
        self.status_code = status_code
        self.code = code
        self.message = message
        self.headers = headers or {}
        self.details = details or {}

    def payload(self) -> dict:
        error = {"codigo": self.code, "mensagem": self.message}
        if self.details:
            error["detalhes"] = self.details
        return {"erro": error}


def invalid_request(message: str = "Dados da requisição inválidos.") -> ApiError:
    return ApiError(400, "requisicao_invalida", message)


def authentication_failed() -> ApiError:
    return ApiError(401, "credenciais_invalidas", "Usuário ou PIN inválidos.")


def session_invalid() -> ApiError:
    return ApiError(
        401,
        "sessao_invalida",
        "Sessão inválida ou expirada.",
        headers={"WWW-Authenticate": "Bearer"},
    )


def pin_change_required() -> ApiError:
    return ApiError(
        403,
        "troca_pin_obrigatoria",
        "É necessário alterar o PIN antes de continuar.",
    )


def too_many_attempts(retry_after: float) -> ApiError:
    seconds = max(1, int(retry_after + 0.999))
    return ApiError(
        429,
        "tentativas_excessivas",
        "Muitas tentativas de acesso. Aguarde e tente novamente.",
        headers={"Retry-After": str(seconds)},
    )
