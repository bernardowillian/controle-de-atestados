"""Operações de backup: geração centralizada, transferência, confirmação e histórico.

Estados: solicitado -> preparando -> gerado -> transferindo -> concluido,
ou falhou, cancelado, expirado. "Concluído" depende da confirmação do cliente,
depois de o arquivo estar salvo e conferido no destino escolhido por ele.

Há no máximo uma operação em andamento; não existe fila. O instantâneo em claro
só existe durante a cifragem; o arquivo cifrado é apagado ao concluir, cancelar
ou expirar, e tudo o que sobrar é removido na inicialização.
"""
from __future__ import annotations

import hashlib
import logging
import re
import shutil
import threading
import time
import uuid
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path

from app.backend import audit, idempotency
from app.backend.auth_service import authorized_read, check_session_in_tx
from app.backend.backup_snapshot import SnapshotError, check_database, take_snapshot
from app.backend.errors import ApiError
from app.database.connection import SCHEMA_VERSION, connect
from app.services import operational_time, sstbackup
from app.services.storage import private_directory

logger = logging.getLogger("controle_atestados.backup")

ACTIVE = ("solicitado", "preparando", "gerado", "transferindo")
PAGE = 20
LATE_DAYS = 3
_TEMPORARY = re.compile(r"^[0-9a-f]{32}\.(db|sstbackup)(-journal|-wal|-shm)?$")
_READ = 1024 * 1024
_CHECK_EVERY = 32  # blocos entre revalidações de sessão durante a transferência


def _marks(states) -> str:
    return ",".join("?" for _ in states)


def situation(last_concluded: float | None, now: float | None = None) -> str:
    """nunca | em_dia | pendente | atrasado, por datas do horário de Brasília."""
    if last_concluded is None:
        return "nunca"
    days = (operational_time.today(now) - operational_time.today(last_concluded)).days
    if days <= 0:
        return "em_dia"
    return "atrasado" if days > LATE_DAYS else "pendente"


def _public(row) -> dict:
    return {
        "operacao": row["operacao"], "estado": row["estado"], "usuario": row["usuario_nome"],
        "criado_em": row["criado_em"], "concluido_em": row["concluido_em"],
        "nome_arquivo": row["nome_arquivo"], "tamanho": row["tamanho"],
        "sha256": row["sha256"], "chave_id": row["chave_id"], "erro": row["erro"],
    }


class BackupManager:
    def __init__(self, config):
        self.config = config
        self.folder = Path(config.backup_tmp_dir
                           or Path(config.database_path).parent / "tmp-backup")
        self._executor = ThreadPoolExecutor(max_workers=1, thread_name_prefix="sst-backup")
        self._cancel: dict[str, threading.Event] = {}
        self._owners: dict[str, tuple[int, str]] = {}
        self._progress: dict[str, tuple[str, int, int]] = {}
        self._closing = threading.Event()

    # -- arquivos ------------------------------------------------------------
    def _path(self, operation: str, suffix: str) -> Path:
        return self.folder / f"{operation}.{suffix}"

    def _remove(self, operation: str) -> None:
        self._owners.pop(operation, None)
        for suffix in ("db", "db-journal", "db-wal", "db-shm", "sstbackup"):
            try:
                self._path(operation, suffix).unlink(missing_ok=True)
            except OSError as exc:
                logger.warning("temporario_nao_removido | op=%s | %s", operation,
                               type(exc).__name__)

    def startup(self) -> None:
        """O processo anterior morreu ou parou: nada em andamento pode continuar."""
        with connect(self.config.database_path) as db:
            if db.execute(f"SELECT 1 FROM backups WHERE estado IN ({_marks(ACTIVE)})",
                          ACTIVE).fetchone():
                db.execute("BEGIN IMMEDIATE")
                for row in db.execute(
                        f"SELECT id FROM backups WHERE estado IN ({_marks(ACTIVE)})",
                        ACTIVE).fetchall():
                    db.execute("UPDATE backups SET estado='falhou', erro='interrompido', "
                               "atualizado_em=? WHERE id=?", (time.time(), row["id"]))
                    audit.record(db, "sistema", "backup_falhou", "backups", row["id"])
        if self.folder.is_dir():
            for item in self.folder.iterdir():
                if _TEMPORARY.match(item.name) and item.is_file():
                    item.unlink(missing_ok=True)

    def close(self) -> None:
        self._closing.set()
        for event in tuple(self._cancel.values()):
            event.set()
        self._executor.shutdown(wait=True, cancel_futures=True)

    # -- estado --------------------------------------------------------------
    def expire(self, now: float | None = None) -> None:
        """Libera operações prontas e abandonadas. Só grava quando há o que expirar."""
        now = time.time() if now is None else now
        limit = now - self.config.backup_ttl_seconds
        query = ("SELECT id,operacao FROM backups WHERE estado IN ('gerado','transferindo') "
                 "AND atualizado_em < ?")
        with connect(self.config.database_path) as db:
            if not db.execute(query, (limit,)).fetchone():
                return
            db.execute("BEGIN IMMEDIATE")
            stale = db.execute(query, (limit,)).fetchall()
            for row in stale:
                db.execute("UPDATE backups SET estado='expirado', atualizado_em=? WHERE id=?",
                           (now, row["id"]))
                audit.record(db, "sistema", "backup_expirado", "backups", row["id"])
        for row in stale:
            self._remove(row["operacao"])

    def _transition(self, operation: str, states, **values) -> bool:
        values["atualizado_em"] = time.time()
        assignments = ",".join(f"{name}=?" for name in values)
        with connect(self.config.database_path) as db:
            db.execute("BEGIN IMMEDIATE")
            cursor = db.execute(
                f"UPDATE backups SET {assignments} WHERE operacao=? "
                f"AND estado IN ({_marks(states)})", (*values.values(), operation, *states))
            return cursor.rowcount == 1

    def _record(self, operation: str, actor: str, action: str) -> None:
        with connect(self.config.database_path) as db:
            row = db.execute("SELECT id FROM backups WHERE operacao=?", (operation,)).fetchone()
            audit.record(db, actor, action, "backups", row["id"])

    def _owned(self, db, session, operation: str):
        row = db.execute("SELECT * FROM backups WHERE operacao=?", (operation,)).fetchone()
        # Operação de outra pessoa é indistinguível de operação inexistente.
        if row is None or row["usuario_id"] != session.user["id"]:
            raise ApiError(404, "backup_nao_encontrado", "Operação de backup não encontrada.")
        return row

    def _write(self, session, work):
        """Mutação autorizada: revalida a sessão na mesma transação."""
        error = result = None
        with connect(self.config.database_path) as db:
            db.execute("BEGIN IMMEDIATE")
            actor_row, error = check_session_in_tx(db, self.config, session, time.time())
            if error is None:
                result = work(db, actor_row,
                              audit.actor_label(actor_row["user_id"], actor_row["login"]))
        if error is not None:
            raise error
        return result

    # -- operações -----------------------------------------------------------
    def request(self, session, key: str) -> dict:
        intent = idempotency.normalize_key(key)
        self.expire()
        public_key = self._public_key()
        self._check_space()
        operation = uuid.uuid4().hex

        abandoned: list[str] = []

        def work(db, actor_row, actor):
            existing = db.execute("SELECT * FROM backups WHERE usuario_id=? AND intencao=?",
                                  (actor_row["user_id"], intent)).fetchone()
            if existing:
                return _public(existing), False
            abandoned.extend(self._release_abandoned(db))
            busy = db.execute(
                f"SELECT usuario_nome FROM backups WHERE estado IN ({_marks(ACTIVE)})",
                ACTIVE).fetchone()
            if busy:
                raise ApiError(409, "backup_em_andamento",
                               f"Há um backup em andamento, solicitado por {busy['usuario_nome']}. "
                               "Aguarde a conclusão e tente novamente.")
            now = time.time()
            stem = f"Gaucha_Atestados_{operational_time.now(now):%Y-%m-%d_%H-%M-%S}"
            name, number = f"{stem}.sstbackup", 1
            while db.execute("SELECT 1 FROM backups WHERE nome_arquivo=?", (name,)).fetchone():
                number += 1
                name = f"{stem}_{number}.sstbackup"
            cursor = db.execute(
                """INSERT INTO backups(operacao,usuario_id,usuario_nome,intencao,estado,
                       criado_em,atualizado_em,nome_arquivo)
                   VALUES (?,?,?,?,'solicitado',?,?,?)""",
                (operation, actor_row["user_id"], actor_row["nome"], intent, now, now, name))
            audit.record(db, actor, "backup_solicitado", "backups", cursor.lastrowid)
            return _public(db.execute("SELECT * FROM backups WHERE id=?",
                                      (cursor.lastrowid,)).fetchone()), True

        result, created = self._write(session, work)
        for stale in abandoned:
            self._stop(stale)
        if created:
            # Só em memória: ao reiniciar, nada em andamento continua.
            self._owners[operation] = (session.session_id, session.token_hash)
            self._cancel[operation] = threading.Event()
            self._progress[operation] = ("preparando", 0, 0)
            actor = audit.actor_label(session.user["id"], session.user["login"])
            self._executor.submit(self._generate, operation, actor, public_key)
        return result

    def _release_abandoned(self, db) -> list[str]:
        """A sessão que pediu a cópia expirou, saiu ou foi revogada na recuperação: ela
        não pode impedir o backup dos demais, mesmo que a pessoa já tenha entrado de novo.
        A operação continua confirmável por quem já salvou o arquivo."""
        now = time.time()
        released = []
        for row in db.execute(f"SELECT id,operacao FROM backups WHERE estado IN ({_marks(ACTIVE)})",
                              ACTIVE).fetchall():
            owner = self._owners.get(row["operacao"])
            if owner is None or db.execute(
                    "SELECT 1 FROM sessoes WHERE id=? AND token_hash=? AND revogada_em IS NULL "
                    "AND expira_absoluta_em>? AND expira_inatividade_em>?",
                    (*owner, now, now)).fetchone():
                continue
            db.execute("UPDATE backups SET estado='expirado', atualizado_em=? WHERE id=?",
                       (now, row["id"]))
            audit.record(db, "sistema", "backup_expirado", "backups", row["id"])
            released.append(row["operacao"])
        return released

    def _public_key(self):
        try:
            if self.config.backup_public_key is None:
                raise sstbackup.BackupFormatError(
                    "A chave pública de backup não está configurada no servidor.")
            return sstbackup.load_public_key(self.config.backup_public_key)
        except sstbackup.BackupFormatError as exc:
            logger.error("chave_publica_indisponivel")
            raise ApiError(503, "chave_backup_indisponivel",
                           f"{exc} Nenhum backup é gerado sem criptografia. Solicite à "
                           "administração técnica.") from exc

    def _check_space(self) -> None:
        private_directory(self.folder)
        database = Path(self.config.database_path)
        size = sum(p.stat().st_size for p in (database, Path(f"{database}-wal")) if p.exists())
        # Instantâneo e arquivo cifrado coexistem por um instante, com folga.
        if shutil.disk_usage(self.folder).free < size * 2 + 64 * 1024 * 1024:
            raise ApiError(507, "espaco_insuficiente",
                           "Não há espaço suficiente no servidor para gerar o backup.")

    def _generate(self, operation: str, actor: str, public_key) -> None:
        cancel = self._cancel[operation]
        snapshot, target = self._path(operation, "db"), self._path(operation, "sstbackup")
        started = time.perf_counter()
        try:
            if not self._transition(operation, ("solicitado",), estado="preparando"):
                return
            take_snapshot(Path(self.config.database_path), snapshot)
            with connect(snapshot) as db:
                check_database(db)
            if cancel.is_set():
                raise InterruptedError("cancelado")

            def progress(done, total):
                self._progress[operation] = ("criptografando", done, total)

            size, digest = sstbackup.encrypt_file(
                snapshot, target, public_key,
                {"operacao": operation, "schema": SCHEMA_VERSION,
                 "criado_em_utc": time.strftime("%Y-%m-%dT%H:%M:%SZ", time.gmtime())},
                progress=progress, cancelled=cancel.is_set)
            snapshot.unlink()
            if not self._transition(operation, ("preparando",), estado="gerado", tamanho=size,
                                    sha256=digest, chave_id=sstbackup.key_id(public_key)):
                raise InterruptedError("cancelado")
            self._record(operation, actor, "backup_gerado")
            logger.info("backup_gerado | op=%s | bytes=%d | %.1fs", operation, size,
                        time.perf_counter() - started)
        except InterruptedError:
            self._remove(operation)
            error = "interrompido" if self._closing.is_set() else None
            if error and self._transition(operation, ("preparando",), estado="falhou",
                                          erro=error):
                self._record(operation, "sistema", "backup_falhou")
        except Exception as exc:
            self._remove(operation)
            if isinstance(exc, SnapshotError):
                code = "banco_inconsistente"
            elif isinstance(exc, OSError) and exc.errno == 28:
                code = "espaco_insuficiente"
            else:
                code = "falha_na_geracao"
            logger.error("backup_falhou | op=%s | %s | %s", operation, code, type(exc).__name__)
            try:
                if self._transition(operation, ACTIVE, estado="falhou", erro=code):
                    self._record(operation, actor, "backup_falhou")
            except Exception as second:
                logger.error("backup_estado_nao_gravado | op=%s | %s", operation,
                             type(second).__name__)
        finally:
            snapshot.unlink(missing_ok=True)
            self._progress.pop(operation, None)
            self._cancel.pop(operation, None)

    def status(self, session, operation: str) -> dict:
        self.expire()
        with authorized_read(self.config, session) as db:
            result = _public(self._owned(db, session, operation))
        stage, done, total = self._progress.get(operation, (result["estado"], 0, 0))
        result.update(etapa=stage, processado=done, total=total)
        return result

    def content(self, session, operation: str, revalidate):
        """(linha, gerador de blocos). `revalidate` interrompe se a sessão cair."""
        self.expire()
        path = self._path(operation, "sstbackup")

        def work(db, actor_row, actor):
            row = self._owned(db, session, operation)
            if row["estado"] not in ("gerado", "transferindo") or not path.is_file():
                raise ApiError(409, "backup_indisponivel",
                               "Este arquivo não está mais disponível. Gere um novo backup.")
            db.execute("UPDATE backups SET estado='transferindo', atualizado_em=? WHERE id=?",
                       (time.time(), row["id"]))
            audit.record(db, actor, "backup_baixado", "backups", row["id"])
            return _public(row)

        row = self._write(session, work)
        stream = path.open("rb")

        def blocks():
            with stream:
                number = 0
                while chunk := stream.read(_READ):
                    number += 1
                    if number % _CHECK_EVERY == 0:
                        revalidate()
                        if not self._transition(operation, ("transferindo",)):
                            raise ConnectionAbortedError("backup cancelado")
                    yield chunk

        return row, blocks()

    def cancel(self, session, operation: str) -> dict:
        def work(db, actor_row, actor):
            row = self._owned(db, session, operation)
            if row["estado"] == "concluido":
                raise ApiError(409, "backup_concluido", "O backup já foi concluído.")
            if row["estado"] in ACTIVE:
                db.execute("UPDATE backups SET estado='cancelado', atualizado_em=? WHERE id=?",
                           (time.time(), row["id"]))
                audit.record(db, actor, "backup_cancelado", "backups", row["id"])
            return _public(db.execute("SELECT * FROM backups WHERE id=?", (row["id"],)).fetchone())

        result = self._write(session, work)
        self._stop(operation)
        return result

    def _stop(self, operation: str) -> None:
        event = self._cancel.get(operation)
        if event:
            event.set()  # a própria geração apaga os arquivos ao parar
        else:
            self._remove(operation)

    def cancel_for_session(self, session) -> None:
        """Saída explícita: não deixa a operação desta sessão prendendo os demais até
        expirar. Outra sessão da mesma conta (outro computador) não é afetada."""
        query = (f"SELECT id,operacao FROM backups WHERE usuario_id=? "
                 f"AND estado IN ({_marks(ACTIVE)})")
        owner = (session.session_id, session.token_hash)
        user_id = session.user["id"]
        with connect(self.config.database_path) as db:
            if not db.execute(query, (user_id, *ACTIVE)).fetchone():
                return
            db.execute("BEGIN IMMEDIATE")
            rows = [row for row in db.execute(query, (user_id, *ACTIVE)).fetchall()
                    if self._owners.get(row["operacao"], owner) == owner]
            for row in rows:
                db.execute("UPDATE backups SET estado='cancelado', atualizado_em=? WHERE id=?",
                           (time.time(), row["id"]))
                audit.record(db, "sistema", "backup_cancelado", "backups", row["id"])
            abandoned = self._release_abandoned(db)
        for operation in [row["operacao"] for row in rows] + abandoned:
            self._stop(operation)

    def confirm(self, session, operation: str, digest: str, size: int) -> dict:
        """Idempotente. Vale também depois de expirar ou de o servidor reiniciar,
        desde que o arquivo salvo seja exatamente o gerado."""

        def work(db, actor_row, actor):
            row = self._owned(db, session, operation)
            matches = row["sha256"] == digest.lower() and row["tamanho"] == size
            if row["estado"] == "concluido" and matches:
                return _public(row)
            recoverable = (row["estado"] in ("gerado", "transferindo", "expirado")
                           or (row["estado"] == "falhou" and row["erro"] == "interrompido"))
            if not matches or not recoverable:
                raise ApiError(409, "confirmacao_recusada",
                               "O arquivo informado não corresponde a uma cópia desta operação.")
            now = time.time()
            db.execute("UPDATE backups SET estado='concluido', erro=NULL, concluido_em=?, "
                       "atualizado_em=? WHERE id=?", (now, now, row["id"]))
            audit.record(db, actor, "backup_concluido", "backups", row["id"])
            return _public(db.execute("SELECT * FROM backups WHERE id=?", (row["id"],)).fetchone())

        result = self._write(session, work)
        self._remove(operation)
        return result

    def history(self, session, page: int) -> dict:
        self.expire()
        with authorized_read(self.config, session) as db:
            total = db.execute("SELECT count(*) FROM backups").fetchone()[0]
            rows = db.execute("SELECT * FROM backups ORDER BY id DESC LIMIT ? OFFSET ?",
                              (PAGE, (page - 1) * PAGE)).fetchall()
            last = db.execute("SELECT * FROM backups WHERE estado='concluido' "
                              "ORDER BY concluido_em DESC LIMIT 1").fetchone()
        # A lista é compartilhada: identificadores e hashes ficam só com o dono.
        items = [{k: v for k, v in _public(r).items() if k not in ("operacao", "sha256")}
                 for r in rows]
        return {
            "itens": items, "total": total, "pagina": page, "por_pagina": PAGE,
            "ultimo": {k: v for k, v in _public(last).items() if k not in ("operacao", "sha256")}
            if last else None,
            "situacao": situation(last["concluido_em"] if last else None),
        }
