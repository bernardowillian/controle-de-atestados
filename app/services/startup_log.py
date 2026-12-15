"""Local startup diagnostics without credentials or record content."""
from datetime import datetime
from pathlib import Path
import traceback
from app import __version__
from app.paths import development_dir
from app.services.storage import private_directory, private_file

def log_path(database=None):
    if database is None:
        root = development_dir()
    else:
        parent = Path(database).parent
        root = parent.parent if parent.name == "dados" else parent
    return root / "logs" / "inicializacao.log"

def log_event(stage, error=None, database=None):
    try:
        path = log_path(database)
        private_directory(path.parent)
        private_file(path,create=True)
        detail = ""
        if error is not None:
            detail = " | " + type(error).__name__
            for frame in traceback.extract_tb(error.__traceback__):
                detail += f" | {Path(frame.filename).name}:{frame.lineno}:{frame.name}"
        if path.exists() and path.stat().st_size > 256*1024:
            path.write_text("",encoding="utf-8")
        with path.open("a",encoding="utf-8") as stream:
            stream.write(f"{datetime.now():%Y-%m-%d %H:%M:%S} | {__version__} | {stage}{detail}\n")
    except Exception:
        pass
