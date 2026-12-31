"""Autoteste do pacote do cliente V2: só componentes do cliente, sem banco e sem rede,
exceto a conferência opcional de um servidor de teste informado explicitamente."""
from __future__ import annotations

import importlib
from io import BytesIO
from pathlib import Path
from tempfile import TemporaryDirectory

# Importados sob demanda pelas telas: precisam estar no pacote.
LAZY_MODULES = ("app.client.opener", "app.services.clipboard", "app.views.cid_v2",
                "app.views.columns_dialog", "app.views.employee_import_v2",
                "app.views.image_preview")


def run(server_config=None):
    from zoneinfo import ZoneInfo

    import xlrd  # noqa: F401 - planilhas .xls
    from openpyxl import Workbook
    from PIL import Image, ImageTk  # noqa: F401

    from app.client.config import ClientConfig
    from app.client.http import ApiClient
    from app.paths import build_info
    from app.services.employee_sheet import read_employees
    from app.services.operational_time import ZONE_NAME
    from app.views.main_window import MainWindow

    for name in LAZY_MODULES:
        importlib.import_module(name)
    ZoneInfo(ZONE_NAME)  # exige a base de fusos no pacote
    from app.views.image_preview import decode_image

    with BytesIO() as stream:
        Image.new("RGB", (4, 4)).save(stream, format="JPEG")
        assert decode_image(stream.getvalue()).size == (4, 4)
    with TemporaryDirectory(prefix="gaucha-smoke-") as folder:
        sheet = Path(folder) / "importacao.xlsx"
        book = Workbook()
        book.active.append(["Cód Emp", "Nome", "Descrição cargo", "CPF"])
        book.active.append(["1", "Pessoa ficticia", "Cargo ficticio", "00000000191"])
        book.save(sheet)
        book.close()
        assert read_employees(sheet)

    info = build_info()
    if info:
        ClientConfig.load()  # configuração distribuída junto do executável
    window = MainWindow(config=ClientConfig())
    window.after_cancel(window._health_after_id)
    window._health_after_id = None
    # Só depois de exibida: no Windows o mainloop do CustomTkinter processa eventos pendentes
    # antes disso, e fechar ali destruiria a janela no meio da própria inicialização.
    window.after(1000, window.close_session)
    assert window.login_view is not None
    window.mainloop()
    assert window._closing

    if server_config:
        config = ClientConfig.from_file(
            Path(server_config), required_environment=info and info["ambiente"],
            require_ca=True)
        with ApiClient(config) as api:
            api.health()
