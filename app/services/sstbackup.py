"""Formato `.sstbackup` versão 3: criptografia híbrida autenticada, em blocos.

    MAGIC | uint32 tamanho do cabeçalho | cabeçalho JSON | bloco 0 | ... | bloco final

* Uma chave AES-256 aleatória por arquivo, protegida pela chave pública de
  recuperação com RSA-OAEP (SHA-256). A chave privada fica fora do servidor.
* Cada bloco é AES-256-GCM. A construção é a STREAM (a mesma do formato `age`):
  o nonce leva o número do bloco e uma marca de último bloco, e o SHA-256 do
  cabeçalho entra como dado autenticado. Alterar, reordenar, remover, acrescentar
  ou truncar qualquer parte faz a autenticação falhar.
* O cabeçalho é público e não contém dado pessoal nem clínico.

Nada decifrado deve ser usado antes de `decrypt_file` terminar sem erro.
"""
from __future__ import annotations

import base64
import hashlib
import json
import os
import struct
from pathlib import Path

from cryptography.exceptions import InvalidTag
from cryptography.hazmat.primitives import hashes, serialization
from cryptography.hazmat.primitives.asymmetric import padding, rsa
from cryptography.hazmat.primitives.ciphers.aead import AESGCM

MAGIC = b"SSTBACKUP3\n"
FORMAT = 3
ALGORITHM = "RSA-OAEP-SHA256+AES-256-GCM-STREAM"
CHUNK = 1024 * 1024
TAG = 16
KEY_BITS = 3072
MAX_HEADER = 16 * 1024


class BackupFormatError(ValueError):
    """Arquivo, chave ou formato recusado. A mensagem pode ser exibida."""


def _oaep():
    return padding.OAEP(mgf=padding.MGF1(hashes.SHA256()), algorithm=hashes.SHA256(), label=None)


def key_id(public_key) -> str:
    der = public_key.public_bytes(serialization.Encoding.DER,
                                  serialization.PublicFormat.SubjectPublicKeyInfo)
    return hashlib.sha256(der).hexdigest()[:16]


def load_public_key(path):
    try:
        data = Path(path).read_bytes()
        if b"PRIVATE KEY" in data:
            raise BackupFormatError("O arquivo configurado contém uma chave privada. "
                                    "No servidor deve ficar somente a chave pública.")
        key = serialization.load_pem_public_key(data)
    except BackupFormatError:
        raise
    except (OSError, ValueError, TypeError) as exc:
        raise BackupFormatError("Chave pública de backup ausente ou inválida.") from exc
    if not isinstance(key, rsa.RSAPublicKey) or key.key_size < KEY_BITS:
        raise BackupFormatError(f"A chave pública deve ser RSA de pelo menos {KEY_BITS} bits.")
    return key


def load_private_key(path, passphrase: str):
    try:
        key = serialization.load_pem_private_key(
            Path(path).read_bytes(), password=passphrase.encode("utf-8") if passphrase else None)
    except (OSError, ValueError, TypeError) as exc:
        raise BackupFormatError("Não foi possível abrir a chave privada: verifique o arquivo "
                                "e a frase de proteção.") from exc
    if not isinstance(key, rsa.RSAPrivateKey):
        raise BackupFormatError("Chave privada de tipo não suportado.")
    return key


def generate_key_pair(passphrase: str) -> tuple[bytes, bytes, str]:
    """(privada protegida por frase, pública, identificador). Nada é gravado aqui."""
    if len(passphrase) < 12:
        raise BackupFormatError("A frase de proteção precisa ter ao menos 12 caracteres.")
    private = rsa.generate_private_key(public_exponent=65537, key_size=KEY_BITS)
    public = private.public_key()
    return (
        private.private_bytes(serialization.Encoding.PEM, serialization.PrivateFormat.PKCS8,
                              serialization.BestAvailableEncryption(passphrase.encode("utf-8"))),
        public.public_bytes(serialization.Encoding.PEM,
                            serialization.PublicFormat.SubjectPublicKeyInfo),
        key_id(public),
    )


def _nonce(counter: int, final: bool) -> bytes:
    return counter.to_bytes(11, "big") + (b"\x01" if final else b"\x00")


def encrypt_file(source, destination, public_key, metadata: dict, *,
                 progress=None, cancelled=None) -> tuple[int, str]:
    """Cifra `source` em `destination` (criado com 0600). Devolve (tamanho, SHA-256)."""
    data_key = AESGCM.generate_key(bit_length=256)
    header = json.dumps({
        **metadata, "formato": FORMAT, "algoritmo": ALGORITHM, "bloco": CHUNK,
        "chave_id": key_id(public_key),
        "chave_cifrada": base64.b64encode(public_key.encrypt(data_key, _oaep())).decode("ascii"),
    }, sort_keys=True, separators=(",", ":")).encode("utf-8")
    prefix = MAGIC + struct.pack(">I", len(header)) + header
    aad = hashlib.sha256(prefix).digest()
    cipher = AESGCM(data_key)
    digest, written, done = hashlib.sha256(), 0, 0
    total = os.path.getsize(source)
    flags = os.O_WRONLY | os.O_CREAT | os.O_EXCL
    with open(source, "rb") as reader, os.fdopen(os.open(destination, flags, 0o600), "wb") as out:
        def write(data):
            nonlocal written
            out.write(data)
            digest.update(data)
            written += len(data)

        write(prefix)
        block, counter = reader.read(CHUNK), 0
        while True:
            if cancelled is not None and cancelled():
                raise InterruptedError("cancelado")
            following = reader.read(CHUNK)
            write(cipher.encrypt(_nonce(counter, not following), block, aad))
            done += len(block)
            if progress is not None:
                progress(done, total)
            if not following:
                break
            block, counter = following, counter + 1
        out.flush()
        os.fsync(out.fileno())
    return written, digest.hexdigest()


def read_header(stream) -> tuple[dict, bytes]:
    """Lê o cabeçalho público. Devolve (campos, dado autenticado)."""
    if stream.read(len(MAGIC)) != MAGIC:
        raise BackupFormatError("Este arquivo não é um backup no formato atual (.sstbackup 3).")
    size = stream.read(4)
    if len(size) != 4 or not 0 < struct.unpack(">I", size)[0] <= MAX_HEADER:
        raise BackupFormatError("Cabeçalho do backup corrompido.")
    raw = stream.read(struct.unpack(">I", size)[0])
    try:
        header = json.loads(raw)
        if (header["formato"] != FORMAT or header["algoritmo"] != ALGORITHM
                or header["bloco"] != CHUNK):
            raise BackupFormatError("Versão de formato de backup desconhecida.")
        header["chave_id"], header["chave_cifrada"]
    except BackupFormatError:
        raise
    except (ValueError, KeyError, TypeError) as exc:
        raise BackupFormatError("Cabeçalho do backup corrompido.") from exc
    return header, hashlib.sha256(MAGIC + size + raw).digest()


def decrypt_file(source, destination, private_key) -> dict:
    """Decifra para um arquivo novo. Em qualquer falha o destino é removido."""
    corrupted = "Backup incompleto, adulterado ou corrompido."
    created = False
    try:
        with open(source, "rb") as reader:
            header, aad = read_header(reader)
            if header["chave_id"] != key_id(private_key.public_key()):
                raise BackupFormatError(
                    f"Este backup foi gerado para outra chave (identificador {header['chave_id']}).")
            try:
                data_key = private_key.decrypt(
                    base64.b64decode(header["chave_cifrada"], validate=True), _oaep())
            except (ValueError, TypeError) as exc:
                raise BackupFormatError(corrupted) from exc
            cipher = AESGCM(data_key)
            fd = os.open(destination, os.O_WRONLY | os.O_CREAT | os.O_EXCL, 0o600)
            created = True
            with os.fdopen(fd, "wb") as out:
                block, counter = reader.read(CHUNK + TAG), 0
                while True:
                    following = reader.read(CHUNK + TAG)
                    try:
                        out.write(cipher.decrypt(_nonce(counter, not following), block, aad))
                    except (InvalidTag, ValueError) as exc:
                        raise BackupFormatError(corrupted) from exc
                    if not following:
                        break
                    block, counter = following, counter + 1
        return header
    except BaseException:
        if created:
            Path(destination).unlink(missing_ok=True)
        raise
