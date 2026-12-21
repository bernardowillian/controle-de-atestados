"""Geração local de CA/certificado TLS de desenvolvimento fora do versionamento."""
from pathlib import Path
import os
import stat
import subprocess
import sys

from cryptography import x509
from cryptography.x509.oid import ExtendedKeyUsageOID
import pytest

from app.backend.dev_certs import generate_dev_certificates

PROJECT_ROOT = Path(__file__).resolve().parents[1]


def _load(path):
    return x509.load_pem_x509_certificate(Path(path).read_bytes())


def test_dev_ca_and_server_certificate_with_loopback_sans(tmp_path):
    directory = tmp_path / "certificados-dev"
    files = generate_dev_certificates(directory)
    for key in ("ca", "ca_key", "cert", "key"):
        assert files[key].is_file()
        if os.name == "posix":
            assert stat.S_IMODE(files[key].stat().st_mode) == 0o600
    ca = _load(files["ca"])
    server = _load(files["cert"])
    assert ca.issuer == ca.subject
    constraints = ca.extensions.get_extension_for_class(x509.BasicConstraints).value
    assert constraints.ca is True and constraints.path_length == 0
    assert server.issuer == ca.subject
    sans = server.extensions.get_extension_for_class(x509.SubjectAlternativeName).value
    dns = set(sans.get_values_for_type(x509.DNSName))
    ips = {str(value) for value in sans.get_values_for_type(x509.IPAddress)}
    assert "localhost" in dns and "127.0.0.1" in ips and "::1" in ips
    eku = server.extensions.get_extension_for_class(x509.ExtendedKeyUsage).value
    assert ExtendedKeyUsageOID.SERVER_AUTH in eku
    assert b"PRIVATE KEY" in files["ca_key"].read_bytes()
    assert b"PRIVATE KEY" in files["key"].read_bytes()
    # Chaves privadas são distintas e não podem ser confundidas com certificados.
    assert files["ca_key"].read_bytes() != files["key"].read_bytes()
    assert b"PRIVATE KEY" not in files["cert"].read_bytes()

    with pytest.raises(FileExistsError):
        generate_dev_certificates(directory)
    old_cert = files["cert"].read_bytes()
    refreshed = generate_dev_certificates(directory, force=True)
    assert refreshed["cert"].read_bytes() != old_cert
    assert _load(refreshed["cert"]).serial_number != server.serial_number


def test_dev_certificate_script_runs_and_never_prints_private_keys(tmp_path):
    script = PROJECT_ROOT / "scripts" / "gerar-certificados-dev.py"
    output = tmp_path / "certificados"
    first = subprocess.run(
        [sys.executable, str(script), "--output", str(output)],
        cwd=PROJECT_ROOT,
        capture_output=True,
        text=True,
        timeout=60,
    )
    assert first.returncode == 0, first.stderr
    assert "CA de desenvolvimento" in first.stdout
    key_text = (output / "server.key").read_text(encoding="utf-8")
    assert "PRIVATE KEY" not in first.stdout
    assert key_text not in first.stdout
    second = subprocess.run(
        [sys.executable, str(script), "--output", str(output)],
        cwd=PROJECT_ROOT,
        capture_output=True,
        text=True,
        timeout=60,
    )
    assert second.returncode == 1
    assert "Já existem certificados" in second.stdout
    forced = subprocess.run(
        [sys.executable, str(script), "--output", str(output), "--force"],
        cwd=PROJECT_ROOT,
        capture_output=True,
        text=True,
        timeout=60,
    )
    assert forced.returncode == 0
    assert (output / "ca.pem").is_file() and (output / "server.pem").is_file()
