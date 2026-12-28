"""Erros de regra de negócio, puros (sem banco), compartilhados por cliente e servidor."""


class RuleError(ValueError):
    """Mensagem segura para o operador; nunca conter SQL, caminhos ou dados pessoais."""

    status = 400
    code = "requisicao_invalida"

    def __init__(self, message, *, code=None, status=None, details=None):
        super().__init__(message)
        if code is not None:
            self.code = code
        if status is not None:
            self.status = status
        self.details = details or {}


class NotFoundError(RuleError):
    status = 404
    code = "nao_encontrado"


class ConflictError(RuleError):
    status = 409
    code = "conflito"


class VersionConflictError(ConflictError):
    code = "conflito_versao"

    def __init__(self, current):
        super().__init__(
            "Este registro foi alterado por outra pessoa. Atualize os dados antes de salvar.",
            details={"versao_atual": int(current)},
        )


def check_version(row, expected):
    """`expected=None` mantém o uso local legado, sem controle otimista."""
    if expected is not None and int(row["versao"]) != int(expected):
        raise VersionConflictError(row["versao"])
