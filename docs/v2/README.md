# Documentação Técnica — Controle de Atestados 2.0

## Identificação da versão

- **Versão estável de referência:** `v1.1.0` (`app/__init__.py`)
- **Commit de referência:** `96b32b7ad342b74350ec8eb1de58cdc8ca22487c`
- **Branch de trabalho:** `develop/v2`
- **Testes automatizados aprovados na referência:** 149
- **Status:** documentação de planejamento. Nenhum código-fonte foi modificado nesta etapa.

## Objetivo desta pasta

Agrupar a documentação oficial da evolução da aplicação desktop local (`Controle de Atestados 1.1.0`) para uma arquitetura **cliente-servidor multiusuário** (versão 2.0), preservando a interface CustomTkinter/Tk, as otimizações de desempenho (RC10–RC13) e o máximo do código existente.

## Conteúdo dos documentos

| Arquivo | Finalidade |
|---------|------------|
| `ARQUITETURA.md` | Visão geral da arquitetura cliente-servidor, componentes, fluxo de dados e diretórios. |
| `REQUISITOS.md` | Requisitos funcionais e não funcionais aprovados para a v2.0. |
| `DECISOES_TECNICAS.md` | Decisões arquiteturais aprovadas, recomendações, metas preliminares e pendências. |
| `PLANO_IMPLEMENTACAO.md` | 7 entregas incrementais com critérios de aceitação, testes, dependências e condições de avanço. |
| `INFRAESTRUTURA.md` | Especificações do servidor Ubuntu 22.04, distribuição de diretórios (SSD/HD), portas e Caddy. |
| `SEGURANCA.md` | Autenticação, sessões, backups, auditoria, proteção de dados médicos e riscos residuais. |
| `API.md` | Inventário preliminar de endpoints REST versionados em `/api/v1/`, contratos e tratamentos. |
| `HOMOLOGACAO.md` | Metas preliminares de desempenho, critérios de homologação Windows e restrições de dados reais. |

## Restrições desta etapa

- Trabalhar exclusivamente na branch `develop/v2`.
- Criar somente documentos da versão 2.0.
- Não modificar código-fonte, testes, dependências, bancos de dados, workflows nem o servidor.
- Não implementar endpoints nem realizar commits/push nesta etapa.
- Não acessar dados médicos reais.
- Não alterar `main`, `maintenance/1.x` nem a tag `v1.1.0`.

## Relação com a v1.1.0

A v2.0 **não reescreve** a aplicação. A camada de negócio existente (`app/services/`), as regras de banco (`app/database/connection.py`) e a interface (`app/views/`) são reaproveitadas com adaptações para comunicação por API REST. A v1.1.0 permanece preservada e não recebe alterações nesta etapa.

## Próximo passo

Aguardar aprovação desta documentação antes de iniciar a implementação da Etapa 1 (Fundação do backend e primeiro fluxo cliente-servidor autenticado), detalhada em `PLANO_IMPLEMENTACAO.md`.
