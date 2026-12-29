"""Prévia consultável do CID-10 na tela de Configurações, com eventos reais (dados fictícios)."""
import pytest

from app.database.connection import connect
from app.views.cid_preview import DEFAULT, STATES
from catalog_support import PIN
from cid_support import cid_zip
from test_catalog_ui_v2 import _query, _type, other, quiet_dialogs, window  # noqa: F401
from test_client_ui_v2 import _pump, cert_set, pytestmark, ui_backend  # noqa: F401
from test_delivery31_ui import _settings, import_enabled  # noqa: F401
from test_records_ui_v2 import _relogin

CODES = 11001  # 11.000 subcategorias fictícias e 1 categoria


@pytest.fixture
def section(window, import_enabled):
    return _settings(window)[1]


def _choose(section, tmp_path, data=None, name="CID10CSV.zip"):
    path = tmp_path / name
    path.write_bytes(data or cid_zip())
    section.set_file(path)


def _preview(window, section, tmp_path, data=None, name="CID10CSV.zip"):
    _choose(section, tmp_path, data, name)
    section.preview_button.invoke()
    _pump(window, lambda: section.signature is not None, description="prévia")
    window.update()


def _rows(section):
    tree = section.table.tree
    return [tree.item(k, "values") for k in tree.get_children()]


def _codes(section):
    return [r[1] for r in _rows(section)]


def _pick_filter(section, label):
    """O mesmo caminho da escolha na lista: define o valor e chama o comando do componente."""
    combo = section.records.filter
    assert label in combo.cget("values") and str(combo.cget("state")) == "readonly"
    combo._dropdown_callback(label)


def _search(window, section, text):
    box = section.records.query
    box.focus_force()
    _type(box, text)
    box._entry.event_generate("<KeyRelease>", when="now")
    assert section.records._debounce is not None
    _pump(window, lambda: section.records._debounce is None, description="pesquisa")


def _imported(ui_backend):
    return _query(ui_backend, "SELECT count(*) FROM cid_catalogo WHERE origem='importado'")[0][0]


def _apply(window, section, quiet_dialogs):
    before = quiet_dialogs.titles().count("Importação do CID concluída")
    section.apply_button.invoke()
    _pump(window, lambda: quiet_dialogs.titles().count("Importação do CID concluída") > before,
          description="importação")
    _pump(window, lambda: not section.busy)


def test_only_new_codes_are_listed_without_writing(window, ui_backend, section, tmp_path):
    assert section.table.empty.cget("text") == STATES["sem_previa"]
    assert str(section.records.query.cget("state")) == "disabled"
    _preview(window, section, tmp_path)
    assert "novos: 11001" in section.message.cget("text")
    assert "divergentes: 0" in section.message.cget("text")
    rows = _rows(section)
    assert len(rows) == 100 and not section.table.empty.winfo_ismapped()
    assert rows[0][:4] == ("Novo", "A00", "CATEGORIA FICTICIA DE EXEMPLO", "—")
    assert rows[0][4] == "cat. 2" and rows[1][4].startswith("sub. ")
    assert section.records.filter.get() == DEFAULT
    assert "1–100 de 11001" in section.records.count.cget("text")
    assert _imported(ui_backend) == 0


def test_search_filters_pages_and_detail(window, ui_backend, section, tmp_path):
    _preview(window, section, tmp_path)
    records = section.records
    assert str(records.previous_button.cget("state")) == "disabled"
    first = _codes(section)
    records.next_button.invoke()
    assert _codes(section) != first and "101–200 de 11001" in records.count.cget("text")
    records.previous_button.invoke()
    assert _codes(section) == first
    for _ in range(records.pages() - 1):
        records.next_button.invoke()
    assert len(_rows(section)) == 1 and "página 111 de 111" in records.count.cget("text")
    assert str(records.next_button.cget("state")) == "disabled"

    _search(window, section, "b12.3")
    assert _codes(section) == ["B12.3"] and "página 1 de 1" in records.count.cget("text")
    _search(window, section, "b123")
    assert _codes(section) == ["B12.3"]
    _search(window, section, "condição C045")  # descrição, com e sem acento
    assert _codes(section) == ["C04.5"]
    _search(window, section, "nada disto existe")
    assert _rows(section) == [] and records.count.cget("text") == "0 resultados"
    assert section.table.empty.cget("text") == STATES["sem_resultado"]
    _search(window, section, "")
    _pick_filter(section, "Inválidos")
    assert _rows(section) == [] and section.table.empty.cget("text") == STATES["sem_resultado"]
    _pick_filter(section, "Novos")
    section.table.tree.selection_set(section.table.tree.get_children()[0])
    window.update()
    assert "Arquivo: CATEGORIA FICTICIA DE EXEMPLO" in records.detail.cget("text")
    assert _imported(ui_backend) == 0
    assert _query(ui_backend, "SELECT count(*) FROM cid_importacoes") == [(0,)]


def test_every_situation_can_be_consulted_and_reimport_never_duplicates(
        window, ui_backend, other, quiet_dialogs, section, tmp_path):
    other.add_manual_cid("B001", "Descricao manual ficticia", idempotency_key="m")
    _preview(window, section, tmp_path)
    _apply(window, section, quiet_dialogs)
    assert _imported(ui_backend) == CODES - 1  # B00.1 continua manual
    assert section.table.empty.cget("text") == STATES["importada"] and _rows(section) == []

    with connect(ui_backend.settings.database_path) as db:  # código importado que saiu do arquivo
        db.execute("INSERT INTO cid_catalogo VALUES ('Z99.9','CODIGO ANTIGO FICTICIO','importado')")
    data = cid_zip({"A000": "Descrição nova fictícia"},
                   ["ZZ;Código inválido", "L001;", "A001;Repetido com outra descrição"])
    _preview(window, section, tmp_path, data)
    expected = {
        "Descrições divergentes": ["A00.0"], "Conflitos com manuais": ["B00.1"],
        "Duplicados no arquivo": ["A00.1"], "Ausentes no arquivo": ["Z99.9"],
        "Inválidos": ["ZZ", "L001"],
    }
    for label, codes in expected.items():
        _pick_filter(section, label)
        assert _codes(section) == codes, label
    _pick_filter(section, "Inválidos")
    assert [r[5] for r in _rows(section)] == ["código inválido", "sem descrição"]
    assert all(r[4].startswith("sub. ") and r[4] != "sub. 0" for r in _rows(section))
    _pick_filter(section, "Duplicados no arquivo")
    assert "com outra descrição" in _rows(section)[0][5]
    _pick_filter(section, "Descrições divergentes")
    assert _rows(section)[0][2:4] == ("DESCRICAO NOVA FICTICIA",
                                      "CONDICAO FICTICIA A000 NAO CLINICA")
    _pick_filter(section, "Conflitos com manuais")
    assert _rows(section)[0][3] == "DESCRICAO MANUAL FICTICIA"
    _pick_filter(section, "Já existentes")
    assert f"de {CODES - 2}" in section.records.count.cget("text")
    _pick_filter(section, "Precisam de atenção")
    assert len(_rows(section)) == 5
    _pick_filter(section, "Todos")
    assert f"de {CODES + 4}" in section.records.count.cget("text")  # duplicado, ausente, 2 inválidas

    _apply(window, section, quiet_dialogs)
    assert _imported(ui_backend) == CODES  # os mesmos, mais o antigo preservado
    assert _query(ui_backend, "SELECT count(*),count(DISTINCT codigo) FROM cid_catalogo") == [
        (CODES + 1, CODES + 1)]
    assert _query(ui_backend, "SELECT descricao,origem FROM cid_catalogo WHERE codigo='B00.1'") \
        == [("DESCRICAO MANUAL FICTICIA", "manual")]


def test_full_size_preview_imports_everything_whatever_is_visible(
        window, ui_backend, quiet_dialogs, section, tmp_path):
    extra = {f"{letter}{n:03d}": f"Condição fictícia {letter}{n:03d}"
             for letter in "LMNO" for n in range(808)}
    _preview(window, section, tmp_path, cid_zip(extra))
    assert "de 14233" in section.records.count.cget("text")
    assert len(section.table.tree.get_children()) == 100
    records = section.records
    records.next_button.invoke()
    _search(window, section, "m00")
    assert 0 < len(_rows(section)) < 100
    _apply(window, section, quiet_dialogs)
    assert _imported(ui_backend) == 14233


def test_discarding_and_replacing_the_file_drop_the_preview(window, ui_backend, section,
                                                            tmp_path):
    _preview(window, section, tmp_path)
    assert not section.card.winfo_ismapped()
    section.discard_button.invoke()
    window.update()
    assert _rows(section) == [] and section.signature is None
    assert section.table.empty.cget("text") == STATES["descartada"]
    assert section.records.count.cget("text") == "" and section.card.winfo_ismapped()
    assert str(section.apply_button.cget("state")) == "disabled"

    _preview(window, section, tmp_path)
    _choose(section, tmp_path, cid_zip({"A000": "Outra"}), name="outro.zip")
    assert _rows(section) == [] and section.signature is None
    assert section.table.empty.cget("text") == STATES["substituida"]
    assert str(section.apply_button.cget("state")) == "disabled"
    assert _imported(ui_backend) == 0


def test_stale_preview_expires_and_bad_file_shows_failure(window, ui_backend, other,
                                                          quiet_dialogs, section, tmp_path):
    _preview(window, section, tmp_path)
    other.add_manual_cid("QD85", "Codigo ficticio", idempotency_key="m")
    section.apply_button.invoke()
    _pump(window, lambda: section.signature is None and not section.busy, description="409")
    assert _rows(section) == [] and section.table.empty.cget("text") == STATES["expirada"]
    assert _imported(ui_backend) == 0

    _choose(section, tmp_path, b"nao e zip", name="ruim.zip")
    section.preview_button.invoke()
    assert section.table.empty.cget("text") == STATES["processando"]
    _pump(window, lambda: not section.busy, description="falha")
    assert section.table.empty.cget("text") == STATES["falha"] and _rows(section) == []


def test_preview_never_reaches_the_next_session(window, ui_backend, other, section, tmp_path):
    other.create_user("Segunda Ficticia", "segunda", "741852", PIN)
    with connect(ui_backend.settings.database_path) as db:
        db.execute("UPDATE usuarios SET trocar_pin=0")
    _preview(window, section, tmp_path)
    old = section.records
    window.logout()
    _pump(window, lambda: not window.authenticated and window.login_view is not None)
    _pump(window, lambda: window._connection_state[0] == "connected")
    assert not old.winfo_exists()
    _relogin(window, "segunda", "741852")
    _view, new = _settings(window)
    assert new.records is not old and new.records.records == [] and new.data is None
    assert new.signature is None and new.table.empty.cget("text") == STATES["sem_previa"]
    assert new.records.filter.get() == DEFAULT
