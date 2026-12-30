# API — Controle de Atestados 2.0

## Visão geral

API REST versionada em `/api/v1/`, implementada com FastAPI e Uvicorn no backend. Topologia futura por HTTPS na rede interna (Caddy reverse proxy em `10.1.10.6:8445`, backend em `127.0.0.1:8002`). As Entregas 1 a 3 implementam, em loopback, autenticação, contas, leitura da auditoria, cadastros, CID, importação de funcionários, atestados, CATs e anexos. Relatórios e backup continuam como propostas. Os caminhos e formatos efetivos de atestados, CATs e anexos são os de [Entrega 3](ENTREGA3.md#4-contratos-apiv1-todos-autenticados), que prevalecem sobre o inventário preliminar abaixo. Contratos efetivos: [Entrega 1](ENTREGA1.md#3-contratos-da-api-apiv1) e [Entrega 2](ENTREGA2.md#4-contratos-apiv1).

## Princípios de projeto

- SQLite acessado exclusivamente pelo backend (modo WAL, conexões independentes por operação, transações curtas, foreign keys, busy timeout).
- `BEGIN IMMEDIATE` mantido nas operações de gravação apropriadas.
- Controle de versão individual por registro editável para evitar sobrescritas concorrentes.
- Revisão global para invalidação de caches (não como único controle de concorrência por registro).
- Idempotência persistente para operações sujeitas a reenvio (não depende exclusivamente da detecção de sobreposição de atestados ou do hash de anexos).
- Tratamento de erros padronizado (JSON) com códigos HTTP apropriados.
- Autenticação por token opaco (sessão) em todos os endpoints operacionais.
- Exceção: endpoint de health check, sem autenticação, não expõe informações sensíveis.
- Erros de autenticação não permitem identificar facilmente quais contas existem.
- Erros não expõem caminhos internos, consultas SQL, credenciais ou informações clínicas.
- A API não permite alteração arbitrária do histórico de auditoria.

## Inventário preliminar de endpoints

> Este inventário inclui propostas. Relatórios, Visão Geral e backup ainda não existem.

### Autenticação e sessão

| Método | Endpoint | Autenticação | Finalidade |
|--------|----------|--------------|------------|
| GET | `/api/v1/health` | Não | Health check; não expõe informações sensíveis |
| POST | `/api/v1/auth/login` | Não | Autentica login + PIN de 6 dígitos; retorna token opaco de sessão |
| POST | `/api/v1/auth/logout` | Sim | Invalida a sessão do token informado |
| POST | `/api/v1/auth/change-pin` | Sim | Troca do próprio PIN com `pin_atual` e `novo_pin`. Revoga as demais sessões |
| GET | `/api/v1/auth/me` | Sim | Dados do usuário autenticado e identificador imutável |

### Usuários e contas (gerenciamento operacional)

| Método | Endpoint | Autenticação | Finalidade |
|--------|----------|--------------|------------|
| GET | `/api/v1/users` | Sim | Listar contas (incluindo desativadas para histórico) |
| POST | `/api/v1/users` | Sim | Criar conta individual |
| PUT | `/api/v1/users/{id}` | Sim | Editar nome, login ou ativo |
| POST | `/api/v1/users/{id}/reset-pin` | Sim | Redefinir PIN; revoga sessões da conta |
| DELETE | `/api/v1/users/{id}` | Sim | Desativar conta (não excluir; impedir se for a última ativa) |

`POST`, `DELETE` e `reset-pin` exigem `confirmacao_pin` (PIN atual do responsável); `change-pin` exige o PIN atual. No `PUT`, o campo é opcional para mudar só o nome e obrigatório quando login ou situação mudam em relação ao gravado; sem ele a resposta é `403 confirmacao_obrigatoria`. PIN incorreto retorna `401 confirmacao_invalida` sem encerrar a sessão. O cliente envia `Idempotency-Key` por intenção; sem o cabeçalho não há garantia de deduplicação. A criação retorna 201 e as demais retornam 200, inclusive na repetição autorizada. A resposta contém `usuario` com dados públicos. Consulte a [política de replay](SEGURANCA.md).

### Catálogos

Implementados na Entrega 2. Mutações exigem `Idempotency-Key`; PUT e DELETE exigem `versao`.

| Método | Endpoint | Autenticação | Finalidade |
|--------|----------|--------------|------------|
| GET | `/api/v1/unidades` | Sim | Listar unidades |
| POST | `/api/v1/unidades` | Sim | Criar unidade |
| PUT | `/api/v1/unidades/{id}` | Sim | Editar unidade |
| DELETE | `/api/v1/unidades/{id}` | Sim | Inativar/excluir unidade (com verificação de vínculos) |
| GET | `/api/v1/cargos` | Sim | Listar cargos |
| POST | `/api/v1/cargos` | Sim | Criar cargo |
| PUT | `/api/v1/cargos/{id}` | Sim | Editar cargo |
| DELETE | `/api/v1/cargos/{id}` | Sim | Inativar/excluir cargo (com verificação de vínculos) |
| GET | `/api/v1/medicos` | Sim | Listar médicos |
| POST | `/api/v1/medicos` | Sim | Criar médico |
| PUT | `/api/v1/medicos/{id}` | Sim | Editar médico |
| DELETE | `/api/v1/medicos/{id}` | Sim | Inativar/excluir médico (com verificação de vínculos) |
| GET | `/api/v1/cid/search` | Sim | Buscar CID-10 por código ou descrição (reaproveitado de `app/services/cid.py`) |
| POST | `/api/v1/cid/manual` | Sim | Cadastrar CID manual |

### Funcionários

| Método | Endpoint | Autenticação | Finalidade |
|--------|----------|--------------|------------|
| GET | `/api/v1/funcionarios` | Sim | Listar funcionários (filtros: unidade, cargo, situação, busca) |
| POST | `/api/v1/funcionarios` | Sim | Criar funcionário (validação de CPF) |
| PUT | `/api/v1/funcionarios/{id}` | Sim | Editar funcionário |
| DELETE | `/api/v1/funcionarios/{id}` | Sim | Excluir funcionário (com verificação de dependências: atestados, CATs, anexos) |
| GET | `/api/v1/funcionarios/{id}/dependencias` | Sim | Contagem de atestados, CATs e anexos vinculados |
| POST | `/api/v1/funcionarios/import/previa` | Sim | Classificar o lote lido da planilha, sem gravar |
| POST | `/api/v1/funcionarios/import` | Sim | Confirmar a importação (assinatura da prévia) |
| GET | `/api/v1/revisao` | Sim | Revisão global dos cadastros |

### Atestados

| Método | Endpoint | Autenticação | Finalidade |
|--------|----------|--------------|------------|
| GET | `/api/v1/atestados` | Sim | Listar atestados (filtros: período, unidade, funcionário, cargo, tipo, motivo, situação) |
| POST | `/api/v1/atestados` | Sim | Criar atestado (controle de sobreposição → 409 em conflito) |
| PUT | `/api/v1/atestados/{id}` | Sim | Editar atestado (controle de versão individual por registro) |
| DELETE | `/api/v1/atestados/{id}` | Sim | Excluir atestado (bloqueado se houver CAT vinculada) |
| GET | `/api/v1/atestados/{id}` | Sim | Detalhar um atestado |
| GET | `/api/v1/atestados/{id}/anexos` | Sim | Listar anexos do atestado |
| POST | `/api/v1/atestados/{id}/anexos` | Sim | Anexar arquivo (multipart, ≤10 MiB, validação de assinatura/SHA-256) |
| GET | `/api/v1/anexos/{id}/download` | Sim | Baixar anexo |
| DELETE | `/api/v1/anexos/{id}` | Sim | Remover anexo |

### CATs

| Método | Endpoint | Autenticação | Finalidade |
|--------|----------|--------------|------------|
| GET | `/api/v1/cats` | Sim | Listar CATs |
| POST | `/api/v1/cats` | Sim | Criar CAT vinculada a atestado |
| PUT | `/api/v1/cats/{id}` | Sim | Editar CAT |
| GET | `/api/v1/cats/{id}/anexos` | Sim | Listar anexos da CAT |
| POST | `/api/v1/cats/{id}/anexos` | Sim | Anexar arquivo à CAT |

### Relatórios e Visão Geral (agregações no servidor)

| Método | Endpoint | Autenticação | Finalidade |
|--------|----------|--------------|------------|
| GET | `/api/v1/visao-geral` | Sim | Indicadores: afastados no período, dias de afastamento (consolidação de sobrepostos), comparecimentos, retornos previstos, CATs pendentes, sem anexo |
| GET | `/api/v1/visao-geral/tabela` | Sim | Tabela organizada para conferência (período, unidade, funcionário, cargo) |
| GET | `/api/v1/relatorios/export` | Sim | Exportação Excel/PDF de relatório por período |

### Auditoria

| Método | Endpoint | Autenticação | Finalidade |
|--------|----------|--------------|------------|
| GET | `/api/v1/auditoria` | Sim | Listar eventos de auditoria (ator, ação, entidade, registro_id); sem conteúdo clínico |

### Backup (execução no servidor — administração técnica)

| Método | Endpoint | Autenticação | Finalidade |
|--------|----------|--------------|------------|
| POST | `/api/v1/backup` | Sim (técnica) | Criar backup criptografado |
| POST | `/api/v1/backup/verify` | Sim (técnica) | Verificar backup sem restaurar |
| POST | `/api/v1/backup/restore` | Sim (técnica) | Restaurar backup (com validação e cópia prévia) |

> Endpoints de backup/restauração são de responsabilidade da administração técnica do servidor, não de usuários operacionais.

## Contratos de dados (exemplos preliminares)

**Health check (response):**
```json
{ "status": "ok", "servico": "controle-de-atestados", "versao_api": "v1" }
```

**Login (request):**
```json
{ "username": "cintia", "pin": "083619" }
```

**Login (resposta parcial)**
```json
{
  "token": "opaco-revogavel-expirável",
  "id_usuario": 1,
  "usuario": "CINTIA",
  "nome": "CINTIA",
  "trocar_pin": false,
  "expira_em": "2026-12-14T20:00:00+00:00",
  "expira_inatividade_em": "2026-12-14T12:30:00+00:00"
}
```

**Atestado (request/response):**
```json
{
  "id": 123,
  "funcionario_id": 8,
  "inicio": "2026-12-14",
  "termino": "2026-12-20",
  "tipo": "medico",
  "motivo": "doenca_comum",
  "afastamento": 1,
  "dias": 7,
  "versao": 1,
  "registro_id_auditoria": 456
}
```

O campo `versao` suporta controle de versão individual por registro editável: atualizações só aceitam se a versão informada corresponder à versão atual no servidor (evita sobrescritas concorrentes).

## Tratamento de erros

| Código | Significado |
|--------|-------------|
| 400 | Requisição inválida / validação de negócio |
| 401 | Não autenticado |
| 403 | Troca de PIN obrigatória |
| 404 | Registro não encontrado |
| 409 | Duplicidade, conflito de versão, registro em uso ou com dependências, prévia desatualizada, última conta ativa, chave incompatível |
| 413 | Corpo da requisição acima de 2 MiB |
| 429 | Tentativas excessivas de autenticação |
| 500 | Erro interno do servidor |
| 503 | SQLite indisponível, saturação criptográfica ou capacidade de idempotência esgotada |

> Respostas de erro de autenticação são genéricas e não revelam se a conta existe. Erros não expõem caminhos internos, consultas SQL, credenciais ou informações clínicas.

## Mecanismos de concorrência e idempotência

- **Controle de versão individual** nos cadastros (Entrega 2): alteração e exclusão exigem a `versao` atual; em conflito, retorna 409. Atestados e CATs o receberam na Entrega 3.
- **Revisão global** (`GET /api/v1/revisao`): usada pela interface para recarregar listas; não substitui a versão do registro.
- **Idempotência persistente:** operações reenviáveis incluem chave de idempotência armazenada no servidor; reenvio após falha de conexão não duplica registros. A idempotência não depende exclusivamente da detecção de sobreposição de atestados nem do hash de anexos.

## O que não está na API desta versão

- Nenhum módulo separado de vale-alimentação.
- Nenhuma integração com sistema de ponto.
- Nenhuma integração com Gaúcha Gestão.
- Nenhuma sincronização offline.
- Nenhuma fila de gravação.
- Nenhuma edição ou exclusão arbitrária de linhas de auditoria pela API.

## Referências ao código existente

- Regras de banco e transações: `app/database/connection.py`
- Regras de negócio reaproveitadas: `app/services/atestados.py`, `cadastros.py`, `cats.py`, `medicos.py`, `cid.py`, `relatorios.py`, `overview.py`, `dashboard.py`, `employee_import.py`, `anexos.py`
- Autenticação existente: `app/services/auth.py`
- Auditoria existente: `app/services/audit.py` + triggers do banco
- Backup existente: `app/services/backups.py`
- Controle de revisão da UI: `app/views/main_window.py` (`_revision`, `view_revisions`)

## Entrega 3.1 (implementado)

Onde este inventário preliminar divergir, valem [ENTREGA3.md](ENTREGA3.md#4-contratos-apiv1-todos-autenticados) e o que segue. Todas as rotas exigem sessão.

| Método | Endpoint | Finalidade |
|---|---|---|
| GET | `/api/v1/cid/status` | Totais, última importação e se a importação está habilitada |
| POST | `/api/v1/cid/import/previa` | `{arquivo, conteudo (base64), fonte, versao}`; não grava. Devolve totais, `assinatura`, amostras e `registros` |
| POST | `/api/v1/cid/import` | Os mesmos campos e `assinatura`; exige `Idempotency-Key` |

- `registros` da prévia: uma lista por registro, `[situacao, codigo, descricao_no_arquivo, descricao_no_catalogo, tabela, linha, detalhe]`; `situacao` é `novo`, `existente`, `divergente`, `manual`, `duplicado`, `invalido` ou `ausente`. Ordem por código, inválidos ao final. Vem inteira (cerca de 1,6 MiB com o catálogo atual), na mesma leitura que gera a `assinatura`; o servidor não guarda a prévia, e pesquisa e páginas ficam no cliente.
- Erros: 403 `importacao_desabilitada`, 409 `previa_desatualizada`, 409 `anexo_compartilhado`.
- `POST /api/v1/atestados/pesquisa` aceita `cat`; a lista traz `cat_situacao` (`nao_vinculada`, `pendente`, `emitida`).
- `GET /api/v1/atestados/{id}` traz `cats`; `GET /api/v1/cats/{id}` traz `atestado` com observações e anexos.

## Entrega 4 (implementado)

- `GET /api/v1/gestao/opcoes`; `POST /api/v1/visao-geral`, `/visao-geral/calendario`, `/visao-geral/detalhes`, `/relatorios`, `/relatorios/exportar`.
- `GET /api/v1/revisao` passou a devolver também `hoje`.
- Contratos, erros e limites em [ENTREGA4.md §4](ENTREGA4.md#4-endpoints). Substituem o inventário preliminar de Visão Geral e relatórios acima.

## Entrega 5 (implementado)

Todas exigem sessão, salvo a saúde. Substituem o inventário preliminar de backup acima;
**não há rota de restauração.**

| Método | Endpoint | Finalidade |
|---|---|---|
| GET | `/api/v1/health` | Processo e API |
| GET | `/api/v1/health/ready` | Banco, marcador e espaço; 200 ou 503, sem detalhes; não grava |
| GET | `/api/v1/sistema` | Versão, versão da API, ambiente e fuso |
| GET, PUT | `/api/v1/preferencias` | `{menu_recolhido, tela_inicial}` do próprio usuário |
| GET | `/api/v1/backups?pagina=` | Histórico (20 por página), último concluído e situação; sem renovar sessão |
| POST | `/api/v1/backups` | Solicita (202); exige `Idempotency-Key` |
| GET | `/api/v1/backups/{operacao}` | Estado e progresso (só o dono) |
| GET | `/api/v1/backups/{operacao}/conteudo` | Arquivo cifrado, com `Content-Length` e `X-Arquivo-SHA256` |
| POST | `/api/v1/backups/{operacao}/cancelar` | Cancela e apaga temporários |
| POST | `/api/v1/backups/{operacao}/confirmar` | `{sha256, tamanho}`; idempotente |

Estados: `solicitado`, `preparando`, `gerado`, `transferindo`, `concluido`, `falhou`,
`cancelado`, `expirado`. Erros: 404 `backup_nao_encontrado`; 409 `backup_em_andamento`,
`backup_indisponivel`, `backup_concluido`, `confirmacao_recusada`; 503
`chave_backup_indisponivel`; 507 `espaco_insuficiente`. A importação do CID continua recusada
(403 `importacao_desabilitada`) sem `SST_CID_IMPORT_ENABLED=1`. O login passa a devolver
`preferencias`.
