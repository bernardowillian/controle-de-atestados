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

## Entrega 4 (29/12/2026)

- paginação dos detalhamentos e das listas do painel;
- pré-agregação ou leitura por período se o histórico crescer (medições em [ENTREGA4.md §10](ENTREGA4.md#10-desempenho), candidato à Entrega 6);
- retenção da auditoria, que cresce com as consultas automáticas;
- fuso do servidor definitivo (`America/Sao_Paulo`), pois a data operacional é a dele;
- fonte Unicode embutida no PDF;
- navegação das faixas do calendário por teclado, uma a uma.

## Entrega 4.1 (29/12/2026)

- ~~homologação visual do responsável e versionamento conjunto das Entregas 4 e 4.1~~ (concluído em 29/12/2026);
- conferência em Windows, nas escalas de 125% e 150%;
- agrupamento opcional no calendário, caso meses com muitos registros fiquem altos demais no uso real;
- filtragem acima da meta sob concorrência, PDFs extensos, respostas de servidor ocupado e paginação geral continuam para a Entrega 6.

## Situação após o encerramento das Entregas 4 e 4.1

Organização das pendências por entrega. **Não autoriza implementar nenhum item.** As seções anteriores guardam os motivos e continuam válidas no que não foi resolvido.

**Entrega 5 — infraestrutura e segurança:** infraestrutura definitiva do servidor; configuração de produção; segurança operacional; permissões do sistema operacional; proteção do armazenamento; proteção dos anexos e dados clínicos em repouso; backup automatizado e externo; criptografia dos backups; procedimentos de restauração e testes de recuperação; política de retenção (inclusive da auditoria); monitoramento e gestão de logs; gestão e renovação de certificados (os de desenvolvimento, AC e servidor, vencem em **20/01/2027**, conferido em 29/12/2026); fuso do servidor (`America/Sao_Paulo`); política definitiva de importação do CID; procedência oficial do catálogo CID; recuperação administrativa de acesso; investigação das alterações de origem não comprovada nos bancos.

**Entrega 6 — Windows e desempenho:** homologação em Windows; escalas de 125% e 150%; compatibilidade com o Microsoft Excel; validação de impressão; desempenho sob concorrência; paginação e otimização das listagens e detalhamentos; filtragem gerencial acima da meta sob carga; PDFs extensos; respostas de servidor ocupado; desempenho da geração de relatórios; empacotamento e validação do cliente Windows.

**Entrega 7 — release e implantação:** instalador definitivo; versionamento de release; publicação; implantação; homologação operacional; autorização para dados reais.

**Melhorias futuras ainda não autorizadas:** importação de funcionários; assistente de unificação de unidades; ampliação da recuperação de rascunhos; decisão sobre troca obrigatória de PIN no primeiro acesso; agrupamento opcional no calendário; fonte Unicode no PDF; navegação das faixas por teclado; demais itens das tabelas acima.

## Entrega 5 (30/12/2026)

Situação das pendências de infraestrutura, backup e certificados registradas acima: tratadas na [Entrega 5](ENTREGA5.md). "Backup automatizado" e "criptografia dos dados armazenados" foram **superados** pela decisão de backup manual e armazenamento convencional. **Nada abaixo foi implementado.**

| Item | Motivo | Quando |
|------|--------|--------|
| Gerar e guardar a chave de recuperação de produção | Só foram usadas chaves descartáveis. | Antes da implantação |
| Confirmar procedência do CID-10 por canal autenticado | O DATASUS respondeu só em HTTP. | Antes de dados reais |
| Confirmar faixa da rede interna, porta 8445 e montagem de `/armazenamento2` | Dependem do servidor real. | Na implantação |
| Homologar no Windows: janela de salvamento, pendrive, Abrir pasta, escalas | Não há ambiente nesta etapa. | Entrega 6 |
| Restringir quem importa o CID e quem gera backup | Qualquer conta ativa pode; não há papéis. | A decidir |
| Reduzir o impacto do backup em consultas sob banco grande | Ver medições no relatório. | Entrega 6 |
| Distinguir, no histórico, cancelamento por falha no destino | Hoje aparece como "Cancelado". | A decidir |
| Teste automatizado que detecte aba sem repintura | Só o roteiro de capturas detectou o caso. | A decidir |

A lista consolidada, por entrega, após a homologação da Entrega 5 está no
[CHECKPOINT_ENTREGA5.md](CHECKPOINT_ENTREGA5.md#pendências).
