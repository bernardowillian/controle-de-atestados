# Checkpoint de interrupção — Entrega 5

Interrompida a pedido do responsável em **29/12/2026, 17:24**. Retomada prevista: **30/12/2026**.

> **ATENÇÃO, antes de abrir o sistema de novo:** o código desta árvore está no **schema 14**.
> Iniciar o backend daqui apontando para `data-v2/entrega4/controle.db` **migra esse banco de
> 13 para 14**, e o código do checkpoint anterior não foi preparado para ele. Não use o banco
> homologado com esta árvore. A homologação da Entrega 5 deve usar uma cópia em
> `data-v2/entrega5/` (procedimento ainda a escrever, ver "Pendências").

## Como retomar (ler nesta ordem)

1. Este documento.
2. O enunciado original (PROMPT 17 — Implementação da Entrega 5, 90 requisitos, relatório
   final de 74 itens). Está na transcrição da sessão:
   `~/.claude/projects/-hd-projetos-empresa-controle-de-atestados/4c40f426-001d-471b-892a-ed17bf78dbd1.jsonl`.
3. `git status` e `git diff`. Nada foi commitado.

Regras que continuam valendo: não alterar `main` nem a tag `v1.1.0`; sem commit, push,
merge, rebase, instalador, release ou implantação; sem dados reais; não tocar em bancos de
homologação, no servidor da empresa, no ERP Contratos, na Gaúcha Gestão, em Cloudflare,
Tailscale, SSH, firewall ou Caddy real; não encerrar processos do responsável; não iniciar as
Entregas 6 ou 7. Armazenamento decidido: SQLite + arquivos com permissões Linux, **sem**
criptografia em repouso; criptografia obrigatória só nos arquivos de backup e HTTPS.

## Estado do Git no momento da interrupção

- Branch `develop/v2`, HEAD `49ed3cefb9cc5bca45976d5f01fa0e1cb0f22a7b` (checkpoint).
- `main` e `v1.1.0^{commit}`: `96b32b7ad342b74350ec8eb1de58cdc8ca22487c` (inalterados).
- Sem stash. `git diff --check` sem apontamentos.
- Modificados e novos: ver `status.txt` no backup.

## Feito

- Diagnóstico, leitura da documentação e backup prévio verificado em
  `/hd/projetos-empresa/backups/controle-de-atestados/entrega5-pre-20261229-154834/`.
- Backup `.sstbackup` (RSA-3072 + AES-256-GCM), administração de chaves e restauração em pasta
  separada: `app/services/sstbackup.py`, `app/backend/backup_*.py`, `routes/system.py`,
  `app/client/backup_flow.py`, `app/views/backup_v2.py`.
- Schema 14 (tabelas `backups` e `preferencias`), preferências por usuário, quatro abas de
  Configurações, fuso `America/Sao_Paulo` (`app/services/operational_time.py`).
- `/api/v1/health/ready`, comandos `recuperar-acesso` e `provisionar`, umask restrita.
- Implantação: `deploy/` (Dockerfile, compose, supervisor, unidade systemd, verificação de
  armazenamento, provisionamento, trecho de Caddy) e `.dockerignore`.
- Certificados de desenvolvimento novos (validade até 29/12/2027) em
  `certificados-dev-entrega5/` (ignorado pelo Git e **fora do backup**). Os antigos, que vencem
  em 20/01/2027, não foram tocados. A CA também é nova, pois a antiga vence no mesmo dia.
- Investigação de gravações no SQLite (`scripts/investigar-gravacoes.py`).

## Defeitos encontrados e corrigidos hoje

| # | Defeito | Correção |
|---|---|---|
| 1 | Primeiro provisionamento era recusado quando a pasta ainda não existia no disco | `deploy/verificar-armazenamento.sh` confere o ancestral existente |
| 2 | Healthcheck e supervisor chamavam `/health`; a rota é `/api/v1/health` | `deploy/compose.yaml`, `deploy/supervisor.sh` |
| 3 | Comentário dizia que o Caddy recusaria carregar sem `SST_REDE_INTERNA`; na verdade carrega e responde 403 a todos | `deploy/Caddyfile.trecho` |
| 4 | Abas de Configurações abertas depois da primeira apareciam **em branco** (área rolável 1×1) | `app/views/page.py`; teste de regressão em `tests/test_delivery5_ui.py` |
| 5 | Sessão expirada/revogada durante o backup deixava a operação bloqueando os demais por até 10 min | `app/backend/backup_service.py` (vínculo da operação com a sessão); teste em `tests/test_delivery5_backup.py` |

## Testes concluídos

| Teste | Resultado | Observação |
|---|---|---|
| Suíte completa antes das mudanças | 519 passaram, 1 aviso, 258,65 s | linha de base |
| Suíte completa no meio da implementação | 542 passaram, 5 falharam | testes adaptados depois; os 4 arquivos afetados: 29 passaram |
| Suíte completa sobre o estado atual | **não executada** | |
| `tests/test_delivery5_backup.py` | 31 passaram | após a correção 5 |
| `tests/test_delivery5_ui.py` | 13 passaram | após a correção 4 |
| `tests/test_delivery5_system.py` | 15 passaram | antes das correções 4 e 5 |
| `scripts/testar-infraestrutura.py` | 44 verificações, 0 falha | imagem construída **antes** da correção 5 |
| `scripts/validar-entrega5.py multiusuario` | 1 execução completa, 25 verificações OK (14 cenários) | clientes reais, XTEST; só o diálogo de arquivo e as falhas são simulados |

**Falhas durante o desenvolvimento** (todas resolvidas): além dos cinco defeitos acima, erros
dos próprios roteiros (cliente HTTP reaberto, campo a mais na troca de PIN, unidade systemd
temporária deixada por uma execução interrompida, corrida ao ler o histórico, digitação
perdendo o foco, conferência de integridade recebendo caminho em vez de conexão).
`systemd-analyze verify` acusa `hd.mount` nesta máquina por um ajuste local do `docker.service`.

**Interrompido:** a repetição do roteiro multiusuário (3 execuções seguidas). A 1ª concluiu;
a 2ª foi cortada no início, sem resultado; a 3ª não começou. Registros em `evidencias/` do
backup (`multi3.log` é de uma rodada anterior, com o erro de integridade já corrigido).

## Investigação de gravações (INT)

Reprodução em banco descartável: tabela em `evidencias/int.md` do backup. Gravam: renovação de
sessão após 5 s, consultas auditadas, atualização automática da Visão geral, login/logout, uso
de sessão expirada, backup, checkpoint do WAL e limpeza na inicialização. Não gravam: saúde,
histórico de backups, restauração separada.

Consulta somente leitura dos horários históricos: 14:54:22 coincide com um evento de auditoria
`exportacao_pdf`/`relatorio_detalhado`. Em 09:38, 10:51 e 14:00 não há evento: **causa não
comprovada**.

### `data-v2/entrega4/controle.db` mudou durante a sessão

- O SHA-256 registrado às 15:48 não confere mais; `mtime` 16:18:45.
- Sem evento de auditoria após 14:54:22 (horário local) e sem tentativa de login registrada.
- **Hipótese** (não comprovada, pois não há cópia anterior do banco): o cliente do responsável,
  aberto e conectado, fez um pedido e o backend apagou a sessão expirada do login das 14:51,
  que de fato não está na tabela `sessoes`.
- Nenhum teste referencia esse banco; meu acesso foi apenas leitura `immutable=1`.
- Permanece no schema 13.

## Processos

Ao interromper, não havia processo, contêiner ou unidade systemd de teste em execução.
Em execução apenas os do responsável, não tocados: backend (PID 1445514, porta 8002) e cliente
(PID 1446061). Ficaram no Docker local as imagens `controle-de-atestados:e5-teste` e
`caddy:2-alpine` (baixada do Docker Hub para o teste).

## Ponto exato da interrupção

Etapa "suítes repetidas e multiusuário com capturas": roteiro multiusuário corrigido e
aprovado uma vez, em repetição. **Próximo passo:** repetir o multiusuário e então executar o
modo `telas`, que **nunca foi executado**; `/hd/projetos-empresa/capturas/entrega5/` não existe.

## Pendências, em ordem

1. Reconstruir a imagem (o backend mudou) e repetir a infraestrutura:
   `docker build -f deploy/Dockerfile -t controle-de-atestados:e5-teste .`
   `.venv/bin/python -u scripts/testar-infraestrutura.py --trabalho /tmp/pasta-vazia`
2. Suíte completa 3 vezes seguidas e 10 repetições dos testes afetados, registrando
   quantidades, falhas, avisos e duração:
   `xvfb-run -a .venv/bin/python -m pytest -q`
3. Multiusuário 3 vezes:
   `xvfb-run -a -s "-screen 0 2560x900x24" .venv/bin/python -u scripts/validar-entrega5.py multiusuario`
4. Capturas em 1280×720, 1366×768, 1600×900 e 1920×1080, **abrindo e conferindo cada uma**:
   `xvfb-run -a -s "-screen 0 1366x768x24" .venv/bin/python scripts/validar-entrega5.py telas --saida /hd/projetos-empresa/capturas/entrega5`
5. Desempenho com 2.000 e 10.000 atestados (`scripts/benchmark-entrega5.py`, a criar),
   comparando com o checkpoint em condições equivalentes.
6. Ambiente de homologação `data-v2/entrega5/`: procedimento de cópia consistente (sem
   executá-lo nos dados do responsável sem autorização), opção 100% sintética e comandos
   **testados** (backend, dois clientes, dados, chaves, CID, encerramento, restauração).
7. CID-10: a fonte oficial responde em `http://www2.datasus.gov.br/cid10/V2008/downloads/CID10CSV.zip`
   (HTTP 200, 306.066 bytes, `Last-Modified` 13/10/2014; HTTPS não conecta). **Não baixado**:
   pedir autorização para baixar e comparar pela prévia; sem isso, registrar como pendência
   antes da implantação. Não importar.
8. Documentação: `ENTREGA5.md` (matriz dos 90 requisitos e roteiro de homologação A–E),
   `RELATORIO_ENTREGA5.md`, implantação, backup/restauração (incluindo substituição do banco com
   parada, preservação e retorno), recuperação administrativa; atualizar README e documentos de
   arquitetura, requisitos, decisões, plano, infraestrutura, segurança, API, homologação,
   padrão visual e melhorias pendentes. Marcar como superadas as propostas antigas de backup
   automático, criptografia de HD/volume, partições e nuvem. Registrar como indisponível o
   relatório de diagnóstico do Prompt 17.0.
9. Conferência final (seção 21 do enunciado) e relatório de 74 itens.

## Limitações já conhecidas, a documentar

- Sessão que expira durante o backup: o arquivo pode ficar salvo e verificado, mas a tela volta
  ao login e perde o resultado; o histórico não mostra conclusão.
- Testes adaptados por mudança legítima de comportamento (schema 14, campo `preferencias` no
  login, tela inicial padrão, abas de Configurações): justificar cada um no relatório.
- Senha antiga `SSTBACKUP2` da versão 1 superada pelo novo formato.
- Quem pertence ao grupo `docker` equivale a administrador do servidor.
- Risco residual: acesso físico ao disco ou administrativo privilegiado (decisão já tomada).
