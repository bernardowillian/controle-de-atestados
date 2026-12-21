"""Reconhecimento explícito de pares TCP confiáveis."""
import ipaddress

from app.backend.config import Settings


def _normalize_ip(value: str) -> str | None:
    candidate = str(value or "").strip()
    if not candidate or len(candidate) > 64 or "%" in candidate:
        return None
    try:
        return str(ipaddress.ip_address(candidate))
    except ValueError:
        return None


def _proxy_entry_matches(entry: str, peer: str) -> bool:
    raw = str(entry or "").strip()
    if not raw:
        return False
    if raw.lower() == "localhost":
        return str(peer).lower() == "localhost"
    try:
        network = ipaddress.ip_network(raw, strict=False)
    except ValueError:
        return False
    normalized = _normalize_ip(peer)
    if normalized is None:
        return False
    try:
        return ipaddress.ip_address(normalized) in network
    except ValueError:
        return False


def is_trusted_proxy(settings: Settings, host: str | None) -> bool:
    if not host:
        return False
    return any(
        _proxy_entry_matches(entry, host) for entry in settings.trusted_proxies
    )
