# Entrega 4.1 — Refinamento visual da Visão Geral e dos Relatórios

**Situação:** **homologada pelo responsável em 29/12/2026** ([seção 14](#14-encerramento-e-aprovação)) e versionada junto com a Entrega 4. Sem tag, release ou instalador. A Entrega 5 não foi iniciada. Resultados de execução: [RELATORIO_ENTREGA4_1.md](RELATORIO_ENTREGA4_1.md).

## 1. Motivação

Na homologação manual da Entrega 4, o responsável confirmou o funcionamento, mas **não aprovou o visual**:

> Fiz a homologação, funcionar está funcionando, porém achei as telas muito poluídas, muito.
> Muita informação grudada uma na outra.
> O calendário eu não quero scroll nele, pode ter scroll na tela, mas não nele.
> Também estou achando poluída a tela de relatórios.

Os 29 requisitos UX4 foram aprovados integralmente pelo responsável em **29/12/2026**.

Causas identificadas no código e nas capturas da Entrega 4: espaçamentos de 2 a 6 px; indicadores sem preenchimento; a página presa à altura da janela, o que dava ao calendário e aos gráficos só a sobra (e uma rolagem própria para cada um); calendário limitado a 4 faixas por semana ("+N no dia"); três gráficos num único Canvas; resumo dos relatórios em um parágrafo em negrito; notas técnicas sempre abertas.

## 2. Arquitetura visual

Novo módulo `app/views/page.py`:

| Componente | Função |
|---|---|
| `ScrollPage` | Única rolagem vertical da tela; sem rolagem horizontal; espaço da barra sempre reservado |
| `Section` | Painel com título, recolhível sem destruir o conteúdo |
| `Flow` | Colunas iguais conforme a largura (filtros, indicadores, gráficos) |
| `WrapRow` | Abas que passam para a linha seguinte |
| `MetricGrid` | Indicadores do resumo do relatório |

Nenhuma regra de negócio, cálculo, contrato de API, exportação ou schema (13) mudou. O cliente continua sem acesso ao SQLite.

Componentes compartilhados alterados: `SmartTable` ganhou o parâmetro `columns_button` (padrão inalterado) e `icons.py` ganhou o ícone `calendar`. Menu lateral, barra superior, login, cadastros, Atestados, CATs, Configurações e Usuários não mudaram.

## 3. Rolagem

| Componente | Vertical | Horizontal |
|---|---|---|
| Páginas Visão geral e Relatórios | Sim | Não |
| Calendário | **Não** | **Não** |
| Gráficos | **Não** | **Não** |
| Tabelas de registros | Quando necessária | Quando necessária |

- Roda do mouse (Linux e formato do Windows), barra, Page Up/Page Down, setas sobre calendário e gráficos, e Tab (o controle focado é trazido para a área visível).
- Sobre uma tabela, a roda rola a tabela; no começo ou no fim dela, volta a mover a página.
- Os vínculos são de uma marca própria de cada página; nada é global (`bind_all`) e tudo é removido quando a tela é destruída.
- A posição é mantida em atualizações automáticas; enquanto um mês carrega, o calendário conserva a altura para a página não saltar.

## 4. Visão geral

Ordem: cabeçalho (fixo), **Filtros** (recolhível), linha de situação, **Situação atual**, **Resumo do período**, **Pendências operacionais**, abas, conteúdo da aba. Cada grupo diz a própria referência temporal.

Filtros recolhidos mostram o período aplicado, os filtros ativos e, havendo, as datas digitadas e ainda não aplicadas. Recolher não consulta, não aplica e não limpa. A semântica dos filtros é a mesma: unidade, cargo, funcionário e atalhos aplicam na hora; datas digitadas, com Enter ou **Aplicar período**. O estado recolhido vale só na sessão.

## 5. Calendário

- Altura = cabeçalho + soma das semanas; cada semana = `máx(100, 30 + faixas × 27 + 8)` px lógicos.
- Todas as faixas são desenhadas: deixou de existir o limite de 4 por semana e o "+N no dia".
- Nomes que não cabem terminam em "…"; a dica e os detalhes mostram o nome inteiro.
- Navegação, legenda, instrução e grade em blocos separados.
- Deixou de rolar sozinho até a semana atual (isso movia a tela sem o operador pedir).

## 6. Gráficos

Três painéis com título, métrica, período de referência e escala própria, com linhas auxiliares. Os dois de evolução ficam lado a lado quando cada um tem ao menos 560 px lógicos; senão, um abaixo do outro. O de unidades cresce com a quantidade de unidades e quebra nomes longos em linhas. Zeros não são escritos sobre os meses vazios; continuam na dica e em **Ver valores**. A dica some ao rolar, trocar de aba ou redimensionar.

## 7. Relatórios

1. **Configuração do relatório:** tipo, período, unidade, cargo, funcionário, **Filtros avançados** (recolhidos; o título diz quantos estão ativos e quais) e, ao final, **Limpar filtros** e **Gerar relatório**. Recolhível só depois de gerar, e nunca automaticamente.
2. Linha de estado (sempre visível: gerando, erro, desatualizado).
3. **Resumo dos resultados:** as mesmas métricas do servidor, inclusive zeros.
4. **Registros encontrados:** quantidade, período e estado; **Colunas** e **Exportar**; tabela com 6 a 15 linhas visíveis; aviso de não somar, quando aplicável; **Abrir registro** e paginação.
5. **Critérios de cálculo deste relatório:** as notas completas, recolhidas.

## 8. Requisitos

"Testado" é teste automatizado e conferência do agente. A homologação dos 29 requisitos pelo responsável é posterior e está na [seção 14](#14-encerramento-e-aprovação); a coluna abaixo preserva a classificação técnica.

| Requisito | Classificação | Evidência |
|---|---|---|
| UX4-01 Margens internas | Implementado e testado | capturas |
| UX4-02 Espaçamentos | Implementado e testado | capturas |
| UX4-03 Separação de blocos | Implementado e testado | capturas |
| UX4-04 Conforto antes de compactação | Implementado e testado | capturas; `PADRAO_VISUAL.md`; julgamento final é do responsável |
| UX4-05 Rolagem da página | Implementado e testado | `test_page_scrolls_by_wheel_and_keyboard…`, `test_tab_key…`, `test_scroll_bindings…` |
| UX4-06 Filtros | Implementado e testado | testes de filtros; capturas |
| UX4-07 Cartões | Implementado e testado | `test_indicators_and_tabs_reflow…` |
| UX4-08 Três grupos | Implementado e testado | idem |
| UX4-09 Abas | Implementado e testado | idem; em 1280 px passam para duas linhas |
| UX4-10 Filtros recolhíveis | Implementado e testado | `test_collapsing_filters…`, `test_collapsed_summary…` |
| UX4-11 Calendário sem rolagem | Implementado e testado | `test_no_inner_scrolling…` |
| UX4-12 Altura dinâmica | Implementado e testado | `test_calendar_shows_every_week_and_every_bar` |
| UX4-13 Células e faixas | Implementado e testado | idem |
| UX4-14 Navegação e legendas | Implementado e testado | capturas; testes da Entrega 4 |
| UX4-15 Gráficos sem rolagem | Implementado e testado | `test_no_inner_scrolling…` |
| UX4-16 Painéis próprios | Implementado e testado | `test_charts_have_own_panels…` |
| UX4-17 Legibilidade | Implementado e testado | idem; capturas |
| UX4-18 Responsivo | Implementado e testado | idem |
| UX4-19 Três seções | Implementado e testado | `test_report_sections_collapse…` |
| UX4-20 Filtros avançados | Implementado e testado | idem |
| UX4-21 Configuração recolhível | Implementado e testado | idem |
| UX4-22 Gerar após os filtros | Implementado e testado | idem |
| UX4-23 Resumo em indicadores | Implementado e testado | `test_every_report_has_metrics…` |
| UX4-24 Exportar e Colunas | Implementado e testado | `test_report_sections_collapse…` |
| UX4-25 Tabela e paginação | Implementado e testado | `test_results_table…`; testes da Entrega 4 |
| UX4-26 Critérios expansíveis | Implementado e testado | `test_every_report…` |
| UX4-27 Abas e 8 relatórios | Implementado e testado | capturas e testes |
| UX4-28 Resoluções e menu | Implementado e testado | capturas nas 4 resoluções; menu recolhido; tela cheia |
| UX4-29 Preservação | Implementado e testado | 501 testes anteriores; 15 cenários da Entrega 4 |

Nenhum requisito Parcial, Pendente ou Bloqueado.

## 9. Desempenho

Medianas em Xvfb 1366×768, mesma máquina e mesma massa fictícia (cerca de 350 funcionários), HTTPS em loopback, com [scripts/benchmark-entrega4_1.py](../../scripts/benchmark-entrega4_1.py). "Antes" é a árvore da Entrega 4 reconstruída do backup.

| Medida | 2.000 antes | 2.000 depois | 10.000 antes | 10.000 depois |
|---|---|---|---|---|
| Primeira carga da Visão geral (ms) | 549,4 | 492,6 | 1.128,5 | 599,1 |
| Volta à tela em cache (ms) | 7,8 | 7,3 | 8,3 | 8,4 |
| Filtrar por unidade (ms) | 143,2 | 123,9 | 506,3 | 327,7 |
| Desenhar o calendário (ms) | 238,3 | 19,1 | 699,4 | 91,8 |
| Desenhar os gráficos (ms) | 2,2 | 2,9 | 2,0 | 3,7 |
| Recolher/expandir o menu (ms) | 171,1 | 55,1 | 434,3 | 183,6 |
| Atualização automática (ms) | 333,2 | 102,6 | 971,1 | 370,8 |
| Recolher/expandir filtros (ms) | — | 5,0 | — | 5,2 |
| Um passo de rolagem (ms) | — | 2,7 | — | 2,9 |
| Relatório de um ano (ms) | 59,7 | 89,7 | 248,9 | 257,9 |
| Registros no mês | 130 | 130 | 642 | 642 |
| Linhas do relatório | 1.371 | 1.371 | 6.742 | 6.742 |
| Altura da página (px) | — | 6.190 | — | 20.862 |
| Memória após 15 ciclos (MB a mais) | 7,7 | 8,1 | 26,1 | 28,0 |
| Componentes criados nos ciclos | 0 | 0 | 0 | 0 |

- A primeira versão da 4.1 **regrediu**: com todas as faixas visíveis, o calendário passou de 236 para 510 ms. A causa era a medição de cada nome no Tk (cerca de 1 ms por chamada). Guardar a largura de cada caractere (`measurer`, em `page.py`) resolveu; os gráficos usam o mesmo.
- O relatório de um ano com 2.000 atestados ficou cerca de 30 ms mais lento (cartões e seções novas); com 10.000 a diferença é pequena.
- Os números de interface da Entrega 4 (284 e 519 ms) vieram de outra forma de medir e não se comparam diretamente; use as colunas acima.

## 10. Capturas

`/hd/projetos-empresa/capturas/entrega4_1/<resolução>/` (fora do Git). Antes: `capturas/entrega4/final3/`, preservada. Os arquivos `composicao-*` são **montagens** de capturas consecutivas da mesma página, para avaliar a organização inteira; não são uma janela real. Reproduzir:

```bash
xvfb-run -a -s "-screen 0 1366x768x24" .venv/bin/python scripts/validar-entrega4_1.py telas --saida /tmp/capturas-41
```

## 11. Limitações

- Nada foi executado em Windows; escalas de 125% e 150% não foram verificadas.
- Avaliação visual feita pelo agente em tela virtual (Xvfb, sem gerenciador de janelas, fonte DejaVu Sans). No Windows a fonte é Segoe UI.
- Calendário: o X11 limita um componente a cerca de 32 mil px. Isso corresponde a cerca de mil registros num único mês (a massa de 10.000 atestados, com 642 no mês, chegou a 20,9 mil px), muito além do esperado para cerca de 350 funcionários; o comportamento acima desse limite não foi testado.
- Com muitos registros no mês, a página fica alta (ver `altura_pagina_px` na medição): é o efeito pedido de mostrar tudo, e pode pedir, no futuro, um agrupamento opcional.
- Nas tabelas, nomes muito longos continuam cortados até o operador alargar a coluna (comportamento anterior, inalterado).
- Permanecem as pendências de [MELHORIAS_PENDENTES.md](MELHORIAS_PENDENTES.md), inclusive filtragem sob concorrência, PDF extenso, respostas de servidor ocupado e paginação geral (Entrega 6).

## 12. Preparar a homologação

Usar **o mesmo banco da Entrega 4** (`data-v2/entrega4`). Não há migração. **Não** executar `scripts/dados-entrega4.py` de novo. Certificados de desenvolvimento válidos até **20/01/2027**; TLS continua obrigatório.

1. Encerrar com Ctrl+C o servidor e o cliente abertos (executam o código anterior) e conferir:

```bash
pgrep -af "app.backend.server|main.py"
```

2. Servidor, na raiz do projeto:

```bash
.venv/bin/python -m app.backend.server --database data-v2/entrega4/controle.db --certfile certificados-dev/server.pem --keyfile certificados-dev/server.key
```

3. Cliente (repetir em outro terminal para o segundo cliente, com outra conta):

```bash
SST_SERVER_URL=https://127.0.0.1:8002 SST_CA_BUNDLE=certificados-dev/ca.pem .venv/bin/python main.py
```

## 13. Roteiro de homologação manual

Fazer na resolução usada no dia a dia. Em **Aprovação**, marcar OK ou descrever o problema. O requisito UX4-29 aparece em dois grupos.

### 1. Organização visual

| Requisito | Ação | Resultado esperado | Aprovação |
|---|---|---|---|
| UX4-01 | Abrir Visão geral e Relatórios | Margens internas visíveis; nada encostado nas bordas | |
| UX4-03 | Observar filtros, indicadores, abas, conteúdo | Cada bloco separado e identificado | |
| UX4-04 | **Conforto visual:** usar as duas telas por alguns minutos na resolução do dia a dia | Leitura confortável, sem sensação de telas poluídas | |

### 2. Espaçamentos

| Requisito | Ação | Resultado esperado | Aprovação |
|---|---|---|---|
| UX4-02 | Observar campos, botões, cartões e seções | Distâncias regulares; nada grudado ou sobreposto | |

### 3. Rolagem

| Requisito | Ação | Resultado esperado | Aprovação |
|---|---|---|---|
| UX4-05 | Rolar com a roda, pela barra, com Page Down e com Tab | Só a página rola; menu e barra superior fixos; sem rolagem lateral | |

### 4. Filtros da Visão geral

| Requisito | Ação | Resultado esperado | Aprovação |
|---|---|---|---|
| UX4-06 | Usar atalhos, datas, unidade, cargo, funcionário e Restaurar | Grupos separados; nomes completos consultáveis; resultados como antes | |
| UX4-10 | Digitar uma data sem aplicar, recolher e expandir os filtros | Resumo com período e filtros; aviso de não aplicado; números não mudam | |

### 5. Indicadores

| Requisito | Ação | Resultado esperado | Aprovação |
|---|---|---|---|
| UX4-07 | Ler os cartões e clicar em um número | Número grande, rótulo sem palavra quebrada; abre o detalhe | |
| UX4-08 | Conferir os três grupos | Situação atual, Resumo do período e Pendências, cada um com sua referência | |

### 6. Abas

| Requisito | Ação | Resultado esperado | Aprovação |
|---|---|---|---|
| UX4-09 | Percorrer as seis abas, com o menu expandido e recolhido | Aba ativa clara; contadores; nenhuma aba escondida | |

### 7. Calendário

| Requisito | Ação | Resultado esperado | Aprovação |
|---|---|---|---|
| UX4-11 | **Conferir que o calendário não tem barra de rolagem própria** (nem vertical, nem lateral) | Nenhuma rolagem interna; a página rola | |
| UX4-12 | Ver um mês com muitos registros e um de 6 semanas; recolher o menu | Todas as semanas e faixas; nada de "+N" | |
| UX4-13 | Clicar em faixa e em dia; ver nomes longos | Faixas maiores; reticências; detalhes completos, sem CPF, CID ou observações | |
| UX4-14 | Usar anterior, próximo, mês atual e listar mês | Navegação no topo; legendas separadas | |

### 8. Gráficos

| Requisito | Ação | Resultado esperado | Aprovação |
|---|---|---|---|
| UX4-15 | **Conferir que os gráficos não têm rolagem própria** e rolar até o último | Nenhuma rolagem interna | |
| UX4-16 | Ver os três painéis | Cada um com título, métrica e período | |
| UX4-17 | Passar o mouse nas barras, rolar e usar **Ver valores** | Eixos legíveis; dica some ao rolar; valores completos, inclusive zeros | |
| UX4-18 | Reduzir e maximizar a janela | Evolução lado a lado só com espaço; unidades em largura total | |

### 9. Configuração dos relatórios

| Requisito | Ação | Resultado esperado | Aprovação |
|---|---|---|---|
| UX4-19 | Gerar um relatório | Configuração, Resumo dos resultados e Registros encontrados separados | |
| UX4-21 | **Recolher configuração** depois de gerar | Resumo com tipo, período, filtros e estado | |
| UX4-22 | Conferir os botões | Limpar filtros e Gerar relatório depois dos filtros | |

### 10. Filtros avançados

| Requisito | Ação | Resultado esperado | Aprovação |
|---|---|---|---|
| UX4-20 | Escolher dois filtros avançados e ocultar | Título mostra quantos e quais; valores mantidos | |

### 11. Resumo

| Requisito | Ação | Resultado esperado | Aprovação |
|---|---|---|---|
| UX4-23 | Conferir os indicadores | Mesmos valores de antes, inclusive zeros, sem parágrafo em negrito | |
| UX4-26 | Expandir **Critérios de cálculo deste relatório** | Textos completos; aviso de não somar visível quando aplicável | |

### 12. Tabelas

| Requisito | Ação | Resultado esperado | Aprovação |
|---|---|---|---|
| UX4-25 | Rolar a tabela até o fim e continuar; paginar; abrir registro | Tabela confortável; depois a página continua | |

### 13. Exportações

| Requisito | Ação | Resultado esperado | Aprovação |
|---|---|---|---|
| UX4-24 | Usar **Colunas** e **Exportar** (Excel e PDF) | Junto da tabela; arquivos como na Entrega 4 | |

### 14. Multiusuário

| Requisito | Ação | Resultado esperado | Aprovação |
|---|---|---|---|
| UX4-29 | No A, ver a parte de baixo do calendário; gravar no B. Depois, no A, recolher a configuração de um relatório, gravar no B e exportar no A | A atualiza sem saltar; aviso de desatualizado; exportação recusada até gerar de novo | |

### 15. Regressão

| Requisito | Ação | Resultado esperado | Aprovação |
|---|---|---|---|
| UX4-27 | Percorrer todas as abas e os oito relatórios | Todos com a nova organização | |
| UX4-28 | Repetir nas resoluções usadas, maximizado e em tela cheia, menu expandido e recolhido | Sem sobreposição nem corte | |
| UX4-29 | Usar Cadastros, Atestados, CAT, Configurações, Usuários e Sair | Como antes | |

## 14. Encerramento e aprovação

Em 29/12/2026, depois de testar a versão refinada, o responsável declarou:

> Tudo homologado e gostei do resultado.

E autorizou o versionamento conjunto:

> Autorizo o versionamento conjunto das Entregas 4 e 4.1, incluindo commit e push para develop/v2.

Os 29 requisitos UX4-01 a UX4-29 ficam **homologados**, por aprovação integral. A aprovação abrange organização da Visão geral e dos Relatórios, espaçamentos, indicadores, calendário, gráficos, filtros, navegação, política de rolagem e a experiência de uso. Não foram informados resultados item a item do roteiro da seção 13. Windows, escalas de 125% e 150% e produção continuam sem homologação.
