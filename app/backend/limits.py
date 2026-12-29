"""Limite do corpo das requisições, aplicado antes de qualquer interpretação."""
from __future__ import annotations

import re

from starlette.responses import JSONResponse

from app.services.anexo_rules import MAX_FILE

# Suficiente para um lote de 5.000 linhas de importação.
MAX_BODY_BYTES = 2 * 1024 * 1024
_UPLOAD = re.compile(r"^/api/v1/(atestados|cats)/[0-9]+/anexos$")


class BodyLimitMiddleware:
    def __init__(self, app, limit: int = MAX_BODY_BYTES):
        self.app = app
        self.limit = limit

    async def __call__(self, scope, receive, send):
        if scope["type"] != "http":
            return await self.app(scope, receive, send)
        declared = dict(scope.get("headers") or ()).get(b"content-length", b"")
        upload = scope.get("method") == "POST" and _UPLOAD.match(scope.get("path", ""))
        if declared.isdigit() and int(declared) > (MAX_FILE if upload else self.limit):
            return await self._reject(scope, receive, send)
        if upload:
            # O envio de anexo não é acumulado aqui: a rota autentica antes de
            # ler o corpo e aplica o limite enquanto lê.
            return await self.app(scope, receive, send)
        messages, size = [], 0
        while True:
            message = await receive()
            messages.append(message)
            if message["type"] != "http.request":
                break
            size += len(message.get("body", b""))
            if size > self.limit:
                return await self._reject(scope, receive, send)
            if not message.get("more_body"):
                break

        async def replay():
            return messages.pop(0) if messages else await receive()

        await self.app(scope, replay, send)

    async def _reject(self, scope, receive, send):
        response = JSONResponse(
            status_code=413,
            content={"erro": {"codigo": "requisicao_muito_grande",
                              "mensagem": "Requisição excede o tamanho permitido."}},
            headers={"Cache-Control": "no-store", "X-Content-Type-Options": "nosniff"},
        )
        await response(scope, receive, send)
