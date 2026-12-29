"""Entrega 4: conteúdo dos arquivos Excel e PDF, com dados fictícios."""
import base64
import io
import re
import zlib
from datetime import date, datetime

import pytest
from openpyxl import load_workbook

from app.services import exportacao, gestao
from app.services.errors import RuleError
from app.services.relatorio_modelos import REPORTS, column_ids
from test_gestao_rules import base, filters, spec

META = {"periodo": "01/12/2026 a 31/12/2026", "gerado_em": "29/12/2026 10:00",
        "filtros": ["Unidade: SEÇÃO DE AÇOUGUE"], "usuario": "OPERAÇÃO FICTÍCIA"}


def pdf_text(content: bytes) -> str:
    """Texto das páginas geradas pelo ReportLab (fluxos ASCII85 + Flate)."""
    pieces = []
    for stream in re.findall(rb"stream\r?\n(.*?)endstream", content, re.S):
        try:
            data = zlib.decompress(base64.a85decode(stream.strip(), adobe=True))
        except (ValueError, zlib.error):
            continue
        for literal in re.findall(rb"\((?:\\.|[^\\()])*\)\s*Tj", data):
            text = literal[1:literal.rindex(b")")]
            text = re.sub(rb"\\([0-7]{3})", lambda m: bytes([int(m.group(1), 8)]), text)
            pieces.append(re.sub(rb"\\(.)", rb"\1", text).decode("cp1252", "replace"))
    return "\n".join(pieces)


def pages(content: bytes) -> list:
    return [(float(w), float(h)) for w, h in re.findall(
        rb"/MediaBox \[ 0 0 ([\d.]+) ([\d.]+) \]", content)]


def many(count, name="JOÃO DA CONCEIÇÃO MUITÍSSIMO LONGO DE ARAÚJO FICTÍCIO"):
    people = {n: {"id": n, "nome": f"{name} {n:03d}", "ativo": 1, "unidade": "N", "cargo": "C"}
              for n in range(1, count + 1)}
    return base([spec("2026-12-01", "2026-12-02", pessoa=n, unidade="SEÇÃO DE AÇOUGUE",
                      cargo="AÇOUGUEIRO") for n in people], people=people)


def test_pdf_is_complete_paginated_and_in_portuguese():
    report = gestao.report(many(150), filters(), "detalhado")
    content = exportacao.pdf(report, META, None, None)
    text = pdf_text(content)
    sizes = pages(content)
    assert len(sizes) > 3 and all(width > height for width, height in sizes)  # paisagem
    assert text.count("Motivo") >= len(sizes)  # cabeçalho repetido em todas as páginas
    assert f"Página {len(sizes)} de {len(sizes)}" in text
    for expected in ("Relatório detalhado de atestados", "Gaúcha Alimentação Coletiva",
                     "01/12/2026 a 31/12/2026", "SEÇÃO DE AÇOUGUE", "Dias consolidados",
                     "300", "OPERAÇÃO FICTÍCIA"):
        assert expected in text, expected
    for number in (1, 77, 150):  # nenhum registro omitido
        assert re.search(rf"\b{number:03d}\b", text), number


def test_pdf_narrow_table_is_portrait_and_limit_is_explicit(monkeypatch):
    report = gestao.report(many(3), filters(), "unidade")
    narrow = exportacao.pdf(report, META, ["unidade", "dias"], None)
    assert all(width < height for width, height in pages(narrow))
    monkeypatch.setattr(exportacao, "MAX_PDF_ROWS", 2)
    detailed = gestao.report(many(3), filters(), "detalhado")
    with pytest.raises(RuleError):
        exportacao.pdf(detailed, META, None, None)


@pytest.mark.parametrize("kind", list(REPORTS))
def test_excel_of_every_report_matches_the_rows_and_types(kind):
    data = base([spec("2026-12-01", "2026-12-05"), spec("2026-12-04", "2026-12-08"),
                 spec("2026-12-09", "2026-12-09", tipo="comparecimento", minutos=0),
                 spec("2026-12-10", "2026-12-10", pessoa=2)],
                cats=[{"doc": 1, "status": "emitida", "emissao": "2026-12-02",
                       "numero": "000123"}])
    report = gestao.report(data, filters(funcionario_id=1) if kind == "historico" else filters(),
                           kind)
    book = load_workbook(io.BytesIO(exportacao.excel(report, META, None, None)))
    assert book.sheetnames == ["Resumo", "Dados"]
    sheet = book["Dados"]
    assert sheet.max_row == len(report["linhas"]) + 1
    assert sheet.max_column == len(column_ids(kind))
    titles = [c.value for c in sheet[1]]
    for row in sheet.iter_rows(min_row=2):
        for title, cell in zip(titles, row):
            if title in ("Início", "Término", "Data", "Emissão") and cell.value not in (None, "—"):
                assert isinstance(cell.value, (datetime, date)), title
                assert cell.number_format == "DD/MM/YYYY"
            if title in ("Documentos", "Dias consolidados", "Dias no período"):
                assert isinstance(cell.value, int), title
    if kind == "cats":
        number = sheet.cell(2, titles.index("Número") + 1)
        assert number.value == "000123" and number.data_type == "s"  # zeros à esquerda
    if kind == "comparecimentos":
        assert sheet.cell(2, titles.index("Duração (minutos)") + 1).value == 0
    summary = {row[0].value: row[1].value for row in book["Resumo"].iter_rows()
               if row[0].value and len(row) > 1}
    for label, value in report["resumo"]:
        assert str(summary[label]) == str(value)  # números vão como número


@pytest.mark.parametrize("name", ["=cmd|' /C calc'!A0", "+55 11", "-2+3", "@SOMA(A1)",
                                  "\t=1", "\r=1"])
def test_excel_never_writes_a_formula_from_data(name):
    people = {1: {"id": 1, "nome": name, "ativo": 1, "unidade": "N", "cargo": "C"}}
    report = gestao.report(base([spec("2026-12-01", "2026-12-01")], people=people), filters(),
                           "detalhado")
    sheet = load_workbook(io.BytesIO(exportacao.excel(report, META, None, None)))["Dados"]
    assert all(cell.data_type != "f" for row in sheet.iter_rows() for cell in row)
    assert sheet["A2"].quotePrefix


def test_column_choice_rules_and_cpf_only_by_request():
    report = gestao.report(many(2), filters(), "detalhado")
    cpfs = {1: "10000010001", 2: "10000010002"}
    header, rows = exportacao.table(report, ["termino", "funcionario"], None)[:2]
    assert len(header) == 2 and len(rows) == 2
    with_cpf = exportacao.excel(report, META, ["funcionario"], cpfs)
    sheet = load_workbook(io.BytesIO(with_cpf))["Dados"]
    assert [c.value for c in sheet[1]] == ["Funcionário", "CPF"]
    for invalid in (["cpf"], [], ["observacoes"], ["funcionario", "funcionario"]):
        with pytest.raises(RuleError):
            exportacao.excel(report, META, invalid, None)
