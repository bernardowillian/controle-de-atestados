# Entrega 2 — Cadastros e importação de funcionários

## 1. Situação

**Encerrada: homologação manual aprovada pelo responsável em 28/12/2026**, junto com a [Entrega 2.1](ENTREGA2_1.md), que complementa esta entrega (interface, correções de auditoria, botão **Salvar** e política de PIN). Windows, rede corporativa e uso de dados reais continuam sem aprovação.

- Branch `develop/v2`, a partir de `5c4f2b8` (Entrega 1, schema v10, 226 testes). Schema v11.
- Versionada em conjunto com a Entrega 2.1, sem tag, release ou instalador.
- Os números das seções de resultados são os da implementação inicial. Os finais do conjunto (326 testes) estão na [Entrega 2.1](ENTREGA2_1.md#11-correções-pós-homologação-211).

## 2. Escopo

Incluído: unidades, cargos, médicos, funcionários, pesquisa do CID-10, cadastro manual de CID, carga do dicionário CID pelo servidor, importação XLS/XLSX com prévia e confirmação, telas v2 correspondentes, controle de versão por registro, revisão global e idempotência.

Fora do escopo: atestados, CATs, anexos, Visão Geral, relatórios, backup pela interface, implantação e acesso offline. Esses módulos seguem exibindo aviso de indisponibilidade.

## 3. Arquitetura efetiva

| Camada | Arquivos | Responsabilidade |
|--------|----------|------------------|
| Regras compartilhadas | `app/services/cadastros.py`, `medicos.py`, `cid.py`, `employee_import.py` | Funções `*_in(db, ...)` operam dentro da transação aberta pelo backend. As funções antigas continuam como invólucros. |
| Regras sem banco | `app/services/rules.py`, `errors.py`, `employee_sheet.py` | Normalização, CPF, erros de regra e leitura de planilha, usados também pelo cliente. |
| Backend | `app/backend/catalog_service.py`, `import_service.py`, `routes/catalogs.py`, `limits.py` | Autorização, transação única, contratos HTTP e limite de corpo. |
| Cliente | `app/client/http.py`, `intents.py` | Chamadas HTTP e chave de idempotência por intenção. |
| Interface | `app/views/catalogs_v2.py`, `cid_v2.py`, `employee_import_v2.py` | Mesmo layout das telas estáveis, sem acesso ao SQLite. |

Toda mutação passa por `run_session_mutation`: `BEGIN IMMEDIATE`, revalidação da sessão e da conta, consulta de replay, aplicação da regra, auditoria, versão, revisão e registro de idempotência. Qualquer erro reverte tudo.

## 4. Contratos (`/api/v1/`)

Todos exigem sessão válida. Com troca de PIN pendente, respondem `403 troca_pin_obrigatoria`. Todas as mutações exigem o cabeçalho `Idempotency-Key`. Campos desconhecidos são recusados, inclusive qualquer tentativa de informar o responsável pela operação.

| Método e rota | Entrada | Resposta |
|---------------|---------|----------|
| GET `unidades`, `cargos`, `medicos` | — | `{"itens": [...], "revisao": n}` |
| POST `unidades`, `cargos` | `nome`, `ativo` | 201 `{"registro": {"id", "versao"}}` |
| PUT `unidades/{id}`, `cargos/{id}` | `nome`, `ativo`, `versao` | 200 `{"registro": {"id", "versao"}}` |
| POST `medicos` | `nome`, `ativo`, `permitir_homonimo` | 201 `registro` |
| PUT `medicos/{id}` | idem, com `versao` | 200 `registro` |
| DELETE `unidades`, `cargos`, `medicos` `/{id}` | corpo `{"versao": n}` | `{"resultado": "excluido" \| "mantido"}` |
| GET `funcionarios` | `unidade_id`, `cargo_id`, `situacao` (`ativo`/`inativo`), `busca` | `itens`, `revisao` |
| POST `funcionarios` | `nome`, `cpf`, `matricula`, `unidade_id`, `cargo_id`, `ativo` | 201 `registro` |
| PUT `funcionarios/{id}` | idem, com `versao` | 200 `registro` |
| DELETE `funcionarios/{id}` | `{"versao": n}` | `{"resultado": "excluido"}` |
| GET `funcionarios/{id}/dependencias` | — | `{"atestados", "cats", "anexos"}` |
| GET `cid/search` | `q`, `origem` (`importado`/`manual`), `limit` (1 a 200) | `itens`, `total`, `catalogo` |
| POST `cid/manual` | `codigo`, `descricao` | 201 `{"codigo"}` |
| POST `funcionarios/import/previa` | lote ([seção 8](#8-importação)) | prévia, sem escrita |
| POST `funcionarios/import` | lote e `assinatura` | resumo |
| GET `revisao` | — | `{"revisao": n}`; não renova a inatividade da sessão |

As respostas de mutação trazem somente identificador e versão. O cliente recarrega a lista para obter os dados, e a tabela de idempotência não guarda CPF nem nome de funcionário.

### Erros

Formato: `{"erro": {"codigo", "mensagem", "detalhes"?}}`, sem SQL, caminhos ou segredos.

| Status | Códigos |
|--------|---------|
| 400 | dados inválidos, `cpf_invalido`, `referencia_invalida` |
| 401 / 403 | sessão ausente, expirada ou revogada / `troca_pin_obrigatoria` |
| 404 | registro não encontrado |
| 409 | `conflito_versao`, `cpf_duplicado`, `nome_duplicado`, `codigo_duplicado`, `medico_homonimo`, `registro_em_uso`, `registro_excluido`, `possui_dependencias`, `previa_desatualizada`, chave reutilizada com conteúdo diferente |
| 413 | `requisicao_muito_grande` (corpo acima de 2 MiB) |
| 503 | SQLite ocupado ou capacidade de idempotência esgotada |

## 5. Regras de negócio

- **Nomes** são normalizados como na versão estável. Unidades e cargos não podem repetir nome. Em unidades, nomes que só diferem por espaços ao redor de `/`, `\` ou `|` são equivalentes (Entrega 2.1); duplicados antigos são preservados.
- **CPF** é validado e único no servidor. O cliente valida antes apenas para orientar o preenchimento.
- **Referências:** unidade e cargo precisam existir e estar ativos. Um vínculo antigo já inativo ou excluído pode ser mantido na edição.
- **Inativar unidade ou cargo** é recusado enquanto houver funcionário ativo vinculado.
- **Excluir unidade ou cargo** remove fisicamente quando não há vínculo. Com funcionário ou histórico em atestado, marca como excluído (`"mantido"`).
- **Excluir médico** remove quando não há atestado; caso contrário, marca como excluído.
- **Excluir funcionário** só é permitido sem atestados, CATs e anexos. Com histórico, a API responde `409 possui_dependencias` e o caminho é desmarcar **Ativo**.
- **Médicos** continuam identificados por nome e número interno; homônimo exige confirmação. CRM, UF e especialidade históricos são somente leitura e a edição não os altera.
- **CID:** o catálogo é local, sem consulta externa. Código manual repetido é recusado.

### Diferença em relação à v1.1.0

A tela estável excluía o funcionário em cascata, apagando atestados, CATs e anexos. A v2 **não expõe a cascata** pela API, para não destruir histórico. A função antiga permanece no código apenas para as telas locais legadas.

## 6. Controle de versão

- Unidades, cargos, médicos e funcionários têm a coluna `versao`, iniciada em 1 e incrementada a cada gravação.
- Alterar, inativar ou excluir exige a versão lida. Se divergir, a API responde `409 conflito_versao` com `detalhes.versao_atual`, sem gravação parcial e sem auditoria de sucesso.
- A tela mantém o que foi digitado e oferece **Carregar versão atual**.
- A tabela `revisao` tem um contador global, mantido por triggers nos cadastros e no catálogo CID. A tela aberta consulta `GET /revisao` no intervalo de `SST_HEALTH_INTERVAL_MS` (15 s por padrão) e recarrega a lista quando muda. A revisão serve só para atualizar telas; não substitui a versão do registro.

## 7. Idempotência

Reutiliza o mecanismo persistente da Entrega 1 (HMAC, escopo por usuário, método, rota e chave; retenção de 24 h; capacidade de 20 mil).

- A sessão é revalidada antes de qualquer replay.
- Repetir a mesma chave e o mesmo conteúdo devolve a resposta original, sem nova gravação e sem conflito de versão.
- A mesma chave com conteúdo diferente retorna 409.
- O cliente mantém a chave enquanto o resultado for desconhecido (timeout, queda de conexão, erro 5xx) e o conteúdo não mudar. Não há reenvio automático.
- As chaves não sobrevivem ao fechamento do cliente. Depois de reabrir, confira a lista antes de repetir.

## 8. Importação

1. O cliente lê a planilha localmente (XLS ou XLSX). O arquivo não é enviado.
2. O usuário informa a unidade, quando a planilha não tem essa coluna, e gera a prévia.
3. O servidor classifica cada linha: novo, já cadastrado, repetido, conflito, inválido ou pendente.
4. Para cada unidade ou cargo inexistente, o usuário escolhe **Criar** ou **Usar existente**. Nada é criado automaticamente.
5. Após a confirmação, o servidor recalcula o plano dentro da transação e compara com a `assinatura` da prévia.

**Atomicidade:** todas as linhas classificadas como novas são gravadas juntas ou nenhuma é. As demais são listadas em `nao_importadas`, com número da linha e situação. Se o plano mudou entre a prévia e a confirmação, a resposta é `409 previa_desatualizada` e nada é gravado. Se outra pessoa apenas criou uma unidade ou cargo que o lote já ia criar, o plano continua válido.

**Conflitos:** funcionário já cadastrado nunca é alterado pela importação. CPF repetido na planilha com dados diferentes exclui todas as ocorrências.

**Dois endpoints:** a prévia é somente leitura e a confirmação é idempotente. Separá-los mantém cada contrato simples e impede que uma prévia grave por engano.

**Limites:** 25 MiB por arquivo, 50 mil linhas lidas, 5 mil linhas por lote, 2 MiB por requisição, 500 decisões de cada tipo.

**Mudança em relação à v1.1.0:** a tela estável criava unidades e cargos inexistentes ao importar. Na v2 isso exige decisão explícita.

**Resposta perdida (Entrega 2.1):** em timeout, queda ou erro 5xx na confirmação, o resultado é desconhecido. Sem mudar planilha nem opções, **Importar novos** reenvia com a mesma chave por até 24 h. Depois de fechar o aplicativo, gerar nova prévia.

## 9. Auditoria e segurança

- O responsável registrado é sempre o da sessão revalidada dentro da transação.
- Os triggers registram inclusão, alteração e exclusão. Há eventos adicionais para exclusão lógica, importação, CID manual e carga do CID (`cli:importar_cid`).
- Sessão revogada antes de a transação obter o lock impede a gravação.
- Logs do backend registram método, rota, status e tempo, sem corpo nem query string.
- A prévia não devolve CPF.
- Backup e restauração migram bancos antigos até a v11. O formato criptografado não mudou.

## 10. Migração do schema (v10 → v11)

`migrate_v10_to_v11` acrescenta `versao INTEGER NOT NULL DEFAULT 1 CHECK(versao>=1)` em `unidades`, `cargos`, `medicos` e `funcionarios`, cria a tabela `revisao` e os triggers de revisão. É executada sob `BEGIN IMMEDIATE`, pode ser repetida e preserva os dados. Não há rebaixamento: um binário da Entrega 1 não abre um banco v11.

> **Atenção:** o banco padrão do servidor continua sendo `data/v2-dev/controle.db`, o da homologação da Entrega 1. Iniciar o servidor sem `SST_DATABASE_PATH` migraria esse banco para v11. Para a Entrega 2, use sempre um caminho próprio, como nos comandos abaixo. O banco da Entrega 1 não foi alterado nesta implementação.

## 11. Ambiente local

Os certificados são os mesmos da [Entrega 1](ENTREGA1.md#6-https-de-desenvolvimento). Gere-os somente se `certificados-dev/` não existir ou estiverem vencidos (os atuais valem até 20/01/2027).

Primeira conta do banco isolado:

```bash
SST_DATABASE_PATH=data-v2/entrega2/controle.db .venv/bin/python -m app.backend.cli criar-primeira-conta --nome "Operadora Teste" --login "operadora teste"
```

Dicionário CID (ZIP oficial CID10CSV do DATASUS, obtido pelo responsável; sem ele o catálogo começa vazio):

```bash
SST_DATABASE_PATH=data-v2/entrega2/controle.db .venv/bin/python -m app.backend.cli importar-cid /caminho/CID10CSV.zip
```

Servidor:

```bash
SST_DATABASE_PATH=data-v2/entrega2/controle.db SST_TLS_CERTFILE=certificados-dev/server.pem SST_TLS_KEYFILE=certificados-dev/server.key SST_PORT=8002 .venv/bin/python -m app.backend.server
```

Cliente (um terminal por janela):

```bash
SST_SERVER_URL=https://127.0.0.1:8002 SST_CA_BUNDLE=certificados-dev/ca.pem .venv/bin/python main.py
```

Planilhas fictícias:

```bash
.venv/bin/python scripts/gerar-planilhas-sinteticas.py --output data-v2/planilhas
```

## 12. Resultados

### Testes automatizados

Comando: `xvfb-run -a -s "-screen 0 1600x900x24" .venv/bin/python -m pytest -q --durations=25`.

| Verificação | Resultado |
|-------------|-----------|
| Referência antes das mudanças | 226 aprovados |
| Suíte final, execução 1 | 277 aprovados, 94,45 s |
| Suíte final, execução 2 | 277 aprovados, 93,46 s |
| Suíte final, execução 3 | 277 aprovados, 94,19 s |
| Concorrência e ciclo de vida da interface, 10 processos independentes | 31 aprovados em cada um (15 casos fora do filtro) |
| `pip check` | sem dependências quebradas |
| `main.py --self-test` | OK |

Os 277 testes são os 226 anteriores e 51 novos (23 de API, 15 de importação, 13 de interface). Há um aviso, já existente antes: depreciação do `TestClient` do Starlette com `httpx`. Nos testes anteriores mudaram somente os valores esperados do novo schema (versão 11 e campo `versao`), e a verificação estática do cliente passou a incluir os três módulos novos.

Uma execução intermediária teve uma falha (276 de 277) no teste de fechamento durante uma gravação. Ele exigia que nada fosse gravado, mas a ordem entre a gravação e o logout dependia das threads. O teste passou a reter apenas a resposta, depois de o servidor gravar, e confere que há um único registro. O caso de sessão revogada antes da gravação continua coberto em teste próprio.

### Desempenho

Comando: `xvfb-run -a -s "-screen 0 1600x900x24" .venv/bin/python scripts/benchmark-cadastros.py --ui`. Ambiente: Linux 7.0.0-48, Python 3.14.4, SQLite 3.46.1, HTTPS em loopback, 350 funcionários fictícios, servidor e clientes no mesmo processo. Nenhum erro em nenhuma medição. Valores em milissegundos.

| Operação | Mediana | p95 | Amostras | Meta |
|----------|--------:|----:|---------:|-----:|
| Listar 350 funcionários | 6,51 | 6,90 | 30 | 200 |
| Buscar por nome | 8,09 | 8,63 | 30 | 200 |
| Buscar por CPF | 8,35 | 11,01 | 30 | 200 |
| Filtrar por unidade | 5,95 | 6,72 | 30 | 200 |
| Filtrar por cargo | 6,45 | 7,26 | 30 | 200 |
| Filtrar por situação | 7,97 | 10,73 | 30 | 200 |
| Consultar revisão | 3,22 | 3,45 | 30 | — |
| Criar funcionário | 4,49 | 5,85 | 30 | 500 |
| Editar funcionário | 4,73 | 5,02 | 30 | 500 |
| Ler XLSX no cliente | 20,98 | 21,90 | 7 | — |
| Prévia de 350 linhas | 18,59 | 20,23 | 30 | — |
| Importar 350 linhas | 23,07 | 32,10 | 5 | — |
| Atualizar lista na tela | 33,01 | 57,90 | 30 | — |
| Primeira abertura do formulário | 59,94 | — | 1 | — |
| Abrir formulário em cache | 9,10 | 10,36 | 30 | 250 |

Concorrência (listagem e criação):

| Clientes | Listar mediana / p95 | Criar mediana / p95 | Amostras |
|---------:|---------------------:|--------------------:|---------:|
| 2 | 15,82 / 18,31 | 7,86 / 9,48 | 20 |
| 5 | 58,47 / 78,05 | 10,82 / 23,24 | 50 |
| 10 | 259,86 / 310,94 | 35,59 / 77,60 | 100 |

Com 10 clientes simultâneos a listagem ficou **acima da meta de 200 ms**. Clientes e servidor disputavam o mesmo processo, o que tende a piorar o número; isso não foi medido em processos separados.

### Critérios de aceitação

| Critério | Situação | Evidência |
|----------|----------|-----------|
| CRUD de unidades, cargos, médicos e funcionários pela API | Atendido | `tests/test_catalog_api.py` |
| CPF, campos obrigatórios, referências e dependências no servidor | Atendido | idem |
| Versão por registro com 409 | Atendido | idem, `tests/test_catalog_ui_v2.py` |
| Idempotência, inclusive resposta perdida | Atendido | idem |
| Importação XLS/XLSX com prévia e confirmação | Atendido | `tests/test_import_api.py` |
| Telas v2 sem acesso direto ao SQLite | Atendido | `tests/test_catalog_ui_v2.py`, `tests/test_client_http.py` |
| Atualização entre dois clientes | Atendido | teste automatizado e homologação manual |
| Migração v10 → v11 preservando dados | Atendido | `tests/test_catalog_api.py`, `tests/test_backend_database.py` |
| Metas de desempenho | Atendidas, exceto listagem com 10 clientes | tabelas acima |
| Compatibilidade Windows | **Não homologada** | apenas verificação estática |
| Homologação manual | Aprovada pelo responsável em 28/12/2026 | seção 13 |

### Riscos residuais

1. `busca` aceita CPF na query string. O cliente v2 não a usa (filtra localmente) e o backend não registra a query, mas um proxy como o Caddy registraria. Revisar antes da implantação.
2. Listagens sem paginação, adequadas ao volume de cerca de 335 funcionários.
3. Windows não homologado. Verificação feita: sintaxe para Python 3.12, ausência de APIs exclusivas de POSIX em `app/` e exclusões do script de build. Nenhum executável foi gerado.
4. Metadados do instalador ainda são 1.1.0.
5. Depois de 24 h não há garantia de deduplicação de um reenvio.

## 13. Roteiro de homologação manual

Homologação aprovada pelo responsável em 28/12/2026. Mantido como referência de regressão.

Usar somente dados fictícios e o banco `data-v2/entrega2/`. Preparar o ambiente conforme a seção 11, com duas janelas do cliente (A e B). Marcar cada item como aprovado ou reprovado.

1. **Cadastros:** em A, criar duas unidades e dois cargos. Editar um nome. Tentar repetir um nome: deve ser recusado.
2. **Atualização entre clientes:** com a mesma lista aberta em B, aguardar até 20 s: os itens aparecem. **Atualizar lista** antecipa.
3. **Funcionários:** criar um com CPF válido. Tentar CPF inválido, CPF repetido e campo obrigatório vazio.
4. **Busca e filtros:** pesquisar por nome e CPF; filtrar por unidade, cargo e situação.
5. **Conflito:** abrir o mesmo funcionário em A e B. Salvar em A e depois em B: B recebe o aviso, mantém o digitado e oferece **Carregar versão atual**.
6. **Inativação e exclusão:** tentar inativar uma unidade com funcionário ativo (recusado). Excluir um funcionário sem histórico. Inativar outro. Excluir uma unidade vinculada: passa a **Excluído**.
7. **Médicos e CID:** criar um médico e um homônimo (pede confirmação). Em **Dicionário CID**, pesquisar por código e descrição e cadastrar um código manual; tentar repeti-lo.
8. **Importação limpa:** importar `funcionarios-ficticios.xlsx` em banco sem esses nomes. Resolver as pendências, conferir a contagem, cancelar na confirmação (nada muda), confirmar e conferir o total. Repetir com o `.xls`: todos aparecem como já cadastrados.
9. **Importação com problemas:** usar `pendencias-ficticias.xlsx` e conferir inválidos, repetidos, conflitos e a grafia errada de unidade. Usar **Usar existente** para corrigi-la.
10. **Prévia desatualizada:** gerar a prévia em A, alterar em B um cadastro que afete o lote e confirmar em A: nada é gravado.
11. **Queda de conexão:** parar o servidor com um formulário preenchido e salvar. Os campos permanecem. Religar, salvar de novo e conferir que não houve duplicação.
12. **Revogação:** desativar ou redefinir o PIN da conta de B a partir de A. A próxima operação de B volta ao login.
13. **Fechamento:** fechar a janela durante uma importação (o diálogo não fecha enquanto grava) e durante um carregamento.
14. **Auditoria:** consultar `GET /api/v1/auditoria` e conferir o responsável, sem CPF nem PIN.
15. **Módulos futuros:** Atestados, CAT, Relatórios, Visão Geral e Backup continuam indisponíveis.

Registrar data, responsável e resultado. Só depois disso a entrega pode ser considerada homologada.
