"""Camada HTTP centralizada (httpx) com TLS obrigatório e token só em memória."""
from __future__ import annotations

import base64
from contextvars import ContextVar
import hashlib
import ssl
import threading

import httpx

from app import __version__
from app.client.config import ClientConfig
from app.compat import API_CONTRACT, SERVICE
from app.client.errors import (
    ApiError,
    AuthenticationError,
    ClientClosedError,
    EnvironmentMismatchError,
    IncompatibleServerError,
    PinChangeRequiredError,
    ServerTimeoutError,
    ServerUnavailableError,
    SessionExpiredError,
    TlsError,
    TransferCancelled,
)


def _is_tls_error(exc: BaseException) -> bool:
    current: BaseException | None = exc
    for _ in range(6):
        if current is None:
            break
        if isinstance(current, ssl.SSLError):
            return True
        if "SSL" in type(current).__name__ or "Certificate" in type(current).__name__:
            return True
        current = current.__cause__ or current.__context__
    return False


class ApiClient:
    """Cliente síncrono; a UI deve chamá-lo fora da thread principal."""

    def __init__(self, config: ClientConfig):
        self.config = config.validated()
        self._token: str | None = None
        self._session_generation = 0
        self._closed = False
        self._lock = threading.RLock()
        self._scheduled_generation = ContextVar("scheduled_generation", default=None)
        self._inflight = 0
        self._client = httpx.Client(
            base_url=self.config.base_url,
            timeout=httpx.Timeout(
                connect=self.config.connect_timeout,
                read=self.config.read_timeout,
                write=self.config.write_timeout,
                pool=self.config.pool_timeout,
            ),
            verify=self.config.verify,
            follow_redirects=False,
            trust_env=False,
            headers={
                "User-Agent": f"GauchaControle/{__version__}",
                "Accept": "application/json",
            },
        )

    def __repr__(self) -> str:
        return f"ApiClient(base_url={self.config.base_url!r}, authenticated={self.is_authenticated})"

    @property
    def is_authenticated(self) -> bool:
        return self._token is not None

    @property
    def session_generation(self) -> int:
        return self._session_generation

    def clear_session(self, generation: int | None = None) -> bool:
        """Descarta o token apenas da memória (sem persistência).

        Quando `generation` é informada, só limpa se ainda corresponde à sessão
        atual; respostas antigas nunca encerram uma sessão mais nova.
        """
        with self._lock:
            if generation is not None and generation != self._session_generation:
                return False
            self._token = None
            self._session_generation += 1
            return True

    def for_current_session(self, operation):
        """Vincula a operação à geração da tela antes de entrar na fila."""
        generation = self.session_generation
        def run():
            marker = self._scheduled_generation.set(generation)
            try:
                return operation()
            finally:
                self._scheduled_generation.reset(marker)
        return run

    def _headers(
        self, idempotency_key: str | None = None, *, include_auth: bool = True
    ) -> dict[str, str]:
        headers: dict[str, str] = {}
        if include_auth and self._token:
            headers["Authorization"] = f"Bearer {self._token}"
        if idempotency_key:
            headers["Idempotency-Key"] = str(idempotency_key)
        return headers

    def _error_payload(self, response: httpx.Response, default_message: str):
        try:
            data = response.json()
            error = data.get("erro", {}) if isinstance(data, dict) else {}
            code = str(error.get("codigo") or f"http_{response.status_code}")
            message = str(error.get("mensagem") or default_message)
        except Exception:
            code = f"http_{response.status_code}"
            message = default_message
        retry_raw = response.headers.get("Retry-After")
        try:
            retry_after = int(retry_raw) if retry_raw else None
        except ValueError:
            retry_after = None
        return code, message, retry_after

    @staticmethod
    def _error_details(response: httpx.Response) -> dict:
        try:
            details = response.json()["erro"].get("detalhes")
        except Exception:
            return {}
        return details if isinstance(details, dict) else {}

    def _send(
        self,
        method: str,
        path: str,
        *,
        json: dict | None = None,
        params: dict | None = None,
        headers: dict | None = None,
        content=None,
        on_chunk=None,
        timeout=None,
    ) -> httpx.Response:
        with self._lock:
            if self._closed:
                raise ClientClosedError("Cliente encerrado.")
            self._inflight += 1
        try:
            if on_chunk is None:
                extra = {} if timeout is None else {"timeout": timeout}
                return self._client.request(
                    method, path, json=json, params=params, headers=headers, content=content,
                    **extra
                )
            with self._client.stream(method, path, params=params, headers=headers) as response:
                body = bytearray()
                for chunk in response.iter_bytes(65536):
                    body.extend(chunk)
                    on_chunk(len(body))
                return httpx.Response(response.status_code, headers={
                    k: v for k, v in response.headers.items()
                    if k.lower() not in ("content-encoding", "content-length", "transfer-encoding")
                }, content=bytes(body))
        except httpx.TimeoutException as exc:
            raise ServerTimeoutError(
                "Tempo limite excedido ao comunicar com o servidor."
            ) from exc
        except httpx.ConnectError as exc:
            if _is_tls_error(exc):
                raise TlsError(
                    "Certificado TLS do servidor não confiável ou incompatível."
                ) from exc
            raise ServerUnavailableError(
                "Servidor indisponível. Verifique a conexão e tente novamente."
            ) from exc
        except httpx.TransportError as exc:
            if _is_tls_error(exc):
                raise TlsError(
                    "Certificado TLS do servidor não confiável ou incompatível."
                ) from exc
            raise ServerUnavailableError(
                "Servidor indisponível. Verifique a conexão e tente novamente."
            ) from exc
        except httpx.HTTPError as exc:
            raise ServerUnavailableError(
                "Falha de comunicação com o servidor."
            ) from exc

        finally:
            with self._lock:
                self._inflight -= 1
                close_transport = self._closed and not self._inflight
            if close_transport:
                self._client.close()

    def _request(
        self,
        method: str,
        path: str,
        *,
        json: dict | None = None,
        params: dict | None = None,
        idempotency_key: str | None = None,
        login_request: bool = False,
        require_auth: bool = True,
        expected_generation: int | None = None,
        content=None,
        extra_headers: dict | None = None,
        on_chunk=None,
        binary: bool = False,
        timeout=None,
    ):
        with self._lock:
            if require_auth and not self._token:
                raise SessionExpiredError("Sessão expirada. Entre novamente.")
            request_generation = self._session_generation
            scheduled = self._scheduled_generation.get()
            if any(g is not None and g != request_generation for g in (expected_generation, scheduled)):
                raise SessionExpiredError("Sessão substituída.")
            headers = self._headers(idempotency_key, include_auth=require_auth)
        headers.update(extra_headers or {})
        response = self._send(method, path, json=json, params=params, headers=headers,
                              content=content, on_chunk=on_chunk, timeout=timeout)
        if require_auth and self.session_generation != request_generation:
            error = SessionExpiredError("Resposta de uma sessão anterior.")
            error.stale = True
            raise error
        if response.status_code == 401:
            code, message, _ = self._error_payload(response, "Usuário ou PIN inválidos.")
            if login_request:
                raise AuthenticationError(message)
            if code == "confirmacao_invalida":
                # Reautenticação sensível recusada: a sessão continua válida.
                raise ApiError(401, code, message)
            current = require_auth and self.clear_session(request_generation)
            error = SessionExpiredError("Sessão expirada. Entre novamente.")
            if not current:
                error.stale = True
            raise error
        if response.status_code == 403:
            code, message, _ = self._error_payload(response, "Acesso não autorizado.")
            if code == "troca_pin_obrigatoria":
                raise PinChangeRequiredError(message)
            raise ApiError(403, code, message)
        if not (200 <= response.status_code < 300):
            code, message, retry_after = self._error_payload(
                response, "Não foi possível concluir a operação."
            )
            if response.status_code == 429:
                raise ApiError(429, code, message, retry_after=retry_after)
            raise ApiError(response.status_code, code, message,
                           details=self._error_details(response))
        if on_chunk is not None or binary:
            digest = response.headers.get("X-Arquivo-SHA256", "")
            if hashlib.sha256(response.content).hexdigest() != digest:
                raise ApiError(502, "resposta_invalida", "O arquivo chegou incompleto ou alterado.")
            return response.content
        if response.status_code == 204 or not response.content:
            return {}
        try:
            data = response.json()
        except Exception as exc:
            raise ApiError(
                502, "resposta_invalida", "Resposta inválida do servidor."
            ) from exc
        if not isinstance(data, dict):
            raise ApiError(502, "resposta_invalida", "Resposta inválida do servidor.")
        return data

    def health(self) -> dict:
        """Disponibilidade e identidade do servidor; recusa o incompatível."""
        data = self._request("GET", "/api/v1/health", require_auth=False)
        if data.get("servico") != SERVICE:
            raise IncompatibleServerError(
                "O endereço configurado não é o servidor do Controle de Atestados.")
        contract = data.get("contrato")
        if contract != API_CONTRACT:
            newer = isinstance(contract, int) and contract > API_CONTRACT
            raise IncompatibleServerError(
                "Esta versão do aplicativo é antiga para o servidor. Instale a versão atual."
                if newer else
                "O servidor está desatualizado para este aplicativo. Avise a administração.")
        environment = data.get("ambiente")
        expected = self.config.ambiente
        # Sem ambiente configurado (código-fonte), produção continua vetada.
        if environment != expected if expected else environment == "producao":
            raise EnvironmentMismatchError(
                "O servidor pertence a outro ambiente. A conexão foi bloqueada.")
        return data

    def login(self, username: str, pin: str) -> dict:
        # Um novo login nunca reutiliza token anterior e invalida respostas
        # pendentes da sessão anterior.
        with self._lock:
            self._token = None
            self._session_generation += 1
            attempt_generation = self._session_generation
        self.health()  # ambiente e contrato conferidos antes de o PIN sair da estação
        data = self._request(
            "POST",
            "/api/v1/auth/login",
            json={"username": username, "pin": pin},
            login_request=True,
            require_auth=False,
        )
        with self._lock:
            if self._closed or self._session_generation != attempt_generation:
                raise SessionExpiredError("Autenticação substituída por outra sessão.")
            token = data.get("token")
            if not isinstance(token, str) or not token:
                raise ApiError(502, "resposta_invalida", "Resposta inválida do servidor.")
            self._token = token
            self._session_generation += 1
            return {key: value for key, value in data.items() if key != "token"}

    def logout(self) -> dict:
        generation = self.session_generation
        try:
            return self._request("POST", "/api/v1/auth/logout", expected_generation=generation)
        finally:
            self.clear_session(generation)

    def me(self) -> dict:
        return self._request("GET", "/api/v1/auth/me")

    def change_pin(self, pin_atual: str, novo_pin: str) -> dict:
        return self._request(
            "POST",
            "/api/v1/auth/change-pin",
            json={"pin_atual": pin_atual, "novo_pin": novo_pin},
        )

    def list_users(self) -> list[dict]:
        data = self._request("GET", "/api/v1/users")
        users = data.get("usuarios", [])
        return users if isinstance(users, list) else []

    def create_user(
        self,
        nome: str,
        login: str,
        pin: str,
        confirmacao_pin: str,
        idempotency_key: str | None = None,
    ) -> dict:
        data = self._request(
            "POST",
            "/api/v1/users",
            json={"nome": nome, "login": login, "pin": pin,
                  "confirmacao_pin": confirmacao_pin},
            idempotency_key=idempotency_key,
        )
        return data.get("usuario", {})

    def update_user(
        self,
        user_id: int,
        *,
        nome: str | None = None,
        login: str | None = None,
        ativo: bool | None = None,
        confirmacao_pin: str | None = None,
        idempotency_key: str | None = None,
    ) -> dict:
        payload: dict = {}
        if confirmacao_pin is not None:
            payload["confirmacao_pin"] = confirmacao_pin
        if nome is not None:
            payload["nome"] = nome
        if login is not None:
            payload["login"] = login
        if ativo is not None:
            payload["ativo"] = ativo
        data = self._request(
            "PUT",
            f"/api/v1/users/{int(user_id)}",
            json=payload,
            idempotency_key=idempotency_key,
        )
        return data.get("usuario", {})

    def deactivate_user(
        self,
        user_id: int,
        confirmacao_pin: str,
        idempotency_key: str | None = None,
    ) -> dict:
        data = self._request(
            "DELETE",
            f"/api/v1/users/{int(user_id)}",
            json={"confirmacao_pin": confirmacao_pin},
            idempotency_key=idempotency_key,
        )
        return data.get("usuario", {})

    def reset_pin(
        self,
        user_id: int,
        novo_pin: str,
        confirmacao_pin: str,
        idempotency_key: str | None = None,
    ) -> dict:
        data = self._request(
            "POST",
            f"/api/v1/users/{int(user_id)}/reset-pin",
            json={"novo_pin": novo_pin, "confirmacao_pin": confirmacao_pin},
            idempotency_key=idempotency_key,
        )
        return data.get("usuario", {})

    def list_audit(self, limit: int = 200) -> list[dict]:
        data = self._request("GET", "/api/v1/auditoria", params={"limit": int(limit)})
        events = data.get("eventos", [])
        return events if isinstance(events, list) else []

    # -- cadastros ---------------------------------------------------------
    # `resource`: "unidades", "cargos", "medicos" ou "funcionarios".
    @staticmethod
    def _resource(resource: str) -> str:
        if resource not in ("unidades", "cargos", "medicos", "funcionarios"):
            raise ValueError("Cadastro inválido.")
        return f"/api/v1/{resource}"

    def list_records(self, resource: str, **filters) -> dict:
        params = {key: value for key, value in filters.items() if value not in (None, "")}
        return self._request("GET", self._resource(resource), params=params or None)

    def create_record(self, resource: str, data: dict, *, idempotency_key: str) -> dict:
        return self._request("POST", self._resource(resource), json=data,
                             idempotency_key=idempotency_key).get("registro", {})

    def update_record(self, resource: str, record_id: int, data: dict, *,
                      idempotency_key: str) -> dict:
        return self._request("PUT", f"{self._resource(resource)}/{int(record_id)}", json=data,
                             idempotency_key=idempotency_key).get("registro", {})

    def delete_record(self, resource: str, record_id: int, versao: int, *,
                      idempotency_key: str) -> dict:
        return self._request("DELETE", f"{self._resource(resource)}/{int(record_id)}",
                             json={"versao": int(versao)}, idempotency_key=idempotency_key)

    def employee_dependencies(self, employee_id: int) -> dict:
        return self._request("GET", f"/api/v1/funcionarios/{int(employee_id)}/dependencias")

    def revision(self) -> int:
        return int(self._request("GET", "/api/v1/revisao").get("revisao", 0))

    def search_cid(self, query: str = "", origin: str = "") -> dict:
        return self._request("GET", "/api/v1/cid/search", params={"q": query, "origem": origin})

    def add_manual_cid(self, code: str, description: str, *, idempotency_key: str) -> str:
        return self._request("POST", "/api/v1/cid/manual",
                             json={"codigo": code, "descricao": description},
                             idempotency_key=idempotency_key).get("codigo", "")

    def cid_status(self) -> dict:
        return self._request("GET", "/api/v1/cid/status")

    def preview_cid_import(self, data: dict) -> dict:
        return self._request("POST", "/api/v1/cid/import/previa", json=data)

    def apply_cid_import(self, data: dict, *, idempotency_key: str) -> dict:
        return self._request("POST", "/api/v1/cid/import", json=data,
                             idempotency_key=idempotency_key)

    def preview_import(self, data: dict) -> dict:
        return self._request("POST", "/api/v1/funcionarios/import/previa", json=data)

    def apply_import(self, data: dict, *, idempotency_key: str) -> dict:
        return self._request("POST", "/api/v1/funcionarios/import", json=data,
                             idempotency_key=idempotency_key)

    # -- atestados, CAT e anexos ----------------------------------------------
    # `resource`: "atestados" ou "cats".
    @staticmethod
    def _records(resource: str) -> str:
        if resource not in ("atestados", "cats"):
            raise ValueError("Registro inválido.")
        return f"/api/v1/{resource}"

    def list_documents(self, resource: str) -> dict:
        return self._request("GET", self._records(resource))

    def search_documents(self, resource: str, filters: dict) -> dict:
        return self._request("POST", f"{self._records(resource)}/pesquisa", json=filters)

    def cat_targets(self) -> dict:
        return self._request("GET", "/api/v1/cats/atestados-vinculaveis")

    def document(self, resource: str, record_id: int) -> dict:
        return self._request("GET", f"{self._records(resource)}/{int(record_id)}")["registro"]

    def create_document(self, resource: str, data: dict, *, idempotency_key: str) -> dict:
        return self._request("POST", self._records(resource), json=data,
                             idempotency_key=idempotency_key).get("registro", {})

    def update_document(self, resource: str, record_id: int, data: dict, *,
                        idempotency_key: str) -> dict:
        return self._request("PUT", f"{self._records(resource)}/{int(record_id)}", json=data,
                             idempotency_key=idempotency_key).get("registro", {})

    def delete_document(self, record_id: int, versao: int, attachments: list,
                        *, idempotency_key: str) -> dict:
        return self._request("DELETE", f"/api/v1/atestados/{int(record_id)}",
                             json={"versao": int(versao), "anexos": list(attachments)},
                             idempotency_key=idempotency_key)

    def list_attachments(self, resource: str, record_id: int) -> list[dict]:
        return self._request(
            "GET", f"{self._records(resource)}/{int(record_id)}/anexos").get("itens", [])

    def upload_attachment(self, resource: str, record_id: int, name: str, data: bytes, *,
                          idempotency_key: str, progress=None, cancel=None) -> int:
        """Envia em blocos. Cancelar antes do último bloco não grava nada no servidor."""
        def blocks():
            for start in range(0, len(data), 65536):
                if cancel is not None and cancel.is_set():
                    raise TransferCancelled("Envio cancelado.")
                yield data[start:start + 65536]
                if progress is not None:
                    progress(min(len(data), start + 65536), len(data))

        return self._request(
            "POST", f"{self._records(resource)}/{int(record_id)}/anexos",
            idempotency_key=idempotency_key, content=blocks(),
            extra_headers={
                "Content-Type": "application/octet-stream",
                "Content-Length": str(len(data)),
                "X-Arquivo-Nome": base64.urlsafe_b64encode(name.encode("utf-8")).decode("ascii"),
                "X-Arquivo-SHA256": hashlib.sha256(data).hexdigest(),
            })["anexo"]["id"]

    def download_attachment(self, resource: str, record_id: int, attachment_id: int, *,
                            purpose: str = "salvar", progress=None, cancel=None) -> bytes:
        def received(size):
            if cancel is not None and cancel.is_set():
                raise TransferCancelled("Download cancelado.")
            if progress is not None:
                progress(size)

        return self._request(
            "GET",
            f"{self._records(resource)}/{int(record_id)}/anexos/{int(attachment_id)}/conteudo",
            params={"finalidade": purpose}, on_chunk=received)

    def remove_attachment(self, resource: str, record_id: int, attachment_id: int, *,
                          idempotency_key: str) -> dict:
        return self._request(
            "DELETE", f"{self._records(resource)}/{int(record_id)}/anexos/{int(attachment_id)}",
            idempotency_key=idempotency_key)

    # -- Visão Geral e relatórios -------------------------------------------------
    def revision_info(self) -> dict:
        return self._request("GET", "/api/v1/revisao")

    def management_options(self) -> dict:
        return self._request("GET", "/api/v1/gestao/opcoes")

    def overview(self, filters: dict, *, automatic: bool = False) -> dict:
        return self._request("POST", "/api/v1/visao-geral", json=filters,
                             extra_headers={"X-Consulta-Automatica": "1"} if automatic else None)

    def calendar(self, filters: dict, *, automatic: bool = False) -> dict:
        return self._request("POST", "/api/v1/visao-geral/calendario", json=filters,
                             extra_headers={"X-Consulta-Automatica": "1"} if automatic else None)

    def indicator_detail(self, filters: dict) -> dict:
        return self._request("POST", "/api/v1/visao-geral/detalhes", json=filters)

    def report(self, filters: dict) -> dict:
        return self._request("POST", "/api/v1/relatorios", json=filters,
                             timeout=self._long_timeout())

    def export_report(self, filters: dict) -> bytes:
        """Arquivo completo, conferido pelo SHA-256; quem chama decide onde salvar."""
        return self._request("POST", "/api/v1/relatorios/exportar", json=filters, binary=True,
                             timeout=self._long_timeout())

    # -- backup, preferências e sistema --------------------------------------------
    def system_info(self) -> dict:
        return self._request("GET", "/api/v1/sistema")

    def preferences(self) -> dict:
        return self._request("GET", "/api/v1/preferencias")

    def save_preferences(self, data: dict) -> dict:
        return self._request("PUT", "/api/v1/preferencias", json=data)

    def backup_history(self, page: int = 1, *, automatic: bool = False) -> dict:
        return self._request("GET", "/api/v1/backups", params={"pagina": int(page)},
                             extra_headers={"X-Consulta-Automatica": "1"} if automatic else None)

    def request_backup(self, *, idempotency_key: str) -> dict:
        return self._request("POST", "/api/v1/backups", idempotency_key=idempotency_key)

    def backup_status(self, operation: str) -> dict:
        return self._request("GET", f"/api/v1/backups/{operation}")

    def cancel_backup(self, operation: str) -> dict:
        return self._request("POST", f"/api/v1/backups/{operation}/cancelar")

    def confirm_backup(self, operation: str, sha256: str, size: int) -> dict:
        return self._request("POST", f"/api/v1/backups/{operation}/confirmar",
                             json={"sha256": sha256, "tamanho": size})

    def download_backup(self, operation: str, write, *, cancel=None) -> None:
        """Entrega o arquivo em blocos a `write`, sem acumulá-lo na memória."""
        with self._lock:
            if self._closed:
                raise ClientClosedError("Cliente encerrado.")
            if not self._token:
                raise SessionExpiredError("Sessão expirada. Entre novamente.")
            generation = self._session_generation
            if self._scheduled_generation.get() not in (None, generation):
                raise SessionExpiredError("Sessão substituída.")
            headers = self._headers()
            self._inflight += 1
        try:
            timeout = httpx.Timeout(connect=self.config.connect_timeout,
                                    read=max(60.0, self.config.read_timeout),
                                    write=self.config.write_timeout,
                                    pool=self.config.pool_timeout)
            with self._client.stream("GET", f"/api/v1/backups/{operation}/conteudo",
                                     headers=headers, timeout=timeout) as response:
                if response.status_code == 401:
                    self.clear_session(generation)
                    raise SessionExpiredError("Sessão expirada. Entre novamente.")
                if response.status_code != 200:
                    response.read()
                    code, message, _ = self._error_payload(
                        response, "Não foi possível transferir o backup.")
                    raise ApiError(response.status_code, code, message)
                for chunk in response.iter_bytes(256 * 1024):
                    if cancel is not None and cancel.is_set():
                        raise TransferCancelled("Backup cancelado.")
                    if self.session_generation != generation:
                        raise SessionExpiredError("Sessão substituída.")
                    write(chunk)
        except httpx.TimeoutException as exc:
            raise ServerTimeoutError("A transferência excedeu o tempo limite.") from exc
        except httpx.HTTPError as exc:
            if _is_tls_error(exc):
                raise TlsError("Certificado TLS do servidor não confiável.") from exc
            raise ServerUnavailableError("A conexão caiu durante a transferência.") from exc
        finally:
            with self._lock:
                self._inflight -= 1
                close_transport = self._closed and not self._inflight
            if close_transport:
                self._client.close()

    def _long_timeout(self):
        return httpx.Timeout(connect=self.config.connect_timeout,
                             read=max(90.0, self.config.read_timeout),
                             write=self.config.write_timeout, pool=self.config.pool_timeout)

    def close(self) -> None:
        with self._lock:
            if self._closed:
                return
            self._closed = True
            self.clear_session()
            if self._inflight:
                return
        self._client.close()

    def __enter__(self):
        return self

    def __exit__(self, exc_type, exc, tb):
        self.close()
        return False
