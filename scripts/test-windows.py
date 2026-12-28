"""Run every test on Windows, isolating repeated navigation Tk roots in CI."""
import os
from pathlib import Path
import subprocess
import sys

import pytest


ROOT = Path(__file__).resolve().parents[1]
TK_FILES = (
    "tests/test_navigation.py", "tests/test_client_ui_v2.py", "tests/test_login_ui.py",
    "tests/test_catalog_ui_v2.py", "tests/test_ux_v21.py", "tests/test_save_button.py",
    "tests/test_cid_selection_ui.py", "tests/test_form_fields_ui.py",
)


class CollectNavigation:
    def __init__(self):
        self.nodes = []

    def pytest_collection_finish(self, session):
        self.nodes = [item.nodeid for item in session.items]


def main():
    os.chdir(ROOT)
    sys.path.insert(0, str(ROOT))
    # Keep pytest collection in the parent; each selected test gets a fresh
    # Python/Tcl interpreter. A failure remains a build-blocking failure.
    collection = CollectNavigation()
    status = pytest.main(["--collect-only", "-q", *TK_FILES], plugins=[collection])
    if status != 0 or not collection.nodes:
        return int(status) or 1
    commands = [["--ignore=" + path for path in TK_FILES]] + [[node] for node in collection.nodes]
    failed = []
    for args in commands:
        print("Executar: " + " ".join(args), flush=True)
        result = subprocess.run([sys.executable, "-m", "pytest", "-q", *args],
                                cwd=ROOT)
        if result.returncode:
            failed.append(" ".join(args))
    if failed:
        print("Falhas: " + "; ".join(failed), flush=True)
        return 1
    print(f"Suite geral e {len(collection.nodes)} testes Tk isolados aprovados.", flush=True)
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
