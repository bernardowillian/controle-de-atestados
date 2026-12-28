"""Respostas automáticas para os diálogos padronizados do cliente 2.0."""
from types import SimpleNamespace

from app.views import dialogs

PIN_TITLE, OPERATOR_PIN = "Confirmar operação", "083619"


def install(monkeypatch):
    """Confirma confirmações; nos demais diálogos devolve a opção neutra.

    `answers[título]` troca a resposta; `log` guarda (título, mensagem, rótulos).
    """
    log, answers = [], {}

    def show(parent, kind, title, message, buttons, *, cancel=None, focus=None):
        log.append((title, message, [b[0] for b in buttons]))
        if title in answers:
            return answers[title]
        return True if any(b[1] is True for b in buttons) else cancel

    def ask_pin(parent):
        log.append((PIN_TITLE, "", ["Cancelar", "Confirmar"]))
        return answers.get(PIN_TITLE, OPERATOR_PIN)

    monkeypatch.setattr(dialogs, "show", show)
    monkeypatch.setattr(dialogs, "ask_pin", ask_pin)
    return SimpleNamespace(log=log, answers=answers, titles=lambda: [entry[0] for entry in log])
