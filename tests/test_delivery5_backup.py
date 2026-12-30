"""Entrega 5: backup pela API, formato cifrado e restauração técnica. Dados sintéticos."""
from datetime import datetime, timezone
import os
import struct
import threading
import time

import pytest

from app.backend import backup_admin, backup_service, backup_snapshot
from app.database.connection import SCHEMA_VERSION, connect
from app.services import operational_time, sstbackup
from delivery5_support import (PASSPHRASE, key_pair, make_backup, open_backup_api, populate, wait,
                               write_keys)


@pytest.fixture
def api(tmp_path):
    yield from open_backup_api(tmp_path)


def _other_user(api):
    created = api.call("POST", "/users", {"nome": "Outra Pessoa", "login": "outra pessoa",
                                          "pin": "135790", "confirmacao_pin": "083619"})
    assert created.status_code == 201, created.text
    return api.login("outra pessoa", "135790")


def _state(api, operation):
    return api.query("SELECT estado, erro FROM backups WHERE operacao=?", (operation,))[0]


def _temporaries(api):
    return sorted(p.name for p in api.manager.folder.iterdir()) if api.manager.folder.is_dir() else []


def _actions(api):
    return [r[0] for r in api.query("SELECT acao FROM auditoria WHERE entidade='backups' "
                                    "ORDER BY id")]


def test_full_backup_restores_every_record_and_invalidates_transient_state(api, tmp_path):
    populate(api)
    assert api.call("PUT", "/preferencias",
                    {"menu_recolhido": True, "tela_inicial": "backup"}).status_code == 200
    with connect(api.settings.database_path) as db:
        before = backup_snapshot.counts(db)
        hashes = list(db.execute("SELECT sha256 FROM anexos UNION ALL SELECT sha256 FROM cat_anexos"))
        users = [tuple(r) for r in db.execute("SELECT * FROM usuarios")]
        records = [tuple(r) for r in db.execute("SELECT * FROM atestados ORDER BY id")]

    status, saved = make_backup(api, tmp_path / "copia.sstbackup")
    assert _temporaries(api) == []
    assert _state(api, status["operacao"]) == ("concluido", None)
    assert _actions(api) == ["backup_solicitado", "backup_gerado", "backup_baixado",
                             "backup_concluido"]
    data = saved.read_bytes()
    assert data.startswith(sstbackup.MAGIC)
    for secret in (b"SQLite format 3", b"Pessoa Ficticia", b"PESSOA FICTICIA", b"%PDF"):
        assert secret not in data

    report = backup_admin.restore(saved, api.private, tmp_path / "recuperado",
                                  operational=api.settings.database_path)
    restored = report["registros"]
    # Diferenças intencionais: o instantâneo tem o histórico até a geração e a
    # restauração acrescenta o próprio registro de auditoria.
    for table in set(before) - {"auditoria", "backups"}:
        assert restored[table] == before[table], table
    assert restored["backups"] == 1
    with connect(tmp_path / "recuperado" / "controle.db") as db:
        assert db.execute("PRAGMA integrity_check").fetchone()[0] == "ok"
        assert db.execute("PRAGMA foreign_key_check").fetchone() is None
        assert [tuple(r) for r in db.execute("SELECT * FROM usuarios")] == users
        assert [tuple(r) for r in db.execute("SELECT * FROM atestados ORDER BY id")] == records
        assert list(db.execute("SELECT sha256 FROM anexos UNION ALL "
                               "SELECT sha256 FROM cat_anexos")) == hashes
        for table in backup_snapshot.TRANSIENT_TABLES:
            assert db.execute(f"SELECT count(*) FROM {table}").fetchone()[0] == 0, table
        assert db.execute("SELECT acao FROM auditoria ORDER BY id DESC").fetchone()[0] \
            == "backup_restaurado"
        assert db.execute("SELECT estado FROM backups").fetchone()[0] == "expirado"
    # Os PINs continuam valendo no banco recuperado; a sessão antiga, não.
    from app.backend import auth_service
    from app.backend.errors import ApiError
    from catalog_support import build_settings
    recovered = build_settings(tmp_path, ).__class__(
        database_path=tmp_path / "recuperado" / "controle.db")
    assert auth_service.login(recovered, "operadora teste", "083619").user["id"] == 1
    with pytest.raises(ApiError):
        auth_service.get_session(recovered, api.token)


@pytest.mark.parametrize("position", ["cabecalho", "metadados", "chave", "conteudo", "final",
                                      "truncado", "acrescido", "blocos"])
def test_tampered_files_never_produce_a_database(api, tmp_path, monkeypatch, position):
    monkeypatch.setattr(sstbackup, "CHUNK", 4096)  # vários blocos em um arquivo pequeno
    populate(api)
    _, saved = make_backup(api, tmp_path / "copia.sstbackup")
    data = bytearray(saved.read_bytes())
    header_size = struct.unpack(">I", data[len(sstbackup.MAGIC):len(sstbackup.MAGIC) + 4])[0]
    body = len(sstbackup.MAGIC) + 4 + header_size
    block = 4096 + sstbackup.TAG
    assert len(data) - body > 3 * block
    if position == "cabecalho":
        data[0] ^= 1
    elif position == "metadados":
        data = bytearray(bytes(data).replace(b'"schema":14', b'"schema":13'))
    elif position == "chave":
        at = bytes(data).index(b'"chave_id":"') + len(b'"chave_id":"')
        data[at] = ord("0") if data[at] != ord("0") else ord("1")
    elif position == "conteudo":
        data[body + 100] ^= 1
    elif position == "final":
        data[-1] ^= 1
    elif position == "truncado":
        # Corte exatamente entre blocos: só a marca de último bloco denuncia.
        data = data[:body + 2 * block]
    elif position == "acrescido":
        data += b"\0" * 10
    else:
        first, second = data[body:body + block], data[body + block:body + 2 * block]
        data[body:body + 2 * block] = second + first
    saved.write_bytes(bytes(data))
    target = tmp_path / "recuperado"
    with pytest.raises(sstbackup.BackupFormatError):
        backup_admin.restore(saved, api.private, target)
    assert not (target / "controle.db").exists()
    assert list(target.iterdir()) == [] if target.exists() else True


def test_wrong_key_unknown_format_and_protected_destinations(api, tmp_path):
    _, saved = make_backup(api, tmp_path / "copia.sstbackup")
    other = write_keys(tmp_path / "outra", "outra")[0]
    other_key = sstbackup.load_private_key(other, PASSPHRASE)
    with pytest.raises(sstbackup.BackupFormatError, match="outra chave"):
        backup_admin.verify(saved, other_key)
    with pytest.raises(sstbackup.BackupFormatError, match="frase"):
        sstbackup.load_private_key(api.private_path, "frase errada mesmo")
    junk = tmp_path / "lixo.sstbackup"
    junk.write_bytes(b"SSTBACKUP9\n" + b"x" * 100)
    with pytest.raises(sstbackup.BackupFormatError):
        backup_admin.verify(junk, api.private)
    database = api.settings.database_path
    for destination in (database.parent, database.parent / "dentro"):
        with pytest.raises(sstbackup.BackupFormatError):
            backup_admin.restore(saved, api.private, destination, operational=database)
    occupied = tmp_path / "ocupada"
    occupied.mkdir()
    (occupied / "controle.db").write_bytes(b"preservar")
    with pytest.raises(sstbackup.BackupFormatError):
        backup_admin.restore(saved, api.private, occupied)
    assert (occupied / "controle.db").read_bytes() == b"preservar"
    assert backup_admin.verify(saved, api.private)["registros"]["usuarios"] == 1


def test_key_tool_creates_protected_keys_once(tmp_path):
    identifier = backup_admin.create_keys(tmp_path / "chaves", PASSPHRASE)
    private = tmp_path / "chaves" / backup_admin.PRIVATE_NAME
    assert b"ENCRYPTED PRIVATE KEY" in private.read_bytes()
    if os.name == "posix":  # no Windows a proteção é por ACL, sem bits de modo
        assert private.stat().st_mode & 0o777 == 0o600
    public = sstbackup.load_public_key(tmp_path / "chaves" / backup_admin.PUBLIC_NAME)
    assert sstbackup.key_id(public) == identifier
    with pytest.raises(sstbackup.BackupFormatError):
        backup_admin.create_keys(tmp_path / "chaves", PASSPHRASE)
    with pytest.raises(sstbackup.BackupFormatError):
        backup_admin.create_keys(tmp_path / "curta", "curta")
    with pytest.raises(sstbackup.BackupFormatError, match="privada"):
        sstbackup.load_public_key(private)


@pytest.mark.parametrize("problem", ["ausente", "inexistente", "invalida"])
def test_without_a_valid_public_key_nothing_is_generated(tmp_path, problem):
    value = None
    if problem != "ausente":
        value = tmp_path / "publica.pem"
        if problem == "invalida":
            value.write_text("nada", encoding="utf-8")
    for api in open_backup_api(tmp_path, backup_public_key=value):
        response = api.call("POST", "/backups")
        assert response.status_code == 503
        assert response.json()["erro"]["codigo"] == "chave_backup_indisponivel"
        assert api.query("SELECT count(*) FROM backups") == [(0,)]


def test_owner_only_idempotent_request_single_active_and_cancel(api):
    other = _other_user(api)
    first = api.call("POST", "/backups", key="intencao-1").json()
    wait(api, first["operacao"])
    again = api.call("POST", "/backups", key="intencao-1").json()
    assert again["operacao"] == first["operacao"]
    assert api.query("SELECT count(*) FROM backups") == [(1,)]
    busy = api.call("POST", "/backups", token=other)
    assert busy.status_code == 409 and busy.json()["erro"]["codigo"] == "backup_em_andamento"
    path = f"/backups/{first['operacao']}"
    for method, url, body in (("GET", path, None), ("GET", path + "/conteudo", None),
                              ("POST", path + "/cancelar", None),
                              ("POST", path + "/confirmar", {"sha256": "0" * 64, "tamanho": 1})):
        assert api.call(method, url, body, token=other).status_code == 404, url
    assert api.client.get("/api/v1" + path + "/conteudo").status_code == 401
    # O histórico é compartilhado, sem identificador nem hash da operação alheia.
    history = api.call("GET", "/backups", token=other).json()
    assert history["itens"][0]["usuario"] == "OPERADORA TESTE"
    assert "operacao" not in history["itens"][0] and "sha256" not in history["itens"][0]

    assert api.call("POST", path + "/cancelar").json()["estado"] == "cancelado"
    assert api.call("POST", path + "/cancelar").json()["estado"] == "cancelado"
    assert _temporaries(api) == []
    assert api.call("GET", path + "/conteudo").status_code == 409
    assert api.call("POST", "/backups", token=other).status_code == 202


def test_cancel_during_preparation_leaves_no_files(api, monkeypatch):
    release = threading.Event()
    original = backup_service.take_snapshot

    def slow(source, destination):
        original(source, destination)
        assert release.wait(20)

    monkeypatch.setattr(backup_service, "take_snapshot", slow)
    operation = api.call("POST", "/backups").json()["operacao"]
    wait(api, operation, ("preparando",))
    assert api.call("POST", f"/backups/{operation}/cancelar").json()["estado"] == "cancelado"
    release.set()
    deadline = time.time() + 10
    while _temporaries(api) and time.time() < deadline:
        time.sleep(0.02)
    assert _temporaries(api) == [] and _state(api, operation) == ("cancelado", None)


def test_writes_continue_during_generation_and_snapshot_is_one_instant(api, tmp_path, monkeypatch):
    populate(api)
    taken, release = threading.Event(), threading.Event()
    original = backup_service.check_database

    def pause(db):
        taken.set()
        assert release.wait(20)
        original(db)

    monkeypatch.setattr(backup_service, "check_database", pause)
    operation = api.call("POST", "/backups").json()["operacao"]
    assert taken.wait(20)
    created = api.create("unidades", nome="Criada durante o backup")
    assert api.get("/unidades")["itens"]
    release.set()
    status = wait(api, operation)
    content = api.call("GET", f"/backups/{operation}/conteudo").content
    assert len(content) == status["tamanho"]
    saved = tmp_path / "c.sstbackup"
    saved.write_bytes(content)
    backup_admin.restore(saved, api.private, tmp_path / "r")
    with connect(tmp_path / "r" / "controle.db") as db:
        assert db.execute("SELECT 1 FROM unidades WHERE id=?", (created,)).fetchone() is None


def test_confirmation_is_checked_idempotent_and_recoverable(api, tmp_path):
    status, _ = make_backup(api, tmp_path / "c.sstbackup", confirm=False)
    path = f"/backups/{status['operacao']}/confirmar"
    good = {"sha256": status["sha256"], "tamanho": status["tamanho"]}
    for bad in ({**good, "sha256": "0" * 64}, {**good, "tamanho": status["tamanho"] + 1}):
        assert api.call("POST", path, bad).json()["erro"]["codigo"] == "confirmacao_recusada"
    # A confirmação se perde e a operação expira: o arquivo salvo ainda é válido.
    with connect(api.settings.database_path) as db:
        db.execute("UPDATE backups SET atualizado_em=0")
    api.manager.expire()
    assert _state(api, status["operacao"]) == ("expirado", None) and _temporaries(api) == []
    first = api.call("POST", path, good).json()
    assert first["estado"] == "concluido"
    assert api.call("POST", path, good).json() == first
    assert _actions(api).count("backup_concluido") == 1
    assert api.call("POST", f"/backups/{status['operacao']}/cancelar").status_code == 409


def test_restart_cleans_temporaries_and_marks_interrupted(tmp_path):
    for api in open_backup_api(tmp_path):
        operation = api.call("POST", "/backups").json()["operacao"]
        status = wait(api, operation)
        settings, folder = api.settings, api.manager.folder
        (folder / ("f" * 32 + ".db")).write_bytes(b"sobra em claro")
        (folder / "nao-e-nosso.txt").write_text("preservar", encoding="utf-8")
    manager = backup_service.BackupManager(settings)
    manager.startup()
    assert sorted(p.name for p in folder.iterdir()) == ["nao-e-nosso.txt"]
    with connect(settings.database_path) as db:
        assert tuple(db.execute("SELECT estado,erro,sha256 FROM backups").fetchone()) == (
            "falhou", "interrompido", status["sha256"])
    manager.close()


def test_failures_are_reported_without_leaving_files(api, monkeypatch):
    def fail(*_args, **_kwargs):
        raise OSError(28, "sem espaço")

    monkeypatch.setattr(backup_service.sstbackup, "encrypt_file", fail)
    operation = api.call("POST", "/backups").json()["operacao"]
    assert wait(api, operation, ("falhou",))["erro"] == "espaco_insuficiente"
    assert _temporaries(api) == [] and _actions(api)[-1] == "backup_falhou"
    monkeypatch.setattr(backup_service.shutil, "disk_usage",
                        lambda _: type("U", (), {"free": 1000})())
    response = api.call("POST", "/backups")
    assert response.status_code == 507
    assert response.json()["erro"]["codigo"] == "espaco_insuficiente"


def test_corrupted_attachment_blocks_the_backup(api):
    populate(api)
    with connect(api.settings.database_path) as db:
        db.execute("UPDATE anexos SET sha256=?", ("0" * 64,))
    operation = api.call("POST", "/backups").json()["operacao"]
    assert wait(api, operation, ("falhou",))["erro"] == "banco_inconsistente"
    assert _temporaries(api) == []


def test_expired_session_stops_operation_and_logout_releases_it(api):
    other = _other_user(api)
    operation = api.call("POST", "/backups", token=other).json()["operacao"]
    wait(api, operation, token=other)
    with connect(api.settings.database_path) as db:
        db.execute("UPDATE sessoes SET revogada_em=1 WHERE usuario_id=2")
    assert api.call("GET", f"/backups/{operation}/conteudo", token=other).status_code == 401
    other = api.login("outra pessoa", "135790")
    assert api.call("POST", "/auth/logout", token=other).status_code == 200
    # A sessão dona já estava revogada: fica "expirado" (ainda confirmável), sem arquivos.
    assert _state(api, operation) == ("expirado", None) and _temporaries(api) == []


@pytest.mark.parametrize("end,relogin", [("revogada_em=1", False), ("expira_absoluta_em=0", False),
                                         ("expira_inatividade_em=0", True)])
def test_owner_without_valid_session_does_not_block_others(api, tmp_path, end, relogin):
    status, saved = make_backup(api, tmp_path / "a.sstbackup", confirm=False)
    other = _other_user(api)
    with connect(api.settings.database_path) as db:
        db.execute(f"UPDATE sessoes SET {end} WHERE usuario_id=1")
    if relogin:  # a sessão nova da mesma pessoa não "revive" a cópia da sessão antiga
        api.login()
    accepted = api.call("POST", "/backups", token=other)
    assert accepted.status_code == 202, accepted.text
    wait(api, accepted.json()["operacao"], token=other)
    assert _state(api, status["operacao"]) == ("expirado", None)
    assert len(_temporaries(api)) == 1  # só a cópia da nova operação
    # Quem já tinha salvo o arquivo ainda registra depois de entrar de novo.
    again = api.login()
    done = api.call("POST", f"/backups/{status['operacao']}/confirmar",
                    {"sha256": status["sha256"], "tamanho": status["tamanho"]}, token=again)
    assert done.json()["estado"] == "concluido" and saved.is_file()


def test_logout_elsewhere_keeps_this_sessions_backup(api):
    operation = api.call("POST", "/backups").json()["operacao"]
    wait(api, operation)
    second = api.login()  # mesma conta em outro computador
    assert api.call("POST", "/auth/logout", token=second).status_code == 200
    assert _state(api, operation) == ("gerado", None)
    assert api.call("POST", "/auth/logout").status_code == 200
    with connect(api.settings.database_path) as db:
        assert db.execute("SELECT estado FROM backups").fetchone()[0] == "cancelado"


def _utc(*parts):
    return datetime(*parts, tzinfo=timezone.utc).timestamp()


@pytest.mark.parametrize("instant,day", [
    (_utc(2026, 12, 30, 2, 59, 59), "2026-12-29"),   # já é dia 30 em UTC
    (_utc(2026, 12, 30, 3, 0, 0), "2026-12-30"),     # virada em Brasília
    (_utc(2027, 2, 1, 2, 30), "2027-01-31"),          # virada de mês
    (_utc(2027, 1, 1, 2, 59), "2026-12-31"),          # virada de ano
])
def test_operational_date_follows_brasilia(instant, day):
    assert operational_time.today(instant).isoformat() == day


def test_backup_indicator_boundaries():
    now = _utc(2027, 1, 5, 2, 0)  # 04/01 às 23h em Brasília
    assert backup_service.situation(None, now) == "nunca"
    assert backup_service.situation(_utc(2027, 1, 4, 3, 0), now) == "em_dia"
    assert backup_service.situation(_utc(2027, 1, 4, 2, 59), now) == "pendente"
    assert backup_service.situation(_utc(2027, 1, 1, 15, 0), now) == "pendente"   # 3 dias
    assert backup_service.situation(_utc(2026, 12, 31, 15, 0), now) == "atrasado"  # 4 dias


def test_file_name_uses_brasilia_time_without_collisions(api, monkeypatch):
    fixed = operational_time.now(_utc(2027, 1, 1, 2, 30, 5))
    monkeypatch.setattr(backup_service.operational_time, "now", lambda instant=None: fixed)
    names = []
    for key in ("um", "dois"):
        response = api.call("POST", "/backups", key=key).json()
        names.append(response["nome_arquivo"])
        wait(api, response["operacao"])
        api.call("POST", f"/backups/{response['operacao']}/cancelar")
    assert names == ["Gaucha_Atestados_2026-12-31_23-30-05.sstbackup",
                     "Gaucha_Atestados_2026-12-31_23-30-05_2.sstbackup"]
