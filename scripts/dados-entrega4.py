"""Registros fictícios da Entrega 4, gravados pela API num servidor já em execução.

    SST_CA_BUNDLE=certificados-dev/ca.pem .venv/bin/python scripts/dados-entrega4.py \
        --url https://localhost:8443 --usuario "login"

O PIN é pedido no terminal e não é gravado. Cria somente cadastros com o prefixo "E4" e não
altera os existentes. Executar uma única vez por banco: se os cadastros E4 já existirem, para.
As datas são relativas ao dia da execução; o resumo impresso no fim traz os valores esperados.
"""
from __future__ import annotations

import argparse
import getpass
import sys
from datetime import date, timedelta
from pathlib import Path
from uuid import uuid4

ROOT = Path(__file__).resolve().parents[1]
sys.path[:0] = [str(ROOT), str(ROOT / "scripts")]

from app.client.config import ClientConfig
from app.client.http import ApiClient
from synthetic_data import fake_cpf

PREFIX = "E4"
PDF = b"%PDF-1.4\nanexo ficticio da entrega 4\n%%EOF\n"


def create(api, resource, data):
    return api.create_record(resource, data, idempotency_key=uuid4().hex)["id"]


def document(api, resource, data):
    return api.create_document(resource, data, idempotency_key=uuid4().hex)["id"]


def atestado(api, person, start: date, end: date, **extra):
    data = {"funcionario_id": person, "inicio": start.isoformat(), "termino": end.isoformat(),
            "tipo": "medico", "motivo": "doenca_comum", "afastamento": True, "minutos": None,
            "observacoes": "", "cids": [], "medico_id": None, **extra}
    return document(api, "atestados", data)


def declaration(api, person, day: date, minutes):
    return atestado(api, person, day, day, tipo="comparecimento", afastamento=False,
                    minutos=minutes)


def cat(api, origin, status="pendente", issued=None, number=""):
    return document(api, "cats", {
        "atestado_id": origin, "tipo": "inicial", "status": status, "numero": number,
        "data_emissao": issued.isoformat() if issued else None, "observacoes": ""})


def seed(api, today: date | None = None, crowd: int = 0) -> dict:
    """Cenário com contas conferíveis. `crowd` acrescenta afastamentos hoje (capturas)."""
    today = today or date.today()
    if any(u["nome"].startswith(PREFIX + " ") for u in api.list_records("unidades")["itens"]):
        raise SystemExit("Os cadastros E4 já existem neste banco. Nada foi alterado.")
    previous = (today.replace(day=1) - timedelta(days=1)).replace(day=1)
    north = create(api, "unidades", {"nome": "E4 UNIDADE NORTE"})
    south = create(api, "unidades", {"nome": "E4 UNIDADE SUL"})
    role_a = create(api, "cargos", {"nome": "E4 AUXILIAR"})
    role_b = create(api, "cargos", {"nome": "E4 COZINHEIRO"})
    numbers = iter(range(9100, 9400))

    def person(name, unit, role):
        return create(api, "funcionarios", {"nome": name, "cpf": fake_cpf(next(numbers)),
                                            "unidade_id": unit, "cargo_id": role})

    alfa = person("E4 ALFA SOBREPOSTO", north, role_a)
    beta = person("E4 BETA AFASTADO HOJE", south, role_b)
    gama = person("E4 GAMA RETORNA HOJE", north, role_b)
    delta = person("E4 DELTA COMPARECIMENTO", south, role_a)
    epsilon = person("E4 EPSILON VIRADA DE MES", north, role_a)

    # ALFA: dias 1 a 5 e 4 a 8 do mês anterior = 2 documentos, 8 dias (nunca 10).
    first = atestado(api, alfa, previous, previous.replace(day=5))
    atestado(api, alfa, previous.replace(day=4), previous.replace(day=8), permitir_sobreposicao=True)
    # BETA: ontem até depois de amanhã; retorno previsto em 3 dias.
    current = atestado(api, beta, today - timedelta(days=1), today + timedelta(days=2),
                       motivo="doenca_ocupacional")
    # GAMA: terminou ontem; retorno previsto hoje.
    ended = atestado(api, gama, today - timedelta(days=3), today - timedelta(days=1),
                     tipo="odontologico")
    declaration(api, delta, today, 90)
    declaration(api, delta, today, None)
    # EPSILON: dia 28 do mês anterior ao dia 6 do mês atual.
    atestado(api, epsilon, previous.replace(day=28), today.replace(day=6))
    cat(api, current)
    cat(api, first, "emitida", previous.replace(day=10), "0001234")
    api.upload_attachment("atestados", first, "laudo-ficticio.pdf", PDF,
                          idempotency_key=uuid4().hex)
    for index in range(crowd):
        extra = person(f"E4 PESSOA ADICIONAL COM NOME BEM LONGO NUMERO {index + 1:02d}",
                       (north, south)[index % 2], (role_a, role_b)[index % 2])
        atestado(api, extra, today - timedelta(days=index % 5),
                 today + timedelta(days=index % 3))
    return {"hoje": today, "mes_anterior": previous, "alfa": alfa, "beta": beta, "gama": gama,
            "delta": delta, "epsilon": epsilon, "atestado_atual": current,
            "atestado_encerrado": ended}


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    parser.add_argument("--url", required=True)
    parser.add_argument("--usuario", required=True)
    arguments = parser.parse_args()
    ca = ROOT / "certificados-dev" / "ca.pem"
    config = ClientConfig.from_env()
    config = ClientConfig(server_url=arguments.url, ca_bundle=config.ca_bundle or ca)
    with ApiClient(config) as api:
        api.login(arguments.usuario, getpass.getpass("PIN (não é gravado): "))
        try:
            info = seed(api)
        finally:
            api.logout()
    previous = info["mes_anterior"]
    print(f"Pronto. Cadastros E4 criados em {info['hoje']:%d/%m/%Y}.")
    print(f"E4 ALFA: 2 documentos e 8 dias em {previous:%m/%Y} (período do dia 1 ao 8).")
    print("E4 BETA: afastado hoje, CAT pendente. E4 GAMA: retorno previsto hoje.")
    print("E4 DELTA: 2 comparecimentos hoje (90 minutos informados em um).")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
