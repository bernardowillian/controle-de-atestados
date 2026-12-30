# Implantação e operação no servidor (futura)

**Nada deste documento foi executado no servidor da empresa.** A Entrega 5 preparou os
arquivos de `deploy/` e os validou em ambiente local isolado
(`scripts/testar-infraestrutura.py`). A implantação acontece em etapa posterior, acompanhada
pelo responsável, via SSH, e exige autorização.

## Arquitetura

```
Cliente desktop ──HTTPS 10.1.10.6:8445──> Caddy (host) ──HTTP 127.0.0.1:8002──> backend
                                                              (Docker, network_mode: host)
systemd (controle-de-atestados.service) ──> supervisor.sh ──> docker compose
SSD  /opt/controle-de-atestados                código e deploy/
HD   /armazenamento2/controle-de-atestados     dados/ (banco, segredo) e chaves/ (chave pública)
```

| Arquivo | Função |
|---|---|
| `deploy/Dockerfile`, `requirements-server.txt` | Imagem só do backend, versões fixadas, usuário sem privilégios |
| `deploy/compose.yaml` | Um processo, loopback, raiz somente leitura, sem capacidades, limites, logs com rotação |
| `deploy/controle-de-atestados.service` | Unidade systemd (`Restart=always`) |
| `deploy/supervisor.sh` | Sobe o contêiner e o acompanha; sai com erro para o systemd reiniciar |
| `deploy/verificar-armazenamento.sh` | Confere o disco antes de iniciar e durante a execução |
| `deploy/provisionar.sh` | Primeira implantação: pastas, banco vazio e marcador, uma única vez |
| `deploy/Caddyfile.trecho` | Bloco a acrescentar ao Caddy existente |
| `deploy/ambiente.exemplo` | Modelo de `/etc/controle-de-atestados/ambiente` (sem segredos) |

### Supervisão: por que não basta o Docker

Um contêiner `unhealthy` não é reiniciado pelo Docker. Por isso o compose usa `restart: "no"`
e quem reinicia é só o systemd: o supervisor confere a cada 15 s o disco e o estado do
contêiner; disco ausente, contêiner parado ou `unhealthy` encerram o supervisor com erro, e a
reinicialização repete a verificação do disco. A prontidão (`/api/v1/health/ready`: marcador,
banco, ao menos 256 MiB livres) é apenas registrada no log, pois reiniciar não devolve espaço.
`StartLimitBurst=10` em 10 minutos evita laço infinito; depois disso, intervenção manual.

### Proteção contra disco ausente

`/armazenamento2` precisa ser um ponto de montagem (e, se `SST_UUID_ESPERADO` estiver
preenchido, o UUID precisa conferir); o marcador e o banco precisam existir; o compose usa
`create_host_path: false` e o backend roda com `SST_REQUIRE_EXISTING_DATABASE=1`. Nenhuma
dessas camadas cria pasta ou banco quando o disco some.

## Pendências para a Entrega 7

Ainda não existem: releases identificadas por commit (hoje a imagem é marcada por `SST_VERSAO`,
por exemplo `2.0.0.dev1`); ensaio de atualização e reversão; montagem real do armazenamento e
recusa de partida sem ela; reinicialização real e supervisão prolongada; certificados e chaves
de backup definitivos; validação da rede local, portas e regras de acesso; confirmação da origem
e versão do CID-10. Lista completa no [checkpoint](CHECKPOINT_ENTREGA5.md#pendências).

## Procedimento de implantação (a executar na etapa própria)

Pré-condições a confirmar antes: faixa CIDR real da rede interna; porta 8445 e 8002 livres;
ponto de montagem e UUID do HD; espaço livre; par de chaves de backup gerado fora do servidor
(ver [BACKUP_RESTAURACAO.md](BACKUP_RESTAURACAO.md)); procedência do CID-10 aceita.

1. Criar o usuário de sistema dedicado, sem shell e **fora do grupo `docker`**:
   `sudo useradd --system --no-create-home --shell /usr/sbin/nologin controle-atestados`
2. Copiar o código revisado para `/opt/controle-de-atestados` (dono `root`, sem escrita para o
   serviço).
3. `sudo install -d -m 755 /etc/controle-de-atestados`, copiar `deploy/ambiente.exemplo` para
   `/etc/controle-de-atestados/ambiente` e preencher `SST_UID`, `SST_GID` (`id
   controle-atestados`) e `SST_UUID_ESPERADO` (`findmnt -no UUID /armazenamento2`).
4. Construir a imagem:
   `docker build -f deploy/Dockerfile -t controle-de-atestados:<SST_VERSAO> .`
5. Provisionar (uma única vez):
   `sudo sh -c 'set -a; . /etc/controle-de-atestados/ambiente; deploy/provisionar.sh'`
6. Instalar a chave **pública** de backup:
   `sudo install -m 640 -g <SST_GID> chave-backup-publica.pem /armazenamento2/controle-de-atestados/chaves/`
7. Instalar e iniciar a unidade:
   `sudo install -m 644 deploy/controle-de-atestados.service /etc/systemd/system/`,
   `sudo systemctl daemon-reload`, `sudo systemctl enable --now controle-de-atestados`
8. Criar a primeira conta (PIN digitado de forma oculta):
   `docker exec -it <contêiner> python -m app.backend.cli criar-primeira-conta`
9. Caddy: acrescentar `deploy/Caddyfile.trecho` ao Caddyfile existente, definir
   `SST_REDE_INTERNA` no ambiente do serviço do Caddy, validar com `caddy validate` e recarregar.
   Guardar cópia do Caddyfile anterior para reverter. Não alterar opções globais nem outros sites.
10. Distribuir aos clientes **somente** o certificado raiz da CA interna do Caddy (na instalação
    por pacote, normalmente
    `/var/lib/caddy/.local/share/caddy/pki/authorities/local/root.crt`; confirmar no servidor) e
    definir `SST_SERVER_URL=https://10.1.10.6:8445` e `SST_CA_BUNDLE=<caminho do root.crt>`.

## Restrição de rede

O backend escuta apenas em loopback (o processo recusa outro endereço). O Caddy escuta só em
`10.1.10.6` e responde 403 a origens fora de `SST_REDE_INTERNA`; o `X-Forwarded-For` enviado
pelo cliente é descartado pelo Caddy. **Depende da topologia real e não foi verificado:** faixa
da rede, roteador e redirecionamentos de porta, ausência de rota no Cloudflare Tunnel e
exposição pela Tailscale (um nó que anuncie a sub-rede `10.1.10.0/24` alcançaria a porta).

## Diagnóstico (somente leitura)

```bash
systemctl status controle-de-atestados
journalctl -u controle-de-atestados --since today
systemctl show controle-de-atestados -p NRestarts
docker compose -f /opt/controle-de-atestados/deploy/compose.yaml ps -a
docker logs --since 24h <contêiner>
findmnt /armazenamento2
df -h /armazenamento2
ss -ltn 'sport = :8002 or sport = :8445'
curl -sS http://127.0.0.1:8002/api/v1/health
curl -sS http://127.0.0.1:8002/api/v1/health/ready
curl -sS --cacert root.crt https://10.1.10.6:8445/api/v1/health
openssl x509 -in root.crt -noout -enddate
docker logs --since 24h <contêiner> 2>&1 | grep -E "backup_|nao_pronto|chave_publica"
```

(`docker compose` precisa das variáveis de `/etc/controle-de-atestados/ambiente`.)

| Sintoma | Causa provável |
|---|---|
| Unidade em `activating` repetidamente | Ver a linha `armazenamento indisponivel:` no journal |
| `ready` responde 503 | Log `nao_pronto`: marcador, banco ou espaço |
| Aplicativo: "chave pública não configurada" | Arquivo ausente ou inválido em `chaves/` |
| "Há um backup em andamento" | Outra operação ativa; expira em até 10 minutos sem dono |
| 403 no HTTPS | Origem fora de `SST_REDE_INTERNA` |

## Logs e retenção

Driver `json-file`, 10 MiB × 5 arquivos, só para este serviço. O backend não grava access log,
PIN, token, CPF, diagnóstico nem corpo de requisição; a auditoria de negócio fica no banco.

## Atualização e reversão

Construir a nova imagem com outra `SST_VERSAO`, gerar um backup pelo aplicativo, parar a
unidade, trocar a versão no arquivo de ambiente e iniciar. **Migrações de schema não voltam:**
para reverter depois de migrar, restaurar o backup anterior com a imagem anterior.

## Riscos residuais

Acesso físico ao disco ou administrativo privilegiado alcança os dados (armazenamento sem
criptografia em repouso, por decisão do responsável). Membros do grupo `docker` equivalem a
administradores. O HD tem muitas horas de uso: a cópia no pendrive é a proteção contra a perda.
