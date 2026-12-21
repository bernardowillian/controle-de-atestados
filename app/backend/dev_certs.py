"""Certificados TLS exclusivos de desenvolvimento (gerados fora do versionamento).

Produz uma CA local e um certificado de servidor com SAN para loopback. O CA
não é confiável no sistema operacional: o cliente o recebe explicitamente por
`SST_CA_BUNDLE`, mantendo a validação TLS ativa.
"""
from __future__ import annotations

import ipaddress
import os
from datetime import datetime, timedelta, timezone
from pathlib import Path

from cryptography import x509
from cryptography.hazmat.primitives import hashes, serialization
from cryptography.hazmat.primitives.asymmetric import rsa
from cryptography.x509.oid import ExtendedKeyUsageOID, NameOID

from app.services.storage import private_directory

CA_CERT_NAME = "ca.pem"
CA_KEY_NAME = "ca.key"
SERVER_CERT_NAME = "server.pem"
SERVER_KEY_NAME = "server.key"


def _write_private(path: Path, data: bytes) -> None:
    path.write_bytes(data)
    if os.name == "posix":
        os.chmod(path, 0o600)


def _name(common_name: str) -> x509.Name:
    return x509.Name(
        [
            x509.NameAttribute(NameOID.ORGANIZATION_NAME, "Gaucha Controle Desenvolvimento"),
            x509.NameAttribute(NameOID.COMMON_NAME, common_name),
        ]
    )


def generate_dev_certificates(
    directory: Path | str,
    *,
    force: bool = False,
    sans: list[str] | None = None,
    valid_days: int = 30,
) -> dict[str, Path]:
    """Gera CA e certificado de servidor em `directory`.

    `sans` permite restringir os nomes (usado em testes de hostname). Por
    padrão inclui `localhost`, `127.0.0.1` e `::1`.
    """
    directory = Path(directory)
    files = {
        "ca": directory / CA_CERT_NAME,
        "ca_key": directory / CA_KEY_NAME,
        "cert": directory / SERVER_CERT_NAME,
        "key": directory / SERVER_KEY_NAME,
    }
    if any(path.exists() for path in files.values()):
        if not force:
            raise FileExistsError(
                "Já existem certificados de desenvolvimento na pasta; use force=True para substituir."
            )
        for path in files.values():
            if path.exists():
                path.unlink()
    private_directory(directory)

    now = datetime.now(timezone.utc)
    ca_key = rsa.generate_private_key(public_exponent=65537, key_size=2048)
    ca_subject = _name("Gaucha Controle Dev CA")
    ca_cert = (
        x509.CertificateBuilder()
        .subject_name(ca_subject)
        .issuer_name(ca_subject)
        .public_key(ca_key.public_key())
        .serial_number(x509.random_serial_number())
        .not_valid_before(now - timedelta(days=1))
        .not_valid_after(now + timedelta(days=max(1, valid_days)))
        .add_extension(x509.BasicConstraints(ca=True, path_length=0), critical=True)
        .add_extension(
            x509.KeyUsage(
                digital_signature=True,
                content_commitment=False,
                key_encipherment=False,
                data_encipherment=False,
                key_agreement=False,
                key_cert_sign=True,
                crl_sign=True,
                encipher_only=False,
                decipher_only=False,
            ),
            critical=True,
        )
        .add_extension(
            x509.SubjectKeyIdentifier.from_public_key(ca_key.public_key()),
            critical=False,
        )
        .sign(ca_key, hashes.SHA256())
    )

    server_key = rsa.generate_private_key(public_exponent=65537, key_size=2048)
    server_public = server_key.public_key()
    names = list(sans) if sans is not None else ["localhost", "127.0.0.1", "::1"]
    general_names: list[x509.GeneralName] = []
    for value in names:
        try:
            general_names.append(x509.IPAddress(ipaddress.ip_address(value)))
        except ValueError:
            general_names.append(x509.DNSName(value))
    if not general_names:
        general_names = [x509.DNSName("localhost")]
    server_cert = (
        x509.CertificateBuilder()
        .subject_name(_name("localhost"))
        .issuer_name(ca_subject)
        .public_key(server_public)
        .serial_number(x509.random_serial_number())
        .not_valid_before(now - timedelta(days=1))
        .not_valid_after(now + timedelta(days=max(1, valid_days)))
        .add_extension(x509.BasicConstraints(ca=False, path_length=None), critical=True)
        .add_extension(
            x509.KeyUsage(
                digital_signature=True,
                content_commitment=False,
                key_encipherment=True,
                data_encipherment=False,
                key_agreement=False,
                key_cert_sign=False,
                crl_sign=False,
                encipher_only=False,
                decipher_only=False,
            ),
            critical=True,
        )
        .add_extension(
            x509.ExtendedKeyUsage([ExtendedKeyUsageOID.SERVER_AUTH]), critical=False
        )
        .add_extension(x509.SubjectAlternativeName(general_names), critical=False)
        .add_extension(
            x509.SubjectKeyIdentifier.from_public_key(server_public), critical=False
        )
        .add_extension(
            x509.AuthorityKeyIdentifier.from_issuer_public_key(ca_key.public_key()),
            critical=False,
        )
        .sign(ca_key, hashes.SHA256())
    )

    _write_private(
        files["ca"],
        ca_cert.public_bytes(serialization.Encoding.PEM),
    )
    _write_private(
        files["ca_key"],
        ca_key.private_bytes(
            serialization.Encoding.PEM,
            serialization.PrivateFormat.PKCS8,
            serialization.NoEncryption(),
        ),
    )
    _write_private(
        files["cert"],
        server_cert.public_bytes(serialization.Encoding.PEM),
    )
    _write_private(
        files["key"],
        server_key.private_bytes(
            serialization.Encoding.PEM,
            serialization.PrivateFormat.PKCS8,
            serialization.NoEncryption(),
        ),
    )
    return files
