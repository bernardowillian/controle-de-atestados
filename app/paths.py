import json
import os
import sys
from pathlib import Path

from app.compat import ENVIRONMENTS

def is_production():
    """Only packaged Windows releases use production by default.
    The explicit homologation switch keeps tests apart from operational data.
    """
    return bool(getattr(sys,"frozen",False) and sys.platform=="win32" and
                "--homologacao" not in sys.argv[1:])

def development_dir() -> Path:
    base = Path(os.environ.get("LOCALAPPDATA") or Path.home() / ".local" / "share")
    return base / "SSTControl" / "Desenvolvimento"

def build_info() -> dict | None:
    """Carimbo gravado no pacote do cliente V2 (`build-info.json`); ausente no código-fonte."""
    bundle = getattr(sys, "_MEIPASS", None)
    if not getattr(sys, "frozen", False) or bundle is None:
        return None
    try:
        info = json.loads((Path(bundle) / "build-info.json").read_text(encoding="utf-8"))
    except (OSError, ValueError):
        return None
    return info if info.get("ambiente") in ENVIRONMENTS else None

def client_root(environment: str) -> Path:
    """Pasta por usuário e por ambiente do cliente V2; separada dos dados da versão 1."""
    base = Path(os.environ.get("LOCALAPPDATA") or Path.home() / ".local" / "share")
    return base / "GauchaControle" / "V2" / environment

def data_dir() -> Path:
    info = build_info()
    if info:
        return client_root(info["ambiente"])
    base = development_dir()
    return base.with_name("Producao") if is_production() else base

def database_path() -> Path:
    return data_dir() / "dados" / "controle.db"
