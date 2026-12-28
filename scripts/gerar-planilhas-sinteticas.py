"""Gera amostras XLSX e XLS fictícias para homologação da importação.

Uso: .venv/bin/python scripts/gerar-planilhas-sinteticas.py --output data-v2/planilhas
"""
from __future__ import annotations

import argparse
from pathlib import Path

from synthetic_data import HEADER, fake_cpf, rows, write_sheet


def main(argv=None) -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--output", default="data-v2/planilhas")
    parser.add_argument("--quantidade", type=int, default=350)
    args = parser.parse_args(argv)
    directory = Path(args.output)
    directory.mkdir(parents=True, exist_ok=True)
    data = rows(args.quantidade)
    problems = [
        ("PESSOA FICTICIA VALIDA", fake_cpf(9001), "UNIDADE ALFA", "AUXILIAR FICTICIO", ""),
        ("PESSOA CPF INVALIDO", "00000000000", "UNIDADE ALFA", "AUXILIAR FICTICIO", ""),
        ("PESSOA REPETIDA", fake_cpf(9002), "UNIDADE ALFA", "AUXILIAR FICTICIO", ""),
        ("PESSOA REPETIDA", fake_cpf(9002), "UNIDADE ALFA", "AUXILIAR FICTICIO", ""),
        ("PESSOA CONFLITANTE A", fake_cpf(9003), "UNIDADE ALFA", "AUXILIAR FICTICIO", ""),
        ("PESSOA CONFLITANTE B", fake_cpf(9003), "UNIDADE BETA", "AUXILIAR FICTICIO", ""),
        ("", fake_cpf(9004), "UNIDADE ALFA", "AUXILIAR FICTICIO", ""),
        ("PESSOA SEM UNIDADE", fake_cpf(9005), "", "AUXILIAR FICTICIO", ""),
        ("PESSOA GRAFIA ERRADA", fake_cpf(9006), "UNIDADE ALFFA", "AUXILIAR FICTICIO", ""),
    ]
    for name, content in (("funcionarios-ficticios.xlsx", data),
                          ("funcionarios-ficticios.xls", data),
                          ("pendencias-ficticias.xlsx", problems)):
        print(write_sheet(directory / name, content, HEADER))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
