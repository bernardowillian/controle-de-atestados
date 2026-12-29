# Entrega 4.1 — Relatório de execução

29/12/2026, desenvolvimento em Linux, somente dados fictícios. **Sem commit, push, tag, release ou instalador. A Entrega 5 não foi iniciada. A homologação visual está pendente.**

Organização das telas, requisitos, desempenho e roteiro: [ENTREGA4_1.md](ENTREGA4_1.md).

## Início, backup e fontes

1. **Git inicial:** `develop/v2` em `d90721e` (schema 13), com a Entrega 4 na árvore de trabalho (18 arquivos modificados e 22 novos), sem stash; `main` em `96b32b7` (v1.1.0).
2. **Backup:** `backups/controle-de-atestados/entrega4_1-pre-20261229-133644` (patch, arquivos novos, fontes, histórico e somas), sem bancos, planilhas, credenciais, chaves ou segredos. Backups anteriores não foram sobrescritos. As somas deles conferiram; dois arquivos `.sha256` antigos apontam para um caminho que não existe mais, e os arquivos locais conferiram manualmente.
3. **Reconstrução:** clone do histórico, patch e arquivos novos reproduziram 244 arquivos. Essa árvore serviu de referência na medição de desempenho.

## Análise

4. **Problemas visuais:** margens de 2 a 6 px; cartões sem preenchimento; calendário e gráficos espremidos na sobra da janela, cada um com rolagem; limite de 4 faixas por semana; três gráficos num só desenho; resumo em parágrafo em negrito; tabela colada nos filtros; notas sempre abertas.
5. **Componentes analisados:** `overview_v2.py`, `calendar_v2.py`, `charts_v2.py`, `reports_v2.py`, `gestao_common.py`, `ui.py` (`SmartTable`), `icons.py`, `native_widgets.py`, `main_window.py`.

## Implementação

6 a 13. Arquitetura, rolagem, espaçamentos, Visão geral, filtros, indicadores, abas e seções recolhíveis: [ENTREGA4_1.md §2 a §4](ENTREGA4_1.md#2-arquitetura-visual) e `PADRAO_VISUAL.md`.

14 a 16. **Calendário:** sem rolagem própria, altura pelo conteúdo; testado com mês vazio, 4, 5 e 6 semanas, sobreposições, viradas de semana e de mês, nomes longos, declarações e 22 faixas simultâneas.

17 a 19. **Gráficos:** sem rolagem, um painel por gráfico, lado a lado apenas com largura suficiente.

20 a 25. **Relatórios:** três seções, filtros avançados recolhidos, configuração recolhível, resumo em indicadores, tabela com ações e critérios expansíveis ([§7](ENTREGA4_1.md#7-relatórios)).

26. **Preservação:** regras, cálculos, filtros, exportações, auditoria, autenticação, sessões, TLS e API inalterados.
27. **Schema:** 13, sem migração.
28. **Matriz dos 29 requisitos:** [§8](ENTREGA4_1.md#8-requisitos). Todos "Implementado e testado".

29. **Arquivos.** Novos: `app/views/page.py`, `tests/test_entrega4_1_ui.py`, `scripts/validar-entrega4_1.py`, `scripts/benchmark-entrega4_1.py`, `docs/v2/ENTREGA4_1.md` e este relatório. Alterados: `calendar_v2.py`, `charts_v2.py`, `overview_v2.py`, `reports_v2.py`, `gestao_common.py`, `ui.py`, `icons.py`, `scripts/validar-entrega4.py` (rola a página antes de clicar) e a documentação.

## Verificação

30. **Testes acrescentados:** 18, em `tests/test_entrega4_1_ui.py`. Nenhum teste anterior foi alterado nesta entrega.

31. **Três suítes completas:**

    | Execução | Resultado | Tempo |
    |---|---|---|
    | 1 | 519 aprovados | 285 s |
    | 2 | 519 aprovados | 269 s |
    | 3 | 519 aprovados | 256 s |

    São os 501 anteriores mais 18. Um aviso em cada execução: descontinuação do `httpx` no `TestClient` do Starlette, já existente. O teste mais lento é `test_server_down_preserves_form` (11 s).

32. **Dez repetições dos testes afetados** (4.1, Entrega 4, `test_ux_v21` e `test_client_ui_v2`):

    Dez execuções independentes, **137 aprovados em cada** (1.370 casos, nenhuma falha).

33. **Multiusuário** (dois processos cliente, um servidor, banco temporário):

    Os 8 cenários da 4.1 e os 15 da Entrega 4 passaram, com banco íntegro, sem duplicação, consultas auditadas e log do servidor limpo.

    Na primeira tentativa desta validação os dois roteiros **falharam** porque foram executados numa tela virtual de 1600 px: a segunda janela começa em x = 1280 e o botão **Gerar relatório**, agora à direita, ficava fora da tela. Repetidos com 2560×900, passaram por completo. A instrução do script da Entrega 4 foi atualizada para essa largura (só o texto).

34. **Desempenho:** [§9](ENTREGA4_1.md#9-desempenho).
35. **Inspeção visual do agente:** capturas em 1280×720, 1366×768, 1600×900 e 1920×1080, incluindo menu recolhido e tela cheia, em Xvfb. Não substitui a sua homologação.
36. **Antes e depois:** comparação com `capturas/entrega4/final3/`: os problemas do item 4 não aparecem nas novas capturas.
37. **Capturas:** `/hd/projetos-empresa/capturas/entrega4_1/` (53 arquivos por resolução; `composicao-*` são montagens).
38. **Defeitos encontrados e corrigidos:**
    - comandos de rolagem não removidos ao destruir a tela (erros em cascata nos testes);
    - Tab não revelava o controle (área de rolagem desatualizada e arredondamento do passo);
    - rótulos de meses omitidos sem necessidade em telas largas;
    - linha de estado do relatório repetia título, período e filtros;
    - roda sobre a barra da tabela movia a página;
    - **desempenho:** calendário de 236 para 510 ms na primeira versão, corrigido com largura por caractere em cache.

39. **Autoteste e dependências:**

    `main.py --self-test` retornou `OK`; `pip check`: nenhuma dependência quebrada. O código não mudou durante a validação (somas antes e depois iguais).

40. **Integridade:** `git diff --check` sem apontamentos; 26 arquivos não rastreados sem espaços finais nem marcas de conflito; `git fsck` sem erros (somente objetos soltos); varredura de dados sensíveis sem achados (a única ocorrência é a máscara `000.000.000-00` usada para medir largura na exportação); somas do backup e o pacote do histórico verificados.
41. **Documentação:** `README.md`, `docs/v2/` (README, ENTREGA4, ENTREGA4_1, os dois relatórios, PADRAO_VISUAL, REQUISITOS, DECISOES_TECNICAS, PLANO_IMPLEMENTACAO, HOMOLOGACAO, MELHORIAS_PENDENTES).

## Bancos, limitações e estado final

42. **Bancos de homologação.** Dos 18 arquivos conferidos sob `data-v2/`, 17 estão idênticos ao início. `data-v2/entrega4/controle.db` **mudou** (gravação às 14:00:30).
    - *Fatos:* o servidor e o cliente do responsável estavam abertos sobre esse banco; o último evento de auditoria é das 13:29, antes do início deste trabalho; a sessão do login das 13:12 não consta mais; os scripts da 4.1 usam somente bancos temporários; `integrity_check` numa cópia: `ok`, schema 13.
    - *Hipótese:* o servidor removeu a sessão expirada por 30 minutos de inatividade, quando o cliente aberto fez um pedido automático.

    O segredo de idempotência não mudou.
43. **Limitações e riscos:** [§11](ENTREGA4_1.md#11-limitações). Em resumo: sem Windows; fonte diferente da do Windows; limite teórico de altura do calendário; filtragem acima da meta sob concorrência e PDF extenso continuam para a Entrega 6.
44. **Git final:** `develop/v2` em `d90721e`, sem commit; `main` e a tag `v1.1.0` intocadas.
45. **Comandos:** [§12](ENTREGA4_1.md#12-preparar-a-homologação). Reiniciar o servidor e o cliente abertos, pois executam o código anterior.
46. **Roteiro manual:** [§13](ENTREGA4_1.md#13-roteiro-de-homologação-manual).
47. **Parecer:**

    **Pronta para a sua homologação visual** em Linux, com dados fictícios. Não está pronta para versionamento, produção ou dados reais antes dessa aprovação e das pendências das Entregas 5 e 6.

As pendências anteriores continuam em [MELHORIAS_PENDENTES.md](MELHORIAS_PENDENTES.md); nenhuma é dada como resolvida.

## Registro de encerramento (posterior ao relatório)

Em 29/12/2026 o responsável homologou o resultado e autorizou o versionamento conjunto ([ENTREGA4_1.md §14](ENTREGA4_1.md#14-encerramento-e-aprovação), [checkpoint](CHECKPOINT_ENTREGA4_1.md)). O texto acima permanece como registro da situação na época.

**Os dois arquivos `.sha256` antigos** citados no item 2, conferidos de novo no encerramento:

| Caminho registrado no arquivo | Localização atual (sob `/hd/projetos-empresa/backups/controle-de-atestados/`) | SHA-256 |
|---|---|---|
| `/home/bernardodev/backups/controle-de-atestados/pre-v2-20261218-170358.bundle` | `pre-v2-20261218-170358.bundle` | igual ao registrado |
| `/home/bernardodev/backups/controle-de-atestados/v1.1.0/checkpoint-v1.1.0.bundle` | `v1.1.0/checkpoint-v1.1.0.bundle` | igual ao registrado |

Os manifestos não foram alterados. `git bundle verify` passou nos dois. A verificação cobre esses bundles; os ZIPs e a pasta do instalador em `v1.1.0/` não têm soma registrada nesses arquivos e não foram verificados.
