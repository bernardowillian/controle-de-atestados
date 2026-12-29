# Entrega 4 — Visão Geral, indicadores, relatórios e exportações

Escopo aprovado pelo responsável em **29/12/2026**. Situação: **homologação funcional manual realizada pelo responsável; visual não aprovado**, refinado na [Entrega 4.1](ENTREGA4_1.md), homologado depois. (Situação **naquele momento**; o encerramento está na [seção 15](#15-encerramento-e-aprovação).) A organização de tela descrita aqui foi substituída pela da 4.1.

Ponto de partida: `develop/v2` em `d90721e` (408 testes, schema 13). Relatório de execução: [RELATORIO_ENTREGA4.md](RELATORIO_ENTREGA4.md).

## 1. Matriz dos 23 requisitos

| Requisito | Onde | Teste principal |
|---|---|---|
| VG-01 Indicadores | 10 cartões em três grupos: situação atual, período, pendências | `test_overview_values_tables_calendar_and_drilldown` |
| VG-02 Filtros combináveis | Período, unidade, cargo, funcionário; limpar um a um ou restaurar | `test_filters_shortcuts_validation_and_restore` |
| VG-03 Atalhos de período | Mês atual (padrão), mês anterior, personalizado; validação nos dois lados | idem; `test_malformed_filters_are_rejected` |
| VG-04 Calendário | Canvas mensal, faixas, legenda, detalhes, lista do dia e do mês | `test_calendar_navigation_is_independent_and_keeps_filters` |
| VG-05 Afastados hoje | Aba própria, período consolidado | `test_current_leaves_and_returns_consolidate_before_predicting` |
| VG-06 Retornos | Hoje e próximos 7 dias | idem |
| VG-07 CATs pendentes | Aba própria; abre a CAT ou o atestado | `test_pendencies_ignore_the_period_and_emitted_uses_emission_date` |
| VG-08 Sem anexos | Aba própria | idem |
| VG-09 Indicadores clicáveis | Detalhamento com os mesmos filtros | `test_every_indicator_matches_its_detail` |
| VG-10 Gráficos | Documentos por mês, dias por mês, dias por unidade | `test_charts_separate_documents_people_and_days` |
| VG-11 Atualização | Revisão do banco e data do servidor; aviso de dados desatualizados | `test_other_client_changes_reach_the_visible_overview`, `test_connection_failure_never_shows_zero_and_recovers` |
| REL-01 Detalhado | Módulo Relatórios | `test_every_report_generates_and_exports_both_formats` |
| REL-02 Por funcionário | idem | `test_multiple_employees_and_homonyms_are_identified_by_id` |
| REL-03 Por unidade | idem | `test_historical_unit_and_role_are_kept_and_groups_are_not_additive` |
| REL-04 Por cargo | idem | idem |
| REL-05 CATs | idem | `test_pendencies_ignore_the_period_and_emitted_uses_emission_date` |
| REL-06 Histórico individual | idem | `test_historical_values_survive_registry_changes` |
| REL-07 Comparecimentos | idem | `test_declarations_give_minutes_and_never_days` |
| REL-08 Sem anexos | idem | `test_report_filters_and_validation` |
| REL-09 Filtros combinados | Só os pertinentes; resultado marcado como desatualizado | `test_report_filters_mark_result_stale_and_clear` |
| REL-10 Excel | Abas Resumo e Dados | `tests/test_gestao_exports.py` |
| REL-11 PDF | Paginado, cabeçalho repetido, retrato ou paisagem | idem |
| REL-12 Colunas | Componente da 3.1; exportação padrão ou visível | `test_export_standard_and_visible_columns`, `test_column_preferences_are_per_report_and_per_session` |

## 2. Equivalência com a versão estável 1.1.0

As consultas locais da 1.x **não** foram copiadas: as regras foram reescritas em [gestao.py](../../app/services/gestao.py), no servidor.

| Recurso anterior | Regra na 1.1.0 | Na 2.0 | Endpoint | Situação |
|---|---|---|---|---|
| Atestados iniciados no mês | início no mês | "Atestados" do período (interseção), com "N iniciados no período" na linha de situação | `/visao-geral` | Preservado e ampliado |
| Funcionários afastados hoje | afastamento abrangendo hoje | igual, um por funcionário, com período consolidado | `/visao-geral` | Preservado |
| Funcionários ativos | cadastro ativo | igual, respeitando filtros do cadastro atual | `/visao-geral` | Preservado |
| Dias de afastamento no mês | união por funcionário | união por funcionário no período escolhido | `/visao-geral` | Preservado |
| CATs emitidas no mês | data de emissão | data de emissão no período | `/visao-geral` | Preservado |
| CATs pendentes | todas | todas, com lista | `/visao-geral` | Preservado |
| Atestados sem anexo | todos | todos os documentos, com lista e relatório | `/visao-geral`, `/relatorios` | Preservado |
| Retornos em 7 dias | união de períodos contínuos | igual, separando "Hoje" | `/visao-geral` | Preservado |
| Calendário mensal | faixas por semana, dica ao passar o mouse | mesma geometria (`calendario.py`), mais detalhes, lista por dia e teclado | `/visao-geral/calendario` | Preservado e ampliado |
| Cores do calendário | em afastamento, programado, finalizado, sem afastamento | mesmas, com símbolo; comparecimento tracejado | — | Preservado |
| Relatório por período | interseção; dias recortados | relatório detalhado | `/relatorios` | Preservado |
| Busca por nome ou CPF no relatório | texto livre | seletor de funcionário (nome ou CPF) | — | Substituído |
| Filtros de unidade, cargo, tipo, motivo | valores históricos | iguais | `/relatorios` | Preservado |
| Filtro de CAT "sem registro" / "não se aplica" | por motivo | "Não vinculada" combinada com o filtro de motivo (decisão da Entrega 3: situação derivada) | `/relatorios` | Alterado, ver nota |
| Coluna CAT com número | resumo textual | situação no detalhado; número no relatório de CATs | `/relatorios` | Alterado |
| Excel e PDF | CPF opcional; sem observações | iguais, com colunas escolhidas | `/relatorios/exportar` | Preservado e ampliado |

## 3. Arquitetura

```
Cliente Tk                         Servidor FastAPI
overview_v2 / reports_v2  ──HTTPS──  routes/management.py
calendar_v2 / charts_v2              gestao_service.py  (sessão, snapshot, auditoria)
gestao_common                        services/gestao.py (regras, únicas)
                                     services/exportacao.py (XLSX e PDF)
services/relatorio_modelos.py  (colunas e filtros, usado pelos dois lados)
```

- Uma única transação de leitura (snapshot WAL) por consulta; uma consulta por tabela, sem N+1.
- Anexos entram só como existência (`SELECT DISTINCT atestado_id`); nenhum BLOB, CID ou observação é lido.
- Cálculo e montagem de arquivos ocorrem fora da transação; a sessão é revalidada antes de auditar e entregar.
- **Schema 13 preservado**: nenhuma tabela nova, nenhuma gravação além da auditoria.

## 4. Endpoints

Todos exigem sessão válida e PIN não pendente. Filtros sempre no corpo, nunca na URL.

| Método e caminho | Corpo | Resposta |
|---|---|---|
| `GET /api/v1/gestao/opcoes` | — | `unidades`, `cargos` (cadastro e valores históricos) |
| `POST /api/v1/visao-geral` | `inicio`, `fim`, `unidade`, `cargo`, `funcionario_id` | `indicadores`, `afastados`, `retornos`, `cats_pendentes`, `sem_anexos` (até 500), `graficos`, `hoje`, `revisao` |
| `POST /api/v1/visao-geral/calendario` | `ano`, `mes`, dimensões | `registros` do mês |
| `POST /api/v1/visao-geral/detalhes` | filtros e `indicador` | `total`, `colunas`, `linhas` |
| `POST /api/v1/relatorios` | filtros, `relatorio`, `tipo`, `motivo`, `cat`, `anexos` | `linhas`, `resumo`, `notas`, `assinatura` |
| `POST /api/v1/relatorios/exportar` | o mesmo, mais `formato`, `colunas`, `incluir_cpf`, `assinatura` | arquivo, com `X-Arquivo-SHA256` |
| `GET /api/v1/revisao` | — | agora também `hoje` (data do servidor) |

Erros específicos: `409 relatorio_desatualizado` (o conteúdo mudou desde a geração), `resultado_muito_grande` (acima de 20.000 linhas, ou 10.000 no PDF; nada é cortado), `503 servidor_ocupado` (mais de duas exportações simultâneas por mais de 30 s).

As duas consultas do painel aceitam `X-Consulta-Automatica: 1`: a atualização automática **não renova** a inatividade da sessão.

## 5. Regras de cálculo

**Períodos** são inclusivos. Entra o documento que toca o período, mesmo iniciado antes. Exemplo: 28/12/2026 a 06/01/2027 são 10 dias; em dezembro contam 4, em janeiro 6.

**Dias consolidados:** união dos intervalos de cada funcionário, somada entre funcionários. Dias 1 a 5 e 4 a 8 são 2 documentos e **8 dias**. CIDs, CATs e anexos não multiplicam. A união é calculada por intervalos, sem expandir dia a dia (os gráficos percorrem meses, não dias).

**Comparecimento** não gera dias nem torna ninguém ausente. Minutos são somados à parte; "não informado" é diferente de zero.

**Atestados no período** não inclui declarações de comparecimento, contadas em cartão próprio.

**Unidade e cargo** são os gravados no documento. **Funcionários ativos** usa o cadastro atual. Funcionários são identificados pelo id; homônimos aparecem como "NOME (cad. N)".

**Grupos não aditivos:** com documentos sobrepostos em unidades (ou cargos) diferentes, o mesmo dia conta em cada grupo e uma vez só no total geral. Não há rateio inventado. O relatório informa "Dias contados em mais de um grupo" e avisa nas notas.

**Situação atual × período × pendências:**

| Grupo | Depende do período? | Depende do dia de hoje? |
|---|---|---|
| Ativos, afastados hoje, retornos | Não | Sim |
| Atestados, afastados, dias, comparecimentos, CATs emitidas | Sim | Não |
| CATs pendentes, sem anexos | Não (no painel) | Não |

**Retorno previsto:** dia seguinte ao fim do período contínuo (sobrepostos e consecutivos são unidos antes), de hoje até sete dias. O filtro de unidade e cargo aplica-se aos documentos que encerram o período.

**Relatório de CATs:** emitida entra pela data de emissão; pendente, pelo período do atestado. A coluna "Incluída pela data de" diz qual valeu.

**Sem anexos:** nenhuma linha em `anexos` para o atestado. Anexos próprios de uma CAT não contam (o compartilhamento da 3.1 é do atestado para a CAT). No painel vale para qualquer data; no relatório aplica-se o período.

**Data operacional:** a do servidor (`date.today()`). No servidor definitivo, o fuso precisa ser `America/Sao_Paulo` (pendência da Entrega 5).

## 6. Atualização entre clientes

Somente o módulo visível consulta a revisão (intervalo padrão: 15 s). Se a revisão ou o dia mudou, o painel consulta de novo, com os filtros **aplicados** (datas digitadas e não aplicadas são respeitadas). Há no máximo um pedido por vez: mudanças durante a consulta descartam a resposta atrasada e repetem. Ao sair da sessão, as telas são destruídas e respostas pendentes são ignoradas.

Falha de comunicação mantém os números anteriores com o aviso **DADOS POSSIVELMENTE DESATUALIZADOS** e o horário; sem nenhum dado, os cartões mostram "—", nunca zero.

Nos relatórios, o resultado não é trocado sozinho: a tela avisa que houve alterações e a exportação é recusada se o conteúdo mudou.

## 7. Exportações, privacidade e auditoria

- **Excel:** aba "Resumo" (identificação, período, filtros, data, totais, notas) e "Dados" (cabeçalho congelado, filtro, datas e números como tal, textos nunca interpretados como fórmula, zeros à esquerda preservados).
- **PDF:** identificação institucional sem logotipo, resumo, tabela com cabeçalho repetido, "Página X de Y", paisagem quando as colunas não cabem em retrato.
- Todas as linhas filtradas são exportadas, não só a página visível.
- **CPF** só com marcação explícita (desligada por padrão) e nunca aparece na tela dos relatórios. Não há coluna de CID, observação ou anexo.
- Os arquivos são montados em memória no servidor. A estação grava em arquivo temporário e renomeia; "Arquivo salvo" só aparece depois disso.
- **Auditoria** (quem, o quê, quando; nunca o conteúdo): `consulta_visao_geral`, `consulta_calendario`, `consulta_indicador`, `consulta_relatorio`, `exportacao_xlsx`, `exportacao_pdf` e a variante `_com_cpf`. A auditoria registra a **geração**, não que o arquivo foi salvo.

A atualização automática também é auditada: com painéis abertos e muitas gravações, a tabela de auditoria cresce mais (ver limitações).

## 8. Alterações em componentes existentes

| Componente | Mudança | Motivo e repercussão |
|---|---|---|
| `main_window.py` | Visão Geral e Relatórios; `open_record`; revisão com data | Módulos novos; demais telas inalteradas |
| `routes/catalogs.py` | `/revisao` devolve `hoje` | Campo adicional; clientes antigos ignoram |
| `client/http.py` | novos métodos; tempo limite maior para relatórios; download verificado | Chamadas antigas inalteradas |
| `services/overview.py` | `calendar_weeks` movido para `calendario.py` e reexportado | Tela local legada inalterada |
| `tests/test_client_ui_v2.py` | o exemplo de módulo indisponível passou de "Relatórios" para "Backup" | Relatórios agora existe; a verificação é a mesma |

## 9. Testes

Ver o relatório para os números finais. Arquivos novos: `tests/test_gestao_rules.py` (regras), `tests/test_gestao_api.py` (API, segurança), `tests/test_gestao_exports.py` (arquivos), `tests/test_gestao_ui.py` (interface real).

```bash
xvfb-run -a -s "-screen 0 1600x900x24" .venv/bin/python -m pytest -q
```

```bash
xvfb-run -a -s "-screen 0 2560x800x24" .venv/bin/python scripts/validar-entrega4.py multiusuario
```

## 10. Desempenho

Medições de 29/12/2026 no computador de desenvolvimento, com servidor e clientes na mesma máquina (HTTPS em loopback, sem latência de rede). Base: 350 funcionários, 2.000 e 10.000 atestados, CATs, sobreposições e um anexo de 200 KB a cada três documentos (bancos de 134 MB e 672 MB). Não são garantia para o servidor da empresa. Reproduzir: `scripts/benchmark-entrega4.py`.

**Metas** (um operador):

| Meta | 2.000 | 10.000 |
|---|---|---|
| Filtrar o painel ≤ 300 ms (pedido e desenho) | 121 ms | **326 ms** (acima) |
| Painel após autenticação ≤ 700 ms | 284 ms | 519 ms |
| Voltar ao painel já carregado ≤ 50 ms | 10 ms | 12 ms |

Outros tempos na tela: detalhamento 139 / 356 ms; relatório detalhado de um ano 131 / 265 ms (100 linhas por página).

**Servidor sem rede (mediana):** leitura do banco 11 / 55 ms; painel 17 / 91 ms; relatório de um ano 22 / 113 ms (1.371 / 6.742 linhas); Excel 0,4 / 1,8 s; PDF 2,7 / 15,6 s. A diferença para os tempos do cliente é transferência, serialização e desenho.

**Clientes simultâneos, todos pedindo ao mesmo tempo** (mediana / p95 / máximo, ms):

| Operação | 1 | 2 | 5 | 10 |
|---|---|---|---|---|
| Painel, 2.000 | 38 / 39 / 39 | 105 / 119 / 119 | 388 / 500 / 516 | 1131 / 1374 / 1388 |
| Painel, 10.000 | 162 / 188 / 188 | 347 / 435 / 435 | 1658 / 1915 / 2027 | 4980 / 5593 / 5615 |
| Filtro por unidade, 2.000 | 41 / 48 / 48 | 97 / 127 / 127 | 422 / 478 / 505 | 1050 / 1223 / 1228 |
| Filtro por unidade, 10.000 | 173 / 177 / 177 | 364 / 439 / 439 | 1851 / 2298 / 2312 | 4893 / 5584 / 5701 |
| Calendário, 2.000 | 18 / 18 / 18 | 47 / 50 / 50 | 312 / 345 / 348 | 885 / 1021 / 1024 |
| Calendário, 10.000 | 65 / 73 / 73 | 186 / 210 / 210 | 1339 / 1442 / 1446 | 4438 / 4626 / 4645 |
| Detalhamento, 2.000 | 36 / 37 / 37 | 79 / 94 / 94 | 387 / 439 / 449 | 1025 / 1144 / 1157 |
| Detalhamento, 10.000 | 159 / 165 / 165 | 331 / 383 / 383 | 1810 / 2020 / 2078 | 4661 / 5115 / 5225 |
| Relatório anual, 2.000 | 51 / 67 / 67 | 111 / 143 / 143 | 481 / 573 / 621 | 1178 / 1368 / 1374 |
| Relatório anual, 10.000 | 223 / 238 / 238 | 480 / 567 / 567 | 1931 / 2186 / 2214 | 5576 / 6478 / 6540 |
| Excel anual, 2.000 | 448 / 484 / 484 | 906 / 939 / 939 | 1687 / 2644 / 2644 | 2602 / 4187 / 4374 |
| Excel anual, 10.000 | 2361 / 2560 / 2560 | 4192 / 4270 / 4270 | 8432 / 10897 / 10897 | 12504 / 20546 / 21239 |
| PDF anual, 2.000 | 2728 / 2789 / 2789 | 5554 / 5688 / 5688 | 9172 / 14122 / 14122 | 14941 / 26529 / 26797 |
| PDF anual, 10.000 | 16112 / 16221 / 16221 | 32511 / 32582 / 32582 | 32978 / 33707 / 33707 | 33362 / 33438 / 33438 |

Amostras pequenas (5 por cliente; 2 nas exportações). **Erros:** só com 10.000 atestados, no PDF anual: `503 servidor_ocupado` em 6 pedidos com 5 clientes e 16 com 10. É a limitação de duas exportações simultâneas; o operador é avisado e repete.

**Tamanhos (2.000 / 10.000):** painel 263 / 397 KB; detalhamento 589 KB / 2,9 MB; relatório anual 586 KB / 2,9 MB; Excel 71 / 314 KB; PDF 227 KB / 1,1 MB.

**Gravação durante exportação:** mediana de 5 ms sozinha; com relatórios e Excel em paralelo, 12 ms (máximo 368 ms) com 2.000 e 108 ms (máximo 684 ms) com 10.000. Nenhuma gravação falhou.

**Gargalos para a Entrega 6:** (1) cada consulta lê e calcula sobre todo o histórico em um único processo Python, e pedidos simultâneos se enfileiram, o que leva a filtragem além de 300 ms a partir de 5 clientes pedindo no mesmo instante; (2) PDF grande; (3) detalhamento sem paginação.

## 11. Capturas e amostras

`/hd/projetos-empresa/capturas/entrega4/final3/` — 1280×720, 1366×768, 1600×900 e 1920×1080, mais `amostra-detalhado.xlsx` e `.pdf`. Fora do repositório.

## 12. Limitações

- Testado somente no Linux (Xvfb). Windows: apenas compatibilidade de código, sem execução; escalas 125%/150% não verificadas.
- O seletor de arquivos do sistema não é automatizado.
- Cada consulta lê todos os documentos do banco: o tempo cresce com o histórico (ver §10).
- Detalhamentos e listas do painel não são paginados (a lista "Sem anexos" do painel mostra os 500 mais recentes; o total e o relatório são completos).
- A tabela de auditoria cresce com as consultas automáticas; não há política de retenção (Entrega 6).
- A dica do calendário e dos gráficos depende do mouse; pelo teclado há "Listar registros do mês" e "Ver valores". As faixas não são percorridas uma a uma por Tab.
- PDF limitado a 10.000 linhas; Excel e tela, a 20.000.
- O CPF exportado é decisão do operador; o arquivo salvo sai do controle do sistema.
- O PDF usa as fontes padrão (Latin-1): caracteres fora desse conjunto podem não ser desenhados.

As pendências anteriores permanecem em [MELHORIAS_PENDENTES.md](MELHORIAS_PENDENTES.md).

## 13. Preparar a homologação

Certificados de desenvolvimento válidos até **20/01/2027**. O banco da 3.1 **não é alterado**: é copiado.

1. Na raiz do projeto, encerrar com Ctrl+C o servidor e os clientes abertos (eles ainda executam o código anterior). Conferir:

```bash
pgrep -af "app.backend.server|main.py"
```

2. Copiar o banco de forma consistente. O comando para se `data-v2/entrega4` já existir:

```bash
mkdir data-v2/entrega4 && .venv/bin/python -c "import sqlite3; o=sqlite3.connect('file:data-v2/entrega3_1/controle.db?mode=ro',uri=True); d=sqlite3.connect('data-v2/entrega4/controle.db'); o.backup(d); q=lambda s:d.execute(s).fetchone()[0]; print('schema',q('PRAGMA user_version'),q('PRAGMA integrity_check'),*(f'{t}={q(\"SELECT COUNT(*) FROM \"+t)}' for t in ('usuarios','funcionarios','atestados','cats','anexos')))" && cp -n data-v2/entrega3_1/idempotencia.secret data-v2/entrega4/
```

Esperado: `schema 13 ok` e contas e registros iguais aos da 3.1 (em 29/12: 3 usuários, 335 funcionários, 2 atestados, 2 CATs, 2 anexos). As contas e os PINs são os mesmos.

3. Servidor:

```bash
SST_CID_IMPORT_ENABLED=1 .venv/bin/python -m app.backend.server --database data-v2/entrega4/controle.db --certfile certificados-dev/server.pem --keyfile certificados-dev/server.key
```

4. Dados fictícios conferíveis (uma única vez; pede o PIN no terminal):

```bash
.venv/bin/python scripts/dados-entrega4.py --url https://127.0.0.1:8002 --usuario SEU_LOGIN
```

5. Primeiro e segundo clientes, cada um em um terminal, com contas diferentes:

```bash
SST_SERVER_URL=https://127.0.0.1:8002 SST_CA_BUNDLE=certificados-dev/ca.pem .venv/bin/python main.py
```

6. Testes automáticos (opcional):

```bash
xvfb-run -a -s "-screen 0 1600x900x24" .venv/bin/python -m pytest -q
```

## 14. Roteiro de homologação manual (somente dados fictícios)

**Base de cálculo.** Os registros do passo 4 são relativos ao dia em que forem criados (**H**). **M** é o mês anterior a H. Filtrar pela unidade `E4 UNIDADE NORTE` ou `SUL` isola as contas dos registros antigos.

| Funcionário | Unidade / cargo | Registros |
|---|---|---|
| E4 ALFA SOBREPOSTO | Norte / Auxiliar | dias 1–5 e 4–8 de M; CAT emitida no dia 10 de M; 1 anexo no primeiro |
| E4 BETA AFASTADO HOJE | Sul / Cozinheiro | H−1 a H+2; CAT pendente |
| E4 GAMA RETORNA HOJE | Norte / Cozinheiro | H−3 a H−1 (odontológico) |
| E4 DELTA COMPARECIMENTO | Sul / Auxiliar | 2 declarações em H: 90 minutos e sem duração |
| E4 EPSILON VIRADA DE MES | Norte / Auxiliar | dia 28 de M até o dia 6 do mês atual |

Marcar **OK** ou descrever a diferença.

| # | Grupo | Ação | Esperado | Requisito | OK |
|---|---|---|---|---|---|
| 01 | Início | Entrar e abrir Visão geral | Abre no mês atual, com horário de atualização | VG-01, 03 | |
| 02 | Indicadores | Filtrar unidade E4 SUL | Afastados hoje 1; Comparecimentos 2; CATs pendentes 1 | VG-01 | |
| 03 | Filtros | Funcionário E4 ALFA, Mês anterior | Atestados 2; Dias 8 (nunca 10); Afastados 1; CATs emitidas 1 | VG-02, 03 | |
| 04 | Filtros | Data final antes da inicial; data 31/02 | Mensagem; números não mudam | VG-03 | |
| 05 | Filtros | X no funcionário; Restaurar filtros | Volta ao mês atual, sem filtros | VG-02 | |
| 06 | Calendário | Mês anterior com ◀; clicar faixa do ALFA | Faixas nos dias 1–8; detalhes sem CPF, CID ou observação | VG-04 | |
| 07 | Calendário | Clicar no número de um dia; Voltar ao mês atual | Lista do dia; hoje destacado; período dos cartões inalterado | VG-04 | |
| 08 | Atuais | Aba Afastados hoje | E4 BETA uma vez, retorno H+3; DELTA não aparece | VG-05 | |
| 09 | Retornos | Aba Retornos previstos | GAMA "Hoje"; BETA "Próximos 7 dias" (H+3) | VG-06 | |
| 10 | CATs | Aba CATs pendentes, Abrir registro, escolher a CAT | Abre a CAT do BETA; voltar mantém os filtros | VG-07 | |
| 11 | Sem anexos | Aba Sem anexos | Não traz o primeiro atestado do ALFA | VG-08 | |
| 12 | Clicáveis | Clicar em Dias de afastamento e em Sem anexos | Total igual ao cartão; abre o registro | VG-09 | |
| 13 | Gráficos | Aba Gráficos; Ver valores | Três gráficos separados, com títulos e valores | VG-10 | |
| 14 | Multiusuário | No cliente B, criar um atestado; aguardar no A | A atualiza em até 15 s, sem clicar | VG-11 | |
| 15 | Multiusuário | Deixar uma data digitada sem aplicar no A e gravar no B | A atualiza mantendo o período aplicado | VG-11 | |
| 16 | Detalhado | Relatórios → Detalhado, E4 ALFA, Mês anterior | 2 linhas; "Dias consolidados: 8" | REL-01, 09 | |
| 17 | Consolidados | Por funcionário, unidade e cargo, mês anterior | ALFA: 2 documentos, 8 dias; nota de grupos não aditivos | REL-02–04 | |
| 18 | CATs | Relatório de CATs, de M dia 1 até H | ALFA por "Emissão", BETA por "Atestado" | REL-05 | |
| 19 | Histórico | Histórico sem funcionário; depois E4 EPSILON de M dia 1 ao fim do mês atual | Botão bloqueado; dias = (dias de M − 27) + 6 | REL-06 | |
| 20 | Comparecimentos | Relatório, mês atual, E4 DELTA | 1 linha, 2 documentos, 90 minutos, 1 sem duração | REL-07 | |
| 21 | Sem anexos | Relatório de M, E4 ALFA | Só o segundo atestado | REL-08 | |
| 22 | Filtros | Mudar um filtro após gerar | Aviso "DESATUALIZADO"; Exportar bloqueado | REL-09 | |
| 23 | Tabela | Ocultar, mover, redimensionar, redefinir; sair e entrar | Outro relatório não muda; volta ao padrão | REL-12 | |
| 24 | Excel | Exportar padrão e "visíveis"; abrir o arquivo | Resumo e Dados; datas e números; sem CPF | REL-10, 12 | |
| 25 | Excel | Exportar com "Incluir CPF" | Coluna CPF presente | REL-10 | |
| 26 | PDF | Exportar o detalhado sem filtros | Cabeçalho repetido, páginas, nada cortado | REL-11 | |
| 27 | Exportação | Gerar; gravar algo no B; exportar no A | Recusa e pede nova geração | REL-09 | |
| 28 | Falha | Parar o servidor (Ctrl+C) e clicar Atualizar | Aviso de dados desatualizados; nada zerado | VG-11 | |
| 29 | Recuperação | Religar o servidor | Volta sozinho, ou após entrar de novo se a sessão venceu | VG-11 | |
| 30 | Regressão | Funcionários, Unidades, Cargos, Médicos, Atestados, CAT, Configurações, Usuários | Como na Entrega 3.1; rascunho preservado ao abrir registro pela Visão geral | — | |

Se H for dia 1, 2 ou 3, o atestado do GAMA começa em M e entra nas contas de M.

## 15. Encerramento e aprovação

Sequência dos fatos, em 29/12/2026:

1. A Entrega 4 foi homologada **funcionalmente**; a primeira interface **não** foi aprovada visualmente.
2. O responsável apontou poluição visual; 29 melhorias foram discutidas e aprovadas.
3. A [Entrega 4.1](ENTREGA4_1.md) as implementou.
4. O responsável homologou o resultado final:

> Tudo homologado e gostei do resultado.

5. E autorizou o versionamento:

> Autorizo o versionamento conjunto das Entregas 4 e 4.1, incluindo commit e push para develop/v2.

Os 23 requisitos da seção 1 (VG-01 a VG-11 e REL-01 a REL-12) ficam **homologados**, por aprovação integral declarada pelo responsável. Não foram informados resultados item a item do roteiro da seção 14. A aprovação não é homologação Windows nem autorização de produção ou de dados reais.
