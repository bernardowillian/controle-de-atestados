#!/usr/bin/env bash
# Passo único e explícito da primeira implantação: pastas, banco vazio e marcador.
# Executar como root, com as variáveis de /etc/controle-de-atestados/ambiente.
set -euo pipefail

aqui="$(cd "$(dirname "$0")" && pwd)"
: "${SST_UID:?}" "${SST_GID:?}" "${SST_ARMAZENAMENTO:?}"
"$aqui/verificar-armazenamento.sh" --antes-do-provisionamento

[ ! -e "$SST_ARMAZENAMENTO/dados/controle.db" ] || { echo "ja provisionado; nada foi alterado" >&2; exit 1; }
install -d -m 700 -o "$SST_UID" -g "$SST_GID" "$SST_ARMAZENAMENTO/dados"
install -d -m 750 -o "${SST_DONO_CHAVES:-root}" -g "$SST_GID" "$SST_ARMAZENAMENTO/chaves"

docker compose -f "$aqui/compose.yaml" run --rm --no-deps --entrypoint python backend \
    -m app.backend.cli provisionar

echo "Proximos passos: criar-primeira-conta e copiar a chave publica de backup para chaves/."
