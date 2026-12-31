"""Entrega 4.1: rolagem única da página, layout responsivo, seções recolhíveis e painéis.

Usa a janela real e eventos reais (roda, teclado, cliques em botões); a geometria é lida dos
widgets desenhados, não de atributos de configuração.
"""
import sys
import tkinter as tk
from datetime import date, timedelta
from tkinter import font as tkfont
from tkinter import ttk

import pytest

ctk = pytest.importorskip("customtkinter")

from app.services.relatorio_modelos import REPORTS
from app.views.filters import ALL
from app.views.page import ScrollPage
from test_catalog_ui_v2 import _person, _seed, _type, other, quiet_dialogs, window  # noqa: F401
from test_client_ui_v2 import _pump, cert_set, pytestmark, ui_backend  # noqa: F401
from test_gestao_ui import add, generate, open_overview, open_reports, pick, value

TODAY = date.today()
FIRST = TODAY.replace(day=1)
LONG_UNIT = "UNIDADE REGIONAL COM NOME ADMINISTRATIVO BASTANTE EXTENSO DO INTERIOR DO ESTADO"


@pytest.fixture
def busy(other):
    """22 pessoas afastadas na mesma semana e uma unidade de nome muito longo."""
    unit, role = _seed(other)
    long_unit = other.create_record("unidades", {"nome": LONG_UNIT}, idempotency_key="ul")["id"]
    people, records = [], []
    for number in range(1, 23):
        person = _person(other, long_unit if number % 2 else unit, role, number,
                         f"Pessoa com nome e sobrenomes bem extensos {number:02d}")
        people.append(person)
        records.append(add(other, person, FIRST.replace(day=10).isoformat(),
                           FIRST.replace(day=12).isoformat(), f"b{number}"))
    return {"unit": unit, "role": role, "people": people, "records": records}


def settle(window, times=6):
    for _ in range(times):
        window.update()


def size(window, width, height):
    window.geometry(f"{width}x{height}+0+0")
    _pump(window, lambda: abs(window.winfo_width() - width) < 4, description="tamanho")
    settle(window)


def wheel(window, widget, notches, down=True):
    for _ in range(notches):
        if sys.platform == "win32":  # no Windows a roda é <MouseWheel>; Button-4/5 são do X11
            widget.event_generate("<MouseWheel>", delta=-120 if down else 120)
        else:
            widget.event_generate("<Button-5>" if down else "<Button-4>")
    settle(window)


def walk(widget):
    yield widget
    for child in widget.winfo_children():
        if not isinstance(child, tk.Toplevel):
            yield from walk(child)


def visible_in(page, widget):
    """O widget está inteiro dentro da área visível da página."""
    top = widget.winfo_rooty()
    view = page.canvas.winfo_rooty()
    return view <= top and top + widget.winfo_height() <= view + page.canvas.winfo_height()


def assert_no_horizontal(page):
    assert page.body.winfo_width() == page.canvas.winfo_width()
    assert page.canvas.xview() == (0.0, 1.0)
    limit = page.body.winfo_rootx() + page.body.winfo_width()
    for widget in walk(page.body):
        if widget.winfo_ismapped() and widget.winfo_class() != "Treeview":
            assert widget.winfo_rootx() + widget.winfo_width() <= limit + 1, str(widget)


def calendar_bottom_is_complete(calendar):
    canvas = calendar.canvas
    box = canvas.bbox("all")
    assert canvas.yview() == (0.0, 1.0)
    assert box[3] <= canvas.winfo_height() + 1, (box, canvas.winfo_height())


# -- rolagem --------------------------------------------------------------------------
def test_page_scrolls_by_wheel_and_keyboard_and_reaches_the_last_week(window, ui_backend, busy):
    size(window, 1280, 720)
    view = open_overview(window)
    page, calendar = view.page, view.calendar
    settle(window)
    assert page.scrollable and page.scrollbar.winfo_ismapped() and page.offset() == 0
    assert_no_horizontal(page)

    wheel(window, calendar.canvas, 3)  # a roda sobre o calendário move a página
    moved = page.offset()
    assert moved > 0 and calendar.canvas.yview() == (0.0, 1.0)
    wheel(window, calendar.canvas, 3, down=False)
    assert page.offset() < moved
    wheel(window, view.tiles["atestados"], 2)  # e sobre qualquer outro widget da página
    assert page.offset() > 0

    page.move_to(0)
    calendar.canvas.event_generate("<MouseWheel>", delta=-120)  # roda no formato do Windows
    settle(window)
    assert page.offset() > 0

    page.move_to(0)
    calendar.canvas.focus_force()
    settle(window)
    calendar.canvas.event_generate("<Next>")
    settle(window)
    assert page.offset() > 0
    calendar.canvas.event_generate("<Prior>")
    settle(window)
    assert page.offset() == 0
    calendar.canvas.event_generate("<Down>")
    settle(window)
    assert page.offset() > 0

    wheel(window, calendar.canvas, 200)
    last = calendar.bars[-1][1]
    bottom = calendar.canvas.winfo_rooty() + calendar.canvas.bbox(last)[3]
    assert page.canvas.winfo_rooty() < bottom <= page.canvas.winfo_rooty() + page.canvas.winfo_height()
    calendar_bottom_is_complete(calendar)


def test_tab_key_brings_the_focused_control_into_view(window, ui_backend, busy):
    size(window, 1280, 720)
    view = open_overview(window)
    button = view.tab_buttons["graficos"]
    assert not visible_in(view.page, button)
    button.focus_force()
    settle(window)
    button.event_generate("<KeyRelease-Tab>")
    settle(window)
    assert visible_in(view.page, button)


def test_tables_scroll_first_and_then_hand_the_wheel_to_the_page(window, ui_backend, busy):
    size(window, 1280, 720)
    view = open_overview(window)
    view.tab_buttons["afastados"].invoke()
    view.tables["anexos"]  # lista com 22 linhas e altura para 12
    view.tab_buttons["anexos"].invoke()
    settle(window)
    page, tree = view.page, view.tables["anexos"].tree
    page.reveal(tree)
    settle(window)
    start = page.offset()
    assert tree.yview()[0] == 0 and tree.yview()[1] < 1
    wheel(window, tree, 1)
    assert tree.yview()[0] > 0 and page.offset() == start
    bar = next(w for w in walk(view.tables["anexos"])
               if isinstance(w, ttk.Scrollbar) and str(w.cget("orient")) == "vertical")
    before = tree.yview()[0]
    wheel(window, bar, 1)  # sobre a barra da tabela, quem rola é a tabela
    assert tree.yview()[0] > before and page.offset() == start
    tree.yview_moveto(0)
    wheel(window, tree, 1, down=False)  # tabela no topo: a página sobe
    assert page.offset() < start


def test_no_inner_scrolling_in_calendar_or_charts(window, ui_backend, busy):
    view = open_overview(window)
    calendar_widgets = list(walk(view.calendar))
    view.tab_buttons["graficos"].invoke()
    settle(window)
    for widget in calendar_widgets + list(walk(view.charts)):
        assert not isinstance(widget, (ttk.Scrollbar, tk.Scrollbar)), str(widget)
    canvases = [view.calendar.canvas, *(card.canvas for card in view.charts.cards)]
    for canvas in canvases:
        assert str(canvas.cget("yscrollcommand")) == ""
        assert str(canvas.cget("xscrollcommand")) == ""
        assert str(canvas.cget("scrollregion")) == ""
    for card in view.charts.cards:
        assert card.canvas.bbox("all")[3] <= card.canvas.winfo_height() + 1


def test_scroll_bindings_exist_only_inside_the_page(window, ui_backend, busy):
    overview = open_overview(window)
    tag = overview.page._tag
    assert tag in overview.calendar.canvas.bindtags()
    assert all(not item.startswith("PageScroll") for item in window.bindtags())
    for sequence in ("<Button-5>", "<MouseWheel>"):
        assert not window.bind_all(sequence)
    window.buttons["Funcionários"].invoke()
    employees = window.catalog_views["Funcionários"]
    _pump(window, lambda: not employees.loading, description="funcionários")
    for widget in walk(employees):
        assert all(not item.startswith("PageScroll") for item in widget.bindtags())
    window.logout_button.invoke()
    _pump(window, lambda: not window.authenticated, description="logout")
    assert window.bind_class(tag) in ((), "")


# -- calendário -------------------------------------------------------------------------
def month(window, view, year, number):
    calendar = view.calendar
    calendar.year, calendar.month = year, number
    calendar._changed()
    _pump(window, lambda: calendar.data is not None and calendar.data["mes"] == number,
          description="mês")
    settle(window)


def test_calendar_shows_every_week_and_every_bar(window, ui_backend, busy, other):
    view = open_overview(window)
    calendar = view.calendar
    assert len(calendar.records) == 22 and len(calendar.bars) == 22
    assert sorted(b[0] for b in calendar.bars) == sorted(busy["records"])
    tall = max(height for _top, height in calendar.week_tops)
    assert tall >= 22 * 27  # a semana cresce com as faixas
    for _record, rect, label in calendar.bars:
        x0, y0, x1, y1 = calendar.canvas.bbox(rect)
        assert y1 <= calendar.canvas.winfo_height()
        left, _top, right, _bottom = calendar.canvas.bbox(label)
        assert left >= x0 - 1 and right <= x1 + 1  # reticências mantêm o nome na faixa
        assert calendar.canvas.itemcget(label, "text")
    calendar_bottom_is_complete(calendar)
    with_bars = calendar.canvas.winfo_height()

    heights = {}
    for year, number, weeks in ((2027, 2, 4), (2026, 9, 5), (2026, 8, 6)):
        month(window, view, year, number)
        assert len(calendar.week_tops) == weeks and not calendar.records
        assert all(height >= 96 for _top, height in calendar.week_tops)
        calendar_bottom_is_complete(calendar)
        heights[weeks] = calendar.canvas.winfo_height()
    assert heights[4] < heights[5] < heights[6] < with_bars
    calendar.today_button.invoke()
    _pump(window, lambda: bool(calendar.records), description="mês atual")
    settle(window)
    assert calendar.canvas.winfo_height() == with_bars


def test_bars_keep_working_after_scrolling_and_width_changes(window, ui_backend, busy,
                                                             monkeypatch):
    view = open_overview(window)
    calendar = view.calendar
    chosen = []
    monkeypatch.setattr(calendar, "show_record_details", chosen.append)
    size(window, 1280, 720)
    narrow = calendar.canvas.winfo_width()
    record, rect, _label = calendar.bars[-1]
    view.page.move_to(10 ** 6)
    settle(window)
    x0, y0, x1, y1 = calendar.canvas.coords(rect)[:4]
    calendar.canvas.event_generate("<Button-1>", x=int(x0 + 4), y=int((y0 + y1) / 2))
    assert chosen == [record]
    window.toggle_sidebar()
    settle(window)
    assert calendar.canvas.winfo_width() > narrow
    calendar_bottom_is_complete(calendar)
    assert_no_horizontal(view.page)
    window.toggle_sidebar()


def test_position_survives_refresh_and_remote_change(window, ui_backend, busy, other):
    size(window, 1280, 720)
    view = open_overview(window)
    view.page.move_to(10 ** 6)
    settle(window)
    offset, height = view.page.offset(), view.calendar.canvas.winfo_height()
    view.filter_section.set_expanded(True)
    view.refresh()
    _pump(window, lambda: not view.loading, description="atualização")
    settle(window)
    assert view.page.offset() == offset
    add(other, busy["people"][0], FIRST.replace(day=20).isoformat(),
        FIRST.replace(day=20).isoformat(), "novo")
    window._check_revision()
    _pump(window, lambda: len(view.calendar.records) == 23 and not view.loading,
          description="registro remoto")
    settle(window)
    assert view.page.offset() == offset and view.tab == "calendario"
    assert view.calendar.canvas.winfo_height() >= height


# -- filtros e indicadores -------------------------------------------------------------
def count_calls(monkeypatch, api):
    calls = []
    for name in ("overview", "calendar", "management_options", "report", "indicator_detail"):
        real = getattr(api, name)

        def counted(*args, _real=real, _name=name, **kwargs):
            calls.append(_name)
            return _real(*args, **kwargs)

        monkeypatch.setattr(api, name, counted)
    return calls


def test_collapsing_filters_keeps_values_and_never_queries(window, ui_backend, busy,
                                                           monkeypatch):
    view = open_overview(window)
    section, filters = view.filter_section, view.filters
    calls = count_calls(monkeypatch, window.api)
    filters.start.focus_force()
    _type(filters.start, "01/01/2020")
    filters.start.event_generate("<KeyRelease>", keysym="0")
    settle(window)
    assert "não aplicadas" in view.pending.cget("text")
    section.toggle_button.invoke()
    settle(window)
    assert not section.body.winfo_ismapped() and section.summary.winfo_ismapped()
    summary = section.summary.cget("text")
    assert f"{FIRST:%d/%m/%Y}" in summary and "ainda não aplicadas" in summary
    assert "01/01/2020" in summary
    view.tab_buttons["graficos"].invoke()
    size(window, 1280, 720)
    section.toggle_button.invoke()
    settle(window)
    assert filters.start.get() == "01/01/2020" and section.body.winfo_ismapped()
    assert calls == []


def test_collapsed_summary_names_active_filters_through_updates(window, ui_backend, busy, other):
    view = open_overview(window)
    pick(window, view, view.filters, busy["people"][1])
    _pump(window, lambda: not view.loading and value(view, "atestados") == "1",
          description="funcionário")
    view.filter_section.toggle_button.invoke()
    add(other, busy["people"][1], FIRST.replace(day=2).isoformat(),
        FIRST.replace(day=2).isoformat(), "remoto")
    window._check_revision()
    _pump(window, lambda: value(view, "atestados") == "2", description="remoto")
    assert not view.filter_section.expanded
    assert "Pessoa com nome e sobrenomes bem extensos 02".upper() in \
        view.filter_section.summary.cget("text").upper()


def test_indicators_and_tabs_reflow_without_breaking_words(window, ui_backend, busy):
    view = open_overview(window)
    columns = {}
    for width in (1024, 1600, 1280):
        size(window, width, 720)
        assert_no_horizontal(view.page)
        columns[width] = view.groups["periodo"].columns
        for tile in view.tiles.values():
            caption = tile.winfo_children()[-1]
            font = tkfont.Font(root=window, font=caption.cget("font"))
            longest = max(caption.cget("text").split(), key=font.measure)
            assert font.measure(longest) <= caption.winfo_width(), (width, longest)
        buttons = list(view.tab_buttons.values())
        for first in buttons:
            assert first.winfo_ismapped()
            for second in buttons:
                if first is not second and first.winfo_y() == second.winfo_y():
                    assert not (first.winfo_x() < second.winfo_x()
                                < first.winfo_x() + first.winfo_width())
    assert columns[1024] < columns[1600] == 5
    size(window, 1280, 720)
    assert {g.title_label.cget("text") for g in view.group_sections.values()} == \
        {"Situação atual", "Resumo do período", "Pendências operacionais"}


# -- gráficos ---------------------------------------------------------------------------
def test_charts_have_own_panels_reflow_and_keep_values(window, ui_backend, busy):
    view = open_overview(window)
    view.tab_buttons["graficos"].invoke()
    charts = view.charts
    size(window, 1600, 900)
    assert charts.evolution.columns == 2
    assert charts.documents.winfo_rooty() == charts.days.winfo_rooty()
    size(window, 1280, 720)
    assert charts.evolution.columns == 1
    assert charts.days.winfo_rooty() > charts.documents.winfo_rooty() + 100
    assert charts.units.winfo_rooty() > charts.days.winfo_rooty()
    assert_no_horizontal(view.page)

    canvas = charts.documents.canvas
    texts = [canvas.itemcget(i, "text") for i in canvas.find_all() if canvas.type(i) == "text"]
    assert sum(t.endswith(f"/{TODAY:%y}") or "/" in t for t in texts) >= 6  # meses no eixo
    assert texts.count("22") == 1  # valor do mês sobre a coluna
    assert any(": 0 atestado(s)" in tip for tip in charts.documents.hits.values())

    units = charts.units.canvas
    names = [units.itemcget(i, "text") for i in units.find_all() if units.type(i) == "text"]
    assert LONG_UNIT in names and "UNIDADE ALFA" in names  # nomes inteiros, nenhuma omitida

    charts.values_button.invoke()
    assert len(charts.dialog.table.get_children()) == len(view.data["graficos"]["evolucao"]) + 2
    charts.dialog.destroy()


def test_tooltip_is_discarded_on_scroll_and_tab_change(window, ui_backend, busy):
    size(window, 1280, 720)
    view = open_overview(window)
    view.tab_buttons["graficos"].invoke()
    settle(window)
    charts = view.charts
    canvas = charts.units.canvas
    view.page.move_to(10 ** 6)
    settle(window)

    def hover():
        area = next(iter(charts.units.hits))
        x0, y0, x1, y1 = canvas.bbox(area)
        canvas.event_generate("<Motion>", x=int((x0 + x1) / 2), y=int((y0 + y1) / 2))
        assert charts._tip is not None

    hover()
    wheel(window, canvas, 1, down=False)
    assert charts._tip is None
    hover()
    view.tab_buttons["calendario"].invoke()
    assert charts._tip is None


# -- relatórios -------------------------------------------------------------------------
def test_report_sections_collapse_without_losing_anything(window, ui_backend, busy, monkeypatch):
    size(window, 1280, 720)
    view = open_reports(window)
    settle(window)
    config, advanced = view.config_section, view.advanced
    assert not advanced.expanded and not advanced.body.winfo_ismapped()
    assert str(config.toggle_button.cget("state")) == "disabled"
    for section in (view.summary_section, view.results_section, view.criteria):
        assert not section.winfo_ismapped()

    advanced.toggle_button.invoke()
    view.extra["anexos"].set("Sem anexos")
    view.filters_changed()
    advanced.toggle_button.invoke()
    settle(window)
    assert "(1 ativo)" in advanced.title_label.cget("text")
    assert "Anexos: Sem anexos" in advanced.subtitle.cget("text")
    assert view.extra["anexos"].get() == "Sem anexos"
    # gerar e limpar vêm depois dos filtros; exportar fica junto dos resultados
    assert view.generate_button.winfo_rooty() > advanced.winfo_rooty()
    assert view.filters.restore_button.winfo_rooty() == view.generate_button.winfo_rooty()

    generate(window, view)
    settle(window)
    assert config.expanded  # nunca recolhe sozinho
    assert view.export_button.master is view.results_section.tools
    assert view.columns_button.master is view.results_section.tools
    calls = count_calls(monkeypatch, window.api)
    config.toggle_button.invoke()
    settle(window)
    text = config.summary.cget("text")
    assert "Relatório detalhado" in text and "Anexos: Sem anexos" in text
    assert "Resultado atualizado" in text and not view.generate_button.winfo_ismapped()
    view.criteria.toggle_button.invoke()
    view.criteria.toggle_button.invoke()
    config.toggle_button.invoke()
    assert view.extra["anexos"].get() == "Sem anexos" and calls == []

    view.filters.previous_button.invoke()
    config.toggle_button.invoke()
    assert "desatualizado" in config.summary.cget("text")
    assert "ainda não aplicados" in config.summary.cget("text")
    assert "DESATUALIZADO" in view.status.cget("text") and view.status.winfo_ismapped()
    assert str(view.export_button.cget("state")) == "disabled"


def test_every_report_has_metrics_table_and_criteria(window, ui_backend, busy):
    size(window, 1280, 720)
    view = open_reports(window)
    for kind, model in REPORTS.items():
        view.kind_combo.set(model["rotulo"])
        view.choose()
        assert not view.results_section.winfo_ismapped() and view.config_section.expanded
        if kind == "historico":
            pick(window, view, view.filters, busy["people"][0])
        generate(window, view)
        settle(window)
        result = view.result
        assert view.summary.pairs == [(a, str(b)) for a, b in result["resumo"]], kind
        assert len(view.summary.items) == len(result["resumo"])
        for note in result["notas"]:
            assert note in view.notes.cget("text")
        assert not view.criteria.expanded
        assert bool(view.caution.winfo_manager()) == any(
            "não são aditivos" in n or "não os some" in n for n in result["notas"])
        assert int(str(view.table_view.tree.cget("height"))) >= 6
        assert view.table_view.columns_button is None
        assert_no_horizontal(view.page_view)


def test_results_table_is_comfortable_and_reachable(window, ui_backend, busy):
    size(window, 1280, 720)
    view = open_reports(window)
    generate(window, view)
    settle(window)
    tree = view.table_view.tree
    assert int(str(tree.cget("height"))) == 15 and tree.winfo_height() >= 15 * 28
    wheel(window, view.summary, 200)
    assert visible_in(view.page_view, view.next_button)
    view.columns_button.invoke()
    assert view.table_view.columns_dialog.winfo_exists()
    view.table_view.columns_dialog.destroy()


def test_logout_resets_collapsed_state(window, ui_backend, busy):
    view = open_overview(window)
    view.filter_section.toggle_button.invoke()
    window.logout_button.invoke()
    _pump(window, lambda: not window.authenticated and window.login_view is not None,
          description="logout")
    assert window.catalog_views == {}
    window.login_view.user_field.insert(0, "operadora teste")
    window.login_view.password_field.insert(0, "083619")
    window.login_view.submit()
    _pump(window, lambda: window.authenticated and window.users_view is not None,
          description="novo login")
    again = open_overview(window)
    assert again is not view and again.filter_section.expanded
    assert again.filters.combos["unidade"].get() == ALL


def test_cached_text_width_matches_tk():
    import tkinter as tk
    from tkinter import font as tkfont

    from app.views.page import measurer

    root = tk.Tk()
    try:
        font = ("DejaVu Sans", -12)
        real, fast = tkfont.Font(root=root, font=font).measure, measurer(root, font)
        for text in ("Maria Aparecida da Conceição…", "‹ ◇ AVATAR Wanderley To ›", "WA.T,Y 00123"):
            assert fast(text) == real(text)
    finally:
        root.destroy()
