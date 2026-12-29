# Melhorias pendentes

Registradas na Entrega 2.1 e mantidas no encerramento, em 28/12/2026. Nenhuma foi implementada.

| Item | Motivo | Quando |
|------|--------|--------|
| Exigir troca de PIN no primeiro acesso de conta nova | Quem cria a conta conhece o PIN inicial. Não substitui a confirmação do responsável, já exigida. Depende de decisão. | A decidir |
| Levar o padrão visual aos módulos ainda não migrados | Visão Geral, relatórios e backup. | Entregas 4 e 5 |
| Assistente para unificar unidades equivalentes | Hoje a transferência é manual. Precisa preservar o histórico. | A decidir |
| Coluna **Motivo** da importação sem rolagem horizontal | A linha selecionada já mostra o texto completo. | Baixa prioridade |
| Homologar no Windows, com escalas de 125% e 150% | Não há ambiente nesta etapa. | Antes de distribuir |
| Infraestrutura: servidor da empresa, backups, criptografia e implantação | Fora do escopo local. | Entrega 5 |
| Renovar certificados de desenvolvimento | Vencem em 20/01/2027. | Antes do vencimento |
| Listagem de funcionários com 10 clientes acima de 200 ms | Risco herdado da Entrega 2. O CPF já não vai na URL. | Antes da implantação |
| Paginar a lista de atestados | p95 de ~1,9 s com 10 clientes simultâneos e 2.000 registros. | Entrega 6 |
| Preservar o assistente de importação e a fila de anexos após sessão expirada | Ficaram fora da recuperação de rascunhos. | A decidir |

## Entrega 3.1 (29/12/2026)

A Entrega 3 teve aprovação funcional com pedidos de usabilidade; os 16 itens aprovados estão na [Entrega 3.1](ENTREGA3_1.md). Configurações está ativado **parcialmente** (só CID-10).

| Item | Motivo | Quando |
|------|--------|--------|
| Melhorar a importação da planilha de funcionários | **Adiada a pedido do responsável.** | A decidir |
| Confirmar a origem exata do ZIP do CID | O arquivo usado foi montado localmente. | Antes de dados reais |
| Restringir quem importa o CID | Hoje qualquer conta ativa, com a chave ligada. | A decidir |
| Demais seções de Configurações | Fora do escopo aprovado. | A decidir |
| Guardar preferências de tabela entre sessões | Fora do escopo aprovado. | A decidir |

## Pendências após o encerramento das Entregas 3 e 3.1

Consolidação de 29/12/2026. **Nada aqui foi implementado.** As tabelas acima guardam os motivos.

**Entrega 4:** Visão Geral, indicadores, relatórios, consultas consolidadas e as exportações previstas no [planejamento](PLANO_IMPLEMENTACAO.md).

**Entrega 5:** infraestrutura definitiva; segurança operacional; backup automatizado e externo; restauração; proteção dos dados armazenados; controle definitivo de quem importa o CID; demais requisitos de segurança previstos.

**Entrega 6:** homologação Windows; escalas de 125% e 150%; paginação das listagens grandes; desempenho multiusuário; investigação da diferença na edição com 10 clientes; empacotamento e instalador.

**Adicionais:**
- melhoria da importação das planilhas de funcionários;
- assistente para unificar unidades;
- recuperação dos rascunhos ainda não abrangidos;
- procedência exata e integridade do catálogo CID antes de produção;
- renovação dos certificados de desenvolvimento (vencem em 20/01/2027);
- decisão sobre troca obrigatória do PIN no primeiro acesso;
- origem não determinada da alteração do arquivo `data-v2/entrega3_1/controle.db` em 29/12 ([registro](ENTREGA3_1.md#ocorrência-não-esclarecida));
- demais riscos residuais em [ENTREGA3_1.md §14](ENTREGA3_1.md#14-limitações-e-riscos-residuais).
