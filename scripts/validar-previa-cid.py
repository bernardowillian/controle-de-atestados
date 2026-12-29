"""Prévia do CID-10 com mouse e teclado reais (XTEST) e capturas. Somente dados fictícios.

    xvfb-run -a -s "-screen 0 1366x768x24" .venv/bin/python scripts/validar-previa-cid.py --cid CID10CSV.zip --saida DIR

A segunda parte usa uma cópia alterada do ZIP, para mostrar divergências, duplicados,
linhas inválidas e código ausente. Capturas existentes nunca são sobrescritas.
"""
from __future__ import annotations

import argparse
import importlib.util
import io
import os
import tempfile
import time
import uuid
import zipfile
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
spec = importlib.util.spec_from_file_location("validar31", ROOT / "scripts" / "validar-entrega3_1.py")
validar31 = importlib.util.module_from_spec(spec)
spec.loader.exec_module(validar31)
base = validar31.base

from app.client.http import ApiClient  # noqa: E402  (caminho preparado pelo módulo acima)


def altered(source: Path, target: Path) -> None:
    """Troca uma descrição, remove um código e acrescenta um repetido e duas linhas ruins."""
    with zipfile.ZipFile(source) as original:
        tables = {Path(n).name.upper(): original.read(n) for n in original.namelist()}
    name = "CID-10-SUBCATEGORIAS.CSV"
    lines = tables[name].decode("latin-1").splitlines()
    header = lines[0].split(";")
    description = header.index("DESCRICAO")
    first = lines[3].split(";")
    first[description] = "Descricao alterada somente para o teste"
    lines[3] = ";".join(first)
    removed = lines.pop(7)  # subcategoria que não se repete: vira "ausente"
    repeated = lines[5].split(";")
    repeated[description] = "Repeticao com outro texto para o teste"
    lines += [";".join(repeated), "ZZ" + ";" * (len(header) - 1), "Z98" + ";" * (len(header) - 1)]
    assert removed
    tables[name] = ("\r\n".join(lines) + "\r\n").encode("latin-1")
    buffer = io.BytesIO()
    with zipfile.ZipFile(buffer, "w", zipfile.ZIP_DEFLATED) as archive:
        for table, content in tables.items():
            archive.writestr(table, content)
    target.write_bytes(buffer.getvalue())


def scenario(c, work, output, size, cid_file):
    from PIL import ImageGrab

    def shot(name):
        c.window.update()
        target = output / f"{size[0]}x{size[1]}-{name}.png"
        if target.exists():
            raise SystemExit(f"{target} já existe; use outro diretório em --saida.")
        ImageGrab.grab().save(target)
        print(f"captura {target.name}", flush=True)

    def visible(widget):
        """O controle inteiro está dentro da janela (nada cortado abaixo ou à direita)."""
        widget.update_idletasks()
        window = c.window
        assert widget.winfo_viewable(), widget
        assert widget.winfo_rooty() + widget.winfo_height() \
            <= window.winfo_rooty() + window.winfo_height(), widget
        assert widget.winfo_rootx() + widget.winfo_width() \
            <= window.winfo_rootx() + window.winfo_width(), widget

    def rows():
        tree = section.table.tree
        return [tree.item(k, "values") for k in tree.get_children()]

    def choose_filter(label, open_shot=None):
        combo = records.filter
        c.click(combo, dx=combo.winfo_width() - 12)
        menu = combo._dropdown_menu
        yield from c.wait(lambda: menu.winfo_ismapped(), "lista de filtros")
        yield 0.4
        if open_shot:
            shot(open_shot)
        index = list(combo.cget("values")).index(label)
        c.x.click(menu.winfo_rootx() + 30, menu.winfo_rooty() + menu.yposition(index) + 8)
        yield from c.wait(lambda: records.filter.get() == label, label)
        yield 0.4

    yield from c.login("primeira", base.PIN)
    c.window.geometry(f"{size[0]}x{size[1] - 48}+0+0")
    settings = yield from c.module("Configurações")
    c.window.geometry(f"{size[0]}x{size[1] - 48}+0+0")
    section = settings.cid
    records = section.records
    yield 1.0
    shot("01-sem-previa")
    section.set_file(cid_file)  # substitui apenas o seletor de arquivos do sistema
    real = section.api.preview_cid_import

    def slow(body):
        time.sleep(1.5)
        return real(body)

    section.api.preview_cid_import = slow
    c.click(section.preview_button)
    yield 0.6
    shot("02-processando")
    yield from c.wait(lambda: section.signature, "prévia", 90)
    section.api.preview_cid_import = real
    yield 0.8
    assert len(rows()) == 100
    for widget in (section.apply_button, section.discard_button, records.next_button,
                   records.query, records.filter, section.table.columns_button):
        visible(widget)
    shot("03-previa-pagina-1")
    c.click(records.next_button)
    yield from c.wait(lambda: records.page == 1, "página 2")
    yield 0.5
    shot("04-previa-pagina-2")
    yield from c.enter(records.query, "diabetes")
    yield 0.8
    assert rows() and records.page == 0
    shot("05-pesquisa")
    tree = section.table.tree
    x, y, _w, h = tree.bbox(tree.get_children()[1])
    c.click(tree, dx=x + 60, dy=y + h // 2)
    yield 0.6
    assert records.detail.winfo_ismapped()
    visible(records.detail)
    shot("06-detalhe-do-registro")
    yield from c.enter(records.query, "zzzz")
    yield 0.8
    assert not rows()
    shot("07-sem-resultado")
    yield from c.enter(records.query, "a0")
    yield 0.6
    yield from choose_filter("Conflitos com manuais", "08-lista-de-filtros")
    yield from c.enter(records.query, "a")
    yield 0.6
    assert [r[1] for r in rows()] == ["A00.1"]
    shot("09-filtro-conflito-manual")
    c.click(section.apply_button)
    yield from c.wait(lambda: c.dialog("Confirmar importação do CID"), "confirmação")
    yield 0.6
    shot("10-confirmacao-com-pagina-filtrada")
    yield from c.press("Confirmar importação do CID", "Importar")
    yield from c.wait(lambda: c.dialog("Importação do CID concluída"), "fim", 120)
    yield from c.close_dialog("Importação do CID concluída")
    total = validar31.query(work, "SELECT count(*) FROM cid_catalogo WHERE origem='importado'")
    assert total == [(14232,)], total  # 14.233 menos o código manual
    yield 0.8
    shot("11-importado")

    changed = work / "CID10CSV-alterado.zip"
    altered(Path(cid_file), changed)
    section.set_file(changed)
    c.click(section.preview_button)
    yield from c.wait(lambda: section.signature, "prévia", 90)
    yield 0.8
    shot("12-previa-reimportacao")
    yield from choose_filter("Precisam de atenção")
    kinds = [r[0] for r in records.matches]
    assert {kind: kinds.count(kind) for kind in set(kinds)} == {
        "divergente": 1, "manual": 1, "duplicado": 264, "invalido": 2}, {k: kinds.count(k) for k in set(kinds)}
    shot("13-precisam-de-atencao")
    yield from choose_filter("Inválidos")
    assert len(rows()) == 2
    shot("13b-invalidos")
    yield from choose_filter("Ausentes no arquivo")
    assert len(rows()) == 1
    shot("14-ausente-mantido")
    section.table.columns_button.invoke()
    yield 0.8
    shot("15-colunas")
    section.table.columns_dialog.destroy()
    yield 0.3
    with ApiClient(base.config(c.port, c.ca)) as api:
        api.login("primeira", base.PIN)
        api.add_manual_cid("QD86", "Codigo ficticio concorrente", idempotency_key=uuid.uuid4().hex)
    c.click(section.apply_button)
    yield from c.press("Confirmar importação do CID", "Importar")
    yield from c.wait(lambda: section.signature is None and not section.busy, "expiração")
    yield 0.8
    shot("16-previa-expirada")
    c.click(section.preview_button)
    yield from c.wait(lambda: section.signature, "prévia", 90)
    yield 0.6
    c.click(section.discard_button)
    yield 0.8
    assert not rows()
    shot("17-descartada")
    bad = work / "CID10CSV.zip"
    bad.write_bytes(b"arquivo ficticio invalido")
    section.set_file(bad)
    c.click(section.preview_button)
    yield from c.wait(lambda: not section.busy and records.state == "falha", "falha")
    yield 0.8
    shot("18-falha")
    print("PRÉVIA DO CID: APROVADA", flush=True)


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--cid", required=True)
    parser.add_argument("--saida", required=True)
    args = parser.parse_args()
    os.environ["SST_CID_IMPORT_ENABLED"] = "1"
    output = Path(args.saida)
    output.mkdir(parents=True, exist_ok=True)
    with tempfile.TemporaryDirectory(prefix="sst-previa-") as directory:
        work = Path(directory)
        certs, port, server = base.environment(work, 14)
        try:
            with ApiClient(base.config(port, certs["ca"])) as api:
                api.login("primeira", base.PIN)
                api.add_manual_cid("A001", "Descricao manual ficticia",
                                   idempotency_key=uuid.uuid4().hex)
            client = validar31.Client(work, port, certs["ca"], "telas")
            client.port, client.ca = port, certs["ca"]
            size = (client.window.winfo_screenwidth(), client.window.winfo_screenheight())
            client.run(scenario(client, work, output, size, args.cid))
        finally:
            server.terminate()
            server.wait(20)
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
