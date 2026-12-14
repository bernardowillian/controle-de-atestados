import sqlite3
from app.services.session import actor
from app.services.storage import private_file
from contextlib import contextmanager
from pathlib import Path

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

@contextmanager
def connect(path: Path):
    path = Path(path)
    path.parent.mkdir(parents=True, exist_ok=True, mode=0o700)
    private_file(path,create=True)
    db = sqlite3.connect(path, timeout=10)
    db.row_factory = sqlite3.Row
    db.create_function("audit_actor", 0, actor.get)
    try:
        db.execute("PRAGMA foreign_keys = ON")
        yield db
        db.commit()
    except Exception:
        db.rollback()
        raise
    finally:
        db.close()

def migrate_attachments(db):
    """Migration v3 -> v4; shared with restoration of old snapshots."""
    db.executescript("""
        BEGIN IMMEDIATE;
        ALTER TABLE anexos ADD COLUMN conteudo BLOB;
        ALTER TABLE anexos ADD COLUMN sha256 TEXT;
        ALTER TABLE anexos ADD COLUMN criado_em TEXT;
        PRAGMA user_version=4;
        COMMIT;
    """)

def initialize(path: Path):
    with connect(path) as db:
        version = db.execute("PRAGMA user_version").fetchone()[0]
        if version == 0:
            db.executescript("BEGIN IMMEDIATE;\n" + SCHEMA + "\nPRAGMA user_version = 1;\nCOMMIT;")
            version = 1
        if version == 1:
            db.executescript("""
                BEGIN IMMEDIATE;
                ALTER TABLE atestados ADD COLUMN afastamento INTEGER CHECK(afastamento IN (0,1));
                ALTER TABLE atestados ADD COLUMN minutos INTEGER CHECK(minutos > 0 AND minutos <= 1440);
                UPDATE atestados SET afastamento = CASE WHEN tipo IN ('comparecimento','acompanhamento') THEN 0 ELSE 1 END;
                PRAGMA user_version = 2;
                COMMIT;
            """)
            version = 2
        if version == 2:
            statements = ["""CREATE TABLE IF NOT EXISTS auditoria (
                id INTEGER PRIMARY KEY, criado_em TEXT NOT NULL DEFAULT CURRENT_TIMESTAMP,
                ator TEXT NOT NULL, acao TEXT NOT NULL, entidade TEXT NOT NULL, registro_id INTEGER
            );"""]
            for table in ("unidades", "cargos", "funcionarios", "atestados", "cats", "anexos"):
                for action, ref in (("INSERT","NEW"),("UPDATE","NEW"),("DELETE","OLD")):
                    statements.append(f"""CREATE TRIGGER IF NOT EXISTS audit_{table}_{action.lower()}
                        AFTER {action} ON {table}
                        BEGIN INSERT INTO auditoria(ator,acao,entidade,registro_id)
                        VALUES (audit_actor(),'{action}','{table}',{ref}.id); END;""")
            db.executescript("BEGIN IMMEDIATE;\n"+"\n".join(statements)+"\nPRAGMA user_version=3;\nCOMMIT;")
            version = 3
        if version == 3:
            migrate_attachments(db)
        elif version != 4:
            raise RuntimeError("Versão de banco incompatível com este aplicativo.")
