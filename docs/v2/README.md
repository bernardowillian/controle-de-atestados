# Documentação Técnica — Controle de Atestados 2.0

## Identificação da versão

- **Versão estável de referência:** `v1.1.0` (o cliente em desenvolvimento usa `2.0.0.dev1`)
- **Commit de referência:** `96b32b7ad342b74350ec8eb1de58cdc8ca22487c`
- **Branch de trabalho:** `develop/v2`
- **Testes automatizados na referência (v1.1.0):** 149
- **Entrega 1 concluída no ambiente local de desenvolvimento** com schema v10. Em 21/12/2026, o responsável pelo projeto aprovou a homologação manual local, incluindo dois clientes simultâneos.
- A suíte passou em três execuções consecutivas com 226 testes cada. As repetições de estabilidade somaram 200 casos sem falhas. Consulte a [validação](VALIDACAO_ENTREGA1.md).
- **Entrega 2 implementada** com schema v11 e **encerrada** com homologação manual aprovada pelo responsável em 28/12/2026. Consulte a [Entrega 2](ENTREGA2.md).
- **Entrega 2.1** (complementar: interface, experiência e correções de auditoria) **encerrada** e homologada na mesma data, sem mudança de schema (326 testes). Consulte a [Entrega 2.1](ENTREGA2_1.md).
- **Entregas 3 e 3.1 encerradas** com homologação manual em Linux aprovada em 29/12/2026, schema v13 (408 testes). Consulte a [Entrega 3.1](ENTREGA3_1.md#17-encerramento-e-aprovação).
- **Entregas 4 e 4.1 encerradas** com homologação manual em Linux em 29/12/2026, schema v13 (519 testes). Consulte o [CHECKPOINT_ENTREGA4_1.md](CHECKPOINT_ENTREGA4_1.md).
- **Entrega 5 encerrada** com homologação manual em Linux em 30/12/2026, schema v14 (584 testes). Consulte o [CHECKPOINT_ENTREGA5.md](CHECKPOINT_ENTREGA5.md).
- Windows e rede corporativa seguem sem homologação. O uso de dados reais continua proibido.

## Objetivo desta pasta

Agrupar a documentação oficial da evolução da aplicação desktop local (`Controle de Atestados 1.1.0`) para uma arquitetura **cliente-servidor multiusuário** (versão 2.0), preservando a interface CustomTkinter/Tk, as otimizações de desempenho (RC10–RC13) e o máximo do código existente.

## Conteúdo dos documentos

| Arquivo | Finalidade |
|---------|------------|
| `ENTREGA1.md` | Registro da implementação da Entrega 1: estrutura, contratos, segurança, configuração, HTTPS de desenvolvimento, testes, medições Linux, roteiro manual e pendências. |
| `ENTREGA2.md` | Cadastros e importação: contratos, regras, versão, idempotência, migração, resultados, riscos e roteiro de homologação. |
| `ENTREGA2_1.md` | Melhorias de interface, correções, política de PIN, resultados e roteiro de homologação. |
| `PADRAO_VISUAL.md` | Paleta, botões, ícones, diálogos, tabelas, formulários e mensagens. |
| `ENTREGA4.md`, `ENTREGA4_1.md` | Visão geral, relatórios, exportações e refinamento visual. |
| `RELATORIO_ENTREGA4.md`, `RELATORIO_ENTREGA4_1.md` | Relatórios de execução. |
| `CHECKPOINT_ENTREGA4_1.md` | Estado do projeto ao encerrar as Entregas 4 e 4.1. |
| `MELHORIAS_PENDENTES.md` | Itens conhecidos ainda não implementados. |
| `ARQUITETURA.md` | Visão geral da arquitetura cliente-servidor, componentes, fluxo de dados e diretórios. |
| `REQUISITOS.md` | Requisitos funcionais e não funcionais aprovados para a v2.0. |
| `DECISOES_TECNICAS.md` | Decisões arquiteturais aprovadas, recomendações, metas preliminares e pendências. |
| `PLANO_IMPLEMENTACAO.md` | 7 entregas incrementais com critérios de aceitação, testes, dependências e condições de avanço. |
| `INFRAESTRUTURA.md` | Especificações do servidor Ubuntu 22.04, distribuição de diretórios (SSD/HD), portas e Caddy. |
| `SEGURANCA.md` | Autenticação, sessões, backups, auditoria, proteção de dados médicos e riscos residuais. |
| `API.md` | Inventário preliminar de endpoints REST versionados em `/api/v1/`, contratos e tratamentos. |
| `ENTREGA5.md`, `RELATORIO_ENTREGA5.md` | Infraestrutura, backup, configurações e recuperação: matriz, roteiro e execução. |
| `CHECKPOINT_ENTREGA5.md` | Estado do projeto ao encerrar a Entrega 5; ponto de retomada. |
| `IMPLANTACAO_SERVIDOR.md`, `BACKUP_RESTAURACAO.md`, `RECUPERACAO_ADMINISTRATIVA.md` | Operação técnica. |
| `HOMOLOGACAO.md` | Metas preliminares de desempenho, critérios de homologação Windows e restrições de dados reais. |

## Relação com a v1.1.0

A v2.0 **não reescreve** a aplicação. A camada de negócio existente (`app/services/`), as regras de banco (`app/database/connection.py`) e a interface (`app/views/`) são reaproveitadas com adaptações para comunicação por API REST. A v1.1.0 permanece preservada e não recebe alterações nesta etapa.

## Estado da implementação

A **Entrega 1** está implementada no computador de desenvolvimento, restrita a loopback e HTTPS com certificado de teste confiável:

- Backend FastAPI/Uvicorn em `app/backend/`, com SQLite exclusivamente no servidor, schema v10, WAL, foreign keys, busy timeout, `BEGIN IMMEDIATE` e migrações incrementais idempotentes.
- Autenticação individual por login e PIN de 6 dígitos com scrypt e salt por conta, lockout persistente, sessões opacas revogáveis, troca obrigatória de PIN, auditoria transacional e criação segura da primeira conta por CLI local.
- Endpoints REST `/api/v1/` de health check, autenticação, sessões, contas e auditoria, com erros padronizados sem vazamento de segredos, SQL, caminhos ou dados clínicos.
- Cliente HTTP centralizado em `app/client/` (httpx), TLS obrigatório sem `verify=False`, token apenas em memória, conexões reutilizadas, timeouts configuráveis, suporte a `Idempotency-Key` e operações de rede fora da thread principal do Tk.
- Interface v2 no fluxo de login, conta e gerenciamento de usuários, com indicador de conexão, troca obrigatória de PIN, logout e módulos ainda não migrados explicitamente indisponíveis.
- Scripts de certificados locais e benchmark, documentados em `ENTREGA1.md`.

As demais entregas (cadastros, atestados, CATs, relatórios, Visão Geral, backup automatizado e implantação no servidor Ubuntu/Caddy) permanecem fora do escopo desta entrega.

## Próximo passo

As **Entregas 4 e 4.1** foram homologadas e versionadas juntas ([CHECKPOINT_ENTREGA4_1.md](CHECKPOINT_ENTREGA4_1.md)). A **[Entrega 5](ENTREGA5.md)** foi homologada manualmente em Linux em 30/12/2026 ([CHECKPOINT_ENTREGA5.md](CHECKPOINT_ENTREGA5.md)) e não foi implantada. A Entrega 6 não foi iniciada. Antes de construir telas novas, consultar [PADRAO_VISUAL.md](PADRAO_VISUAL.md) e [MELHORIAS_PENDENTES.md](MELHORIAS_PENDENTES.md).

## Entrega 3

[ENTREGA3.md](ENTREGA3.md): atestados, CATs, anexos, rascunhos e schema 12. Encerrada: homologação manual em Linux aprovada em 29/12/2026.

## Entrega 3.1

[ENTREGA3_1.md](ENTREGA3_1.md): usabilidade, CID-10, seletores, anexos integrados, personalização de tabelas e schema 13. Encerrada: homologação manual em Linux aprovada em 29/12/2026, junto com a Entrega 3.

## Entrega 4

[ENTREGA4.md](ENTREGA4.md): Visão geral, relatórios e exportações; regras, contratos, matriz de equivalência e roteiro. Execução e resultados em [RELATORIO_ENTREGA4.md](RELATORIO_ENTREGA4.md). Encerrada: homologação funcional e, após a 4.1, visual, em 29/12/2026.

## Entrega 4.1

[ENTREGA4_1.md](ENTREGA4_1.md): refinamento visual da Visão geral e dos Relatórios, requisitos UX4 e roteiro. Execução em [RELATORIO_ENTREGA4_1.md](RELATORIO_ENTREGA4_1.md). Encerrada: homologação visual em 29/12/2026.
