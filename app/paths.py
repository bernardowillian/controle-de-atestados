import os
import sys
from pathlib import Path

def is_production():
    """Only packaged Windows releases use production by default.
    The explicit homologation switch keeps tests apart from operational data.
    """
    return bool(getattr(sys,"frozen",False) and sys.platform=="win32" and
                "--homologacao" not in sys.argv[1:])

def development_dir() -> Path:
    base = Path(os.environ.get("LOCALAPPDATA") or Path.home() / ".local" / "share")
    return base / "SSTControl" / "Desenvolvimento"

def data_dir() -> Path:
    base = development_dir()
    return base.with_name("Producao") if is_production() else base

def database_path() -> Path:
    return data_dir() / "dados" / "controle.db"
