"""End-to-end recovery of every operational table into a separate database."""
from __future__ import annotations

from datetime import date
from pathlib import Path

from app.backend import auth_service
from app.backend.config import Settings
from app.backend.errors import ApiError
from app.backend.user_service import create_first_account, create_user
from app.database.connection import connect, initialize, SCHEMA_VERSION
from app.services.anexos import add_attachment_bytes, attachment_data
from app.services.atestados import save_record
from app.services.backups import create_backup, restore_backup, verify_backup
from app.services.cadastros import delete_catalog, save_catalog, save_employee
from app.services.cats import save_cat
from app.services.cid import save_manual_cid
from app.services.medicos import delete_doctor, save_doctor


def rows(path):
    with connect(path) as db:
        tables = [
            r[0]
            for r in db.execute(
                "SELECT name FROM sqlite_master WHERE type='table' "
                "AND name NOT LIKE 'sqlite_%' ORDER BY name"
            )
        ]
        return {
            table: [
                tuple(r)
                for r in db.execute('SELECT * FROM "' + table + '" ORDER BY rowid')
            ]
            for table in tables
        }


def run_full_restore(root, password):
    root = Path(root)
    source = root / "origem" / "dados" / "controle.db"
    target = root / "destino" / "dados" / "controle.db"
    initialize(source)
    initialize(target)
    source_settings = Settings(database_path=source)
    target_settings = Settings(database_path=target)
    create_first_account(
        source_settings, "Operador origem", "Operador origem", "083619"
    )
    create_first_account(
        target_settings, "Operador destino", "Operador destino", "294831"
    )
    # Contas, sessões e tentativas de login ficam no mesmo banco operacional.
    original = auth_service.login(
        source_settings, "Operador origem", "083619", origin="127.0.0.1"
    )
    old_target = auth_service.login(target_settings, "Operador destino", "294831")
    responsible = auth_service.get_session(source_settings, original.token)
    create_user(source_settings, "Outra pessoa", "Outra conta", "485026",
                responsible, "083619", idempotency_key="restore-fixture")
    try:
        auth_service.login(
            source_settings, "Operador origem", "000000", origin="127.0.0.1"
        )
    except ApiError as exc:
        assert exc.status_code == 401

    unit = save_catalog(source, "unidades", "Unidade fictícia")
    role = save_catalog(source, "cargos", "Cargo fictício")
    person = save_employee(
        source,
        "Pessoa fictícia",
        "00000000191",
        unit,
        role,
        registration="FICTICIO",
    )
    doctor = save_doctor(source, "Médico fictício")
    with connect(source) as db:
        db.execute(
            "INSERT INTO cid_catalogo(codigo,descricao,origem) "
            "VALUES ('A00','EXEMPLO IMPORTADO','importado')"
        )
    save_manual_cid(source, "B00", "EXEMPLO MANUAL")
    with connect(source) as db:
        db.execute(
            "INSERT INTO cid_importacoes(ator,arquivo,sha256,total,novos,atualizados) "
            "VALUES ('ficticio','CID10CSV.zip',?,1,1,0)", ("0" * 64,))
    day = date(2025, 1, 2)
    record = save_record(
        source,
        person,
        day,
        date(2025, 1, 4),
        "medico",
        "doenca_comum",
        notes="Observação fictícia",
        doctor_id=doctor,
        cid_codes=["A00", "B00"],
    )
    cat = save_cat(
        source,
        record,
        "inicial",
        "emitida",
        "CAT-FICTICIA",
        day,
        notes="Observação CAT",
    )
    pdf = b"%PDF-1.4\nFICTICIO ATESTADO\n"
    cat_pdf = b"%PDF-1.4\nFICTICIO CAT\n"
    attachment = add_attachment_bytes(source, record, "atestado.pdf", pdf)
    cat_attachment = add_attachment_bytes(
        source, cat, "cat.pdf", cat_pdf, owner="cat"
    )
    assert delete_catalog(source, "unidades", unit) == "retained"
    assert delete_catalog(source, "cargos", role) == "retained"
    assert delete_doctor(source, doctor) == "retained"
    with connect(source) as db:
        db.execute(
            "INSERT INTO preferencias(usuario_id,menu_recolhido,tela_inicial) "
            "SELECT min(id),1,'backup' FROM usuarios")
        db.execute(
            "INSERT INTO backups(operacao,usuario_id,usuario_nome,intencao,estado,criado_em,"
            "atualizado_em,nome_arquivo) SELECT ?,min(id),'Ficticio',?,'cancelado',0,0,"
            "'ficticio.sstbackup' FROM usuarios", ("0" * 32, "0" * 64))
    expected = rows(source)
    assert set(expected) == {
        "backups",
        "preferencias",
        "unidades",
        "cargos",
        "funcionarios",
        "medicos",
        "cid_catalogo",
        "cid_importacoes",
        "atestados",
        "atestado_cids",
        "cats",
        "anexos",
        "cat_anexos",
        "auditoria",
        "usuarios",
        "sessoes",
        "tentativas_login",
        "idempotencia",
        "revisao",
    }
    assert all(expected.values())
    backup = root / "integral.sstbackup"
    if not password:
        try:
            create_backup(source, backup)
        except ValueError as exc:
            assert "exigem senha" in str(exc)
            assert not backup.exists()
        else:
            raise AssertionError("Backup com credenciais sem senha.")
        password = "Teste-4938"
    create_backup(source, backup, password)
    assert verify_backup(target, backup, password) == {
        "version": SCHEMA_VERSION,
        "attachments": 2,
    }
    save_catalog(target, "unidades", "Base anterior")
    previous = restore_backup(target, backup, password)
    assert previous.is_file()
    assert verify_backup(target, previous, password)["attachments"] == 0
    restored = rows(target)
    assert set(restored) == set(expected)
    for table in expected:
        if table == "auditoria":
            assert restored[table][:-1] == expected[table]
        elif table == "idempotencia":
            assert restored[table] == []
        elif table == "sessoes":
            assert [r[:-2] for r in restored[table]] == [r[:-2] for r in expected[table]]
            assert all(r[-2] and r[-1] == "backup_restaurado" for r in restored[table])
        else:
            assert restored[table] == expected[table], table
    for token in (original.token, old_target.token):
        try:
            auth_service.get_session(target_settings, token)
        except ApiError as exc:
            assert exc.status_code == 401
        else:
            raise AssertionError("Sessão anterior válida após restauração.")
    with connect(target) as db:
        assert db.execute("PRAGMA integrity_check").fetchone()[0] == "ok"
        assert db.execute("PRAGMA foreign_key_check").fetchone() is None
        assert (
            db.execute("SELECT acao FROM auditoria ORDER BY id DESC LIMIT 1").fetchone()[0]
            == "backup_restaurado"
        )
    assert attachment_data(target, record, attachment)[1] == pdf
    assert attachment_data(target, cat, cat_attachment, owner="cat")[1] == cat_pdf
    assert (
        auth_service.login(
            target_settings, "Operador origem", "083619", origin="127.0.0.1"
        ).user["login"]
        == "OPERADOR ORIGEM"
    )
    try:
        auth_service.login(
            target_settings, "Operador destino", "294831", origin="127.0.0.1"
        )
    except ApiError as exc:
        assert exc.status_code == 401
    else:
        raise AssertionError("Conta de destino antiga não deveria existir após restauração.")
