"""Autoteste do cliente empacotado contra um backend sintético em HTTPS no loopback.

Roda no ambiente de testes (com backend). Aprova o ambiente correto e exige a recusa
quando o mesmo endereço responde como produção. Nada persiste além da pasta temporária.

    python scripts/smoke-client.py EXECUTAVEL CONFIG.json PASTA_DOS_CERTIFICADOS
"""
from __future__ import annotations

import subprocess
import sys
import tempfile
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
from app.backend.config import Settings  # noqa: E402
from app.backend.local_server import LocalUvicornServer  # noqa: E402
from app.backend.main import create_app  # noqa: E402


def main(executable: str, config: str, certificates: str) -> int:
    certificates = Path(certificates)
    for environment, expected in (("homologacao", 0), ("producao", 1)):
        with tempfile.TemporaryDirectory(prefix="sst-smoke-") as folder:
            settings = Settings(database_path=Path(folder) / "dados" / "controle.db",
                                environment=environment, log_level="CRITICAL").validated()
            marker = Path(folder) / "resultado.txt"
            with LocalUvicornServer(create_app(settings), port=8445,
                                    certfile=certificates / "server.pem",
                                    keyfile=certificates / "server.key"):
                code = subprocess.run([executable, "--self-test", str(marker), config],
                                      timeout=180).returncode
            result = marker.read_text(encoding="utf-8").strip()
            print(f"servidor={environment} código={code}: {result.splitlines()[-1]}")
            refused = "EnvironmentMismatchError" in result
            if code != expected or (result == "OK") == bool(expected) or refused != bool(expected):
                print(result)
                return 1
    return 0


if __name__ == "__main__":
    raise SystemExit(main(*sys.argv[1:]))
