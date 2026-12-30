"""Data e hora operacionais (horário de Brasília).

Os timestamps técnicos (auditoria, sessões) continuam em UTC. Datas de negócio,
nomes de arquivo e o que é exibido ao usuário usam este módulo, sem depender do
fuso do sistema operacional ou do container.
"""
from __future__ import annotations

from datetime import date, datetime, timedelta, timezone

ZONE_NAME = "America/Sao_Paulo"


def _zone():
    try:
        from zoneinfo import ZoneInfo
        return ZoneInfo(ZONE_NAME)
    except (ImportError, KeyError, OSError):
        # Sem a base de fusos (Windows sem o pacote tzdata): o Brasil não adota
        # horário de verão desde 2019, então UTC-3 fixo é o equivalente atual.
        return timezone(timedelta(hours=-3), ZONE_NAME)


ZONE = _zone()


def now(instant: float | None = None) -> datetime:
    """Momento atual (ou o timestamp informado) no fuso operacional."""
    if instant is None:
        return datetime.now(ZONE)
    return datetime.fromtimestamp(instant, ZONE)


def today(instant: float | None = None) -> date:
    return now(instant).date()


def from_utc_text(value: str) -> datetime:
    """Converte um CURRENT_TIMESTAMP do SQLite (UTC) para o fuso operacional."""
    parsed = datetime.strptime(value, "%Y-%m-%d %H:%M:%S").replace(tzinfo=timezone.utc)
    return parsed.astimezone(ZONE)
