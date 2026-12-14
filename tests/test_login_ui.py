import os
import sys
import pytest

pytest.importorskip("customtkinter")
from app.services.gui_smoke import run_login_flow

@pytest.mark.skipif(sys.platform.startswith("linux") and not os.environ.get("DISPLAY"),
                    reason="Sessão gráfica X11 indisponível.")
def test_real_login_flow(tmp_path):
    run_login_flow(tmp_path/"dados"/"controle.db")
