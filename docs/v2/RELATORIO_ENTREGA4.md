# Entrega 4 — Relatório de execução

29/12/2026, desenvolvimento em Linux, somente dados fictícios. **Sem commit, push, tag, release ou instalador. A Entrega 5 não foi iniciada.** Este relatório registra a situação ao fim da Entrega 4. Depois dele, o responsável homologou o funcionamento e não aprovou o visual; ver [Entrega 4.1](ENTREGA4_1.md).

Detalhes técnicos, regras, contratos, matriz de equivalência, desempenho e roteiro: [ENTREGA4.md](ENTREGA4.md).

## Início, backup e fontes

1. **Git inicial:** `develop/v2` em `d90721ec996d815d5ce4e186847e69bc678b3f7d`, igual a `origin`; árvore limpa, sem stash; `main` em `96b32b7` (tag `v1.1.0`). Havia um servidor e um cliente de desenvolvimento do responsável abertos sobre `data-v2/entrega3_1`, que não foram encerrados.
2. **Backup:** `/hd/projetos-empresa/backups/controle-de-atestados/entrega4-pre-20261229-103057` (fontes, documentos, testes, scripts, manifesto, bundle, checksums e patch), sem bancos, chaves ou credenciais; nenhum backup anterior foi sobrescrito.
3. **Verificação:** checksums, `git bundle verify`, extração do tar e reconstrução por clone conferidos. Os backups anteriores também foram conferidos.
4. **Documentos analisados:** os de `docs/v2`, e na versão 1.1.0 a Visão geral, os relatórios, as regras de datas, as consultas, os testes e as exportações.
5. **Matriz de equivalência:** [ENTREGA4.md §2](ENTREGA4.md#2-equivalência-com-a-versão-estável-110).
6. **Arquitetura:** regras em um só módulo do servidor; cliente apenas apresenta ([§3](ENTREGA4.md#3-arquitetura)).
7. **Endpoints:** seis novos sob `/api/v1/` e `hoje` em `/revisao` ([§4](ENTREGA4.md#4-endpoints)).
8. **Schema:** 13, sem alteração.

## 9. Matriz dos 23 requisitos

| Requisito | Classificação | Ressalva |
|---|---|---|
| VG-01 a VG-09 | Implementado e testado | VG-09: detalhamentos sem paginação |
| VG-10 | Implementado e testado | Legibilidade com muitas unidades e nomes longos conferida por capturas, não por teste |
| VG-11 | Implementado e testado | — |
| REL-01 a REL-09 | Implementado e testado | — |
| REL-10 | Implementado e testado | Aberto com `openpyxl`; não aberto no Microsoft Excel |
| REL-11 | Implementado e testado | Texto extraído e páginas conferidas; não impresso em papel |
| REL-12 | Implementado e testado | — |

Nenhum requisito Parcial, Pendente ou Bloqueado. "Testado" significa teste automatizado e conferência do agente; **não** é homologação.

## Funcionamento

10. **Visão geral:** filtros, linha de situação, dez indicadores e seis abas (calendário, afastados, retornos, CATs, sem anexos, gráficos).
11. **Indicadores:** situação atual, período e pendências, separados e rotulados; regras em [§5](ENTREGA4.md#5-regras-de-cálculo).
12. **Filtros e períodos:** inclusivos; mês atual por padrão, mês anterior e personalizado; validação no cliente e no servidor.
13. **Calendário:** mês independente do período, faixas, legenda, hoje destacado, detalhes sem dados clínicos, lista por dia e por mês.
14. **Retornos:** dia seguinte ao fim do período contínuo, hoje e próximos sete dias, marcados como previsão.
15. **CATs pendentes:** lista com abertura da CAT ou do atestado; sem inferência legal.
16. **Sem anexos:** documentos sem arquivo no atestado; informação operacional.
17. **Clicáveis:** o detalhamento usa o mesmo cálculo do cartão.
18. **Gráficos:** três, com escalas e métricas separadas e valores consultáveis; sem biblioteca nova.
19. **Atualização:** revisão e data do servidor a cada 15 s no módulo visível, um pedido por vez, filtros aplicados preservados, aviso de dados desatualizados.
20. **Relatórios:** detalhado; por funcionário, unidade e cargo; CATs; histórico; comparecimentos; sem anexos.
21. **Consolidação:** união por funcionário; grupos não somáveis são informados.
22. **Histórico:** unidade e cargo do documento, identidade pelo id, inativos e excluídos consultáveis.
23. **Excel:** Resumo e Dados, tipos nativos, proteção contra fórmulas, todas as linhas.
24. **PDF:** cabeçalho repetido, paginação, orientação automática, limite declarado de 10.000 linhas.
25. **Colunas:** componente da 3.1, por relatório e por sessão; exportação padrão ou visível.
26. **Segurança e auditoria:** sessão revalidada, auditoria sem conteúdo, CPF só por opção, sem CID ou observações.

## 27. Arquivos

**Novos:** `app/services/{gestao,exportacao,relatorio_modelos,calendario}.py`, `app/backend/gestao_service.py`, `app/backend/routes/management.py`, `app/views/{overview_v2,reports_v2,calendar_v2,charts_v2,gestao_common}.py`, `scripts/{dados,validar,benchmark}-entrega4.py`, `tests/test_gestao_{rules,api,exports,ui}.py`, `docs/v2/{ENTREGA4,RELATORIO_ENTREGA4}.md`.

**Alterados:** `app/backend/{main,schemas}.py`, `app/backend/routes/catalogs.py`, `app/client/http.py`, `app/services/overview.py`, `app/views/main_window.py`, `tests/test_client_ui_v2.py`, `README.md` e os documentos de `docs/v2`.

## Testes e validação

28. **Testes novos:** 93 (de 408 para 501), cobrindo agregação, API e segurança, conteúdo de Excel e PDF e a interface real. Nenhum teste removido; em `test_client_ui_v2.py`, o exemplo de módulo indisponível passou de "Relatórios" para "Backup".
29. **Três suítes independentes:** 501 aprovados em cada uma (227, 225 e 226 s), com um aviso de descontinuação da biblioteca Starlette sobre o `httpx`, não suprimido.
30. **Dez repetições** dos testes da Entrega 4 e dos componentes compartilhados: 127 aprovados em cada uma, sem falhas.
31. **Multiusuário:** servidor e dois clientes em processos separados, HTTPS confiável, banco temporário: 15 cenários aprovados, banco íntegro e sem duplicação, auditoria presente, log do servidor sem dados pessoais.
32. **Desempenho:** [§10](ENTREGA4.md#10-desempenho). Painel em 284 / 519 ms após a autenticação e volta em 10 / 12 ms (2.000 / 10.000 atestados); filtragem em 121 / 326 ms.
33. **Inspeção visual (pelo agente):** quatro resoluções, menu expandido e recolhido. Tela cheia verificada por teste, não por captura.
34. **Capturas:** `/hd/projetos-empresa/capturas/entrega4/final3/` (válidas). As pastas anteriores em `entrega4/` mostram telas antes das correções.
35. **Amostras:** `amostra-detalhado.xlsx` e `.pdf` na mesma pasta.
36. **Autoteste:** `OK`. **pip check:** sem dependências quebradas.
37. **Integridade:** `git diff --check` e `git fsck` sem erros (há objetos soltos, inofensivos); backup conferido; varredura sem chaves, tokens ou CPFs reais; nenhum processo iniciado pelo agente ficou aberto. Bancos `entrega2`, `entrega3` e a cópia vazia da 3.1 inalterados. **`data-v2/entrega3_1/controle.db` mudou de hash** (modificado às 10:51): está em uso pelo servidor do responsável, aberto durante todo o trabalho; contagens e integridade conferem e o último registro de auditoria (10:21) é anterior à referência. A causa provável é a gravação de sessão ou o checkpoint desse servidor, mas não foi comprovada. O agente só o abriu em somente leitura, para testar a cópia.
38. **Documentação:** `ENTREGA4.md`, este relatório, `README.md` e os documentos de `docs/v2` citados no escopo.

### Defeitos encontrados durante o desenvolvimento e corrigidos

- "Não informada" na coluna de minutos de atestados com afastamento.
- Calendário não mostrava a semana atual em 720 px.
- Nota cortada em "Valores dos gráficos"; nome de funcionário cortado sem reticências no filtro.
- Vão entre filtros no relatório de comparecimentos.
- Atualização automática usava datas digitadas e ainda não aplicadas.
- Título do mês cortado no calendário; "Comparecimentos" quebrado no meio da palavra.
- Nomes ultrapassando as faixas do calendário.

### O que cada verificação cobre

| Tipo | Situação |
|---|---|
| Testes automatizados | feitos (acima) |
| Validação manual pelo agente | execução real por script em HTTPS; dados fictícios e valores do roteiro conferidos |
| Inspeção visual | feita pelo agente nas capturas |
| Homologação pelo responsável | **não feita** |
| Windows | apenas compatibilidade de código; nada executado |
| Não investigado | escalas 125%/150%, rede real, Microsoft Excel, impressão |

## Limitações, estado final e uso

39. **Limitações e riscos:** [§12](ENTREGA4.md#12-limitações). Em resumo: sem Windows; filtragem acima de 300 ms com 5 ou mais pedidos simultâneos, e um pouco acima com 10.000 atestados; PDF anual grande leva 16 s e recusa com "servidor ocupado" sob concorrência; auditoria cresce com a atualização automática.
40. **Git final:** `develop/v2` em `d90721e`, sem commit; alterações apenas na árvore de trabalho; `main` intocada.
41. **Comandos:** [§13](ENTREGA4.md#13-preparar-a-homologação). Reiniciar o servidor e o cliente que estão abertos, pois executam o código anterior.
42. **Roteiro manual:** [§14](ENTREGA4.md#14-roteiro-de-homologação-manual-somente-dados-fictícios).
43. **Parecer:** **pronta para a homologação manual** em Linux com dados fictícios. Não está pronta para versionamento, produção ou dados reais antes da sua aprovação e das pendências das Entregas 5 e 6.

Pendências anteriores continuam em [MELHORIAS_PENDENTES.md](MELHORIAS_PENDENTES.md); nenhuma é dada como resolvida.

## Registro de encerramento (posterior ao relatório)

Em 29/12/2026 o resultado, já com o refinamento da 4.1, foi homologado pelo responsável e o versionamento conjunto foi autorizado ([ENTREGA4.md §15](ENTREGA4.md#15-encerramento-e-aprovação), [checkpoint](CHECKPOINT_ENTREGA4_1.md)). O texto acima permanece como registro da situação na época.
