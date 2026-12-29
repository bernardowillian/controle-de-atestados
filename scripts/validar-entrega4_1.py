"""Entrega 4.1: capturas reais da Visão Geral e dos Relatórios, em várias posições da página.

    xvfb-run -a -s "-screen 0 1366x768x24" .venv/bin/python scripts/validar-entrega4_1.py \
        telas --saida DIR
    xvfb-run -a -s "-screen 0 2560x900x24" .venv/bin/python scripts/validar-entrega4_1.py \
        multiusuario

Somente Linux/X11 e dados fictícios em diretório temporário, com HTTPS e certificados de
desenvolvimento gerados na hora. Arquivos `composicao-*` são montagens de capturas
consecutivas da mesma página (para avaliar a organização inteira): não são uma janela real.
"""
from __future__ import annotations

import argparse
import importlib.util
import subprocess
import sys
import tempfile
import time
from datetime import date, timedelta
from pathlib import Path
from uuid import uuid4

ROOT = Path(__file__).resolve().parents[1]
sys.path[:0] = [str(ROOT), str(ROOT / "scripts")]
spec = importlib.util.spec_from_file_location("val_e4", ROOT / "scripts" / "validar-entrega4.py")
e4 = importlib.util.module_from_spec(spec)
spec.loader.exec_module(e4)

SIX_WEEKS = (2026, 8)  # agosto de 2026 ocupa seis semanas começando na segunda
FIVE_WEEKS = (2026, 9)
FOUR_WEEKS = (2027, 2)  # fevereiro de 2027: quatro semanas exatas
EMPTY = (2024, 3)


def seed(api) -> dict:
    """Cenário da Entrega 4 mais nomes extensos, um mês de seis semanas e 24 faixas juntas."""
    info = e4.data_script.seed(api, crowd=24)
    create, atestado = e4.data_script.create, e4.data_script.atestado
    unit = create(api, "unidades", {
        "nome": "E4 UNIDADE REGIONAL COM NOME ADMINISTRATIVO MUITO EXTENSO DO INTERIOR"})
    role = create(api, "cargos", {"nome": "E4 ASSISTENTE DE ALIMENTACAO COLETIVA"})
    year, month = SIX_WEEKS
    for index in range(22):
        person = create(api, "funcionarios", {
            "nome": f"E4 COLABORADORA COM SOBRENOMES BASTANTE LONGOS {index + 1:02d}",
            "cpf": e4.data_script.fake_cpf(9600 + index), "unidade_id": unit, "cargo_id": role})
        atestado(api, person, date(year, month, 10), date(year, month, 12 + index % 4))
        if index < 3:  # atravessa semanas e o fim do mês
            atestado(api, person, date(year, month, 27), date(year, month + 1, 3))
    return info


def capture(output: Path, width: int, height: int, window, grab) -> None:
    from app.services.relatorio_modelos import REPORTS
    from app.views import reports_v2

    names: list = []

    def shot(name):
        e4.settle(window, 0.45)
        file = output / f"{width}x{height}-{len(names) + 1:02d}-{name}.png"
        grab.grab().save(file)
        names.append(file.name)

    def at(view, widget=None, extra=0):
        """Rola a página até o início do widget (ou o topo)."""
        page = getattr(view, "page_view", None) or view.page
        e4.settle(window, 0.2)
        if widget is None:
            page.move_to(0)
        else:
            page.move_to(widget.winfo_rooty() - page.body.winfo_rooty() - 10 + extra)

    def bottom(view):
        page = getattr(view, "page_view", None) or view.page
        e4.settle(window, 0.2)
        page.move_to(page.body.winfo_reqheight())

    def composite(view, name):
        """Monta a página inteira a partir de recortes consecutivos da área rolável."""
        from PIL import Image

        page = getattr(view, "page_view", None) or view.page
        at(view)
        e4.settle(window, 0.5)
        canvas = page.canvas
        x, y = canvas.winfo_rootx(), canvas.winfo_rooty()
        w, h = canvas.winfo_width(), canvas.winfo_height()
        total = max(h, page.body.winfo_reqheight())
        image = Image.new("RGB", (w, total), "#F3F6F2")
        offset = 0
        while True:
            page.move_to(offset)
            e4.settle(window, 0.35)
            real = page.offset()
            image.paste(grab.grab((x, y, x + w, y + h)), (0, real))
            if real + h >= total:
                break
            offset = real + h
        image.save(output / f"composicao-{width}x{height}-{name}.png")
        at(view)

    window.buttons["Visão geral"].invoke()
    view = window.catalog_views["Visão geral"]
    e4.pump(window, lambda: not view.loading and view.data is not None, label="painel")
    shot("visao-topo-filtros-expandidos")
    composite(view, "visao-calendario")
    view.filter_section.toggle_button.invoke()
    shot("filtros-recolhidos")
    view.filter_section.toggle_button.invoke()
    at(view, view.group_sections["atual"])
    shot("indicadores")
    at(view, view.group_sections["pendencias"])
    shot("pendencias-e-abas")
    at(view, view.tabs)
    shot("calendario-parte-superior")
    bottom(view)
    shot("calendario-parte-inferior")
    view.tiles["sem_anexos"].event_generate("<Button-1>")
    e4.pump(window, lambda: view.detail_dialog is not None, label="detalhe")
    shot("indicador-clicado")
    view.detail_dialog.destroy()

    calendar = view.calendar

    def month(value, name, positions=("topo",)):
        calendar.year, calendar.month = value
        calendar._changed()
        e4.pump(window, lambda: calendar.data is not None, label="mês")
        for position in positions:
            at(view, view.tabs) if position == "topo" else bottom(view)
            shot(f"{name}-{position}")

    month(SIX_WEEKS, "calendario-6-semanas-muitos-registros", ("topo", "fim"))
    composite(view, "calendario-6-semanas")
    month(FIVE_WEEKS, "calendario-5-semanas")
    month(FOUR_WEEKS, "calendario-4-semanas")
    month(EMPTY, "calendario-vazio")
    calendar.today_button.invoke()
    e4.pump(window, lambda: bool(calendar.records), label="mês atual")
    calendar.list_day(calendar.today.day)
    shot("detalhes-do-dia")
    calendar.dialog.destroy()

    def capture_details():
        dialog = e4._toplevel(window, "Detalhes do registro")
        if dialog is None or not dialog.winfo_viewable():
            window.after(200, capture_details)
            return
        window.after(400, lambda: (grab.grab().save(output / f"{width}x{height}-registro.png"),
                                   dialog.destroy()))

    window.after(200, capture_details)
    calendar.show_record_details(next(iter(calendar.records)))

    for key in ("afastados", "retornos", "cats", "anexos"):
        view.tab_buttons[key].invoke()
        e4.settle(window, 0.3)
        at(view, view.tabs)
        shot("aba-" + key)
    view.tab_buttons["graficos"].invoke()
    e4.settle(window, 0.6)
    at(view, view.tabs)
    shot("graficos")
    at(view, view.charts.units)
    shot("graficos-ultimo-painel")
    bottom(view)
    shot("graficos-fim-da-pagina")
    composite(view, "graficos")
    view.charts.show_values()
    shot("graficos-valores")
    view.charts.dialog.destroy()
    view.tab_buttons["calendario"].invoke()
    at(view)
    window.toggle_sidebar()
    shot("menu-recolhido")
    at(view, view.tabs)
    shot("menu-recolhido-calendario")
    window.toggle_sidebar()
    window.set_fullscreen(True)
    at(view)
    shot("tela-cheia")
    window.set_fullscreen(False)

    # -- relatórios ----------------------------------------------------------
    window.buttons["Relatórios"].invoke()
    reports = window.catalog_views["Relatórios"]
    e4.pump(window, lambda: reports._options_loaded, label="opções")
    shot("rel-configuracao-inicial")
    reports.advanced.toggle_button.invoke()
    at(reports, reports.advanced)
    shot("rel-avancados-expandidos")
    reports.extra["cat"].set("Pendente")
    reports.extra["anexos"].set("Sem anexos")
    reports.filters_changed()
    reports.advanced.toggle_button.invoke()
    at(reports, reports.advanced, -200)
    shot("rel-avancados-ativos-recolhidos")
    reports.filters.restore_button.invoke()

    def generate(label):
        reports.generate_button.invoke()
        e4.pump(window, lambda: not reports.generating, label=label)
        e4.settle(window, 0.3)

    info_start = date.today().replace(day=1) - timedelta(days=45)
    for index, (kind, model) in enumerate(REPORTS.items(), 1):
        reports.kind_combo.set(model["rotulo"])
        reports.choose()
        if kind == "historico":
            people = window.api.list_records("funcionarios")["itens"]
            reports.filters._set_employee(next(p for p in people if "DELTA" in p["nome"]))
        else:
            reports.filters._set_employee(None)
        reports.filters.set_period(info_start, date.today() + timedelta(days=30))
        reports.filters_changed()
        generate(kind)
        at(reports, reports.summary_section)
        shot(f"rel{index}-{kind}")
        if kind == "detalhado":
            composite(reports, "relatorio-detalhado")
            at(reports, reports.results_section)
            shot("rel-tabela")
            bottom(reports)
            shot("rel-criterios-recolhidos")
            reports.criteria.toggle_button.invoke()
            bottom(reports)
            shot("rel-criterios-expandidos")
            reports.criteria.toggle_button.invoke()
    reports.kind_combo.set(REPORTS["detalhado"]["rotulo"])
    reports.choose()
    reports.filters._set_employee(None)
    reports.filters_changed()
    previous_page = reports_v2.PAGE
    reports_v2.PAGE = 10
    generate("paginado")
    reports.next_button.invoke()
    at(reports, reports.results_section, 150)
    shot("rel-paginacao")
    reports_v2.PAGE = previous_page
    reports.render()
    reports.config_section.toggle_button.invoke()
    at(reports)
    shot("rel-configuracao-recolhida")
    reports.table_view.open_columns()
    shot("rel-colunas")
    reports.table_view.columns_dialog.destroy()
    reports.export_button.invoke()
    shot("rel-exportacao")
    dialog = reports.export_dialog
    for extension in ("xlsx", "pdf"):
        target = output / f"amostra-detalhado.{extension}"
        dialog.ask_path = lambda *_args, value=target: str(value)
        dialog.format.set(extension)
        dialog.export_button.invoke()
        e4.pump(window, lambda: not dialog.busy, label="exportação")
    shot("rel-exportado")
    dialog.destroy()
    reports.config_section.toggle_button.invoke()
    reports.filters.previous_button.invoke()
    at(reports)
    shot("rel-desatualizado")
    reports.config_section.toggle_button.invoke()
    shot("rel-desatualizado-recolhido")
    reports.config_section.toggle_button.invoke()
    reports.filters.set_period(date(2001, 1, 1), date(2001, 1, 31))
    reports.filters_changed()
    generate("vazio")
    at(reports, reports.summary_section)
    shot("rel-vazio")
    print(f"{len(names) + 1} capturas em {output}")


# -- dois clientes em processos separados, pela interface ------------------------------
def settle_page(client, view):
    client.pump(lambda: not view.loading and view.data is not None, "painel")
    e4.settle(client.window, 0.6)


def client_a(c):
    check = e4.check
    c.login("primeira", e4.PIN)
    panel = c.module("Visão geral")
    before = c.value(panel, "atestados")

    # 1: filtros recolhidos
    c.click(panel.filter_section.toggle_button)
    c.mark("a1")
    c.await_mark("b1")
    c.pump(lambda: c.value(panel, "atestados") == before + 1, "remoto 1")
    check(not panel.filter_section.expanded, "01 filtros seguem recolhidos e números atualizam")
    c.click(panel.filter_section.toggle_button)

    # 2: parte inferior do calendário
    panel.page.move_to(panel.page.body.winfo_reqheight())
    e4.settle(c.window, 0.6)
    offset, count = panel.page.offset(), len(panel.calendar.records)
    ends = sorted(r["termino"] for r in panel.calendar.records.values())
    c.mark("a2")
    c.await_mark("b2")
    c.pump(lambda: sorted(r["termino"] for r in panel.calendar.records.values()) != ends,
           "remoto 2")
    e4.settle(c.window, 0.6)
    check(offset > 0 and panel.page.offset() == offset and panel.tab == "calendario"
          and len(panel.calendar.records) == count,
          f"02 alteração remota preserva a posição no fim do calendário ({offset} px)")

    # 3: último gráfico
    panel.page.move_to(0)
    c.click(panel.tab_buttons["graficos"])
    e4.settle(c.window, 0.6)
    panel.page.move_to(panel.page.body.winfo_reqheight())
    e4.settle(c.window, 0.6)
    offset = panel.page.offset()
    total = panel.data["graficos"]["total_dias_periodo"]
    c.mark("a3")
    c.await_mark("b3")
    c.pump(lambda: panel.data["graficos"]["total_dias_periodo"] != total, "remoto 3")
    e4.settle(c.window, 0.8)
    check(panel.tab == "graficos" and panel.page.offset() == offset,
          f"03 último gráfico: aba e posição preservadas ({offset} px)")

    # 4: datas digitadas e não aplicadas
    panel.page.move_to(0)
    field = panel.filters.start
    field.delete(0, "end")
    field.insert(0, "01/01/2020")
    field.event_generate("<KeyRelease>", keysym="0")
    applied, before = dict(panel.applied), c.value(panel, "atestados")
    c.mark("a4")
    c.await_mark("b4")
    c.pump(lambda: c.value(panel, "atestados") == before + 1, "remoto 4")
    check(field.get() == "01/01/2020" and panel.applied == applied
          and "não aplicadas" in panel.pending.cget("text"),
          "04 datas não aplicadas continuam digitadas e sinalizadas")
    c.click(panel.filters.restore_button)
    settle_page(c, panel)

    # 5: configuração do relatório recolhida
    report = c.module("Relatórios")
    c.generate(report)
    c.click(report.config_section.toggle_button)
    c.mark("a5")
    c.await_mark("b5")
    c.pump(lambda: report.changed, "aviso de alteração", timeout=90)
    check(not report.config_section.expanded
          and "desatualizado" in report.config_section.summary.cget("text"),
          "05 configuração recolhida permanece e avisa a alteração remota")

    # 6: personalização própria
    report.table_view.set_column_visible("motivo", False)
    c.mark("a6")
    c.await_mark("b6")
    check("motivo" not in report.table_view.visible_columns()
          and "cargo" in report.table_view.visible_columns(),
          "06 cada cliente mantém a própria personalização")

    # 7: exportar depois de alteração remota
    target = c.work / "a.xlsx"
    text = c.export(report, target)
    check("Nenhum arquivo foi gravado" in text and not target.exists(),
          "07 exportação recusada após alteração remota, sem arquivo")
    c.click(report.config_section.toggle_button)
    c.generate(report)
    text = c.export(report, target)
    check(text.startswith("Arquivo salvo") and target.exists(),
          "07b depois de gerar de novo, a exportação grava")

    # 8: logout de A com B trabalhando
    c.click(c.window.logout_button)
    c.pump(lambda: not c.window.authenticated and c.window.login_view is not None, "logout")
    check(c.window.catalog_views == {} and c.window.table_prefs == {},
          "08 logout descarta telas, estados recolhidos e preferências de A")
    c.mark("a-saiu")
    c.await_mark("b-fim")


def client_b(c):
    check = e4.check
    c.login("segunda", "741852")
    api = c.window.api
    people = api.list_records("funcionarios")["itens"]
    today = date.today()

    def register(person, offset=0):
        e4.data_script.atestado(api, person["id"], today + timedelta(days=offset),
                                today + timedelta(days=offset))

    c.await_mark("a1")
    register(people[0])
    c.mark("b1")

    c.await_mark("a2")
    record = next(r for r in api.list_documents("atestados")["itens"]
                  if r["funcionario_id"] == people[0]["id"])
    full = api.document("atestados", record["id"])
    keys = ("funcionario_id", "inicio", "tipo", "motivo", "afastamento", "minutos",
            "observacoes", "medico_id", "versao")
    api.update_document("atestados", record["id"],
                        {**{k: full[k] for k in keys}, "cids": [],
                         "afastamento": bool(full["afastamento"]), "observacoes": full["observacoes"] or "",
                         "termino": (today + timedelta(days=1)).isoformat()},
                        idempotency_key=uuid4().hex)
    c.mark("b2")

    c.await_mark("a3")
    register(people[1], -3)
    c.mark("b3")

    c.await_mark("a4")
    register(people[2], -6)
    c.mark("b4")

    c.await_mark("a5")
    register(people[0], -9)
    c.mark("b5")

    c.await_mark("a6")
    report = c.module("Relatórios")
    c.generate(report)
    report.table_view.set_column_visible("cargo", False)
    check("motivo" in report.table_view.visible_columns(),
          "06b a coluna ocultada por A continua visível em B")
    c.mark("b6")

    c.await_mark("a-saiu")
    c.generate(report)
    panel = c.module("Visão geral")
    check(c.window.authenticated and c.value(panel, "atestados") >= 1,
          "08b B continua consultando depois do logout de A")
    c.mark("b-fim")


def client(arguments) -> int:
    work = Path(arguments.trabalho)
    window = None
    try:
        value = e4.Client(work, arguments.porta, work / "certs" / "ca.pem", arguments.papel)
        window = value.window
        (client_a if arguments.papel == "a" else client_b)(value)
        return 0
    except Exception:
        import traceback

        traceback.print_exc()
        return 1
    finally:
        if window is not None and not window._closing:
            window.destroy()


def multiuser(arguments) -> int:
    from synthetic_data import fake_cpf

    with tempfile.TemporaryDirectory() as work:
        work = Path(work)
        certificates = e4.generate_dev_certificates(work / "certs")
        settings = e4.Settings(database_path=work / "dados" / "controle.db",
                               log_level="CRITICAL").validated()
        e4.create_first_account(settings, "Primeira Ficticia", "primeira", e4.PIN)
        with __import__("socket").socket() as probe:
            probe.bind(("127.0.0.1", 0))
            port = probe.getsockname()[1]
        server = e4.base.start_server(work, certificates, port)
        clients = []
        try:
            url = f"https://127.0.0.1:{port}"
            with e4.ApiClient(e4.client_config(url, certificates["ca"])) as api:
                api.login("primeira", e4.PIN)
                api.create_user("Segunda Ficticia", "segunda", "741852", e4.PIN)
                unit = e4.data_script.create(api, "unidades", {"nome": "Unidade Alfa"})
                role = e4.data_script.create(api, "cargos", {"nome": "Auxiliar"})
                for number in range(1, 25):
                    person = e4.data_script.create(api, "funcionarios", {
                        "nome": f"Pessoa Ficticia {number:02d}", "cpf": fake_cpf(number),
                        "unidade_id": unit, "cargo_id": role})
                    if number > 3:  # muitas faixas: a página fica bem mais alta que a janela
                        e4.data_script.atestado(api, person, date.today(), date.today())
            clients = [subprocess.Popen(
                [sys.executable, str(Path(__file__).resolve()), "cliente", "--papel", role_,
                 "--trabalho", str(work), "--porta", str(port)], cwd=ROOT) for role_ in "ab"]
            deadline = time.monotonic() + 420
            while any(p.poll() is None for p in clients) and time.monotonic() < deadline:
                if any(p.poll() not in (None, 0) for p in clients):
                    break
                time.sleep(0.1)
            codes = [p.poll() for p in clients]
            e4.check(codes == [0, 0], f"clientes encerrados sem erro: {codes}")
        finally:
            for process in clients:
                if process.poll() is None:
                    process.kill()  # somente processos iniciados por este script
            server.terminate()
            server.wait(15)
    print("Validação multiusuário 4.1 concluída.")
    return 0


def screens(arguments) -> int:
    from PIL import ImageGrab
    from tkinter import Tk

    output = Path(arguments.saida)
    output.mkdir(parents=True, exist_ok=True)
    screen = Tk()
    width, height = screen.winfo_screenwidth(), screen.winfo_screenheight()
    screen.destroy()
    with tempfile.TemporaryDirectory() as work:
        work = Path(work)
        certificates = e4.generate_dev_certificates(work / "certs")
        settings = e4.Settings(database_path=work / "dados" / "controle.db",
                               log_level="CRITICAL").validated()
        e4.create_first_account(settings, "Operadora Teste", "operadora teste", e4.PIN)
        server = e4.LocalUvicornServer(e4.create_app(settings), certfile=certificates["cert"],
                                       keyfile=certificates["key"]).start()
        window = None
        try:
            with e4.ApiClient(e4.client_config(server.base_url, certificates["ca"])) as api:
                api.login("operadora teste", e4.PIN)
                seed(api)
            window = e4.open_window(server.base_url, certificates["ca"], width, height)
            capture(output, width, height, window, ImageGrab)
        finally:
            if window is not None:
                window.destroy()
            server.stop()
    return 0


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    commands = parser.add_subparsers(dest="command", required=True)
    telas = commands.add_parser("telas")
    telas.add_argument("--saida", required=True)
    telas.set_defaults(run=screens)
    commands.add_parser("multiusuario").set_defaults(run=multiuser)
    one = commands.add_parser("cliente", help="uso interno")
    one.add_argument("--papel", choices="ab", required=True)
    one.add_argument("--trabalho", required=True)
    one.add_argument("--porta", type=int, required=True)
    one.set_defaults(run=client)
    arguments = parser.parse_args()
    return arguments.run(arguments)


if __name__ == "__main__":
    raise SystemExit(main())
