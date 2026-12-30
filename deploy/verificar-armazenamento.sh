#!/usr/bin/env bash
# Confere que os dados estão no disco esperado. Somente leitura: nada é criado.
# Uso: verificar-armazenamento.sh [--antes-do-provisionamento]
set -euo pipefail

falhar() { echo "armazenamento indisponivel: $1" >&2; exit 1; }

: "${SST_ARMAZENAMENTO:?informe SST_ARMAZENAMENTO}"
: "${SST_PONTO_MONTAGEM:?informe SST_PONTO_MONTAGEM}"

mountpoint -q -- "$SST_PONTO_MONTAGEM" || falhar "$SST_PONTO_MONTAGEM nao esta montado"
alvo="$SST_ARMAZENAMENTO"
if [ "${1:-}" = "--antes-do-provisionamento" ]; then
    # Na primeira implantação a pasta ainda não existe: confere o disco que a receberá.
    while [ ! -e "$alvo" ]; do alvo="$(dirname "$alvo")"; done
fi
[ "$(findmnt -n -o TARGET --target "$alvo" 2>/dev/null || true)" = "${SST_PONTO_MONTAGEM%/}" ] \
    || falhar "$SST_ARMAZENAMENTO nao pertence a $SST_PONTO_MONTAGEM"
if [ -n "${SST_UUID_ESPERADO:-}" ]; then
    [ "$(findmnt -n -o UUID --mountpoint "$SST_PONTO_MONTAGEM")" = "$SST_UUID_ESPERADO" ] \
        || falhar "UUID do disco diferente do esperado"
fi
[ "${1:-}" = "--antes-do-provisionamento" ] && exit 0

for pasta in dados chaves; do
    [ -d "$SST_ARMAZENAMENTO/$pasta" ] || falhar "pasta $pasta ausente"
done
[ -f "$SST_ARMAZENAMENTO/dados/.armazenamento" ] || falhar "marcador ausente"
[ -f "$SST_ARMAZENAMENTO/dados/controle.db" ] || falhar "banco ausente"
if [ -n "${SST_UID:-}" ]; then
    [ "$(stat -c %u "$SST_ARMAZENAMENTO/dados/controle.db")" = "$SST_UID" ] \
        || falhar "banco nao pertence ao usuario do servico"
fi
case "$(stat -c %a "$SST_ARMAZENAMENTO/dados")" in
    700|750) ;;
    *) falhar "permissao da pasta de dados deve ser 700 ou 750" ;;
esac
