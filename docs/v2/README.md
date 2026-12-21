# Documentação Técnica — Controle de Atestados 2.0

## Identificação da versão

- **Versão estável de referência:** `v1.1.0` (o cliente em desenvolvimento usa `2.0.0.dev1`)
- **Commit de referência:** `96b32b7ad342b74350ec8eb1de58cdc8ca22487c`
- **Branch de trabalho:** `develop/v2`
- **Testes automatizados na referência (v1.1.0):** 149
- **Entrega 1 concluída no ambiente local de desenvolvimento** com schema v10. Em 21/12/2026, o responsável pelo projeto aprovou a homologação manual local, incluindo dois clientes simultâneos.
- A suíte passou em três execuções consecutivas com 226 testes cada. As repetições de estabilidade somaram 200 casos sem falhas. Consulte a [validação](VALIDACAO_ENTREGA1.md).
- Windows e rede corporativa seguem sem homologação. O uso de dados reais continua proibido.

## Objetivo desta pasta

Agrupar a documentação oficial da evolução da aplicação desktop local (`Controle de Atestados 1.1.0`) para uma arquitetura **cliente-servidor multiusuário** (versão 2.0), preservando a interface CustomTkinter/Tk, as otimizações de desempenho (RC10–RC13) e o máximo do código existente.

## Conteúdo dos documentos

| Arquivo | Finalidade |
|---------|------------|
| `ENTREGA1.md` | Registro da implementação da Entrega 1: estrutura, contratos, segurança, configuração, HTTPS de desenvolvimento, testes, medições Linux, roteiro manual e pendências. |
| `ARQUITETURA.md` | Visão geral da arquitetura cliente-servidor, componentes, fluxo de dados e diretórios. |
| `REQUISITOS.md` | Requisitos funcionais e não funcionais aprovados para a v2.0. |
| `DECISOES_TECNICAS.md` | Decisões arquiteturais aprovadas, recomendações, metas preliminares e pendências. |
| `PLANO_IMPLEMENTACAO.md` | 7 entregas incrementais com critérios de aceitação, testes, dependências e condições de avanço. |
| `INFRAESTRUTURA.md` | Especificações do servidor Ubuntu 22.04, distribuição de diretórios (SSD/HD), portas e Caddy. |
| `SEGURANCA.md` | Autenticação, sessões, backups, auditoria, proteção de dados médicos e riscos residuais. |
| `API.md` | Inventário preliminar de endpoints REST versionados em `/api/v1/`, contratos e tratamentos. |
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

Aguardar autorização do responsável antes de iniciar a **Entrega 2 — Cadastros e importação de funcionários**, conforme [plano de implementação](PLANO_IMPLEMENTACAO.md).
