"""Contratos Pydantic da API v1 (validação de forma; regras ficam nos serviços)."""
from __future__ import annotations

from typing import Annotated, Literal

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


class CidImportRequest(_StrictModel):
    arquivo: str = Field(min_length=1, max_length=255)
    # ZIP em base64; o corpo inteiro respeita o limite geral de 2 MiB.
    conteudo: str = Field(min_length=1, max_length=2_000_000)
    fonte: str = Field(default="", max_length=200)
    versao: str = Field(default="", max_length=50)


class CidImportConfirmRequest(CidImportRequest):
    assinatura: str = Field(min_length=64, max_length=64)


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


# -- atestados e CAT ---------------------------------------------------------
_Date = Annotated[str, Field(pattern=r"^\d{4}-\d{2}-\d{2}$")]
_Notes = Annotated[str, Field(max_length=10000)]
_Filter = Annotated[str, Field(max_length=200)]


class AtestadoRequest(_StrictModel):
    funcionario_id: _Id
    inicio: _Date
    termino: _Date
    tipo: _Filter
    motivo: _Filter
    afastamento: StrictBool
    minutos: Annotated[int, Field(strict=True)] | None = None
    observacoes: _Notes = ""
    cids: list[Annotated[str, Field(min_length=1, max_length=20)]] = Field(
        default_factory=list, max_length=50)
    medico_id: _Id | None = None
    permitir_sobreposicao: StrictBool = False


class AtestadoUpdateRequest(AtestadoRequest):
    versao: _Id


class AtestadoDeleteRequest(VersionRequest):
    # Anexos vistos pelo operador: um novo anexo de outra pessoa impede a exclusão.
    anexos: list[_Id] = Field(default_factory=list, max_length=1000)


class AtestadoSearchRequest(_StrictModel):
    busca: _Filter = ""
    funcionario_id: _Id | None = None
    unidade: _Filter = ""
    cargo: _Filter = ""
    tipo: _Filter = ""
    motivo: _Filter = ""
    situacao: _Filter = ""
    cat: Literal["", "nao_vinculada", "pendente", "emitida"] = ""
    inicio_de: _Date | None = None
    inicio_ate: _Date | None = None


class CatRequest(_StrictModel):
    atestado_id: _Id
    tipo: _Filter
    status: _Filter
    numero: _Filter = ""
    data_emissao: _Date | None = None
    observacoes: _Notes = ""


class CatUpdateRequest(CatRequest):
    versao: _Id


class CatSearchRequest(_StrictModel):
    busca: _Filter = ""
    atestado_id: _Id | None = None
    unidade: _Filter = ""
    cargo: _Filter = ""
    tipo: _Filter = ""
    status: _Filter = ""


class EmployeeSearchRequest(_StrictModel):
    busca: _Filter = ""
    unidade_id: _Id | None = None
    cargo_id: _Id | None = None
    situacao: Literal["ativo", "inativo"] | None = None


class CalendarRequest(_StrictModel):
    ano: Annotated[int, Field(strict=True, ge=1900, le=9998)]
    mes: Annotated[int, Field(strict=True, ge=1, le=12)]
    unidade: _Filter = ""
    cargo: _Filter = ""
    funcionario_id: _Id | None = None


class OverviewRequest(_StrictModel):
    inicio: _Date
    fim: _Date
    unidade: _Filter = ""
    cargo: _Filter = ""
    funcionario_id: _Id | None = None


class IndicatorRequest(OverviewRequest):
    indicador: Annotated[str, Field(pattern=r"^[a-z_]{1,40}$")]


class ReportRequest(OverviewRequest):
    relatorio: Literal["detalhado", "funcionario", "unidade", "cargo", "cats", "historico",
                       "comparecimentos", "sem_anexos"]
    tipo: _Filter = ""
    motivo: _Filter = ""
    cat: Literal["", "nao_vinculada", "pendente", "emitida"] = ""
    anexos: Literal["", "com", "sem"] = ""


class ExportRequest(ReportRequest):
    formato: Literal["xlsx", "pdf"]
    colunas: list[Annotated[str, Field(max_length=40)]] | None = Field(default=None, max_length=30)
    incluir_cpf: StrictBool = False
    assinatura: Annotated[str, Field(pattern=r"^[0-9a-f]{64}$")]


# -- backup e preferências ----------------------------------------------------
class BackupConfirmRequest(_StrictModel):
    sha256: str = Field(pattern="^[0-9a-fA-F]{64}$")
    tamanho: int = Field(strict=True, ge=1)


class PreferencesRequest(_StrictModel):
    menu_recolhido: StrictBool
    tela_inicial: str = Field(min_length=1, max_length=30)
