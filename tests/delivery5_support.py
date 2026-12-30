"""Apoio da Entrega 5: chave de recuperação descartável e dados sintéticos."""
from datetime import date
from functools import lru_cache
import hashlib
import time

from catalog_support import open_api
from synthetic_data import fake_cpf

from app.services import sstbackup
from app.services.anexos import add_attachment_bytes
from app.services.atestados import save_record
from app.services.cats import save_cat
from app.database.connection import connect

PASSPHRASE = "frase-de-teste-descartavel"


@lru_cache(maxsize=2)
def key_pair(label="principal"):
    """(privada PEM, pública PEM, identificador); geradas só na memória dos testes."""
    return sstbackup.generate_key_pair(PASSPHRASE)


def write_keys(folder, label="principal"):
    private, public, _ = key_pair(label)
    folder.mkdir(parents=True, exist_ok=True)
    paths = folder / f"{label}-privada.pem", folder / f"{label}-publica.pem"
    paths[0].write_bytes(private)
    paths[1].write_bytes(public)
    return paths


def open_backup_api(directory, **overrides):
    private, public = write_keys(directory / "chaves")
    overrides.setdefault("backup_public_key", public)
    for api in open_api(directory, **overrides):
        api.private_path = private
        api.private = sstbackup.load_private_key(private, PASSPHRASE)
        api.manager = api.client.app.state.backups
        yield api


def populate(api, records=3):
    unit = api.create("unidades", nome="Unidade sintetica")
    role = api.create("cargos", nome="Cargo sintetico")
    doctor = api.create("medicos", nome="Profissional Sintetico")
    path = api.settings.database_path
    person = api.create("funcionarios", nome="Pessoa Ficticia", cpf=fake_cpf(1), matricula="1",
                        unidade_id=unit, cargo_id=role, ativo=True)
    with connect(path) as db:
        db.execute("INSERT INTO cid_catalogo(codigo,descricao,origem) "
                   "VALUES ('A00','Exemplo sintetico','importado')")
    ids = []
    for number in range(records):
        start = date(2025, 1, 2 + number % 20)
        # Períodos sobrepostos de propósito.
        ids.append(save_record(path, person, start, date(2025, 1, 25), "medico", "doenca_comum",
                               doctor_id=doctor, cid_codes=["A00"], allow_overlap=True))
    save_record(path, person, date(2025, 2, 1), date(2025, 2, 1), "comparecimento", "outro",
                False, 60)
    cat = save_cat(path, ids[0], "inicial", "emitida", "CAT-SINTETICA", date(2025, 1, 5))
    add_attachment_bytes(path, ids[0], "a.pdf", b"%PDF-1.4\n" + b"sintetico" * 100)
    add_attachment_bytes(path, ids[0], "b.png", b"\x89PNG\r\n\x1a\n" + bytes(range(256)) * 8)
    add_attachment_bytes(path, cat, "c.jpg", b"\xff\xd8\xff\xe0" + b"j" * 500, owner="cat")
    return ids


def wait(api, operation, states=("gerado",), token=None, timeout=60):
    deadline = time.time() + timeout
    while True:
        response = api.call("GET", f"/backups/{operation}", token=token)
        assert response.status_code == 200, response.text
        body = response.json()
        if body["estado"] in states:
            return body
        assert body["estado"] not in ("falhou", "cancelado"), body
        assert time.time() < deadline, body
        time.sleep(0.02)


def make_backup(api, destination, confirm=True):
    """Fluxo completo pela API; devolve a operação concluída e o caminho salvo."""
    response = api.call("POST", "/backups")
    assert response.status_code == 202, response.text
    status = wait(api, response.json()["operacao"])
    content = api.call("GET", f"/backups/{status['operacao']}/conteudo")
    assert content.status_code == 200, content.text
    assert hashlib.sha256(content.content).hexdigest() == status["sha256"]
    assert len(content.content) == status["tamanho"]
    destination.write_bytes(content.content)
    if confirm:
        done = api.call("POST", f"/backups/{status['operacao']}/confirmar",
                        {"sha256": status["sha256"], "tamanho": status["tamanho"]})
        assert done.status_code == 200, done.text
    return status, destination
