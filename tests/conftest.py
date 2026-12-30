"""Cada teste de tela cria e destrói o próprio interpretador Tk; o que sobra dele fica em
ciclos de referência. Se o coletor de lixo o liberar depois numa thread do servidor de teste,
o Tcl aborta o processo (Tcl_AsyncDelete). A coleta é feita aqui, na thread principal."""
import gc
import sys

import pytest


@pytest.fixture(autouse=True)
def _collect_tk_on_main_thread():
    yield
    if "tkinter" in sys.modules:
        gc.collect()
