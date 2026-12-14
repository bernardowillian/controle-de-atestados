"""Identidade da sessão da interface, sem credenciais em logs."""
from contextvars import ContextVar

actor = ContextVar("audit_actor", default="sistema")
