"""Definição única dos relatórios: colunas, filtros aplicáveis e formatação de valores.

Puro (sem banco): o servidor monta e exporta com estas definições e o cliente desenha as
tabelas com as mesmas. CPF não é coluna de nenhum relatório: só entra na exportação, por
marcação explícita.
"""
from datetime import date

NOT_INFORMED = "Não informada"
UNIDENTIFIED = "Não identificada"

# coluna: (id, título, formato, largura mínima, peso)
_NAME = ("funcionario", "Funcionário", "text", 180, 3)
_UNIT = ("unidade", "Unidade", "text", 120, 2)
_ROLE = ("cargo", "Cargo", "text", 100, 2)
_TYPE = ("tipo", "Tipo de documento", "text", 150, 1)
_REASON = ("motivo", "Motivo registrado", "text", 150, 1)
_START = ("inicio", "Início", "date", 92, 0)
_END = ("termino", "Término", "date", 92, 0)
_DURATION = ("duracao", "Duração original (dias)", "int", 90, 0)
_IN_PERIOD = ("dias_periodo", "Dias no período", "int", 90, 0)
_CAT = ("cat", "CAT", "text", 110, 0)
_ATTACHED = ("anexos", "Anexos", "text", 70, 0)
_DOCUMENTS = ("documentos", "Documentos", "int", 100, 0)
_DAYS = ("dias", "Dias consolidados", "int", 120, 0)
_DECLARATIONS = ("comparecimentos", "Comparecimentos", "int", 125, 0)
_CATS = ("cats", "CATs vinculadas", "int", 115, 0)
_PEOPLE = ("funcionarios", "Funcionários afastados", "int", 150, 0)

FILTERS = ("unidade", "cargo", "funcionario", "tipo", "motivo", "cat", "anexos")

REPORTS = {
    "detalhado": {
        "titulo": "Relatório detalhado de atestados",
        "rotulo": "Detalhado de atestados",
        "colunas": [_NAME, _UNIT, _ROLE, _TYPE, _REASON, _START, _END, _DURATION, _IN_PERIOD,
                    _CAT, _ATTACHED],
        "filtros": FILTERS, "cpf": True,
    },
    "funcionario": {
        "titulo": "Consolidado por funcionário",
        "rotulo": "Consolidado por funcionário",
        "colunas": [_NAME, _UNIT, _ROLE, _DOCUMENTS,
                    ("com_afastamento", "Com afastamento", "int", 125, 0), _DAYS, _DECLARATIONS,
                    _CATS],
        "filtros": FILTERS, "cpf": True,
    },
    "unidade": {
        "titulo": "Consolidado por unidade",
        "rotulo": "Consolidado por unidade",
        "colunas": [("unidade", "Unidade (no documento)", "text", 220, 1), _PEOPLE, _DOCUMENTS,
                    _DAYS, _DECLARATIONS, _CATS],
        "filtros": FILTERS, "cpf": False,
    },
    "cargo": {
        "titulo": "Consolidado por cargo",
        "rotulo": "Consolidado por cargo",
        "colunas": [("cargo", "Cargo (no documento)", "text", 220, 1), _PEOPLE, _DOCUMENTS,
                    _DAYS, _DECLARATIONS, _CATS],
        "filtros": FILTERS, "cpf": False,
    },
    "cats": {
        "titulo": "Relatório de CATs",
        "rotulo": "CATs",
        "colunas": [_NAME, _UNIT, _ROLE, ("atestado", "Atestado", "text", 70, 0),
                    ("inicio", "Início do atestado", "date", 92, 0),
                    ("termino", "Término do atestado", "date", 92, 0),
                    ("tipo_cat", "Tipo da CAT", "text", 100, 1),
                    ("situacao", "Situação", "text", 85, 0), ("numero", "Número", "text", 100, 1),
                    ("emissao", "Emissão", "date", 92, 0),
                    ("referencia", "Incluída pela data de", "text", 140, 0)],
        "filtros": ("unidade", "cargo", "funcionario", "tipo", "motivo", "cat"), "cpf": True,
    },
    "historico": {
        "titulo": "Histórico individual do funcionário",
        "rotulo": "Histórico individual",
        "colunas": [_START, _END, _TYPE, _REASON, _UNIT, _ROLE, _DURATION, _IN_PERIOD,
                    ("minutos", "Minutos", "minutes", 100, 0), _CAT, _ATTACHED],
        "filtros": FILTERS, "cpf": True,
    },
    "comparecimentos": {
        "titulo": "Declarações de comparecimento",
        "rotulo": "Declarações de comparecimento",
        "colunas": [_NAME, _UNIT, _ROLE, ("data", "Data", "date", 92, 0), _DOCUMENTS,
                    ("minutos", "Duração (minutos)", "minutes", 130, 0),
                    ("sem_duracao", "Sem duração informada", "int", 150, 0)],
        "filtros": ("unidade", "cargo", "funcionario", "motivo", "cat", "anexos"), "cpf": True,
    },
    "sem_anexos": {
        "titulo": "Documentos sem anexos",
        "rotulo": "Documentos sem anexos",
        "colunas": [_NAME, _UNIT, _ROLE, _TYPE, _REASON, _START, _END, _IN_PERIOD, _CAT],
        "filtros": ("unidade", "cargo", "funcionario", "tipo", "motivo", "cat"), "cpf": True,
    },
}


def columns(kind):
    return REPORTS[kind]["colunas"]


def column_ids(kind):
    return [c[0] for c in columns(kind)]


def format_date(value):
    return date.fromisoformat(value).strftime("%d/%m/%Y") if value else ""


def format_value(kind, value):
    """Texto exibido na tela e no PDF."""
    if kind == "minutes":
        return NOT_INFORMED if value is None else str(value)
    if value is None or value == "":
        return "—"
    if kind == "date":
        return format_date(value)
    return str(value)
