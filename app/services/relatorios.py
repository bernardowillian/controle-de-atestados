"""Consultas por período e exportações locais, sem observações clínicas."""
from collections import defaultdict
from datetime import date
from pathlib import Path
from app.database.connection import connect
from app.services.atestados import list_records, TIPOS, MOTIVOS, format_date
from app.services.cats import list_cats, TIPOS_CAT, STATUS_CAT, MOTIVOS_CAT
from app.services.cadastros import format_cpf
from app.services.text_rules import search_key
from app.services.dates import count_days

def report(path, start, end, query="", unit="", role="", kind="", reason="", cat_status=""):
    if type(start) is not date or type(end) is not date or end < start:
        raise ValueError("Informe um período válido.")
    if cat_status not in ("", "pendente", "emitida", "sem_registro", "nao_aplicavel"):
        raise ValueError("Situação de CAT inválida.")
    by_record = defaultdict(list)
    for cat in list_cats(path):
        by_record[cat["atestado_id"]].append(cat)
    rows = []
    intervals = defaultdict(list)
    q = search_key(query)
    for item in list_records(path):
        a,b = date.fromisoformat(item["inicio"]), date.fromisoformat(item["termino"])
        if a > end or b < start:
            continue
        if q and q not in search_key(item["nome"]+" "+item["cpf"]+" "+format_cpf(item["cpf"])):
            continue
        if ((unit and search_key(item["unidade_historica"]) != search_key(unit))
                or (role and search_key(item["cargo_historico"]) != search_key(role))
                or (kind and item["tipo"] != kind) or (reason and item["motivo"] != reason)):
            continue
        cats = by_record[item["id"]]
        states = {c["status"] for c in cats} or ({"sem_registro"} if item["motivo"] in MOTIVOS_CAT else {"nao_aplicavel"})
        if cat_status and cat_status not in states:
            continue
        item["dias_periodo"] = 0
        if item["afastamento"]:
            clipped = (max(start,a), min(end,b))
            intervals[item["funcionario_id"]].append(clipped)
            item["dias_periodo"] = count_days(*clipped)
        item["cat_resumo"] = "; ".join(f'{TIPOS_CAT[c["tipo"]]} - {STATUS_CAT[c["status"]]}' +
                                      (f' ({c["numero"]})' if c["numero"] else "") for c in cats) or (
            "Sem registro" if item["motivo"] in MOTIVOS_CAT else "Não se aplica")
        item["cats"] = cats
        rows.append(item)
    total = 0
    for group in intervals.values():
        ordered = sorted(group)
        a,b = ordered[0]
        for x,y in ordered[1:]:
            if x <= b:
                b = max(b,y)
            else:
                total += count_days(a,b)
                a,b = x,y
        total += count_days(a,b)
    return {"rows":rows,"start":start,"end":end,"documentos":len(rows),
            "funcionarios":len({r["funcionario_id"] for r in rows}),"dias":total,
            "cats_pendentes":sum(c["status"]=="pendente" for r in rows for c in r["cats"]),
            "cats_emitidas":sum(c["status"]=="emitida" for r in rows for c in r["cats"])}

def table_data(data, include_cpf=False):
    headers = ["Funcionário", "Unidade", "Cargo", "Início", "Término", "Dias no período",
               "Tipo", "Motivo", "CAT"]
    if include_cpf:
        headers.insert(1,"CPF")
    values = []
    for r in data["rows"]:
        row = [r["nome"], r["unidade_historica"], r["cargo_historico"], format_date(r["inicio"]),
               format_date(r["termino"]), r["dias_periodo"], TIPOS[r["tipo"]],
               MOTIVOS[r["motivo"]],r["cat_resumo"]]
        if include_cpf:
            row.insert(1,format_cpf(r["cpf"]))
        values.append(row)
    return headers, values

def summary_lines(data):
    return [
        f'Período: {data["start"]:%d/%m/%Y} a {data["end"]:%d/%m/%Y}',
        f'Documentos: {data["documentos"]} | Funcionários distintos: {data["funcionarios"]}',
        f'Dias de afastamento distintos por funcionário: {data["dias"]}',
        f'CATs vinculadas: {data["cats_pendentes"]} pendente(s), {data["cats_emitidas"]} emitida(s)',
        "Dias por linha são recortados ao período; o total consolidado elimina sobreposições.",
        "CATs são vinculadas aos documentos filtrados, independentemente da data de emissão.",
        "AMBIENTE DE DESENVOLVIMENTO - SOMENTE DADOS FICTÍCIOS",
    ]

def export_excel(data, destination, include_cpf=False):
    from openpyxl import Workbook
    from openpyxl.styles import Font, PatternFill, Alignment
    from openpyxl.utils import get_column_letter
    wb = Workbook()
    ws = wb.active
    ws.title = "Atestados"
    headers, values = table_data(data,include_cpf)
    ws.append(headers)
    for row in values:
        ws.append(row)
        # Treat all user-provided strings as text, not Excel formulas.
        for cell in ws[ws.max_row]:
            if isinstance(cell.value,str):
                cell.data_type = "s"
            cell.alignment = Alignment(vertical="top", wrap_text=True)
    for cell in ws[1]:
        cell.fill = PatternFill("solid",fgColor="08752E")
        cell.font = Font(color="FFFFFF",bold=True)
        cell.alignment = Alignment(wrap_text=True,vertical="center")
    ws.row_dimensions[1].height = 30
    ws.freeze_panes = "B2"
    ws.auto_filter.ref = ws.dimensions
    for i,h in enumerate(headers,1):
        ws.column_dimensions[get_column_letter(i)].width = 34 if h in ("Funcionário","CAT","Motivo","Tipo") else 19
    summary = wb.create_sheet("Resumo",0)
    summary.column_dimensions["A"].width = 110
    summary.append(["Gaúcha - Controle de Atestados"])
    summary["A1"].font = Font(bold=True,color="08752E",size=15)
    for line in summary_lines(data):
        summary.append([line])
    wb.active = 0
    wb.save(Path(destination))

def export_pdf(data, destination, include_cpf=False):
    from xml.sax.saxutils import escape
    from reportlab.lib import colors
    from reportlab.lib.pagesizes import A4, landscape
    from reportlab.lib.styles import getSampleStyleSheet, ParagraphStyle
    from reportlab.platypus import SimpleDocTemplate, Paragraph, Spacer, LongTable, TableStyle
    styles = getSampleStyleSheet()
    title = ParagraphStyle("Brand",parent=styles["Title"],textColor=colors.HexColor("#08752E"),alignment=0)
    body = ParagraphStyle("BodySmall",parent=styles["Normal"],fontSize=8,leading=10,splitLongWords=True)
    head = ParagraphStyle("Head",parent=body,fontName="Helvetica-Bold",textColor=colors.white)
    def para(value,style=body):
        # Escape user text; insert break opportunities for very long tokens.
        return Paragraph(escape(str(value)),style)
    doc = SimpleDocTemplate(str(destination),pagesize=landscape(A4),leftMargin=24,rightMargin=24,topMargin=26,bottomMargin=26)
    story = [para("Gaúcha - Controle de Atestados",title)]
    story.extend(para(line) for line in summary_lines(data))
    story.append(Spacer(1,12))
    headers,values = table_data(data,include_cpf)
    if not values:
        story.append(para("Nenhum documento encontrado no período."))
    else:
        weights = [1.4,1.0,1.0,.8,.8,.55,1.15,1.25,1.35]
        if include_cpf:
            weights.insert(1,.95)
        widths = [doc.width*w/sum(weights) for w in weights]
        rows = [[para(h,head) for h in headers]]+[[para(v) for v in row] for row in values]
        table = LongTable(rows,colWidths=widths,repeatRows=1,splitByRow=1,splitInRow=1)
        table.setStyle(TableStyle([
            ("BACKGROUND",(0,0),(-1,0),colors.HexColor("#08752E")),
            ("ROWBACKGROUNDS",(0,1),(-1,-1),[colors.white,colors.HexColor("#F5F7F5")]),
            ("VALIGN",(0,0),(-1,-1),"TOP"),("GRID",(0,0),(-1,-1),.3,colors.HexColor("#E0E7E1")),
        ]))
        story.append(table)
    def footer(canvas, document):
        canvas.setFont("Helvetica",8)
        canvas.drawRightString(document.pagesize[0]-24,14,f"Página {document.page}")
    doc.build(story,onFirstPage=footer,onLaterPages=footer)
