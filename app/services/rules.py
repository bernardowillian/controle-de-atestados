"""Regras puras de cadastro, usáveis pelo cliente sem importar a camada de banco."""
import re
from app.services.errors import RuleError
from app.services.text_rules import normalize_name


def clean_name(value):
    value = normalize_name(value)
    if not value:
        raise RuleError("Informe o nome.")
    return value


def unit_key(value):
    """Chave de equivalência de unidades: ignora espaços ao redor de separadores."""
    return re.sub(r"\s*([/\\|])\s*", r"\1", normalize_name(value))


def equivalent_unit_names(rows):
    """Grupos de unidades vigentes cujo nome difere só no espaçamento dos separadores."""
    groups = {}
    for row in rows:
        if not row.get("excluido"):
            groups.setdefault(unit_key(row["nome"]), []).append(row["nome"])
    return [sorted(names) for names in groups.values() if len(names) > 1]


def normalize_cpf(value):
    value = value.strip()
    if not re.fullmatch(r"[0-9]{11}|[0-9]{3}\.[0-9]{3}\.[0-9]{3}-[0-9]{2}", value):
        raise RuleError("Informe um CPF com 11 dígitos.", code="cpf_invalido")
    digits = re.sub(r"[^0-9]", "", value)
    if len(set(digits)) == 1:
        raise RuleError("CPF inválido: todos os dígitos são iguais.", code="cpf_invalido")
    for size in (9, 10):
        total = sum(int(digits[i]) * (size + 1 - i) for i in range(size))
        check = (total * 10 % 11) % 10
        if check != int(digits[size]):
            raise RuleError("CPF inválido: confira os dígitos.", code="cpf_invalido")
    return digits


def format_cpf(cpf):
    return f"{cpf[:3]}.{cpf[3:6]}.{cpf[6:9]}-{cpf[9:]}"


def catalog_status(row):
    return "Excluído" if row.get("excluido") else "Ativo" if row["ativo"] else "Inativo"
