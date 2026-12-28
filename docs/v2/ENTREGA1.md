# Entrega 1 — Fundação do backend e primeiro fluxo autenticado

## 1. Situação

**Entrega 1 concluída no ambiente local de desenvolvimento Linux**, com dados fictícios, banco de desenvolvimento ou temporário e HTTPS em loopback. Após a revisão técnica, o responsável pelo projeto aprovou a homologação manual local em 21/12/2026, incluindo a operação simultânea de dois clientes. A aprovação não abrange Windows, rede corporativa ou uso de dados reais.

A `v1.1.0`, as branches `main` e `maintenance/1.x` e a tag `v1.1.0` permanecem intactas.

- Branch de trabalho: `develop/v2` (commit base `e9286f7`).
- A [validação corretiva](VALIDACAO_ENTREGA1.md) distingue os 149 casos de referência dos 77 adicionais.
- O servidor Ubuntu, Caddy e Docker **não** foram utilizados nesta etapa (restrição explícita do ambiente de desenvolvimento). O backend foi executado localmente em loopback com certificado de teste confiável.

## 2. Estrutura implementada

### Backend (`app/backend/`)

| Arquivo | Responsabilidade |
|---------|------------------|
| `config.py` | Configuração explícita por ambiente (`SST_*`), validação de faixas e loopback padrão. |
| `errors.py` | Erros padronizados `{"erro": {"codigo", "mensagem"}}`, sem ecoar entrada, SQL, caminhos ou segredos. |
| `security.py` | PIN de 6 dígitos ASCII, scrypt (`n=32768, r=8, p=1, dklen=32, maxmem=64 MiB`), salt individual de 16 bytes, tokens opacos de 256 bits e hash SHA-256 de token. |
| `account_rules.py` | Normalização/validação de login, nome e PIN; projeção pública de conta sem hashes/salt. |
| `audit.py` | Auditoria transacional com ator `usuario:<id>:<login>` ou `tentativa:<login>` e listagem somente leitura. |
| `auth_service.py` | Login, lockout persistente exponencial, sessões absolutas/inatividade, logout, reautenticação e troca de PIN. |
| `user_service.py` | CRUD de contas, redefinição de PIN, proteção da última conta ativa e primeira conta por CLI. |
| `dependencies.py` | Sessão Bearer, origem da requisição (proxy confiável apenas se explicitamente habilitado), ator de auditoria via `ContextVar` e bloqueio `troca_pin_obrigatoria`. |
| `schemas.py` | Contratos Pydantic de entrada. |
| `routes/` | `/health`, `/auth/*`, `/users/*`, `/auditoria` sob `/api/v1/`. |
| `main.py` | Fábrica FastAPI, lifespan com inicialização/migração/limpeza, middleware de logs com request ID e handlers de erro. |
| `server.py` | Execução Uvicorn em processo único, restrita a loopback. |
| `cli.py` | `python -m app.backend.cli criar-primeira-conta` com PIN oculto via `getpass` e sem PIN em argumentos. |
| `dev_certs.py` | Geração de CA local e certificado servidor com SAN de loopback (ou SANs informados), chaves com permissão `0600` em POSIX. |
| `local_server.py` | Uvicorn TLS em thread daemon para testes de integração/HTTPS, restrito a loopback. |

### Cliente HTTP (`app/client/`)

| Arquivo | Responsabilidade |
|---------|------------------|
| `config.py` | `SST_SERVER_URL`, `SST_CA_BUNDLE`, timeouts, intervalo de health check, threads e `SST_ALLOW_HTTP_LOOPBACK` (somente loopback em testes). |
| `http.py` | `ApiClient` centralizado em httpx: HTTPS obrigatório, `verify` nunca `False`, conexões reutilizadas, sem retry automático, `Idempotency-Key`, token apenas em memória, tradução de erros HTTP/TLS/timeout/indisponibilidade. |
| `worker.py` | `BackgroundRunner`: rede em pool de threads dedicado; callbacks drenados por `root.after` na thread principal do Tk. |
| `errors.py` | Erros tipados do cliente (`TlsError`, `ServerTimeoutError`, `ServerUnavailableError`, `SessionExpiredError`, `PinChangeRequiredError`, `AuthenticationError`, `ApiError`). |

### Interface v2 (`app/views/`)

- `login_v2.py` (`LoginView`): usuário e PIN mascarado, estado de carregamento, indicador de conexão, mensagens claras e ação de verificar conexão.
- `account_v2.py` (`AccountView`): troca obrigatória ou voluntária de PIN e logout.
- `users_v2.py` (`UsersView`): listagem, criação, edição, redefinição de PIN e desativação/reativação via API, com confirmação do PIN do responsável e `Idempotency-Key`.
- `main_window.py` (`MainWindow`): cliente HTTP puro, sem acesso ao SQLite; preserva sidebar e identidade visual Gaúcha/CustomTkinter; health check assíncrono; logout/close; identificação do usuário; módulos ainda não migrados exibem indisponibilidade explícita.

### Banco (`app/database/connection.py`)

- Schema **v10**. A migração 8 → 9 acrescenta `usuarios`, `sessoes` e `tentativas_login`. A 9 → 10 inclui `idempotencia`. Cada etapa revalida a versão sob `BEGIN IMMEDIATE`.
- `initialize()` exige WAL; `connect()` ativa `busy_timeout` de 10000 ms e `foreign_keys=ON`; conexões independentes por operação; exceções fazem rollback.
- Dados legados v1.1.0 preservados na migração; backups/restauração (`app/services/backups.py`) validam e migram até v10.
- O arquivo SQLite é acessado apenas pelo backend; cliente/UI v2 não importam `sqlite3` nem `app.database` (verificado por teste).

### Ajustes de compatibilidade

- `app/services/auth.py` mantém a API legada para regressão e reutiliza o mesmo `hash_pin` scrypt.
- `app/services/full_restore_smoke.py` adaptado à v10 e ao fluxo de contas/sessões/tentativas.
- `app/services/gui_smoke.py::run_login_flow` usa backend HTTPS temporário e `LoginView` v2.
- `tests/legacy_main_window.py` preserva a antiga janela de navegação para os testes legados de navegação; `tests/test_navigation.py` aponta para esse harness.
- Testes legados de versão do banco atualizados de v8 para v10. Nenhum teste de referência foi excluído ou ignorado.

## 3. Contratos da API (`/api/v1/`)

> **Alterado pela [Entrega 2.1](ENTREGA2_1.md#6-política-de-confirmação-por-pin):** criar, editar e desativar contas não usam mais `confirmacao_pin`; a tabela abaixo é o registro histórico da Entrega 1.

| Método | Rota | Autenticação | Resumo |
|--------|------|--------------|--------|
| GET | `/` e `/health` | Não | Health check: `{"status": "ok", "servico": "controle-de-atestados", "versao_api": "v1"}`. |
| POST | `/auth/login` | Não | Login + PIN; retorna token opaco e dados públicos da conta/sessão. |
| POST | `/auth/logout` | Bearer | Revoga a sessão atual. |
| GET | `/auth/me` | Bearer | Dados públicos do usuário, `trocar_pin` e expirações da sessão. |
| POST | `/auth/change-pin` | Bearer | Troca o próprio PIN (`pin_atual`, `novo_pin`); revoga as demais sessões. |
| GET | `/users` | Bearer + PIN OK | Lista contas (inclui desativadas; sem hashes/salt). |
| POST | `/users` | Bearer + PIN OK | Cria conta (`nome`, `login`, `pin`, `confirmacao_pin`). |
| PUT | `/users/{id}` | Bearer + PIN OK | Edita `nome`, `login` ou `ativo`. Exige `confirmacao_pin`. |
| DELETE | `/users/{id}` | Bearer + PIN OK | Exige `confirmacao_pin` e desativa a conta, preservando a última ativa. |
| POST | `/users/{id}/reset-pin` | Bearer + PIN OK | Redefine PIN (`novo_pin`, `confirmacao_pin`), marca `trocar_pin=true` e revoga sessões da conta. |
| GET | `/auditoria?limit=` | Bearer + PIN OK | Lista eventos recentes (somente leitura). |

- Erros: `400 requisicao_invalida`, `401 credenciais_invalidas/sessao_invalida/confirmacao_invalida`, `403 troca_pin_obrigatoria`, `404 usuario_nao_encontrado` (e `nao_encontrado` genérico), `405 metodo_nao_permitido`, `409 login_duplicado/ultima_conta_ativa/primeira_conta_ja_definida`, `429 tentativas_excessivas` com `Retry-After`, `500 erro_interno`.
- Login inválido, login inexistente e conta inativa retornam a mesma resposta genérica (`401 credenciais_invalidas`, `"Usuário ou PIN inválidos."`).
- Cabeçalhos comuns: `Cache-Control: no-store`, `X-Request-ID`, `X-Content-Type-Options: nosniff`, `Referrer-Policy: no-referrer`; `401` de sessão inclui `WWW-Authenticate: Bearer`.
- Não existe endpoint de mutação de auditoria; `POST/PUT/PATCH/DELETE /auditoria` retornam `405`, mesmo autenticado.

As operações de contas aceitam `Idempotency-Key`. Reuso divergente retorna 409. Indisponibilidade do banco ou saturação retorna 503. Consulte [segurança e restauração](SEGURANCA.md) para os limites e a política de replay.

## 4. Segurança implementada

- **PIN:** exatamente 6 dígitos ASCII (`0-9`); validação rejeita outros formatos sem ecoar o valor.
- **Armazenamento:** somente `pin_hash` (32 bytes) e `pin_salt` (16 bytes) em BLOB; scrypt `n=32768, r=8, p=1, dklen=32, maxmem=64 MiB`; salt individual por conta; nenhum PIN em claro no banco, auditoria ou logs.
- **Tempo de resposta:** verificação de conta inexistente executa verificação fictícia com o mesmo custo scrypt; respostas continuam genéricas.
- **Sessões:** token opaco com pelo menos 256 bits; servidor guarda apenas SHA-256; expiração absoluta e por inatividade; logout revoga somente a sessão atual; desativação, redefinição de PIN e troca de PIN revogam sessões conforme regra.
- **Bloqueio por tentativas:** persistente em `tentativas_login`, com limites configuráveis por conta+origem, conta global e origem global; atraso exponencial limitado por `lockout_max_seconds` e resposta `429` com `Retry-After`; reautenticação sensível possui lockout próprio sem derrubar a sessão válida (401 `confirmacao_invalida`).
- **Primeira conta:** criada apenas por CLI local, PIN oculto (`getpass`) e confirmação; sem credenciais padrão, sem endpoint público e sem PIN em `argv`; concorrência resolvida com `BEGIN IMMEDIATE` (somente uma criação vence, demais recebem `409 primeira_conta_ja_definida`).
- **Última conta ativa:** desativação bloqueada com `409 ultima_conta_ativa`, inclusive sob concorrência; IDs de contas nunca são reutilizados.
- **Troca obrigatória:** após reset de PIN, `trocar_pin=true` restringe a API às rotas de sessão/troca (`me`, `logout`, `change-pin`) até a troca; demais rotas retornam `403 troca_pin_obrigatoria`.
- **Auditoria:** transacional nas operações; ator autenticado inclui ID imutável e login; falhas registram `tentativa:<login>`; registros não contêm PIN, hash, salt, token nem conteúdo clínico; API somente leitura.
- **Logs do backend:** método/rota/status/tempo/request ID; nunca incluem PIN, tokens, `Authorization`, SQL detalhado ou dados clínicos.
- **HTTPS dev:** CA local + certificado de servidor RSA 2048 com SAN de loopback; cliente valida CA explicitamente confiável e hostname; CA desconhecida e hostname divergente falham com `TlsError`, caminho inexistente gera `ClientConfigError`; HTTP só é aceito em loopback com flag de teste explícita; `verify=False` não é usado em código de produção nem de teste.
- **Token no cliente:** apenas atributo em memória; `repr` do cliente não expõe token; logout/expiração limpam o token; nenhum arquivo do cliente/teste contém o token persistido.

## 5. Configuração por ambiente

### Backend

| Variável | Padrão | Observação |
|----------|--------|------------|
| `SST_DATABASE_PATH` | `data/v2-dev/controle.db` | Banco de desenvolvimento (não usar dados reais). |
| `SST_HOST` | `127.0.0.1` | Aceita apenas loopback nesta entrega (`127.0.0.1`, `localhost`, `::1`). |
| `SST_PORT` | `8002` | Porta local do backend. |
| `SST_SESSION_ABSOLUTE_SECONDS` | `28800` | Mínimo 60 s. |
| `SST_SESSION_INACTIVITY_SECONDS` | `1800` | Mínimo 30 s e ≤ expiração absoluta. |
| `SST_LOCKOUT_ACCOUNT_ORIGIN_LIMIT` | `5` | Falhas antes do bloqueio conta+origem. |
| `SST_LOCKOUT_ACCOUNT_LIMIT` | `10` | Falhas antes do bloqueio global da conta. |
| `SST_LOCKOUT_ORIGIN_LIMIT` | `20` | Falhas antes do bloqueio global da origem. |
| `SST_LOCKOUT_BASE_SECONDS` | `30` | Base do bloqueio exponencial. |
| `SST_LOCKOUT_MAX_SECONDS` | `900` | Teto do bloqueio. |
| `SST_LOCKOUT_RETENTION_SECONDS` | `86400` | Retenção/limpeza de tentativas. |
| `SST_LOCKOUT_MAX_RECORDS` | `20000` | Limite de registros de tentativas. |
| `SST_TRUST_PROXY_HEADERS` | `0` | `X-Forwarded-For` ignorado salvo habilitação explícita (uso atrás de proxy confiável). |
| `SST_TRUSTED_PROXIES` | `127.0.0.1,::1,localhost` | IPs ou redes separados por vírgulas. Restringir ao par real. |
| `SST_CRYPTO_MAX_CONCURRENCY` / `SST_CRYPTO_WAIT_SECONDS` | 2 / 3 | Vagas por processo e espera em segundos. |
| `SST_SESSION_TOUCH_INTERVAL_SECONDS` | 5 | Intervalo entre gravações do último acesso. |
| `SST_IDEMPOTENCY_RETENTION_SECONDS` / `SST_IDEMPOTENCY_MAX_RECORDS` | 86400 / 20000 | Validade e capacidade. |
| `SST_IDEMPOTENCY_SECRET` | vazio | Segredo externo opcional, protegido e estável. Por padrão usa arquivo privado junto ao banco. |
| `SST_TLS_CERTFILE` / `SST_TLS_KEYFILE` | vazio | Obrigatórios em conjunto para HTTPS direto (desenvolvimento). |
| `SST_LOG_LEVEL` | `INFO` | Nível de log do backend. |

### Cliente

| Variável | Padrão | Observação |
|----------|--------|------------|
| `SST_SERVER_URL` | `https://127.0.0.1:8445` | Origem HTTPS; HTTP só em loopback com flag explícita. |
| `SST_CA_BUNDLE` | vazio | CA de teste confiável para HTTPS de desenvolvimento. |
| `SST_CONNECT_TIMEOUT` | `3.0` | Timeout de conexão (s). |
| `SST_READ_TIMEOUT` | `10.0` | Timeout de leitura (s). |
| `SST_WRITE_TIMEOUT` | `10.0` | Timeout de escrita (s). |
| `SST_POOL_TIMEOUT` | `3.0` | Timeout do pool de conexões (s). |
| `SST_ALLOW_HTTP_LOOPBACK` | `0` | Permite HTTP sem TLS apenas em loopback, para testes controlados. |
| `SST_HEALTH_INTERVAL_MS` | `15000` | Intervalo mínimo 250 ms. |
| `SST_WORKER_THREADS` | `2` | 1 a 4 threads de rede. |

## 6. HTTPS de desenvolvimento

Gerar CA e certificado locais fora do versionamento (pasta já ignorada pelo `.gitignore`):

```bash
.venv/bin/python scripts/gerar-certificados-dev.py --output certificados-dev
```

O comando grava `ca.pem`, `ca.key`, `server.pem` e `server.key` com permissão `0600` em POSIX, recusa sobrescrever sem `--force` e nunca imprime chaves privadas. O certificado do servidor contém SAN `localhost`, `127.0.0.1` e `::1`.

## 7. Testes

No Linux, execute a partir da raiz do projeto.

```bash
xvfb-run -a -s "-screen 0 1600x900x24" .venv/bin/python -m pytest -q --durations=25
```

A suíte passou em três execuções consecutivas de 226 testes cada. As repetições direcionadas de estabilidade totalizaram 200 casos sem falhas. O [relatório de validação](VALIDACAO_ENTREGA1.md) registra as execuções, o aviso de depreciação do TestClient e a divisão entre regressão legada e interface atual.

Novos arquivos de teste:

| Arquivo | Testes | Cobertura principal |
|---------|--------|---------------------|
| `tests/test_backend_database.py` | 4 | Schema v10, WAL, FK, busy timeout, permissões, conexões independentes, `BEGIN IMMEDIATE`, inicialização concorrente, migração v8→v10 idempotente preservando legado. |
| `tests/test_backend_auth.py` | 17 | Parâmetros scrypt/salt/hash, PIN 6 ASCII, CLI primeira conta (inclusive concorrente e sem PIN em argv), login genérico, token hash, lockout conta/origem/global/exponencial persistente, expiração/inatividade/revogação, troca de PIN, auditoria sem segredos, API de erros/logs, ator em triggers. |
| `tests/test_backend_config.py` | 13 | Defaults, variáveis de ambiente, validação, loopback do servidor, TLS, `X-Forwarded-For` condicionado. |
| `tests/test_backend_users.py` | 5 | CRUD, validações, auditoria sem segredos, última conta ativa concorrente, reset de PIN e troca obrigatória, reautenticação com lockout próprio, sessão de responsável desativada. |
| `tests/test_client_http.py` | 11 | Gerações, respostas atrasadas e fila. Config HTTPS/loopback, CA confiável e não confiável, hostname divergente, timeout, indisponibilidade, sem retry, `Idempotency-Key`, token só em memória, sessão expirada/revogada, `401 confirmacao_invalida` mantendo sessão, `429`, troca obrigatória. |
| `tests/test_client_ui_v2.py` | 9 | Entry point, resposta perdida, fechamento durante HTTP. Callbacks na thread principal do Tk, falha TLS exibida sem desabilitar verificação, troca obrigatória bloqueando painel, sessão expirada retornando ao login, fluxo de criação/edição/reset/desativação de usuários e módulos indisponíveis. |
| `tests/test_v2_security.py` | 16 | Revogação, concorrência, replay após reinício, limpeza, limites, autenticação e recuperação. |
| `tests/test_dev_certs.py` | 2 | CA/certificado com SAN, permissões, force e privacidade das chaves, script CLI. |

## 8. Medições Linux

Script:

```bash
.venv/bin/python scripts/benchmark-v2.py --samples 7
```

Veja a [comparação com as medições anteriores](VALIDACAO_ENTREGA1.md). O script mede também ciclos com 2, 5 e 10 clientes e o pico de memória do processo no Linux.

## 9. Roteiro manual de verificação

Pré-requisitos: `.venv` com dependências instaladas (`pip install -r requirements-dev.txt`) e sessão gráfica disponível.

1. **Gerar certificados locais:**
   ```bash
   .venv/bin/python scripts/gerar-certificados-dev.py --output certificados-dev
   ```
2. **Criar a primeira conta (terminal interativo; PIN oculto):**
   ```bash
   SST_DATABASE_PATH=data/v2-dev/controle.db \
     .venv/bin/python -m app.backend.cli criar-primeira-conta \
     --nome "Operadora Desenvolvimento" --login "operadora dev"
   ```
   Confirmar que o PIN não aparece na tela, no histórico nem no arquivo do banco.
3. **Subir o backend em HTTPS local:**
   ```bash
   SST_DATABASE_PATH=data/v2-dev/controle.db \
   SST_TLS_CERTFILE=certificados-dev/server.pem \
   SST_TLS_KEYFILE=certificados-dev/server.key \
   SST_HOST=127.0.0.1 SST_PORT=8002 \
     .venv/bin/python -m app.backend.server
   ```
   Validar `GET https://127.0.0.1:8002/api/v1/health` confiando em `certificados-dev/ca.pem` (nunca desabilitar TLS).
4. **Abrir o cliente apontando para o backend de desenvolvimento:**
   ```bash
   SST_SERVER_URL=https://127.0.0.1:8002 \
   SST_CA_BUNDLE=certificados-dev/ca.pem \
     .venv/bin/python main.py
   ```
5. **Conferir na interface:**
   - Indicador de conexão fica disponível; tentar URL/CA inválida mostra erro TLS sem desativar validação.
   - Login com PIN errado mostra mensagem genérica; login correto abre o painel identificando nome, login e ID.
   - Em **Usuários**, criar uma conta, editá-la, redefinir o PIN (a conta fica com troca obrigatória), entrar com a nova conta e confirmar que o painel só abre após alterar o PIN.
   - Tentar desativar a última conta ativa é bloqueado; desativar a outra conta encerra suas sessões e impede novo login.
   - Sair (logout) retorna à tela de login; ao fechar a janela autenticada o cliente tenta revogar a sessão. Sem confirmação do servidor, a sessão remota pode persistir até expirar.
   - Módulos ainda não migrados exibem aviso explícito de indisponibilidade, sem acesso a banco local.
6. **Conferir auditoria e logs:** consultar `GET /api/v1/auditoria` autenticado e verificar que não há PIN, hash, salt, token, SQL ou caminho interno nos eventos nem nos logs.

## 10. Critérios da Entrega 1

### Atendidos

- Backend FastAPI/Uvicorn em processo único, loopback, API `/api/v1/`, health check e configuração por ambiente.
- SQLite exclusivo do backend, schema v10, WAL, foreign keys, busy timeout, `BEGIN IMMEDIATE`, migrações incrementais/idempotentes e concorrência validada.
- Login individual com PIN de 6 dígitos, scrypt com salt por conta, lockout persistente, respostas genéricas e proteção contra enumeração.
- Sessões opacas ≥256 bits, hash SHA-256 no servidor, expiração absoluta/inatividade, logout e revogação em desativação/reset/troca de PIN.
- Primeira conta por CLI local segura, sem credenciais padrão, sem PIN em argumentos e protegida contra concorrência.
- Última conta ativa protegida inclusive sob concorrência; IDs nunca reutilizados.
- Auditoria transacional sem segredos e sem endpoint de mutação.
- Cliente httpx centralizado com HTTPS validado, token apenas em memória, conexões reutilizadas, timeouts, sem retry automático, `Idempotency-Key` e rede fora da thread do Tk.
- UI v2 de login/conta/usuários preservando identidade Gaúcha/CustomTkinter, com indicador de conexão, troca obrigatória, logout e placeholders explícitos sem banco local.
- HTTPS de desenvolvimento com CA e certificado confiáveis, validação de hostname, erros TLS/timeout/indisponibilidade/sessão expirada testados.
- 149 casos de referência preservados e 77 adicionais na suíte Linux.

### Não atendidos nesta etapa / fora do escopo do ambiente de desenvolvimento

- **Docker Compose e Caddy** não foram criados nem executados: o ambiente de desenvolvimento tem restrição explícita de não usar Docker/Caddy; o backend roda localmente em loopback com TLS de teste. A publicação em `10.1.10.6:8445` e o arquivo Compose permanecem para a etapa de infraestrutura/implantação.
- **Implantação no servidor Ubuntu `/opt/controle-de-atestados/`** não realizada; código permanece no diretório do projeto em `develop/v2`.
- **Backup/restauração automatizados no servidor, monitoração e firewall** não fazem parte da Entrega 1 nem foram executados.
- **Módulos das Entregas 2–7** (cadastros, funcionários, atestados, CATs, anexos, Visão Geral, relatórios, backup pela UI) não migrados; na v2 aparecem explicitamente indisponíveis.
- **Homologação Windows e uso de dados reais** não realizados; somente dados fictícios, conforme `HOMOLOGACAO.md`.
