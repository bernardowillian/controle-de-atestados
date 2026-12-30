#!/usr/bin/env bash
# Processo principal da unidade systemd: sobe o contêiner e o acompanha.
# Sai com erro quando o disco some ou o serviço deixa de responder, para que o
# systemd reinicie (e a verificação do disco volte a ser feita).
set -euo pipefail

aqui="$(cd "$(dirname "$0")" && pwd)"
compose=(docker compose -f "$aqui/compose.yaml")
intervalo="${SST_SUPERVISAO_INTERVALO:-15}"

"$aqui/verificar-armazenamento.sh"

parar() { "${compose[@]}" stop -t 30 backend >/dev/null 2>&1 || true; }
trap 'parar; exit 0' TERM INT

"${compose[@]}" up -d --no-build backend
id="$("${compose[@]}" ps -a -q backend)"
pronto=sim

while true; do
    sleep "$intervalo" & wait $!
    if ! "$aqui/verificar-armazenamento.sh"; then parar; exit 1; fi
    estado="$(docker inspect -f '{{.State.Status}} {{if .State.Health}}{{.State.Health.Status}}{{end}}' "$id" 2>/dev/null || echo ausente)"
    case "$estado" in
        "running healthy"|"running starting") ;;
        *) echo "servico com problema: $estado" >&2; parar; exit 1 ;;
    esac
    # Prontidão (banco, espaço): apenas registrada; reiniciar não devolve espaço.
    if docker exec "$id" python -c "import os,urllib.request as u; u.urlopen('http://127.0.0.1:'+os.environ['SST_PORT']+'/api/v1/health/ready', timeout=5)" >/dev/null 2>&1; then
        [ "$pronto" = sim ] || echo "servico voltou a ficar pronto" >&2
        pronto=sim
    else
        [ "$pronto" = nao ] || echo "servico nao esta pronto (ver logs do backend)" >&2
        pronto=nao
    fi
done
