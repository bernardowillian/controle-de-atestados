import sqlite3
import time
from contextlib import contextmanager
from pathlib import Path

from app.services.storage import private_file
from app.services.session import actor

SCHEMA = """
CREATE TABLE IF NOT EXISTS unidades (
    id INTEGER PRIMARY KEY,
    nome TEXT NOT NULL COLLATE NOCASE UNIQUE CHECK(length(trim(nome)) > 0),
    ativo INTEGER NOT NULL DEFAULT 1 CHECK(ativo IN (0,1))
);
CREATE TABLE IF NOT EXISTS cargos (
    id INTEGER PRIMARY KEY,
    nome TEXT NOT NULL COLLATE NOCASE UNIQUE CHECK(length(trim(nome)) > 0),
    ativo INTEGER NOT NULL DEFAULT 1 CHECK(ativo IN (0,1))
);
CREATE TABLE IF NOT EXISTS funcionarios (
    id INTEGER PRIMARY KEY,
    nome TEXT NOT NULL CHECK(length(trim(nome)) > 0),
    cpf TEXT NOT NULL UNIQUE CHECK(length(cpf)=11 AND cpf NOT GLOB '*[^0-9]*'),
    matricula TEXT,
    unidade_id INTEGER NOT NULL REFERENCES unidades(id),
    cargo_id INTEGER NOT NULL REFERENCES cargos(id),
    ativo INTEGER NOT NULL DEFAULT 1 CHECK(ativo IN (0,1))
);
CREATE TABLE IF NOT EXISTS atestados (
    id INTEGER PRIMARY KEY,
    funcionario_id INTEGER NOT NULL REFERENCES funcionarios(id),
    unidade_historica TEXT NOT NULL,
    cargo_historico TEXT NOT NULL,
    inicio TEXT NOT NULL,
    termino TEXT NOT NULL,
    tipo TEXT NOT NULL CHECK(tipo IN ('medico','odontologico','acompanhamento','comparecimento','outro')),
    motivo TEXT NOT NULL CHECK(motivo IN ('doenca_comum','acidente_tipico','acidente_trajeto','doenca_ocupacional','outro')),
    observacoes TEXT,
    criado_em TEXT NOT NULL DEFAULT CURRENT_TIMESTAMP,
    CHECK(termino >= inicio)
);
CREATE TABLE IF NOT EXISTS cats (
    id INTEGER PRIMARY KEY,
    atestado_id INTEGER NOT NULL REFERENCES atestados(id),
    tipo TEXT NOT NULL CHECK(tipo IN ('inicial','reabertura','obito')),
    status TEXT NOT NULL CHECK(status IN ('pendente','emitida')),
    numero TEXT,
    data_emissao TEXT,
    CHECK(status <> 'emitida' OR (numero IS NOT NULL AND length(trim(numero)) > 0 AND data_emissao IS NOT NULL))
);
CREATE TABLE IF NOT EXISTS anexos (
    id INTEGER PRIMARY KEY,
    atestado_id INTEGER NOT NULL REFERENCES atestados(id),
    caminho_relativo TEXT NOT NULL UNIQUE,
    nome_original TEXT NOT NULL
);
CREATE INDEX IF NOT EXISTS idx_atestados_periodo ON atestados(inicio, termino);
CREATE INDEX IF NOT EXISTS idx_atestados_funcionario ON atestados(funcionario_id);
CREATE INDEX IF NOT EXISTS idx_cats_atestado ON cats(atestado_id);
"""

SCHEMA_VERSION = 14
BUSY_TIMEOUT_MS = 10000

# Bancos que nunca podem ser criados implicitamente (armazenamento de produção):
# se o disco sumir, a conexão falha em vez de gerar um banco vazio em outro lugar.
_EXISTING_ONLY: set[str] = set()


def require_existing(path: Path, required: bool = True) -> None:
    key = str(Path(path).absolute())
    (_EXISTING_ONLY.add if required else _EXISTING_ONLY.discard)(key)


@contextmanager
def connect(path: Path):
    path = Path(path)
    if str(path.absolute()) in _EXISTING_ONLY:
        if not path.is_file():
            raise sqlite3.OperationalError("Banco de dados operacional ausente.")
        private_file(path)
        db = sqlite3.connect(path.absolute().as_uri() + "?mode=rw", uri=True,
                             timeout=BUSY_TIMEOUT_MS / 1000)
    else:
        path.parent.mkdir(parents=True, exist_ok=True, mode=0o700)
        private_file(path, create=True)
        db = sqlite3.connect(path, timeout=BUSY_TIMEOUT_MS / 1000)
    db.row_factory = sqlite3.Row
    db.create_function("audit_actor", 0, actor.get)
    try:
        db.execute(f"PRAGMA busy_timeout = {BUSY_TIMEOUT_MS}")
        db.execute("PRAGMA foreign_keys = ON")
        yield db
        db.commit()
    except Exception:
        db.rollback()
        raise
    finally:
        db.close()


def _user_version(db) -> int:
    return int(db.execute("PRAGMA user_version").fetchone()[0])


def _split_script(script: str) -> list[str]:
    statements: list[str] = []
    buffer: list[str] = []
    for line in script.splitlines():
        buffer.append(line)
        candidate = "\n".join(buffer)
        if sqlite3.complete_statement(candidate):
            statement = candidate.strip()
            if statement:
                statements.append(statement)
            buffer = []
    remainder = "\n".join(buffer).strip()
    if remainder:
        statements.append(remainder)
    return statements


def _run_migration(
    db,
    expected_version: int,
    new_version: int,
    statements: list[str],
    *,
    fk_off: bool = False,
) -> bool:
    """Aplica uma migração sob BEGIN IMMEDIATE, revalidando a versão após o lock.

    Se outro processo já concluiu a etapa, a função não altera nada. Isso torna
    a inicialização concorrente segura sem executar migrações em duplicidade.
    """
    if fk_off:
        db.execute("PRAGMA foreign_keys=OFF")
    try:
        db.execute("BEGIN IMMEDIATE")
        if _user_version(db) != expected_version:
            db.rollback()
            return False
        for statement in statements:
            db.execute(statement)
        db.execute(f"PRAGMA user_version={int(new_version)}")
        if fk_off and db.execute("PRAGMA foreign_key_check").fetchone():
            raise RuntimeError("Migração médica contém vínculos inválidos.")
        db.commit()
        return True
    except Exception:
        db.rollback()
        raise
    finally:
        if fk_off:
            db.execute("PRAGMA foreign_keys=ON")


def migrate_v1_to_v2(db) -> bool:
    """Schema 1 -> 2: leave indicator and optional minutes."""
    return _run_migration(
        db,
        1,
        2,
        [
            "ALTER TABLE atestados ADD COLUMN afastamento INTEGER CHECK(afastamento IN (0,1))",
            "ALTER TABLE atestados ADD COLUMN minutos INTEGER CHECK(minutos > 0 AND minutos <= 1440)",
            "UPDATE atestados SET afastamento = CASE WHEN tipo IN ('comparecimento','acompanhamento') THEN 0 ELSE 1 END",
        ],
    )


def migrate_audit(db) -> bool:
    """Schema 2 -> 3: audit table and triggers on original tables."""
    statements = [
        """CREATE TABLE IF NOT EXISTS auditoria (
            id INTEGER PRIMARY KEY, criado_em TEXT NOT NULL DEFAULT CURRENT_TIMESTAMP,
            ator TEXT NOT NULL, acao TEXT NOT NULL, entidade TEXT NOT NULL, registro_id INTEGER
        );"""
    ]
    for table in ("unidades", "cargos", "funcionarios", "atestados", "cats", "anexos"):
        for action, ref in (("INSERT", "NEW"), ("UPDATE", "NEW"), ("DELETE", "OLD")):
            statements.append(
                f"""CREATE TRIGGER IF NOT EXISTS audit_{table}_{action.lower()}
                    AFTER {action} ON {table}
                    BEGIN INSERT INTO auditoria(ator,acao,entidade,registro_id)
                    VALUES (audit_actor(),'{action}','{table}',{ref}.id); END;"""
            )
    return _run_migration(db, 2, 3, statements)


def migrate_attachments(db) -> bool:
    """Migration v3 -> v4; shared with restoration of old snapshots."""
    return _run_migration(
        db,
        3,
        4,
        [
            "ALTER TABLE anexos ADD COLUMN conteudo BLOB",
            "ALTER TABLE anexos ADD COLUMN sha256 TEXT",
            "ALTER TABLE anexos ADD COLUMN criado_em TEXT",
        ],
    )


def migrate_medical(db) -> bool:
    """Schema 4 -> 5. Optional CID and physician; preserve all old records."""
    statements = [
        """CREATE TABLE medicos (
        id INTEGER PRIMARY KEY,
        nome TEXT NOT NULL CHECK(length(trim(nome))>0),
        crm TEXT NOT NULL CHECK(length(crm)>0 AND crm NOT GLOB '*[^0-9]*'),
        uf TEXT NOT NULL CHECK(length(uf)=2),
        especialidade TEXT,
        ativo INTEGER NOT NULL DEFAULT 1 CHECK(ativo IN (0,1)),
        UNIQUE(uf,crm)
    );""",
        """CREATE TABLE cid_catalogo (
        codigo TEXT PRIMARY KEY NOT NULL,
        descricao TEXT NOT NULL CHECK(length(trim(descricao))>0)
    );""",
        "ALTER TABLE atestados ADD COLUMN cid_codigo TEXT",
        "ALTER TABLE atestados ADD COLUMN cid_descricao TEXT",
        "ALTER TABLE atestados ADD COLUMN medico_id INTEGER REFERENCES medicos(id)",
        "ALTER TABLE atestados ADD COLUMN medico_nome TEXT",
        "ALTER TABLE atestados ADD COLUMN medico_crm TEXT",
        "ALTER TABLE atestados ADD COLUMN medico_uf TEXT",
    ]
    for action, ref in (("INSERT", "NEW"), ("UPDATE", "NEW"), ("DELETE", "OLD")):
        statements.append(
            f"""CREATE TRIGGER audit_medicos_{action.lower()} AFTER {action} ON medicos
            BEGIN INSERT INTO auditoria(ator,acao,entidade,registro_id)
            VALUES (audit_actor(),'{action}','medicos',{ref}.id); END;"""
        )
    return _run_migration(db, 4, 5, statements)


def migrate_simple_medical(db) -> bool:
    """Schema 5 -> 6: keep historical CRM, allow name-only physicians and multiple CIDs."""
    statements = [
        """CREATE TABLE medicos_novo (
            id INTEGER PRIMARY KEY,
            nome TEXT NOT NULL CHECK(length(trim(nome))>0),
            crm TEXT,
            uf TEXT,
            especialidade TEXT,
            ativo INTEGER NOT NULL DEFAULT 1 CHECK(ativo IN (0,1)),
            UNIQUE(uf,crm)
        )""",
        "INSERT INTO medicos_novo SELECT * FROM medicos",
        "DROP TABLE medicos",
        "ALTER TABLE medicos_novo RENAME TO medicos",
        """CREATE TRIGGER audit_medicos_insert AFTER INSERT ON medicos
            BEGIN INSERT INTO auditoria(ator,acao,entidade,registro_id) VALUES (audit_actor(),'INSERT','medicos',NEW.id); END""",
        """CREATE TRIGGER audit_medicos_update AFTER UPDATE ON medicos
            BEGIN INSERT INTO auditoria(ator,acao,entidade,registro_id) VALUES (audit_actor(),'UPDATE','medicos',NEW.id); END""",
        """CREATE TRIGGER audit_medicos_delete AFTER DELETE ON medicos
            BEGIN INSERT INTO auditoria(ator,acao,entidade,registro_id) VALUES (audit_actor(),'DELETE','medicos',OLD.id); END""",
        "ALTER TABLE cid_catalogo ADD COLUMN origem TEXT NOT NULL DEFAULT 'importado' CHECK(origem IN ('importado','manual'))",
        """CREATE TABLE atestado_cids (
            atestado_id INTEGER NOT NULL REFERENCES atestados(id),
            codigo TEXT NOT NULL,
            descricao TEXT NOT NULL,
            ordem INTEGER NOT NULL,
            PRIMARY KEY(atestado_id,codigo)
        )""",
        "INSERT INTO atestado_cids SELECT id,cid_codigo,COALESCE(cid_descricao,''),0 FROM atestados WHERE cid_codigo IS NOT NULL",
    ]
    return _run_migration(db, 5, 6, statements, fk_off=True)


def migrate_cat_documents(db) -> bool:
    """Schema 6 -> 7: CAT observations and independent attachments."""
    statements = [
        "ALTER TABLE cats ADD COLUMN observacoes TEXT",
        """CREATE TABLE cat_anexos (
        id INTEGER PRIMARY KEY,
        cat_id INTEGER NOT NULL REFERENCES cats(id),
        caminho_relativo TEXT NOT NULL UNIQUE,
        nome_original TEXT NOT NULL,
        conteudo BLOB NOT NULL,
        sha256 TEXT NOT NULL,
        criado_em TEXT NOT NULL
    )""",
        "CREATE INDEX idx_cat_anexos_cat ON cat_anexos(cat_id)",
    ]
    for action, ref in (("INSERT", "NEW"), ("UPDATE", "NEW"), ("DELETE", "OLD")):
        statements.append(
            f"""CREATE TRIGGER audit_cat_anexos_{action.lower()} AFTER {action} ON cat_anexos
            BEGIN INSERT INTO auditoria(ator,acao,entidade,registro_id)
            VALUES (audit_actor(),'{action}','cat_anexos',{ref}.id); END"""
        )
    return _run_migration(db, 6, 7, statements)


def migrate_deleted_catalogs(db) -> bool:
    """Schema 7 -> 8: distinguish deletion from ordinary inactivation."""
    statements = [
        f"ALTER TABLE {table} ADD COLUMN excluido INTEGER NOT NULL DEFAULT 0 CHECK(excluido IN (0,1) AND (excluido=0 OR ativo=0))"
        for table in ("unidades", "cargos", "medicos")
    ]
    return _run_migration(db, 7, 8, statements)


def migrate_v2_auth(db) -> bool:
    """Schema 8 -> 9: contas individuais, sessões opacas e proteção de login."""
    statements = [
        """CREATE TABLE IF NOT EXISTS usuarios (
            id INTEGER PRIMARY KEY,
            nome TEXT NOT NULL CHECK(length(trim(nome)) > 0),
            login TEXT NOT NULL COLLATE NOCASE UNIQUE
                CHECK(length(trim(login)) BETWEEN 3 AND 80),
            pin_hash BLOB NOT NULL CHECK(length(pin_hash) = 32),
            pin_salt BLOB NOT NULL CHECK(length(pin_salt) = 16),
            ativo INTEGER NOT NULL DEFAULT 1 CHECK(ativo IN (0,1)),
            trocar_pin INTEGER NOT NULL DEFAULT 0 CHECK(trocar_pin IN (0,1)),
            criado_em TEXT NOT NULL DEFAULT CURRENT_TIMESTAMP,
            atualizado_em TEXT NOT NULL DEFAULT CURRENT_TIMESTAMP
        )""",
        """CREATE TABLE IF NOT EXISTS sessoes (
            id INTEGER PRIMARY KEY,
            usuario_id INTEGER NOT NULL REFERENCES usuarios(id),
            token_hash TEXT NOT NULL UNIQUE CHECK(length(token_hash) = 64),
            criada_em REAL NOT NULL,
            ultimo_acesso_em REAL NOT NULL,
            expira_absoluta_em REAL NOT NULL,
            expira_inatividade_em REAL NOT NULL,
            revogada_em REAL,
            motivo_revogacao TEXT
        )""",
        "CREATE INDEX IF NOT EXISTS idx_sessoes_usuario ON sessoes(usuario_id)",
        "CREATE INDEX IF NOT EXISTS idx_sessoes_expira ON sessoes(expira_absoluta_em, expira_inatividade_em)",
        """CREATE TABLE IF NOT EXISTS tentativas_login (
            chave TEXT PRIMARY KEY,
            falhas INTEGER NOT NULL DEFAULT 0 CHECK(falhas >= 0),
            bloqueado_ate REAL NOT NULL DEFAULT 0,
            atualizado_em REAL NOT NULL
        )""",
        "CREATE INDEX IF NOT EXISTS idx_tentativas_bloqueio ON tentativas_login(bloqueado_ate)",
    ]
    return _run_migration(db, 8, 9, statements)


def migrate_v9_to_v10(db) -> bool:
    """Schema 9 -> 10: idempotência persistente de mutações da API."""
    statements = [
        """CREATE TABLE IF NOT EXISTS idempotencia (
            id INTEGER PRIMARY KEY,
            usuario_id INTEGER NOT NULL REFERENCES usuarios(id),
            metodo TEXT NOT NULL CHECK(length(metodo) > 0),
            operacao TEXT NOT NULL CHECK(length(operacao) > 0),
            chave TEXT NOT NULL CHECK(length(chave) > 0),
            requisicao_hmac TEXT NOT NULL CHECK(length(requisicao_hmac) = 64),
            status_http INTEGER NOT NULL,
            resposta_json TEXT NOT NULL,
            criado_em REAL NOT NULL,
            expira_em REAL NOT NULL,
            UNIQUE(usuario_id, metodo, operacao, chave)
        )""",
        "CREATE INDEX IF NOT EXISTS idx_idempotencia_expira ON idempotencia(expira_em)",
    ]
    return _run_migration(db, 9, 10, statements)


VERSIONED_TABLES = ("unidades", "cargos", "medicos", "funcionarios")
REVISION_TABLES = (*VERSIONED_TABLES, "cid_catalogo")


def migrate_v10_to_v11(db) -> bool:
    """Schema 10 -> 11: versão por registro editável e revisão global de cadastros.

    A versão individual é incrementada explicitamente pelos serviços. A revisão
    global é mantida por gatilhos para cobrir qualquer gravação nos cadastros.
    """
    statements = [
        f"ALTER TABLE {table} ADD COLUMN versao INTEGER NOT NULL DEFAULT 1 CHECK(versao >= 1)"
        for table in VERSIONED_TABLES
        # Bancos reconstruídos a partir de snapshots antigos podem já ter a coluna.
        if "versao" not in {row[1] for row in db.execute(f"PRAGMA table_info({table})")}
    ]
    statements += [
        """CREATE TABLE IF NOT EXISTS revisao (
            id INTEGER PRIMARY KEY CHECK(id = 1),
            valor INTEGER NOT NULL
        )""",
        "INSERT OR IGNORE INTO revisao(id,valor) VALUES (1,1)",
    ]
    for table in REVISION_TABLES:
        for action in ("INSERT", "UPDATE", "DELETE"):
            statements.append(
                f"""CREATE TRIGGER IF NOT EXISTS revisao_{table}_{action.lower()}
                    AFTER {action} ON {table}
                    BEGIN UPDATE revisao SET valor=valor+1 WHERE id=1; END"""
            )
    return _run_migration(db, 10, 11, statements)


OPERATIONAL_TABLES = ("atestados", "atestado_cids", "cats", "anexos", "cat_anexos")


def migrate_v11_to_v12(db) -> bool:
    """Schema 11 -> 12: versão de atestados e CAT, e revisão das listas operacionais."""
    statements = [
        f"ALTER TABLE {table} ADD COLUMN versao INTEGER NOT NULL DEFAULT 1 CHECK(versao >= 1)"
        for table in ("atestados", "cats")
        if "versao" not in {row[1] for row in db.execute(f"PRAGMA table_info({table})")}
    ]
    statements.append("CREATE INDEX IF NOT EXISTS idx_anexos_atestado ON anexos(atestado_id)")
    for table in OPERATIONAL_TABLES:
        for action in ("INSERT", "UPDATE", "DELETE"):
            statements.append(
                f"""CREATE TRIGGER IF NOT EXISTS revisao_{table}_{action.lower()}
                    AFTER {action} ON {table}
                    BEGIN UPDATE revisao SET valor=valor+1 WHERE id=1; END"""
            )
    return _run_migration(db, 11, 12, statements)


def migrate_v12_to_v13(db) -> bool:
    """Schema 12 -> 13: procedência das importações do catálogo CID."""
    return _run_migration(db, 12, 13, [
        """CREATE TABLE IF NOT EXISTS cid_importacoes (
            id INTEGER PRIMARY KEY,
            criado_em TEXT NOT NULL DEFAULT CURRENT_TIMESTAMP,
            ator TEXT NOT NULL,
            arquivo TEXT NOT NULL,
            sha256 TEXT NOT NULL CHECK(length(sha256) = 64),
            fonte TEXT NOT NULL DEFAULT '',
            versao TEXT NOT NULL DEFAULT '',
            total INTEGER NOT NULL,
            novos INTEGER NOT NULL,
            atualizados INTEGER NOT NULL
        )""",
    ])


def migrate_v13_to_v14(db) -> bool:
    """Schema 13 -> 14: histórico de backups e preferências individuais."""
    return _run_migration(db, 13, 14, [
        """CREATE TABLE IF NOT EXISTS backups (
            id INTEGER PRIMARY KEY,
            operacao TEXT NOT NULL UNIQUE CHECK(length(operacao) = 32),
            usuario_id INTEGER NOT NULL REFERENCES usuarios(id),
            usuario_nome TEXT NOT NULL,
            intencao TEXT NOT NULL CHECK(length(intencao) = 64),
            estado TEXT NOT NULL CHECK(estado IN ('solicitado','preparando','gerado',
                'transferindo','concluido','falhou','cancelado','expirado')),
            criado_em REAL NOT NULL,
            atualizado_em REAL NOT NULL,
            concluido_em REAL,
            nome_arquivo TEXT NOT NULL,
            tamanho INTEGER,
            sha256 TEXT,
            chave_id TEXT,
            erro TEXT,
            UNIQUE(usuario_id, intencao)
        )""",
        "CREATE INDEX IF NOT EXISTS idx_backups_estado ON backups(estado)",
        "CREATE INDEX IF NOT EXISTS idx_backups_concluido ON backups(concluido_em)",
        """CREATE TABLE IF NOT EXISTS preferencias (
            usuario_id INTEGER PRIMARY KEY REFERENCES usuarios(id),
            menu_recolhido INTEGER NOT NULL DEFAULT 0 CHECK(menu_recolhido IN (0,1)),
            tela_inicial TEXT NOT NULL,
            atualizado_em TEXT NOT NULL DEFAULT CURRENT_TIMESTAMP
        )""",
    ])


def next_record_id(db, table):
    if table not in ("unidades", "cargos", "medicos", "funcionarios", "atestados", "cats", "anexos", "cat_anexos"):
        raise ValueError("Tabela inválida.")
    return db.execute(
        f"""SELECT max(
        (SELECT COALESCE(max(id),0) FROM {table}),
        (SELECT COALESCE(max(registro_id),0) FROM auditoria WHERE entidade=?)
    )+1""",
        (table,),
    ).fetchone()[0]


def initialize(path: Path):
    with connect(path) as db:
        # A conversão inicial para WAL pode devolver SQLITE_BUSY sem esperar
        # pelo busy handler. Repetir apenas este PRAGMA dentro do mesmo orçamento.
        deadline = time.monotonic() + BUSY_TIMEOUT_MS / 1000
        while True:
            try:
                journal = db.execute("PRAGMA journal_mode=WAL").fetchone()[0].lower()
                break
            except sqlite3.OperationalError as exc:
                if getattr(exc, "sqlite_errorcode", None) != sqlite3.SQLITE_BUSY or time.monotonic() >= deadline:
                    raise
                time.sleep(0.01)
        if journal != "wal":
            raise RuntimeError("Não foi possível ativar o modo WAL no banco de dados.")
        if _user_version(db) == 0:
            _run_migration(db, 0, 1, _split_script(SCHEMA))
        steps = (
            (1, migrate_v1_to_v2),
            (2, migrate_audit),
            (3, migrate_attachments),
            (4, migrate_medical),
            (5, migrate_simple_medical),
            (6, migrate_cat_documents),
            (7, migrate_deleted_catalogs),
            (8, migrate_v2_auth),
            (9, migrate_v9_to_v10),
            (10, migrate_v10_to_v11),
            (11, migrate_v11_to_v12),
            (12, migrate_v12_to_v13),
            (13, migrate_v13_to_v14),
        )
        for expected, migration in steps:
            if _user_version(db) == expected:
                migration(db)
        if _user_version(db) != SCHEMA_VERSION:
            raise RuntimeError("Versão de banco incompatível com este aplicativo.")
