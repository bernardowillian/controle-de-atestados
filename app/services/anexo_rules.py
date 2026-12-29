"""Validação de anexos, pura (sem banco): usada pelo servidor e pelo cliente."""
from pathlib import Path

from app.services.errors import RuleError

MAX_FILE = 10 * 1024 * 1024
EXTENSIONS = {".pdf", ".jpg", ".jpeg", ".png"}
# Nomes reservados pelo Windows: o anexo precisa poder ser salvo na estação.
_RESERVED = {"con", "prn", "aux", "nul", *(f"com{i}" for i in range(10)),
             *(f"lpt{i}" for i in range(10))}


def signature_matches(data, suffix):
    if suffix == ".pdf":
        return data.startswith(b"%PDF-")
    if suffix in (".jpg", ".jpeg"):
        return data.startswith(b"\xff\xd8\xff")
    if suffix == ".png":
        return data.startswith(b"\x89PNG\r\n\x1a\n")
    return False


def check_name(name):
    """O nome é só um rótulo: nunca é usado como caminho no servidor."""
    suffix = Path(name).suffix.lower() if name else ""
    if (not name or len(name) > 255 or not name.isprintable() or name != name.strip()
            or any(c in name for c in '/\\:*?"<>|') or name.startswith(".") or name.endswith(".")
            or name.split(".")[0].lower() in _RESERVED):
        raise RuleError("Nome de arquivo inválido ou muito longo.", code="nome_arquivo_invalido")
    if suffix not in EXTENSIONS:
        raise RuleError("Selecione um PDF, JPG, JPEG ou PNG.", code="formato_nao_permitido")
    return suffix


def check_size(size):
    if not 0 < size <= MAX_FILE:
        raise RuleError("O arquivo deve ter até 10 MiB e não pode estar vazio.",
                        code="arquivo_invalido")


def check_file(name, data):
    suffix = check_name(name)
    check_size(len(data))
    if not signature_matches(data, suffix):
        raise RuleError("O conteúdo não corresponde ao tipo de arquivo informado.",
                        code="conteudo_incompativel")
    return suffix
