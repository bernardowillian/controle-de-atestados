# Relatório de execução — Entrega 5

Datas: 29/12/2026 (implementação, interrompida às 17:24) e 30/12/2026 (retomada). Matriz,
roteiro de homologação e comandos: [ENTREGA5.md](ENTREGA5.md).

> Os itens 1 a 74 são o registro da **implementação**, anterior à homologação manual. A
> situação atual está em [Consolidação](#consolidação) e no
> [checkpoint](CHECKPOINT_ENTREGA5.md).

## Repositório e preparação

1. **Estado inicial:** `develop/v2` em `49ed3cefb9cc5bca45976d5f01fa0e1cb0f22a7b`; `main` e `v1.1.0^{commit}` em `96b32b7ad342b74350ec8eb1de58cdc8ca22487c`; sem stash.
2. **Checkpoint confirmado:** o mesmo HEAD, conferido de novo na retomada. A interrupção está em [CHECKPOINT_INTERRUPCAO_ENTREGA5.md](CHECKPOINT_INTERRUPCAO_ENTREGA5.md) (registro histórico; suas pendências foram tratadas depois). O relatório de diagnóstico do Prompt 17.0 não estava disponível.
3. **Backup pré-implementação:** `/hd/projetos-empresa/backups/controle-de-atestados/entrega5-pre-20261229-154834/`, além de `entrega5-interrupcao-20261229-172539/`.
4. **Checksums:** `SHA256SUMS` conferidos nos dois.
5. **Reconstrução:** verificada na criação (bundle, patch e fonte); na retomada, os 280 arquivos do backup de interrupção coincidiam com a árvore.
6. **Processos:** na interrupção havia só o backend (porta 8002) e o cliente do responsável, não tocados. Na retomada, nenhum processo de teste.
7. **Bancos preservados:** 22 hashes registrados em 30/12 e conferidos no fim (item 65).
8. **Suíte inicial:** 519 aprovados, 1 aviso, 258,65 s.

## Infraestrutura e segurança

9. **Arquitetura:** cliente desktop → HTTPS 8445 (Caddy do host) → backend único em 127.0.0.1:8002, em contêiner com rede do host, supervisionado por systemd; SQLite no HD.
10. **Dockerfile:** somente backend, dependências fixadas, sem bibliotecas gráficas, sem bancos, chaves ou segredos.
11. **Compose:** usuário não root, sistema somente leitura, sem capacidades, `no-new-privileges`, 1 GiB, 2 CPUs, 200 processos, `restart: "no"`, parada em 30 s, volumes sem criação automática.
12. **Systemd:** unidade `controle-de-atestados.service`, `Restart=always`, limite de 10 partidas em 10 min.
13. **Supervisão:** `supervisor.sh` acompanha processo, saúde, prontidão e armazenamento; um `up -d` isolado não é considerado saudável.
14. **Montagem ausente:** verificação de montagem e marcador, bind sem `create_host_path`, `SST_REQUIRE_EXISTING_DATABASE` e provisionamento explícito.
15. **Caddy futuro:** bloco em `deploy/Caddyfile.trecho`, sem opções globais; o Caddy real não foi tocado.
16. **Rede:** backend só em loopback; Caddy no IP interno com lista CIDR obrigatória (sem ela, 403 a todos); cabeçalho de origem do cliente descartado. Topologia, roteador, Cloudflare e Tailscale dependem da implantação.
17. **Fuso:** `America/Sao_Paulo` explícito no código (`operational_time.py`); auditoria em UTC; servidor inalterado.
18. **Permissões:** pastas 0700, arquivos 0600, umask restrita.
19. **Certificados:** nova CA e certificado em `certificados-dev-entrega5/` (até 29/12/2027; `localhost`, `127.0.0.1`, `::1`; chaves 0600). Os antigos vencem em 20/01/2027 e não foram alterados. Clientes precisam confiar na nova CA.

## Backup

20. **Arquitetura:** o cliente pede, o backend gera e cifra, o cliente baixa para um parcial no destino, confere e promove, e então confirma.
21. **Snapshot:** API de backup do SQLite, sem parar os usuários.
22. **Formato:** `.sstbackup` versão 3; chave de dados por cópia, AES-256-GCM em blocos de 1 MiB com ordem, cabeçalho e fim autenticados; chave embrulhada com RSA-3072 OAEP-SHA256.
23. **Chaves:** par gerado por `backup_admin gerar-chave`; pública no servidor, privada com frase fora dele. Só chaves descartáveis foram criadas.
24. **Conteúdo:** todo o banco (cadastros, atestados, CATs, anexos, CID, usuários e hashes, preferências, auditoria, histórico). Ficam fora ou são invalidados: sessões, tentativas de login, idempotência, `idempotencia.secret`, TLS e chaves.
25. **Transferência:** HTTPS validado, em blocos, vinculada à operação e ao usuário.
26. **Integridade:** banco e anexos verificados antes de cifrar; tamanho e SHA-256 no destino. O cliente não decifra; a autenticação completa ocorre na restauração.
27. **Histórico:** centralizado e paginado.
28. **Auditoria:** solicitação, conclusão, falha, cancelamento e recuperação.
29. **Cancelamento:** remove parciais e libera o servidor; sair durante a cópia pede confirmação.
30. **Temporários:** pasta restrita, limpeza no fim, no cancelamento, na expiração e na partida. Não há promessa de apagamento físico.
31. **Falhas:** servidor indisponível, sessão expirada ou revogada, falta de espaço (servidor e destino), destino sem permissão ou desconectado, arquivo existente, truncado ou divergente, falha de cifra, chave pública ausente, reinício, confirmação perdida e pedidos simultâneos. Disco cheio e pendrive removido foram **simulados** por erro do sistema. Falta de internet não afeta: nada depende dela (por projeto, sem teste específico).
32. **Interface:** indicadores, cópia, histórico e avisos (em dia, pendente, atrasado, nunca), só no módulo Backup.
33. **Restauração:** `backup_admin inspecionar | verificar | restaurar`, só em pasta nova; a substituição do banco operacional está documentada e não foi executada.
34. **Recuperação integral:** registros, identificadores, vínculos, anexos, usuários e autenticação conferidos em dados sintéticos; adulteração de cabeçalho, conteúdo, ordem de blocos, final, identificador de chave, chave errada e truncamento não produzem banco.

## Configurações e operação

35. **Geral:** empresa, departamento, fuso, conexão, HTTPS e ambiente; só consulta.
36. **Preferências:** menu lateral e tela inicial, salvar e restaurar padrões.
37. **Persistência:** no servidor, por identificador do usuário (sobrevive à troca de login e separa ambientes por banco).
38. **Catálogo CID-10:** importação, prévia e filtros preservados; quantidade, origem, versão e última importação.
39. **Procedência:** baixado em 30/12/2026 10:41:52 UTC, com autorização, de `http://www2.datasus.gov.br/cid10/V2008/downloads/CID10CSV.zip` (306.066 bytes; `Last-Modified` 13/10/2014; SHA-256 `84f23809275575f751255048064bbb244b0de33fd5987ab98df0f98e5f5d2c95`; versão "V2008" pelo caminho; CSVs de 01/10/2007). Arquivo local: SHA-256 `f0ac9693307afb03eb9ea2e006fd3132685d6bc92779d2b4419f296941e62b41`, preservado. Categorias 2.045 e subcategorias 12.451: 14.496 linhas, 14.233 códigos distintos, 263 repetidos; nenhum código ou descrição diferente; só muda o fim de linha (CRLF no oficial). HTTPS não conecta, então **a autenticidade não está criptograficamente provada**. Nada foi importado em banco do responsável.
40. **Sobre:** versões reais do cliente e do servidor, ambiente, compatibilidade, desenvolvimento e uso interno.
41. **Monitoramento:** `/health` (vida) e `/health/ready` (banco e armazenamento), sem gravar nem renovar sessão.
42. **Logs:** Docker `json-file`, 5 arquivos de 10 MiB; sem PIN nem token na varredura.
43. **Recuperação administrativa:** `cli recuperar-acesso`, em terminal, pelo dono do banco; PIN provisório oculto, sessões revogadas, auditado; sem endpoint e sem senha mestra. Quem administra o sistema operacional tem acesso privilegiado.
44. **Gravações no SQLite:** ver seção própria abaixo.
45. **Schema:** 13 → 14, com as tabelas `backups` e `preferencias`; testado em banco vazio, sintético e volumoso, nunca nos originais.

## Testes

46. **Automatizados:** 584 testes (os 519 anteriores mais os novos). Nenhum removido. Adaptações: schema esperado 13→14; campo `preferencias` no login; o cenário antigo fixa "Usuários" como tela inicial, pois o padrão passou a ser preferência da conta; a asserção de "módulo não disponível" deu lugar à de que Backup existe; o CID passou a ser uma aba; um teste que só passava em 29/12 passou a fixar o relógio também na rota.
47. **Três suítes completas:** 584 aprovados, 0 falhas, 1 aviso em cada: 358,8 s, 372,3 s e 368,9 s. O aviso é a depreciação `httpx`/`starlette.testclient`.
48. **Dez repetições direcionadas:** 118 aprovados, 0 falhas, 1 aviso em cada uma das 10, entre 100,7 e 162,5 s (arquivos da Entrega 5, gestão, interface v2, interface 3.1 e armazenamento).
49. **Multiusuário:** 3 execuções seguidas, 26 verificações e 0 falhas em cada. Dois clientes desktop reais, contas distintas, 14 cenários, XTEST; só o diálogo de arquivo e as falhas são simulados.
50. **Segurança:** adulteração, chaves, sessões, autorização por usuário, recuperação, permissões, logs e origem forjada.
51. **Infraestrutura isolada:** 44 verificações, 0 falhas. Imagem reconstruída com o código final. systemd de usuário; Caddy e disco cheio em ambiente descartável. Não equivale a reinício do servidor.
52. **Fuso:** meia-noite em Brasília e em UTC, virada de mês e ano, nomes e indicadores, com relógio fixado.

## Desempenho

53. Máquina de desenvolvimento, HDD, carga 1,8 a 3; banco sintético com anexos de 200 KB.

| Medida | 2.000 atestados | 10.000 atestados |
|---|---|---|
| Banco / anexos | 134,7 MB / 666 | 672,1 MB / 3.333 |
| Snapshot / verificação / criptografia | 2,38 / 0,38 / 2,0 s | 10,83 / 1,82 / 9,46 s |
| Transferência / verificação no cliente | 4,01 / 0,34 s | 13,94 / 1,49 s |
| Fluxo completo | 12,0 s | 43,5 s |
| Restauração | 4,7 s | 14,2 s |

Medianas e p95, em ms (parado → durante o backup):

| Operação | 2.000 | 10.000 |
|---|---|---|
| Painel | 393/475 → 609/2017 | 386/521 → 469/4377 (máx. 7695) |
| Relatório do mês | 374/397 → 523/1593 | 283/604 → 332/4528 |
| Exportação Excel | 405/477 → 541/1913 | 471/602 → 497/3937 (máx. 7819) |
| Gravação | 340/471 → 188/1031 | 246/341 → 204/1744 (máx. 3252) |

**O backup degrada visivelmente o p95** das consultas simultâneas, sobretudo com 10.000. Nessa medição, as cópias da fase de gravações em 10.000 **falharam** com um 503 "banco temporariamente indisponível"; o cliente passou a repetir o pedido. Três execuções posteriores concluíram (45 a 48 s, 129 a 148 gravações, pior espera 7,4 s, contra o limite de 10 s). A causa provável é disputa de disco, não comprovada. As medições são anteriores a essa correção e à do item 44.

Comparação com o checkpoint `49ed3ce` (2.000, 1 e 5 clientes, 7 repetições, 2 execuções por árvore): servidor −3% a +4%; 1 cliente −1% a +8%; 5 clientes +3% a +11%; gravação isolada 5,3 → 5,0 ms; gravação durante exportação 112 → 99 ms. A piora com 5 clientes não foi investigada.

54. **Recursos:** em repouso, 50 MiB de 1 GiB no contêiner; servidor até 102 MB de RSS; pico de ~52 MB nas fases de backup; temporários até cerca de 2× o banco (1.344 MB em 10.000); interface com p95 de ~6 ms no laço.

## Interface, documentação e conferência

55. **Capturas:** 88 em `/hd/projetos-empresa/capturas/entrega5/` (22 por resolução: 1280×720, 1366×768, 1600×900, 1920×1080), abertas e conferidas. Corrigidos: aba "Sobre o sistema" em branco e título errado do diálogo de saída. Observações aceitas: em 1280×720 o nome do responsável quebra em duas linhas; cancelamento por falha de destino aparece como "Cancelado". O teste automatizado não reproduz a aba em branco; quem a verifica é o roteiro de capturas.
56. **Documentação criada:** ENTREGA5, RELATORIO_ENTREGA5, IMPLANTACAO_SERVIDOR, BACKUP_RESTAURACAO, RECUPERACAO_ADMINISTRATIVA, checkpoint de interrupção.
57. **Atualizada:** README principal e da v2, ARQUITETURA, REQUISITOS, DECISOES_TECNICAS, PLANO_IMPLEMENTACAO, INFRAESTRUTURA, SEGURANCA, API, HOMOLOGACAO, PADRAO_VISUAL, MELHORIAS_PENDENTES. Relatórios históricos preservados; planos antigos marcados como superados.
58. **Matriz:** [ENTREGA5.md](ENTREGA5.md#matriz-de-rastreabilidade-90-requisitos): 63 implementados e testados, 9 aguardando homologação, 13 parcialmente validados, 5 dependentes da implantação.
59. **Arquivos:** 59 modificados (862 inserções, 101 remoções) e 37 novos (`git status`).
60. **Dependências:** nenhuma nova em execução no Linux; `tzdata` no Windows; `deploy/requirements-server.txt` fixa as versões da imagem.
61. **Autoteste:** `main.py --self-test` terminou com 0 e gravou `OK`.
62. **`pip check`:** `No broken requirements found.`
63. **`git diff --check`:** sem apontamentos.
64. **`git fsck`:** sem erros; apenas três objetos soltos (*dangling*).
65. **Bancos:** os 22 hashes de 30/12 conferem; `data-v2/entrega4/controle.db` permanece em `011d77a7…`, schema 13. `data-v2/entrega5/` não foi criado: a cópia dos seus dados depende de você.
66. **Processos:** nenhum processo, unidade ou contêiner de teste em execução. Os contêineres da Gaúcha Gestão local não foram tocados. Ficaram no Docker as imagens `controle-de-atestados:e5-teste` e `caddy:2-alpine`.
67. **Riscos residuais:** acesso físico ao disco ou administrativo privilegiado lê os dados (decisão aceita, sem criptografia em repouso); grupo `docker` equivale a administrador; perda da chave privada ou da frase torna os backups irrecuperáveis; a retenção depende do operador; qualquer conta ativa gera backup e, se habilitado, importa CID.
68. **Limitações:** sem Windows, pendrive real, escalas, servidor, rede interna nem reinício real; CID sem canal autenticado; a pendência de registro após sessão expirada se perde se o aplicativo for fechado; latência sob backup.
69. **Pendentes:** nenhum requisito sem implementação. 27 ainda não estão comprovados por completo: 9 de homologação, 13 parciais e 5 de implantação.
70. **Comandos de homologação:** [ENTREGA5.md](ENTREGA5.md#ambiente-de-homologação-data-v2entrega5).
71. **Produção:** nada foi implantado nem alterado no servidor da empresa.
72. **Git:** nenhum commit, push, merge, rebase, tag ou release.
73. **Entrega 6:** não iniciada.
74. **Parecer:** **apta para homologação manual no Linux.** Não é apta para produção antes de: homologação no Windows, chave de recuperação definitiva, procedência do CID por canal autenticado, confirmação da rede e da montagem no servidor e decisão sobre a latência durante o backup.

## Defeitos encontrados e corrigidos

Além dos cinco listados no checkpoint de interrupção:

| Defeito | Correção |
|---|---|
| Ajuste de permissões liberava os bloqueios do SQLite e outro processo podia apagar o WAL (**anterior a esta entrega**) | `storage.py`; teste com segundo processo |
| Sessão expirada após salvar perdia o registro da cópia | Pendência em memória e "Registrar novamente" |
| Sair em outra sessão cancelava o backup desta | Cancelamento por sessão |
| Um 503 passageiro derrubava o backup | Repetição no cliente |
| Sair durante o backup falava em "alterações não salvas" | Diálogo próprio |
| Aba "Sobre o sistema" em branco | `page.py` |
| Teste dependente da data; suíte abortava no encerramento do Tcl | `test_gestao_api.py`; `conftest.py` |

## Gravações no SQLite (INT)

**Fatos:** em banco descartável, gravam renovação de sessão, consultas auditadas, atualização automática da Visão geral, login e logout, uso de sessão expirada, backup, checkpoint do WAL e limpeza na partida; não gravam saúde, histórico de backups nem restauração separada. O evento de 14:54:22 coincide com `exportacao_pdf`. **Inconclusivos:** 09:38, 10:51, 14:00:30 e a alteração de `data-v2/entrega4/controle.db` às 16:18:45 de 29/12 (mudou o hash, sem evento de auditoria). A expiração de sessão é apenas **hipótese**, não causa comprovada. O banco segue no schema 13.

## Consolidação

30/12/2026, após a homologação manual ([registro](ENTREGA5.md#registro-da-homologação-manual)).
Somente documentação foi alterada; nenhum arquivo de código ou teste mudou desde o item 74.

| Verificação | Resultado |
|---|---|
| `xvfb-run -a -s "-screen 0 1600x900x24" .venv/bin/python -m pytest -q -p no:cacheprovider --durations=25` | 584 coletados e aprovados; 0 falhas; 0 ignorados; 1 aviso (depreciação `httpx` no `TestClient`); 340,75 s |
| Comparação com as três suítes da implementação | mesma quantidade e aviso; antes 358,8, 372,3 e 368,9 s |
| Testes mais demorados | `test_delivery5_ui::test_server_unavailable_is_explained` 11,6 s; `test_catalog_ui_v2::test_server_down_preserves_form` 11,1 s; demais até 4,4 s |
| `main.py --self-test` | saída 0, `OK` |
| `pip check`; compilação dos `.py`; `bash -n` dos scripts de `deploy/`; `git diff --check` | sem problemas |
| `git fsck` | sem erros; três objetos soltos (*dangling*) |

**Não repetidos** (valem os resultados históricos acima): multiusuário automatizado, dez
repetições direcionadas, infraestrutura em contêiner, benchmarks e capturas.

Matriz atualizada: 35 homologados no Linux, 34 implementados e testados, 4 aguardando
homologação, 12 parcialmente validados e 5 dependentes da implantação (total 90).
