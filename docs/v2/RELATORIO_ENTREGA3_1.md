# Relatório final — Entrega 3.1 (29/12/2026)

Detalhes, tabelas de desempenho, comandos e roteiro: [ENTREGA3_1.md](ENTREGA3_1.md).

**Encerramento (29/12/2026):** aprovação integral do responsável em Linux, inclusive a correção do CID (10/10). [Registro](ENTREGA3_1.md#17-encerramento-e-aprovação). O restante deste relatório é o histórico anterior à aprovação.

**Níveis, que não se confundem:** implementação concluída; testes automatizados aprovados (Linux); validação visual feita por capturas (Linux); validação multiusuário automatizada aprovada; **homologação pelo responsável: feita em Linux em 29/12/2026, com uma ressalva** (prévia do CID), corrigida e aguardando aprovação.

## Correção final da homologação (29/12/2026)

As seções abaixo desta registram o fechamento anterior à homologação; onde falam de prévia do CID, contagem de testes ou Git, vale este bloco.

- **Defeito:** a prévia mostrava os totais e a tabela vazia. A rota só enviava amostras de problemas; com todos os códigos novos, não havia o que listar. A inspeção anterior do assistente aprovou uma captura com essa tabela vazia: foi uma falha.
- **Correção:** todos os registros classificados, com pesquisa, filtro por situação, total e páginas de 100; estados distintos da tabela ([ENTREGA3_1.md §3](ENTREGA3_1.md#3-catálogo-cid-10)).
- **Inalterado:** regras de importação, autorização, confirmação, schema e tabela compartilhada.
- **Testes:** 8 novos, 408 no total. Três suítes: **408 aprovados em cada** (205, 205 e 201 s), com o mesmo aviso de depreciação. Dez repetições: **132 aprovados em cada** (103 a 120 s por rodada), com o mesmo aviso.
- **Desempenho:** primeira página em 446 ms (p95) com o catálogo completo; pesquisa, filtro e página até 11 ms; resposta de 1,61 MiB.
- **Capturas:** 76 em `capturas/entrega3_1-previa-cid/final2/`.

## Matriz dos 16 itens

| Item | Descrição | Classificação |
|---|---|---|
| UX31-01 | Importação do CID-10 oficial | Implementado e testado (origem exata do ZIP não confirmada) |
| UX31-02 | Anexos opcionais no formulário | Implementado e testado |
| UX31-03 | Retirada de "Salvar e anexar" e "Anexos" | Implementado e testado |
| UX31-04 | Seletor de funcionário | Implementado e testado |
| UX31-05 | Reorganização do formulário | Implementado e testado |
| UX31-06 | Seletor de atestado na CAT | Implementado e testado |
| UX31-07 | Observação automática na CAT | Implementado e testado |
| UX31-08 | Observação complementar no atestado | Implementado e testado |
| UX31-09 | Compartilhamento de anexos | Implementado e testado |
| UX31-10 | Mostrar/ocultar colunas | Implementado e testado |
| UX31-11 | Mover/redimensionar colunas | Implementado e testado |
| UX31-12 | Personalização por sessão | Implementado e testado |
| UX31-13 | Redefinir colunas | Implementado e testado |
| UX31-14 | Coluna de situação da CAT | Implementado e testado |
| UX31-15 | Filtro por situação da CAT | Implementado e testado |
| UX31-16 | Padronização visual | Implementado e testado; o julgamento estético é da homologação |

## Os 37 itens

1. **Git inicial:** `develop/v2`, `f5514da`, com a Entrega 3 não commitada; `main` em `96b32b7`.
2. **Backup:** `…/backups/controle-de-atestados/entrega3-homologada-20261228-165910/` (antes da 3.1) e `entrega3_1-interrupcao-20261228-1730/`; somas e bundle conferidos; na retomada, árvore idêntica ao backup.
3. **CID:** ZIP localizado em `materiais/cid10-controle-de-atestados/`.
4. **URL de origem:** **não confirmada.** O código cita `https://www2.datasus.gov.br/cid10/V2008/downloads/CID10CSV.zip`.
5. **Formato e procedência:** dois CSV, ISO-8859-1, `;`, layout DATASUS V2008, 14.233 códigos válidos; ZIP montado localmente.
6. **Importação:** prévia, confirmação assinada, transação única, idempotente, auditada, desligada por padrão (`SST_CID_IMPORT_ENABLED=1`).
7. **Fluxo de anexos:** escolhidos no formulário; um único Salvar.
8. **Consistência:** salvamento parcial informado; novo Salvar repete só o pendente, sem duplicar.
9. **Seletor de funcionário:** pesquisa, filtros, Enter/duplo clique.
10. **Formulário:** duas colunas com seções; priorizado 1366×768.
11. **Seletor de atestado na CAT:** mesmo componente.
12. **Observações:** fonte única; a outra tela só exibe.
13. **Compartilhamento:** sem segunda cópia; arquivo repetido recusado.
14. **Exclusão e preservação:** remover documento compartilhado pede confirmação; atestado com CAT não é excluído; a CAT não é excluída.
15. **Personalização:** mostrar, ocultar, mover, redimensionar, redefinir.
16. **Cobertura:** componente compartilhado: atestados, CATs, cadastros (unidades, cargos, médicos, funcionários), usuários, seletores, anexos, CID e importação. Ajustes guardados por tabela identificada.
17. **Isolamento:** memória por sessão; descartado ao sair ou expirar; uma estação não afeta outra.
18. **Situação da CAT:** Não vinculada, Pendente (prevalece), Emitida; marca, texto e cor; filtro próprio.
19. **Banco:** schema 13, tabela `cid_importacoes`. Migração testada na cópia do banco de homologação e em 35 bancos do código da Entrega 3: registros idênticos, anexos com o mesmo SHA-256, sem erros de integridade. O código da Entrega 3 recusa o banco já migrado.
20. **API:** três rotas de CID, filtro `cat`, `cat_situacao`, `cats` e `atestado` nos detalhes, erro `anexo_compartilhado`.
21. **Histórico:** unidade, cargo e médico preservados (teste automatizado); nome e CPF vêm do cadastro atual, como antes.
22. **Backup e restauração:** com documentos próprios e compartilhados, CATs e CID, SHA-256 conferido: aprovado (teste automatizado).
23. **Testes anteriores:** os 372 casos mantidos, alguns reescritos para os novos widgets ou para o schema 13.
24. **Testes novos:** 28 (16 de API, 12 de interface).
25. **Três suítes:** 400 aprovados em cada (193, 192, 193 s), 1 aviso de depreciação.
26. **Dez repetições:** 124 aprovados em cada.
27. **Multiusuário:** aprovado depois dos ajustes visuais; integridade ok, nenhum dado sensível no log.
28. **Visual:** quatro resoluções. 319 capturas geradas na retomada (mais 9 de 28/12, superadas e não inspecionadas). Inspecionadas: três rodadas de 29 e o conjunto `final/` de 116. No conjunto atual, `final2/` (116), 18 diferem de `final/`: 12 foram vistas inteiras; as 6 do CID diferem só numa área de 10×10 pixels (o horário), conferida em 2 delas.
29. **Local:** `/hd/projetos-empresa/capturas/entrega3_1-retomada/final2/`.
30. **Desempenho:** sem erros; criação e edição abaixo de 500 ms. Edição com 10 clientes: p95 243–249 ms, contra 199 ms do código da Entrega 3 medido hoje. Lista de atestados com 10 clientes: ~1,9 s, como antes.
31. **Autoteste e `pip check`:** aprovados. Também `git diff --check`, `git fsck` (só objetos soltos) e varredura de dados sensíveis.
32. **Documentação:** ENTREGA3_1 (nova), este relatório, checkpoint, README (raiz e v2), ENTREGA3, ARQUITETURA, REQUISITOS, DECISOES_TECNICAS, PLANO_IMPLEMENTACAO, API, SEGURANCA, HOMOLOGACAO, PADRAO_VISUAL, MELHORIAS_PENDENTES.
33. **Limitações e riscos:** sem Windows nem escalas 125%/150% (inspeção só estática); origem do ZIP; com a chave ligada qualquer conta importa o CID; limite de ~1,4 MiB para o ZIP pela tela; lista sem paginação; anexos sem criptografia própria; certificados vencem em 20/01/2027.
34. **Iniciar:** [ENTREGA3_1.md §15](ENTREGA3_1.md#15-preparar-a-homologação). O servidor foi ensaiado numa cópia temporária: respondeu e migrou para 13.
35. **Roteiro manual:** [ENTREGA3_1.md §16](ENTREGA3_1.md#16-roteiro-de-homologação-manual-somente-dados-fictícios).
36. **Git final:** `develop/v2`, HEAD `f5514da` inalterado, `main` `96b32b7`, sem stash; 47 arquivos modificados e os novos sem rastreamento. Sem commit, push, tag, release ou instalador.
37. **Parecer:** em condições de ir para homologação manual. Não está homologada.

## Retomada

- **Checkpoint:** backup íntegro, árvore idêntica, HEAD esperado, sem processos pendentes.
- **Reaproveitado:** implementação, testes novos, roteiro multiusuário, investigação do CID. A suíte de 400 testes de 28/12 serviu de evidência intermediária.
- **Retomado:** capturas, inspeção, migração, desempenho, validação final, documentação.
- **Ajustes após a retomada:** botão Remover e coluna Estado cortados; coluna CAT fora da tela e, após reordenar, com valores trocados; caixa de leitura com aparência editável; seletor de CID baixo; dicionário descentralizado; texto de pendência truncado; erro encoberto por diálogo.
- **Bancos de homologação:** `data-v2/entrega2` e `data-v2/entrega3` com os mesmos hashes do início de hoje. O de `entrega3` mudou em 28/12 pelo uso do cliente do responsável, antes da interrupção, e segue no schema 12.
- **Processos:** os iniciados por mim foram encerrados; nenhum servidor, cliente, teste ou display virtual ativo.
