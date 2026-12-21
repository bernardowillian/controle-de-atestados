"""Executor limitado de operações de rede; callbacks somente na thread do Tk."""
from __future__ import annotations

from concurrent.futures import ThreadPoolExecutor



class BackgroundRunner:
    """Executa chamadas bloqueantes fora da thread principal.

    Futuros são consultados por `root.after` na tela, portanto
    os callbacks sempre rodam na thread principal do Tk.
    """

    def __init__(self, root, max_workers: int = 2, poll_ms: int = 25):
        self.root = root
        self.poll_ms = poll_ms
        self._pending = {}
        self._executor = ThreadPoolExecutor(
            max_workers=max(1, min(4, int(max_workers))),
            thread_name_prefix="sst-rede",
        )
        self._closed = False
        self._after_id = self.root.after(self.poll_ms, self._poll)

    def submit(self, operation, on_success=None, on_error=None, *, owner=None) -> None:
        if self._closed:
            raise RuntimeError("Executor de rede encerrado.")
        if not callable(operation):
            raise TypeError("Operação inválida.")

        # Nenhuma referência a root, widgets ou callbacks no trabalho de rede.
        if owner is not None and getattr(owner, "api", None) is not None:
            operation = owner.api.for_current_session(operation)
        future = self._executor.submit(operation)
        self._pending[future] = (owner, on_success, on_error)

    def _poll(self) -> None:
        if self._closed:
            return
        for future in tuple(self._pending):
            if self._closed:
                return
            if not future.done():
                continue
            owner, success, failure = self._pending.pop(future)
            if owner is not None and not owner.winfo_exists():
                continue
            error = future.exception()
            callback = failure if error else success
            if callback is not None:
                try:
                    callback(error if error else future.result())
                except Exception as exc:
                    self.root.report_callback_exception(type(exc), exc, exc.__traceback__)
        if not self._closed:
            self._after_id = self.root.after(self.poll_ms, self._poll)

    def _alive_root(self) -> bool:
        try:
            return bool(self.root.winfo_exists())
        except Exception:
            return False

    def close(self) -> None:
        if self._closed:
            return
        self._closed = True
        try:
            if self._alive_root():
                self.root.after_cancel(self._after_id)
        except Exception:
            pass
        self._pending.clear()
        self._executor.shutdown(wait=False, cancel_futures=True)
        self.root = None
