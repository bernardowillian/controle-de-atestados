"""Shared storage and search normalization for human-entered text."""
import unicodedata

def normalize_text(value):
    return "".join(c for c in unicodedata.normalize("NFD",value.upper())
                   if not unicodedata.combining(c)).strip()

def normalize_name(value):
    return " ".join(normalize_text(value).split())

def search_key(value):
    return normalize_name(value)

def mask_cpf(value):
    digits = "".join(c for c in value if c in "0123456789")
    return (digits[:3] + ("."+digits[3:6] if len(digits)>3 else "")
            + ("."+digits[6:9] if len(digits)>6 else "")
            + ("-"+digits[9:] if len(digits)>9 else ""))
