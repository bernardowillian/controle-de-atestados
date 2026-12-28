"""Dados exclusivamente fictícios para testes, homologação e medições."""
from __future__ import annotations

from pathlib import Path

UNITS = ("UNIDADE ALFA", "UNIDADE BETA", "UNIDADE GAMA", "UNIDADE DELTA")
ROLES = ("AUXILIAR FICTICIO", "COZINHEIRO FICTICIO", "MOTORISTA FICTICIO",
         "ADMINISTRATIVO FICTICIO", "ACOUGUEIRO FICTICIO")
HEADER = ("Nome", "CPF", "Unidade", "Cargo", "Matrícula")


def fake_cpf(number: int) -> str:
    """CPF sintético com dígitos verificadores válidos, a partir de um sequencial."""
    digits = [int(c) for c in f"{100000000 + number:09d}"]
    for size in (9, 10):
        total = sum(digits[i] * (size + 1 - i) for i in range(size))
        digits.append((total * 10 % 11) % 10)
    return "".join(map(str, digits))


def rows(count: int = 350) -> list[tuple]:
    return [(f"PESSOA FICTICIA {i:04d}", fake_cpf(i), UNITS[i % len(UNITS)],
             ROLES[i % len(ROLES)], f"F{i:05d}") for i in range(1, count + 1)]


def write_sheet(path, data, header=HEADER) -> Path:
    path = Path(path)
    if path.suffix.lower() == ".xls":
        import xlwt  # somente desenvolvimento

        book = xlwt.Workbook()
        sheet = book.add_sheet("Funcionarios")
        for line, values in enumerate((header, *data)):
            for column, value in enumerate(values):
                sheet.write(line, column, value)
        book.save(str(path))
    else:
        from openpyxl import Workbook

        book = Workbook()
        book.active.append(list(header))
        for values in data:
            book.active.append(list(values))
        book.save(path)
        book.close()
    return path
