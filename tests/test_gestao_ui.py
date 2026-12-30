"""Entrega 4 na interface real: botões e controles, dados vindos da API, dois clientes."""
from datetime import date, timedelta

import pytest
from openpyxl import load_workbook

ctk = pytest.importorskip("customtkinter")

from app.views import reports_v2
from app.client.errors import ServerTimeoutError
from app.views.filters import ALL
from app.views.gestao_common import ListDialog
from test_catalog_ui_v2 import _person, _query, _seed, _type, other, quiet_dialogs, window  # noqa: F401
from test_client_ui_v2 import _pump, cert_set, pytestmark, ui_backend  # noqa: F401

TODAY = date.today()


def day(offset):
    return (TODAY + timedelta(days=offset)).isoformat()


def add(other, person, start, end, key, **extra):
    data = {"funcionario_id": person, "inicio": start, "termino": end, "tipo": "medico",
            "motivo": "doenca_comum", "afastamento": True, "minutos": None,
            "observacoes": "anotacao reservada", "cids": [], "medico_id": None, **extra}
    return other.create_document("atestados", data, idempotency_key=key)["id"]


@pytest.fixture
def data(other):
    unit, role = _seed(other)
    first, second = _person(other, unit, role, 1), _person(other, unit, role, 2)
    current = add(other, first, day(0), day(2), "a1")
    declaration = add(other, second, day(0), day(0), "a2", tipo="comparecimento",
                      afastamento=False, minutos=30)
    other.create_document("cats", {"atestado_id": current, "tipo": "inicial", "status": "pendente",
                                   "numero": "", "data_emissao": None, "observacoes": ""},
                          idempotency_key="c1")
    return {"unit": unit, "role": role, "first": first, "second": second, "current": current,
            "declaration": declaration}


def open_overview(window):
    window.buttons["Visão geral"].invoke()
    view = window.catalog_views["Visão geral"]
    _pump(window, lambda: not view.loading and view.data is not None, description="painel")
    return view


def value(view, name):
    return view.values[name].cget("text")


def open_reports(window):
    window.buttons["Relatórios"].invoke()
    view = window.catalog_views["Relatórios"]
    _pump(window, lambda: view._options_loaded, description="opções dos relatórios")
    return view


def generate(window, view):
    view.generate_button.invoke()
    _pump(window, lambda: not view.generating, description="relatório")


def pick(window, view, filters, employee_id):
    filters.employee_button.invoke()
    selector = filters.selector
    _pump(window, lambda: str(employee_id) in selector.shown, description="seletor")
    selector.table.selection_set(str(employee_id))
    selector.confirm_button.configure(state="normal")
    selector.confirm_button.invoke()


def test_overview_values_tables_calendar_and_drilldown(window, ui_backend, data):
    view = open_overview(window)
    assert value(view, "afastados_hoje") == "1" and value(view, "comparecimentos") == "1"
    assert value(view, "atestados") == "1" and value(view, "cats_pendentes") == "1"
    assert value(view, "sem_anexos") == "2" and value(view, "funcionarios_ativos") == "2"
    assert "atualizado às" in view.status.cget("text")
    assert set(view.calendar.records) == {data["current"], data["declaration"]}
    view.tab_buttons["afastados"].invoke()
    table = view.tables["afastados"].tree
    assert table.item(table.get_children()[0], "values")[0] == "PESSOA 1"
    assert str(view.open_buttons["afastados"].cget("state")) == "disabled"
    table.selection_set(table.get_children()[0])
    window.update()
    assert str(view.open_buttons["afastados"].cget("state")) == "normal"
    for key in ("cats", "anexos", "graficos", "retornos", "calendario"):
        view.tab_buttons[key].invoke()
        window.update()

    view.tiles["sem_anexos"].event_generate("<Button-1>")
    _pump(window, lambda: view.detail_dialog is not None, description="detalhamento")
    dialog = view.detail_dialog
    assert isinstance(dialog, ListDialog) and len(dialog.table.get_children()) == 2
    assert "Total: 2" in dialog.summary.cget("text")
    dialog.close_button.invoke()
    assert not dialog.winfo_exists()

    view.detail_dialog = None
    view.tiles["afastados_hoje"].event_generate("<Button-1>")
    _pump(window, lambda: view.detail_dialog is not None, description="detalhamento")
    view.detail_dialog.open_button.invoke()  # abre o atestado de origem no módulo próprio
    records = window.catalog_views["Atestados"]
    _pump(window, lambda: records.selected == data["current"] and records.editor.winfo_viewable(),
          description="registro aberto")
    records.close_editor()
    window.buttons["Visão geral"].invoke()
    assert window.catalog_views["Visão geral"] is view and value(view, "atestados") == "1"


def test_filters_shortcuts_validation_and_restore(window, ui_backend, data, other):
    view = open_overview(window)
    filters = view.filters
    assert filters.start.get() == f"{TODAY.replace(day=1):%d/%m/%Y}"
    filters.previous_button.invoke()
    _pump(window, lambda: not view.loading, description="mês anterior")
    previous = TODAY.replace(day=1) - timedelta(days=1)
    assert filters.end.get() == f"{previous:%d/%m/%Y}" and value(view, "atestados") == "0"
    assert value(view, "afastados_hoje") == "1"  # situação atual não é histórica

    _type(filters.start, "31/02/2026")
    view.apply_button.invoke()
    assert "data válida" in view.status.cget("text") and not view.loading
    _type(filters.start, "10/01/2026")
    _type(filters.end, "01/01/2026")
    view.apply_button.invoke()
    assert "anterior à inicial" in view.status.cget("text")
    assert value(view, "atestados") == "0"

    filters.restore_button.invoke()
    _pump(window, lambda: not view.loading and value(view, "atestados") == "1",
          description="restaurado")
    pick(window, view, filters, data["second"])
    _pump(window, lambda: not view.loading and value(view, "atestados") == "0",
          description="funcionário")
    assert value(view, "comparecimentos") == "1" and filters.employee_button.cget("text") == "PESSOA 2"
    assert set(view.calendar.records) == {data["declaration"]}
    filters.clear_employee_button.invoke()
    _pump(window, lambda: not view.loading and value(view, "atestados") == "1",
          description="funcionário limpo")
    combo = filters.combos["unidade"]
    assert "UNIDADE ALFA" in combo.cget("values") and combo.get() == ALL


def test_calendar_navigation_is_independent_and_keeps_filters(window, ui_backend, data):
    view = open_overview(window)
    calendar, period = view.calendar, view.filters.start.get()
    calendar.next_button.invoke()
    calendar.next_button.invoke()
    _pump(window, lambda: calendar.data is not None and calendar.data["mes"] == calendar.month,
          description="dois meses à frente")
    assert calendar.records == {} and view.filters.start.get() == period
    assert str(calendar.list_button.cget("state")) == "disabled"
    calendar.today_button.invoke()
    _pump(window, lambda: bool(calendar.records), description="mês atual")
    assert (calendar.year, calendar.month) == (TODAY.year, TODAY.month)
    calendar.list_button.invoke()
    dialog = calendar.dialog
    assert len(dialog.table.get_children()) == 2
    dialog.close_button.invoke()
    assert "anotacao" not in calendar.text_of(data["current"]).lower()


def test_other_client_changes_reach_the_visible_overview(window, ui_backend, data, other):
    window.config = window.config  # intervalo de teste vem da configuração do cliente
    view = open_overview(window)
    add(other, data["second"], day(0), day(1), "novo")
    window._check_revision()
    _pump(window, lambda: value(view, "afastados_hoje") == "2", description="atualização")
    other.create_record("unidades", {"nome": "Unidade beta"}, idempotency_key="u2")
    window.buttons["Unidades"].invoke()
    window.buttons["Visão geral"].invoke()
    _pump(window, lambda: not view.loading, description="retorno ao módulo")


def test_connection_failure_never_shows_zero_and_recovers(window, ui_backend, data, monkeypatch):
    real = window.api.overview

    def fail(*args, **kwargs):
        raise ServerTimeoutError("x")

    monkeypatch.setattr(window.api, "overview", fail)
    window.buttons["Visão geral"].invoke()
    view = window.catalog_views["Visão geral"]
    _pump(window, lambda: not view.loading, description="falha inicial")
    assert view.data is None and value(view, "dias") == "—"
    assert "Nenhum dado foi carregado" in view.status.cget("text")
    monkeypatch.setattr(window.api, "overview", real)
    view.refresh_button.invoke()
    _pump(window, lambda: view.data is not None, description="recuperado")
    monkeypatch.setattr(window.api, "overview", fail)
    view.refresh_button.invoke()
    _pump(window, lambda: not view.loading and view.stale, description="falha posterior")
    assert value(view, "atestados") == "1"
    assert "DESATUALIZADOS" in view.status.cget("text")
    monkeypatch.setattr(window.api, "overview", real)
    window._check_revision()
    _pump(window, lambda: not view.stale, description="recuperação automática")


def test_late_response_does_not_replace_newer_filters(window, ui_backend, data):
    view = open_overview(window)
    view.refresh_button.invoke()
    view.filters.previous_button.invoke()  # muda o filtro com a consulta ainda em andamento
    _pump(window, lambda: not view.loading and view._again is None, description="última consulta")
    previous = TODAY.replace(day=1) - timedelta(days=1)
    assert view.applied["fim"] == previous.isoformat() and value(view, "atestados") == "0"


def test_every_report_shows_server_rows(window, ui_backend, data):
    view = open_reports(window)
    assert str(view.export_button.cget("state")) == "disabled"
    expected = {"detalhado": 2, "funcionario": 2, "unidade": 1, "cargo": 1, "cats": 1,
                "comparecimentos": 1, "sem_anexos": 2, "historico": 1}
    from app.services.relatorio_modelos import REPORTS
    for kind, rows in expected.items():
        view.kind_combo.set(REPORTS[kind]["rotulo"])
        view.choose()
        assert view.result is None
        if kind == "historico":
            assert str(view.generate_button.cget("state")) == "disabled"
            pick(window, view, view.filters, data["first"])
        generate(window, view)
        assert len(view.table_view.tree.get_children()) == rows, (kind, view.failure)
        assert view.summary.cget("text") and str(view.export_button.cget("state")) == "normal"
        for key, box in view.extra_boxes.items():
            assert box.winfo_manager() == ("grid" if key in REPORTS[kind]["filtros"] else "")


def test_report_filters_mark_result_stale_and_clear(window, ui_backend, data):
    view = open_reports(window)
    generate(window, view)
    view.extra["anexos"].set("Com anexos")
    view.filters_changed()
    assert "DESATUALIZADO" in view.status.cget("text")
    assert str(view.export_button.cget("state")) == "disabled"
    view.extra["anexos"].set(ALL)
    view.filters_changed()
    assert str(view.export_button.cget("state")) == "normal"
    view.extra["cat"].set("Pendente")
    view.filters_changed()
    generate(window, view)
    assert len(view.table_view.tree.get_children()) == 1
    view.table_view.tree.selection_set(view.table_view.tree.get_children()[0])
    window.update()
    assert str(view.open_button.cget("state")) == "normal"
    view.filters.restore_button.invoke()
    assert view.extra["cat"].get() == ALL


def test_export_standard_and_visible_columns(window, ui_backend, data, tmp_path, monkeypatch):
    view = open_reports(window)
    generate(window, view)
    table = view.table_view
    table.set_column_visible("motivo", False)
    table.move_column("inicio", 0)
    view.export_button.invoke()
    dialog = view.export_dialog
    assert dialog.cpf.get() is False
    target = tmp_path / "visiveis.xlsx"
    monkeypatch.setattr(dialog, "ask_path", lambda *_: str(target))
    dialog.columns_choice.set("visiveis")
    dialog.export_button.invoke()
    _pump(window, lambda: not dialog.busy, description="exportação")
    assert "Arquivo salvo em" in dialog.message.cget("text"), dialog.message.cget("text")
    header = [c.value for c in next(load_workbook(target)["Dados"].iter_rows())]
    assert header[0] == "Início" and "Motivo registrado" not in header and "CPF" not in header

    target = tmp_path / "padrao.pdf"
    monkeypatch.setattr(dialog, "ask_path", lambda *_: str(target))
    dialog.format.set("pdf")
    dialog.export_button.invoke()
    _pump(window, lambda: not dialog.busy, description="pdf")
    assert target.read_bytes().startswith(b"%PDF")
    assert not list(tmp_path.glob("*.parcial"))

    opened = []
    monkeypatch.setattr(reports_v2, "open_path", opened.append)
    dialog.open_button.invoke()
    _pump(window, lambda: "aberto no aplicativo" in dialog.message.cget("text"))
    assert opened == [str(target)]
    dialog.update()
    for button in (dialog.export_button, dialog.open_button, dialog.cancel_button):
        right = button.winfo_rootx() + button.winfo_width()
        assert button.winfo_viewable() and right <= dialog.winfo_rootx() + dialog.winfo_width()


def test_export_cancel_write_error_stale_and_communication(window, ui_backend, data, other,
                                                           tmp_path, monkeypatch):
    view = open_reports(window)
    generate(window, view)
    view.export_button.invoke()
    dialog = view.export_dialog
    monkeypatch.setattr(dialog, "ask_path", lambda *_: "")
    dialog.export_button.invoke()  # desistiu na escolha do local
    assert not dialog.busy
    monkeypatch.setattr(dialog, "ask_path", lambda *_: str(tmp_path / "nao-existe" / "r.xlsx"))
    dialog.export_button.invoke()
    _pump(window, lambda: not dialog.busy, description="erro de escrita")
    assert "Não foi possível salvar" in dialog.message.cget("text")

    real = window.api.export_report

    def fail(_data):
        raise ServerTimeoutError("x")

    monkeypatch.setattr(window.api, "export_report", fail)
    target = tmp_path / "r.xlsx"
    monkeypatch.setattr(dialog, "ask_path", lambda *_: str(target))
    dialog.export_button.invoke()
    _pump(window, lambda: not dialog.busy, description="falha de comunicação")
    assert "Nenhum arquivo foi gravado" in dialog.message.cget("text") and not target.exists()

    monkeypatch.setattr(window.api, "export_report", real)
    add(other, data["second"], day(0), day(1), "mudou")
    dialog.export_button.invoke()
    _pump(window, lambda: not dialog.busy, description="recusa")
    assert "Nenhum arquivo foi gravado" in dialog.message.cget("text") and not target.exists()
    assert "DESATUALIZADO" in view.status.cget("text")
    assert str(view.export_button.cget("state")) == "disabled"

    generate(window, view)
    view.export_button.invoke()
    dialog = view.export_dialog
    monkeypatch.setattr(dialog, "ask_path", lambda *_: str(target))
    dialog.export_button.invoke()
    dialog.cancel_button.invoke()
    assert not dialog.winfo_exists()
    _pump(window, lambda: not view.runner._pending, description="resposta atrasada")
    assert not target.exists() or target.stat().st_size > 0


def test_revoked_session_discards_management_data_and_preferences(window, ui_backend, data):
    view = open_reports(window)
    generate(window, view)
    view.table_view.set_column_visible("motivo", False)
    assert window.table_prefs["rel_detalhado"]["hidden"] == {"motivo"}
    from app.database.connection import connect
    with connect(ui_backend.settings.database_path) as db:
        db.execute("UPDATE sessoes SET revogada_em=strftime('%s','now')")
    view.generate_button.invoke()
    _pump(window, lambda: not window.authenticated, description="sessão revogada")
    assert window.catalog_views == {} and window.table_prefs == {}
    assert not view.winfo_exists()


def test_keyboard_menu_fullscreen_and_module_reopening(window, ui_backend, data):
    view = open_overview(window)
    view.tiles["comparecimentos"].focus_force()
    window.update()
    view.tiles["comparecimentos"].event_generate("<Return>")
    _pump(window, lambda: view.detail_dialog is not None, description="detalhe por teclado")
    assert len(view.detail_dialog.table.get_children()) == 1
    view.detail_dialog.event_generate("<Escape>")
    window.update()
    for width, height in ((1280, 720), (1920, 1080)):
        window.geometry(f"{width}x{height}+0+0")
        window.toggle_sidebar()
        window.set_fullscreen(True)
        window.update()
        assert all(tile.winfo_ismapped() for tile in view.tiles.values())
        window.set_fullscreen(False)
        window.toggle_sidebar()
    view.calendar.canvas.focus_force()
    month = view.calendar.month
    view.calendar.canvas.event_generate("<Left>")
    window.update()
    assert view.calendar.month == (month - 2) % 12 + 1
    view.calendar.canvas.event_generate("<Home>")
    window.update()
    assert view.calendar.month == month
    reports = open_reports(window)
    for _ in range(2):
        assert open_overview(window) is view
        assert open_reports(window) is reports


def test_column_preferences_are_per_report_and_per_session(window, ui_backend, data):
    view = open_reports(window)
    generate(window, view)
    detailed = view.table_view
    detailed.set_column_visible("cargo", False)
    detailed.set_column_width("funcionario", 333)
    view.kind_combo.set("Consolidado por funcionário")
    view.choose()
    generate(window, view)
    assert "cargo" in view.table_view.visible_columns()
    view.kind_combo.set("Detalhado de atestados")
    view.choose()
    assert view.table_view is detailed and "cargo" not in detailed.visible_columns()
    assert detailed.tree.column("funcionario", "width") == 333
    detailed.reset_columns()
    assert "cargo" in detailed.visible_columns()
    detailed.set_column_visible("cargo", False)
    generate(window, view)
    assert len(view.result["linhas"]) == 2  # colunas não mudam o resultado
    window.logout_button.invoke()
    _pump(window, lambda: not window.authenticated and window.login_view is not None,
          description="logout")
    assert window.table_prefs == {} and window.catalog_views == {}


def test_report_pages_show_all_rows_and_never_cpf(window, ui_backend, data, monkeypatch):
    from app.views import reports_v2
    monkeypatch.setattr(reports_v2, "PAGE", 1)
    view = open_reports(window)
    generate(window, view)
    seen = []
    for page in (1, 2):
        items = view.table_view.tree.get_children()
        assert len(items) == 1 and f"página {page} de 2" in view.page_label.cget("text")
        seen.append(items[0])
        shown = str(view.table_view.tree.item(items[0], "values"))
        assert "anotacao" not in shown.lower() and ".100-" not in shown
        view.next_button.invoke()
    assert len(set(seen)) == 2 and str(view.next_button.cget("state")) == "disabled"
    view.previous_button.invoke()
    assert view.table_view.tree.get_children()[0] == seen[0]


def test_automatic_refresh_keeps_applied_period_and_day_change_moves_it(window, ui_backend, data,
                                                                      other, monkeypatch):
    view = open_overview(window)
    _type(view.filters.start, "01/01/2020")  # digitado, ainda não aplicado
    add(other, data["second"], day(0), day(1), "auto")
    window._check_revision()
    _pump(window, lambda: value(view, "atestados") == "2", description="atualização")
    assert view.applied["inicio"] == TODAY.replace(day=1).isoformat()

    view.filters.restore_button.invoke()
    _pump(window, lambda: not view.loading, description="restaurado")
    from app.services import gestao
    later = (TODAY.replace(day=28) + timedelta(days=10)).replace(day=1)  # próximo mês
    monkeypatch.setattr(gestao, "today_operational", lambda: later)
    monkeypatch.setattr("app.backend.routes.catalogs.today_operational", lambda: later)
    window._check_revision()
    _pump(window, lambda: view.data["hoje"] == later.isoformat() and not view.loading,
          description="virada do dia")
    assert view.applied["inicio"] == later.isoformat()
    assert view.filters.today == later
