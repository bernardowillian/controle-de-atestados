# Checkpoint — encerramento das Entregas 4 e 4.1

29/12/2026. **A Entrega 5 ainda não foi iniciada** e aguarda definição de escopo e autorização.

## Estado do projeto

| Item | Valor |
|---|---|
| Repositório | `https://github.com/bernardowillian/controle-de-atestados` |
| Branch de desenvolvimento | `develop/v2` |
| Checkpoint anterior | `d90721ec996d815d5ce4e186847e69bc678b3f7d` |
| Versão em desenvolvimento / estável | `2.0.0.dev1` / `v1.1.0` (`main` em `96b32b7`) |
| Schema | 13, sem migração nas Entregas 4 e 4.1 |

O hash do commit deste encerramento não aparece aqui (seria autorreferência); ver `git log` e o manifesto complementar do backup.

## Entregas

Homologadas e versionadas: 1, 2, 2.1, 3, 3.1, 4 e 4.1. Pendentes: 5, 6 e 7.

**Requisitos homologados agora: 52** — 23 da Entrega 4 ([matriz](ENTREGA4.md#1-matriz-dos-23-requisitos)) e 29 da 4.1 ([matriz](ENTREGA4_1.md#8-requisitos)). Homologação declarada pelo responsável: *"Tudo homologado e gostei do resultado."* Vale para Linux com dados fictícios; não é homologação Windows nem autorização de implantação.

## Verificações

- **Testes:** 519 (111 a mais que os 408 da 3.1). Evolução: 149, 226, 277, 326, 372, 408, 501, 519. Único teste anterior alterado desde `d90721e`: em `test_client_ui_v2.py`, o exemplo de módulo indisponível passou de "Relatórios" para "Backup".
- **Antes do encerramento:** três suítes completas e dez repetições direcionadas (137 testes) aprovadas ([relatório](RELATORIO_ENTREGA4_1.md)).
- **No encerramento:** suíte completa com **519 aprovados** em 257 s (um aviso, já existente, de descontinuação do `httpx` no `TestClient` do Starlette); `main.py --self-test <arquivo>` com `OK`; `pip check` sem dependências quebradas; sem dependências novas nas Entregas 4 e 4.1.
- **Multiusuário:** 23 cenários (15 da 4 e 8 da 4.1), registrados no relatório da 4.1 e não repetidos no encerramento, porque o código não mudou. A primeira tentativa final dos roteiros **falhou** porque a tela virtual de 1600 px deixava o botão da segunda janela fora da área; repetidos em 2560 px, passaram.
- **Revisão no encerramento:** direcionada (rotas, serviços, consultas, exportações, telas novas, diffs e scripts), sem falha impeditiva. Os testes novos não foram relidos linha a linha.
- **Desempenho:** medições preservadas em [ENTREGA4.md §10](ENTREGA4.md#10-desempenho) e [ENTREGA4_1.md §9](ENTREGA4_1.md#9-desempenho), com métodos diferentes: não comparar entre si. Os gargalos sob concorrência **não** estão resolvidos.

## Evidências visuais (fora do Git)

- `/hd/projetos-empresa/capturas/entrega4/final3/` (antes, quatro resoluções e amostras de exportação);
- `/hd/projetos-empresa/capturas/entrega4_1/` (depois; 53 arquivos por resolução: 1280×720, 1366×768, 1600×900 e 1920×1080). Os `composicao-*` são montagens, não uma janela real.

## Backup final

`/hd/projetos-empresa/backups/controle-de-atestados/entrega4_e_4_1-homologada-20261229-145851/`: estado homologado **antes** desta documentação de encerramento. 250 arquivos; histórico, patch, arquivos novos, fontes, manifesto, somas e instruções. Somas e `git bundle verify` aprovados; reconstruído de duas formas, sem diferenças. Sem bancos, chaves, certificados, segredos ou planilhas.

## Arquitetura

Backend FastAPI independente, REST sob HTTPS; SQLite acessado somente pelo backend; cliente Tk sem acesso ao banco; sessões individuais, auditoria, controle de concorrência e idempotência. Regras gerenciais só no servidor (`app/services/gestao.py`).

## Inicialização (desenvolvimento)

Banco homologado: `data-v2/entrega4/controle.db`. **Não** recriar e **não** repetir `scripts/dados-entrega4.py`.

```bash
cd /hd/projetos-empresa/controle-de-atestados

SST_CID_IMPORT_ENABLED=1 \
.venv/bin/python -m app.backend.server \
  --database data-v2/entrega4/controle.db \
  --certfile certificados-dev/server.pem \
  --keyfile certificados-dev/server.key
```

```bash
cd /hd/projetos-empresa/controle-de-atestados

SST_SERVER_URL=https://127.0.0.1:8002 \
SST_CA_BUNDLE=certificados-dev/ca.pem \
.venv/bin/python main.py
```

`SST_CID_IMPORT_ENABLED=1` é configuração do ambiente de desenvolvimento, **não** a política de produção. Certificados válidos até **20/01/2027**; TLS obrigatório.

## Ocorrências nos bancos

Nenhuma causa está comprovada. Não há falha de segurança demonstrada; a investigação fica para a Entrega 5.

| Quando | Fatos | Hipótese |
|---|---|---|
| Entrega 3.1 | `entrega3_1/controle.db` modificado sem registro novo correspondente ([registro](ENTREGA3_1.md#ocorrência-não-esclarecida)) | não determinada |
| Entrega 4, ~10:51 | o mesmo arquivo mudou de hash; contagens e integridade conferiam; havia servidor do responsável aberto | gravação de sessão ou checkpoint desse servidor |
| Entrega 4.1, 14:00:30 | `entrega4/controle.db` gravado; último evento de auditoria às 13:29; sessão das 13:12 ausente; scripts usavam bancos temporários | expiração da sessão por inatividade |

No encerramento, o arquivo `entrega4/controle.db` tinha modificação às 14:54:22, anterior a este trabalho e posterior à abertura do servidor e do cliente pelo responsável (14:51). Os bancos não foram abertos pelo encerramento: a conferência de schema e integridade usou cópias temporárias (`entrega3_1` e `entrega4`: schema 13, `integrity_check` ok, sem violação de chave estrangeira).

## Limitações e pendências

Sem Windows, escalas de 125%/150%, Microsoft Excel, impressão ou rede real. Filtragem acima de 300 ms sob concorrência, PDF extenso, "servidor ocupado" e paginação seguem para a Entrega 6. Lista completa em [MELHORIAS_PENDENTES.md](MELHORIAS_PENDENTES.md#situação-após-o-encerramento-das-entregas-4-e-41).

## Próxima etapa prevista

Entrega 5 — infraestrutura, segurança de armazenamento, backups e implantação ([plano](PLANO_IMPLEMENTACAO.md)). Somente após autorização.
