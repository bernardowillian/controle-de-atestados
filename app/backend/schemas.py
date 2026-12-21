"""Contratos Pydantic da API v1 (validação de forma; regras ficam nos serviços)."""
from __future__ import annotations

from pydantic import BaseModel, ConfigDict, Field


class _StrictModel(BaseModel):
    model_config = ConfigDict(extra="forbid", str_strip_whitespace=False)


class LoginRequest(_StrictModel):
    username: str = Field(min_length=1, max_length=80)
    pin: str = Field(min_length=1, max_length=64)


class ChangePinRequest(_StrictModel):
    pin_atual: str = Field(min_length=1, max_length=64)
    novo_pin: str = Field(min_length=1, max_length=64)


class CreateUserRequest(_StrictModel):
    nome: str = Field(min_length=1, max_length=120)
    login: str = Field(min_length=1, max_length=80)
    pin: str = Field(min_length=1, max_length=64)
    confirmacao_pin: str = Field(min_length=1, max_length=64)


class UpdateUserRequest(_StrictModel):
    nome: str | None = Field(default=None, min_length=1, max_length=120)
    login: str | None = Field(default=None, min_length=1, max_length=80)
    ativo: bool | None = None
    confirmacao_pin: str = Field(min_length=1, max_length=64)


class DeactivateUserRequest(_StrictModel):
    confirmacao_pin: str = Field(min_length=1, max_length=64)


class ResetPinRequest(_StrictModel):
    novo_pin: str = Field(min_length=1, max_length=64)
    confirmacao_pin: str = Field(min_length=1, max_length=64)
