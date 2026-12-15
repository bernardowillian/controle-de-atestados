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

def migrate_medical(db):
    """Schema 4 -> 5. Optional CID and physician; preserve all old records."""
    statements = ["""CREATE TABLE medicos (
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
    "ALTER TABLE atestados ADD COLUMN cid_codigo TEXT;",
    "ALTER TABLE atestados ADD COLUMN cid_descricao TEXT;",
    "ALTER TABLE atestados ADD COLUMN medico_id INTEGER REFERENCES medicos(id);",
    "ALTER TABLE atestados ADD COLUMN medico_nome TEXT;",
    "ALTER TABLE atestados ADD COLUMN medico_crm TEXT;",
    "ALTER TABLE atestados ADD COLUMN medico_uf TEXT;"]
    for action, ref in (("INSERT","NEW"),("UPDATE","NEW"),("DELETE","OLD")):
        statements.append(f"""CREATE TRIGGER audit_medicos_{action.lower()} AFTER {action} ON medicos
            BEGIN INSERT INTO auditoria(ator,acao,entidade,registro_id)
            VALUES (audit_actor(),'{action}','medicos',{ref}.id); END;""")
    db.executescript("BEGIN IMMEDIATE;\n"+"\n".join(statements)+"\nPRAGMA user_version=5;\nCOMMIT;")

def migrate_simple_medical(db):
    """Schema 5 -> 6: keep historical CRM, allow name-only physicians and multiple CIDs."""
    db.execute("PRAGMA foreign_keys=OFF")
    try:
        db.executescript("""
            BEGIN IMMEDIATE;
            CREATE TABLE medicos_novo (
                id INTEGER PRIMARY KEY,
                nome TEXT NOT NULL CHECK(length(trim(nome))>0),
                crm TEXT,
                uf TEXT,
                especialidade TEXT,
                ativo INTEGER NOT NULL DEFAULT 1 CHECK(ativo IN (0,1)),
                UNIQUE(uf,crm)
            );
            INSERT INTO medicos_novo SELECT * FROM medicos;
            DROP TABLE medicos;
            ALTER TABLE medicos_novo RENAME TO medicos;
            CREATE TRIGGER audit_medicos_insert AFTER INSERT ON medicos
                BEGIN INSERT INTO auditoria(ator,acao,entidade,registro_id) VALUES (audit_actor(),'INSERT','medicos',NEW.id); END;
            CREATE TRIGGER audit_medicos_update AFTER UPDATE ON medicos
                BEGIN INSERT INTO auditoria(ator,acao,entidade,registro_id) VALUES (audit_actor(),'UPDATE','medicos',NEW.id); END;
            CREATE TRIGGER audit_medicos_delete AFTER DELETE ON medicos
                BEGIN INSERT INTO auditoria(ator,acao,entidade,registro_id) VALUES (audit_actor(),'DELETE','medicos',OLD.id); END;
            ALTER TABLE cid_catalogo ADD COLUMN origem TEXT NOT NULL DEFAULT 'importado' CHECK(origem IN ('importado','manual'));
            CREATE TABLE atestado_cids (
                atestado_id INTEGER NOT NULL REFERENCES atestados(id),
                codigo TEXT NOT NULL,
                descricao TEXT NOT NULL,
                ordem INTEGER NOT NULL,
                PRIMARY KEY(atestado_id,codigo)
            );
            INSERT INTO atestado_cids SELECT id,cid_codigo,COALESCE(cid_descricao,''),0 FROM atestados WHERE cid_codigo IS NOT NULL;
            PRAGMA user_version=6;
        """)
        if db.execute("PRAGMA foreign_key_check").fetchone():
            raise RuntimeError("Migração médica contém vínculos inválidos.")
        db.commit()
    except Exception:
        db.rollback()
        raise
    finally:
        db.execute("PRAGMA foreign_keys=ON")

def migrate_cat_documents(db):
    """Schema 6 -> 7: CAT observations and independent attachments."""
    statements = ["ALTER TABLE cats ADD COLUMN observacoes TEXT;", """CREATE TABLE cat_anexos (
        id INTEGER PRIMARY KEY,
        cat_id INTEGER NOT NULL REFERENCES cats(id),
        caminho_relativo TEXT NOT NULL UNIQUE,
        nome_original TEXT NOT NULL,
        conteudo BLOB NOT NULL,
        sha256 TEXT NOT NULL,
        criado_em TEXT NOT NULL
    );""", "CREATE INDEX idx_cat_anexos_cat ON cat_anexos(cat_id);"]
    for action, ref in (("INSERT","NEW"),("UPDATE","NEW"),("DELETE","OLD")):
        statements.append(f"""CREATE TRIGGER audit_cat_anexos_{action.lower()} AFTER {action} ON cat_anexos
            BEGIN INSERT INTO auditoria(ator,acao,entidade,registro_id)
            VALUES (audit_actor(),'{action}','cat_anexos',{ref}.id); END;""")
    db.executescript("BEGIN IMMEDIATE;\n"+"\n".join(statements)+"\nPRAGMA user_version=7;\nCOMMIT;")

def migrate_deleted_catalogs(db):
    """Schema 7 -> 8: distinguish deletion from ordinary inactivation."""
    statements = [f"ALTER TABLE {table} ADD COLUMN excluido INTEGER NOT NULL DEFAULT 0 CHECK(excluido IN (0,1) AND (excluido=0 OR ativo=0));"
                  for table in ("unidades","cargos","medicos")]
    db.executescript("BEGIN IMMEDIATE;\n"+"\n".join(statements)+"\nPRAGMA user_version=8;\nCOMMIT;")

def next_record_id(db,table):
    if table not in ("unidades","cargos","medicos","funcionarios","atestados","cats","anexos","cat_anexos"):
        raise ValueError("Tabela inválida.")
    return db.execute(f"""SELECT max(
        (SELECT COALESCE(max(id),0) FROM {table}),
        (SELECT COALESCE(max(registro_id),0) FROM auditoria WHERE entidade=?)
    )+1""",(table,)).fetchone()[0]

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
            version = 4
        if version == 4:
            migrate_medical(db)
            version = 5
        if version == 5:
            migrate_simple_medical(db)
            version = 6
        if version == 6:
            migrate_cat_documents(db)
            version = 7
        if version == 7:
            migrate_deleted_catalogs(db)
        elif version != 8:
            raise RuntimeError("Versão de banco incompatível com este aplicativo.")
