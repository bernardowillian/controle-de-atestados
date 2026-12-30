"""Compila o cliente V2 com PyInstaller e confere o conteúdo do pacote.

Execute num ambiente criado só com `requirements-build.txt`: o backend não instalado não
tem como entrar no pacote. A saída fica em `dist/GauchaControle/`.
"""
from __future__ import annotations

import argparse
import json
import os
import shutil
import subprocess
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))
from app import __version__  # noqa: E402
from app.client.config import ClientConfig  # noqa: E402

NAME = "GauchaControle"
EXCLUDED = ("app.backend", "app.database", "app.services.selftest", "fastapi", "starlette",
            "uvicorn", "pydantic", "pytest", "cryptography", "reportlab", "click", "pygments")
FORBIDDEN_SUFFIXES = (".db", ".db-wal", ".db-shm", ".sqlite", ".sqlite3", ".sstbackup",
                      ".key", ".pfx", ".p12", ".secret")


def commit() -> str:
    def git(*args):
        return subprocess.run(["git", *args], cwd=ROOT, capture_output=True, text=True,
                              check=True).stdout.strip()
    return git("rev-parse", "HEAD") + ("-com-alteracoes" if git("status", "--porcelain") else "")


def version_file(target: Path, label: str) -> None:
    numbers = (2, 0, 0, 1)
    strings = {"CompanyName": "Gaúcha Alimentação Coletiva",
               "FileDescription": f"Gaúcha Controle de Atestados ({label})",
               "FileVersion": __version__, "ProductName": "Gaúcha - Controle de Atestados 2",
               "ProductVersion": __version__, "OriginalFilename": f"{NAME}.exe"}
    entries = ",".join(f"StringStruct({k!r},{v!r})" for k, v in strings.items())
    target.write_text(
        f"VSVersionInfo(ffi=FixedFileInfo(filevers={numbers},prodvers={numbers}),kids=["
        f"StringFileInfo([StringTable('041604B0',[{entries}])]),"
        "VarFileInfo([VarStruct('Translation',[0x0416,1200])])])", encoding="utf-8")


def packaged_modules(executable: Path) -> list[str]:
    from PyInstaller.archive.readers import CArchiveReader
    archive = CArchiveReader(str(executable))
    name = next(n for n in archive.toc if n.startswith("PYZ"))
    return sorted(archive.open_embedded_archive(name).toc)


def verify(folder: Path, executable: Path) -> list[str]:
    modules = packaged_modules(executable)
    bad = [m for m in modules if any(m == e or m.startswith(e + ".") for e in EXCLUDED)]
    for path in folder.rglob("*"):
        if not path.is_file():
            continue
        if path.name.lower().endswith(FORBIDDEN_SUFFIXES):
            bad.append(str(path))
        elif path.suffix.lower() in (".pem", ".json", ".txt", ".ini", ".env"):
            if b"PRIVATE KEY-----" in path.read_bytes():
                bad.append(str(path))
    if bad:
        raise SystemExit("Conteúdo proibido no pacote: " + ", ".join(bad))
    return modules


def main(argv=None) -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--config", type=Path, required=True, help="cliente.json a distribuir")
    parser.add_argument("--ca", type=Path, required=True, help="certificado PÚBLICO da CA")
    args = parser.parse_args(argv)
    data = json.loads(args.config.read_text(encoding="utf-8"))
    environment = data["ambiente"]
    os.chdir(ROOT)
    work = ROOT / "build"
    shutil.rmtree(work / "config", ignore_errors=True)
    (work / "config").mkdir(parents=True)
    shutil.copyfile(args.config, work / "config" / "cliente.json")
    shutil.copyfile(args.ca, work / "config" / data["certificado_ca"])
    ClientConfig.from_file(work / "config" / "cliente.json", require_ca=True)

    info = {"ambiente": environment, "versao": __version__, "commit": commit(),
            "arquitetura": "x64", "python": sys.version.split()[0], "experimental": True}
    (work / "build-info.json").write_text(json.dumps(info, indent=2), encoding="utf-8")
    command = [sys.executable, "-m", "PyInstaller", "--noconfirm", "--clean", "--onedir",
               "--windowed", "--name", NAME, "--specpath", str(work),
               "--add-data", f"{work / 'build-info.json'}{os.pathsep}.",
               "--add-data", f"{ROOT / 'app/assets/GauchaControle.ico'}{os.pathsep}app/assets",
               "--collect-all", "customtkinter", "--collect-data", "certifi",
               "--collect-data", "tzdata", "--hidden-import", "tzdata",
               "--hidden-import", "PIL._tkinter_finder"]
    for module in EXCLUDED:
        command += ["--exclude-module", module]
    if sys.platform == "win32":
        version_file(work / "versao.txt", "HOMOLOGAÇÃO" if environment == "homologacao"
                     else environment)
        command += ["--icon", str(ROOT / "app/assets/GauchaControle.ico"),
                    "--version-file", str(work / "versao.txt")]
    subprocess.run([*command, str(ROOT / "main.py")], check=True)

    folder = ROOT / "dist" / NAME
    executable = folder / (NAME + (".exe" if sys.platform == "win32" else ""))
    shutil.copytree(work / "config", folder / "config")
    modules = verify(folder, executable)
    (ROOT / "dist" / "modulos-do-pacote.txt").write_text("\n".join(modules), encoding="utf-8")
    (ROOT / "dist" / "build-info.json").write_text(json.dumps(info, indent=2), encoding="utf-8")
    print(f"Pacote conferido: {folder} ({len(modules)} módulos, ambiente {environment})")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
