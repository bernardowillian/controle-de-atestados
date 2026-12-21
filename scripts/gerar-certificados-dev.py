"""Gera CA e certificado TLS apenas para desenvolvimento local em loopback."""
from __future__ import annotations

import argparse
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
from app.backend.dev_certs import generate_dev_certificates


def main(argv=None) -> int:
    parser = argparse.ArgumentParser(
        description="Gera certificados TLS de desenvolvimento (não versionar)."
    )
    parser.add_argument(
        "--output",
        default="certificados-dev",
        help="Pasta de saída (padrão: certificados-dev, ignorada pelo Git).",
    )
    parser.add_argument(
        "--force", action="store_true", help="Substitui certificados existentes."
    )
    parser.add_argument(
        "--days", type=int, default=30, help="Validade em dias (padrão: 30)."
    )
    args = parser.parse_args(argv)
    try:
        files = generate_dev_certificates(
            Path(args.output), force=args.force, valid_days=args.days
        )
    except FileExistsError as exc:
        print(str(exc))
        return 1
    print(f"CA de desenvolvimento: {files['ca']}")
    print(f"Certificado do servidor: {files['cert']}")
    print(f"Chave privada do servidor (não compartilhar): {files['key']}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
