"""Contratos Pydantic da API v1 (validação de forma; regras ficam nos serviços)."""
from __future__ import annotations

from typing import Annotated

from pydantic import BaseModel, ConfigDict, Field, StrictBool

from app.services.employee_sheet import MAX_IMPORT_ROWS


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
    # Exigido pelo servidor quando o login ou a situação realmente mudam.
    confirmacao_pin: str | None = Field(default=None, min_length=1, max_length=64)


class DeactivateUserRequest(_StrictModel):
    confirmacao_pin: str = Field(min_length=1, max_length=64)


class ResetPinRequest(_StrictModel):
    novo_pin: str = Field(min_length=1, max_length=64)
    confirmacao_pin: str = Field(min_length=1, max_length=64)


# -- cadastros ---------------------------------------------------------------
_Id = Annotated[int, Field(strict=True, ge=1, le=2**62)]


class VersionRequest(_StrictModel):
    versao: _Id


class CatalogRequest(_StrictModel):
    nome: str = Field(min_length=1, max_length=200)
    ativo: StrictBool = True


class CatalogUpdateRequest(CatalogRequest):
    versao: _Id


class DoctorRequest(_StrictModel):
    nome: str = Field(min_length=1, max_length=255)
    ativo: StrictBool = True
    permitir_homonimo: StrictBool = False


class DoctorUpdateRequest(DoctorRequest):
    versao: _Id


class EmployeeRequest(_StrictModel):
    nome: str = Field(min_length=1, max_length=300)
    cpf: str = Field(min_length=1, max_length=20)
    matricula: str = Field(default="", max_length=100)
    unidade_id: _Id
    cargo_id: _Id
    ativo: StrictBool = True


class EmployeeUpdateRequest(EmployeeRequest):
    versao: _Id


class ManualCidRequest(_StrictModel):
    codigo: str = Field(min_length=1, max_length=20)
    descricao: str = Field(min_length=1, max_length=1000)


_Cell = Annotated[str, Field(max_length=2000)]
_Name = Annotated[str, Field(min_length=1, max_length=200)]


class ImportRow(_StrictModel):
    linha: _Id
    nome: _Cell = ""
    cpf: _Cell = ""
    unidade: _Cell = ""
    cargo: _Cell = ""
    matricula: _Cell = ""
    departamento: _Cell = ""
    erro_leitura: _Cell = ""


class ImportRequest(_StrictModel):
    linhas: list[ImportRow] = Field(min_length=1, max_length=MAX_IMPORT_ROWS)
    tem_unidade: StrictBool
    unidade_padrao: str = Field(default="", max_length=200)
    permitir_cargo_ausente: StrictBool = False
    criar_unidades: list[_Name] = Field(default_factory=list, max_length=500)
    criar_cargos: list[_Name] = Field(default_factory=list, max_length=500)
    mapear_unidades: dict[_Name, _Name] = Field(default_factory=dict, max_length=500)
    mapear_cargos: dict[_Name, _Name] = Field(default_factory=dict, max_length=500)


class ImportConfirmRequest(ImportRequest):
    assinatura: str = Field(min_length=64, max_length=64)
