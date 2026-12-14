import os
from pathlib import Path

def development_dir() -> Path:
    base = Path(os.environ.get("LOCALAPPDATA") or Path.home() / ".local" / "share")
    return base / "SSTControl" / "Desenvolvimento"

def database_path() -> Path:
    return development_dir() / "dados" / "controle.db"
