"""Arquivos XLSX e PDF dos relatórios, montados em memória pelo servidor.

Recebe somente o resultado já filtrado do relatório: não há CID, observação clínica nem
conteúdo de anexo para incluir. CPF só entra quando pedido explicitamente.
"""
from __future__ import annotations

import io
import re
from datetime import date

from app.services.errors import RuleError
from app.services.relatorio_modelos import REPORTS, columns, format_value
from app.services.rules import format_cpf

COMPANY = "Gaúcha Alimentação Coletiva"
SYSTEM = "Controle de Atestados"
MAX_PDF_ROWS = 10000
FORMULA_PREFIXES = ("=", "+", "-", "@", "\t", "\r")
_ILLEGAL = re.compile(r"[\x00-\x08\x0b\x0c\x0e-\x1f]")


def select_columns(kind, chosen=None):
    """`chosen=None`: colunas padrão. Senão, as visíveis na tela, na ordem informada."""
    available = {c[0]: c for c in columns(kind)}
    if chosen is None:
        return list(columns(kind))
    if (not chosen or len(set(chosen)) != len(chosen)
            or any(key not in available for key in chosen)):
        raise RuleError("Selecione ao menos uma coluna válida do relatório.")
    return [available[key] for key in chosen]


def table(report, chosen=None, cpfs=None):
    """(colunas, linhas de valores). `cpfs`: funcionario_id -> CPF, só quando autorizado."""
    selected = select_columns(report["tipo"], chosen)
    rows = [[row.get(c[0]) for c in selected] for row in report["linhas"]]
    if cpfs is not None:
        if not REPORTS[report["tipo"]]["cpf"]:
            raise RuleError("Este relatório não tem CPF.")
        ids = [c[0] for c in selected]
        position = ids.index("funcionario") + 1 if "funcionario" in ids else 0
        selected.insert(position, ("cpf", "CPF", "text", 110, 0))
        for values, row in zip(rows, report["linhas"]):
            values.insert(position, format_cpf(cpfs[row["_fid"]]))
    return selected, rows


def _clean(value):
    return _ILLEGAL.sub("", value) if isinstance(value, str) else value


def excel(report, meta, chosen=None, cpfs=None) -> bytes:
    from openpyxl import Workbook
    from openpyxl.styles import Alignment, Font, PatternFill
    from openpyxl.utils import get_column_letter

    selected, rows = table(report, chosen, cpfs)
    book = Workbook()
    summary = book.active
    summary.title = "Resumo"
    data = book.create_sheet("Dados")

    def write(sheet, row, column, value, kind="text"):
        if kind == "date" and value:
            value = date.fromisoformat(value)
        elif kind == "minutes" and value is None:
            value = format_value(kind, value)
        cell = sheet.cell(row, column, _clean(value))
        if isinstance(cell.value, str):
            cell.data_type = "s"  # nunca é interpretado como fórmula
            if cell.value.startswith(FORMULA_PREFIXES):
                cell.quotePrefix = True  # continua texto mesmo se a célula for editada
        elif isinstance(cell.value, date):
            cell.number_format = "DD/MM/YYYY"
        elif isinstance(cell.value, int):
            cell.number_format = "0"
        return cell

    write(summary, 1, 1, f"{COMPANY} — {SYSTEM}").font = Font(bold=True, color="096B2A", size=14)
    write(summary, 2, 1, report["titulo"]).font = Font(bold=True, size=13)
    line = 4
    for label, value in (("Período consultado", meta["periodo"]), ("Gerado em", meta["gerado_em"]),
                         ("Gerado por", meta["usuario"])):
        write(summary, line, 1, label).font = Font(bold=True)
        write(summary, line, 2, value)
        line += 1
    write(summary, line, 1, "Filtros aplicados").font = Font(bold=True)
    for text in meta["filtros"]:
        write(summary, line, 2, text)
        line += 1
    line += 1
    write(summary, line, 1, "Totais").font = Font(bold=True)
    line += 1
    for label, value in report["resumo"]:
        write(summary, line, 1, label)
        write(summary, line, 2, int(value) if str(value).isdigit() else value)
        line += 1
    line += 1
    write(summary, line, 1, "Critérios").font = Font(bold=True)
    for note in report["notas"]:
        line += 1
        write(summary, line, 1, note).alignment = Alignment(wrap_text=True, vertical="top")
        summary.merge_cells(start_row=line, start_column=1, end_row=line, end_column=2)
        summary.row_dimensions[line].height = 15 * (1 + len(note) // 90)
    summary.column_dimensions["A"].width = 38
    summary.column_dimensions["B"].width = 62
    summary.page_setup.fitToWidth = 1

    fill = PatternFill("solid", fgColor="096B2A")
    for index, (_key, title, kind, width, _weight) in enumerate(selected, 1):
        cell = write(data, 1, index, title)
        cell.fill, cell.font = fill, Font(color="FFFFFF", bold=True)
        cell.alignment = Alignment(wrap_text=True, vertical="center")
        data.column_dimensions[get_column_letter(index)].width = max(12, min(46, width / 5.5))
    data.row_dimensions[1].height = 30
    wrap = Alignment(vertical="top", wrap_text=True)
    for number, values in enumerate(rows, 2):
        for index, value in enumerate(values, 1):
            kind = selected[index - 1][2]
            write(data, number, index, None if value == "" else value, kind).alignment = wrap
    data.freeze_panes = "B2" if len(selected) > 1 else "A2"
    data.auto_filter.ref = f"A1:{get_column_letter(len(selected))}{max(1, len(rows) + 1)}"
    data.print_title_rows = "1:1"
    data.page_setup.orientation = "landscape"
    data.page_setup.fitToWidth = 1
    data.page_setup.fitToHeight = 0
    data.sheet_properties.pageSetUpPr.fitToPage = True

    output = io.BytesIO()
    book.save(output)
    return output.getvalue()


def pdf(report, meta, chosen=None, cpfs=None) -> bytes:
    from xml.sax.saxutils import escape

    from reportlab.lib import colors
    from reportlab.lib.pagesizes import A4, landscape
    from reportlab.lib.styles import ParagraphStyle, getSampleStyleSheet
    from reportlab.pdfbase.pdfmetrics import stringWidth
    from reportlab.pdfgen import canvas as canvas_module
    from reportlab.platypus import (LongTable, Paragraph, SimpleDocTemplate, Spacer, Table,
                                    TableStyle)

    selected, rows = table(report, chosen, cpfs)
    if len(rows) > MAX_PDF_ROWS:
        raise RuleError(f"O PDF aceita até {MAX_PDF_ROWS} linhas. Use o Excel ou aplique filtros; "
                        "nada foi cortado.", code="resultado_muito_grande")
    page = landscape(A4) if sum(c[3] for c in selected) > 540 else A4
    margin = 28
    usable = page[0] - 2 * margin
    size = 7.5 if len(selected) > 8 else 8.5
    styles = getSampleStyleSheet()
    body = ParagraphStyle("corpo", parent=styles["Normal"], fontSize=size, leading=size + 2,
                          splitLongWords=True)
    number = ParagraphStyle("numero", parent=body, alignment=2)
    head = ParagraphStyle("cabecalho", parent=body, fontName="Helvetica-Bold",
                          textColor=colors.white)
    title = ParagraphStyle("titulo", parent=styles["Title"], fontSize=14, leading=18, alignment=0,
                           textColor=colors.HexColor("#096B2A"), spaceAfter=4)
    info = ParagraphStyle("info", parent=body, fontSize=8.5, leading=11)

    def para(text, style=body):
        return Paragraph(escape(_clean(str(text))), style)

    story = [para(report["titulo"], title), para(f"Período consultado: {meta['periodo']}", info),
             para("Filtros: " + " • ".join(meta["filtros"]), info),
             para(f"Gerado em {meta['gerado_em']} por {meta['usuario']}", info), Spacer(1, 8)]
    pairs = [[para(label, info), para(value, info)] for label, value in report["resumo"]]
    summary = Table(pairs, colWidths=[190, 80], hAlign="LEFT")
    summary.setStyle(TableStyle([
        ("BACKGROUND", (0, 0), (-1, -1), colors.HexColor("#F3F6F2")),
        ("GRID", (0, 0), (-1, -1), .3, colors.HexColor("#D5DED4")),
        ("VALIGN", (0, 0), (-1, -1), "TOP")]))
    story += [summary, Spacer(1, 6)]
    story += [para(note, ParagraphStyle("nota", parent=info, textColor=colors.HexColor("#556275")))
              for note in report["notas"]]
    story.append(Spacer(1, 10))

    if not rows:
        story.append(para("Nenhum registro encontrado para os filtros informados.", info))
    else:
        texts = [[format_value(c[2], v) for c, v in zip(selected, values)] for values in rows]
        # Cada coluna recebe ao menos a maior palavra do título; a sobra segue a largura da tela.
        floors = [max([stringWidth(w, "Helvetica-Bold", size) for w in c[1].split()] + [20]) + 10
                  for c in selected]
        for index, column in enumerate(selected):
            if column[2] == "date" or column[0] == "cpf":
                sample = "00/00/0000" if column[2] == "date" else "000.000.000-00"
                floors[index] = max(floors[index], stringWidth(sample, "Helvetica", size) + 10)
        weights = [c[3] for c in selected]
        spare = max(0, usable - sum(floors))
        widths = [f + spare * w / sum(weights) for f, w in zip(floors, weights)]
        if sum(widths) > usable:
            widths = [w * usable / sum(widths) for w in widths]
        cells = [[para(c[1], head) for c in selected]]
        cells += [[para(text, number if c[2] in ("int", "minutes") else body)
                   for c, text in zip(selected, values)] for values in texts]
        grid = LongTable(cells, colWidths=widths, repeatRows=1, splitByRow=1, splitInRow=1,
                         hAlign="LEFT")
        grid.setStyle(TableStyle([
            ("BACKGROUND", (0, 0), (-1, 0), colors.HexColor("#096B2A")),
            ("ROWBACKGROUNDS", (0, 1), (-1, -1), [colors.white, colors.HexColor("#EEF4EC")]),
            ("GRID", (0, 0), (-1, -1), .3, colors.HexColor("#D5DED4")),
            ("VALIGN", (0, 0), (-1, -1), "TOP"),
            ("LEFTPADDING", (0, 0), (-1, -1), 4), ("RIGHTPADDING", (0, 0), (-1, -1), 4)]))
        story.append(grid)
    story += [Spacer(1, 6), para(f"Total de linhas: {len(rows)}", info)]

    header = f"{COMPANY} — {SYSTEM}"

    class Numbered(canvas_module.Canvas):
        """Guarda as páginas para escrever "Página X de Y" ao final."""

        def __init__(self, *args, **kwargs):
            super().__init__(*args, **kwargs)
            self.pages = []

        def showPage(self):
            self.pages.append(dict(self.__dict__))
            self._startPage()

        def save(self):
            for state in self.pages:
                self.__dict__.update(state)
                self.setFont("Helvetica-Bold", 8)
                self.setFillColor(colors.HexColor("#096B2A"))
                self.drawString(margin, page[1] - 20, header)
                self.setFont("Helvetica", 8)
                self.setFillColor(colors.HexColor("#25303D"))
                self.drawRightString(page[0] - margin, page[1] - 20,
                                     f"{report['titulo']} • {meta['periodo']}")
                self.drawString(margin, 14, "Documento interno: contém dados pessoais.")
                self.drawRightString(page[0] - margin, 14,
                                     f"Página {self._pageNumber} de {len(self.pages)}")
                super().showPage()
            super().save()

    output = io.BytesIO()
    document = SimpleDocTemplate(output, pagesize=page, leftMargin=margin, rightMargin=margin,
                                 topMargin=34, bottomMargin=28, title=report["titulo"],
                                 author=COMPANY)
    document.build(story, canvasmaker=Numbered)
    return output.getvalue()
