# Entrega 3 — Atestados, CATs e anexos na arquitetura multiusuário

Situação: **encerrada: homologação manual em Linux aprovada pelo responsável em 29/12/2026**, junto com a [Entrega 3.1](ENTREGA3_1.md#17-encerramento-e-aprovação), e versionada com ela em `develop/v2`. Sem homologação Windows nem autorização para produção ou dados reais. Os números de testes e o schema 12 abaixo são os da implementação inicial; os finais estão na 3.1. Base: `develop/v2`, checkpoint `f5514da1734cdd9bb9a2717724ab28f7304fd000` (326 testes). Referência estável: `v1.1.0`, não alterada.

## 1. O que foi entregue

- API `/api/v1/atestados` e `/api/v1/cats`, com anexos centralizados, concorrência por versão, idempotência persistente e auditoria de leituras sensíveis.
- Telas **Atestados** e **Controle de CAT** usando somente a API, no padrão visual aprovado.
- Recuperação de rascunhos após expiração da sessão, também nos cadastros da Entrega 2.
- Schema 12 (migração do 11 transacional e preservando dados).

## 2. Matriz de equivalência com a v1.1.0

| Recurso da versão estável | Situação | Observação |
|---|---|---|
| Lista de atestados (12 colunas) e de CATs (8 colunas) | Adaptada | Dados vêm da API, sem observações |
| Filtros Unidade, Cargo, Tipo, Motivo (atestado) e Situação | Adaptada | Aplicados em memória; a API também os oferece em `POST .../pesquisa` |
| Busca por texto, incluindo CPF e descrição de CID | Adaptada | CPF nunca vai na URL |
| Busca e lista de funcionários no formulário; funcionário fixo na edição | Adaptada | Inativos continuam permitidos |
| Tipo, Motivo, “Gera afastamento”, Calcular por, “/” para data, minutos, prévia | Reutilizada | Regras puras em `app/services/afastamento.py`, validadas de novo no servidor |
| Seleção de vários CIDs | Reimplementada | Dicionário do servidor com cesta de selecionados; cadastro manual mantido |
| Médico e “Cadastrar médico” com homônimos | Reimplementada | Cadastro rápido com nome (ativo), como na estável |
| Observações em maiúsculas sem acentos | Reutilizada | |
| Período sobreposto: avisar e permitir registrar | Adaptada | 409 `periodo_sobreposto` + reenvio confirmado |
| Salvar, Novo/limpar, Salvar e anexar | Adaptada | “Limpar progresso” |
| Excluir atestado (bloqueado com CAT; remove anexos e CIDs) | Adaptada | Exige versão e a lista atual de anexos |
| Histórico: unidade, cargo, médico e CID no registro | Reutilizada | Nome e CPF continuam vindo do cadastro atual |
| CAT: atestado fixo na edição; Pendente sem número/data; emissão não futura | Reutilizada | |
| CAT: exclusão | Não aplicável | A versão estável não exclui CAT |
| Anexos: adicionar vários, colar imagem, visualizar, salvar no PC, remover | Reimplementada | Pela API; 10 MiB por arquivo, sem limite total |
| Visualização de PDF | Não aplicável | A estável também não exibe PDF; salva-se a cópia |
| Visão Geral, relatórios, exportações e backup pela interface | Pendente para outra entrega | Entregas 4 e 5 |

## 3. Arquitetura

```
Tela (documents_base → atestados_v2 / cats_v2 / attachments_v2)
  └─ ApiClient (HTTPS, TLS validado, pool, timeouts) em thread de trabalho
       └─ routes/records.py → records_service.py → services/atestados|cats|anexos → SQLite (WAL, FK)
```

O cliente não abre o banco e não importa serviços que o façam: `afastamento.py` e `anexo_rules.py` são módulos puros.

## 4. Contratos (`/api/v1`, todos autenticados)

| Método e caminho | Função |
|---|---|
| `GET /atestados`, `GET /cats` | Lista (sem observações) com `revisao` |
| `POST /atestados/pesquisa`, `POST /cats/pesquisa` | Busca e filtros no corpo |
| `GET /atestados/{id}`, `GET /cats/{id}` | Detalhe com observações e anexos; auditado |
| `POST /atestados`, `POST /cats` | Criação (201) |
| `PUT /atestados/{id}`, `PUT /cats/{id}` | Edição com `versao` |
| `DELETE /atestados/{id}` | Corpo `{versao, anexos:[ids]}` |
| `GET /cats/atestados-vinculaveis` | Somente identificação para escolha |
| `GET, POST /{atestados|cats}/{id}/anexos` | Listar e enviar |
| `GET /{…}/{id}/anexos/{aid}/conteudo?finalidade=visualizar|salvar` | Conteúdo, com `X-Arquivo-SHA256` |
| `DELETE /{…}/{id}/anexos/{aid}` | Remover |
| `POST /funcionarios/pesquisa` | Busca de funcionários com CPF no corpo |

Mutações exigem `Idempotency-Key` e devolvem só identificador e versão. Envio de anexo: corpo binário, `Content-Length`, `X-Arquivo-Nome` (base64url UTF-8) e `X-Arquivo-SHA256`.

Desvios em relação ao inventário preliminar, deliberados:
- corpo binário em vez de `multipart`, para não acrescentar dependência;
- anexos sob o registro (atestado e CAT têm tabelas e identificadores próprios);
- `GET /funcionarios?busca=` agora recusa (400) texto com aparência de número (3 ou mais dígitos).

Códigos novos: `periodo_sobreposto`, `possui_cat`, `anexos_alterados`, `numero_duplicado`, `cat_pendente_duplicada`, `anexo_duplicado`, `anexo_indisponivel`, `anexo_corrompido`, `nome_arquivo_invalido`, `formato_nao_permitido`, `conteudo_incompativel`, `arquivo_invalido`.

## 5. Banco: schema 12

`migrate_v11_to_v12`: coluna `versao` em `atestados` e `cats`, índice `idx_anexos_atestado` e gatilhos de `revisao` em `atestados`, `atestado_cids`, `cats`, `anexos` e `cat_anexos`. Também é aplicada ao restaurar backups antigos. Um banco já migrado não abre em uma versão anterior do backend: faça cópia antes de testar o retorno.

## 6. Anexos: armazenamento, integridade e recuperação

- Continuam como BLOB no SQLite (decisão já aprovada): metadados e conteúdo na mesma transação, sem arquivo órfão, e o backup existente já os inclui.
- Aceitos: PDF, JPG, JPEG e PNG, conferidos pela extensão **e** pela assinatura do conteúdo. Nomes com separadores de caminho, ocultos ou reservados do Windows são recusados; o nome é só rótulo.
- SHA-256 conferido no envio, na leitura (409 `anexo_corrompido`) e pelo cliente no download.
- Envio interrompido ou cancelado não grava nada. Sem resposta, o item fica “Resultado desconhecido” e **Reenviar** usa a mesma chave.
- Conferência no servidor, sem nomes nem conteúdo: `SST_DATABASE_PATH=… python -m app.backend.verify_attachments` (código 1 se houver inconsistência).
- Recuperação: restaurar um backup íntegro. Arquivo apenas enfileirado no cliente não sobrevive ao fechamento ou à expiração da sessão.
- Arquivos temporários no cliente: a visualização é em memória; “Salvar no PC” usa um temporário `.sst-*` na própria pasta escolhida e o troca de uma vez. Nada é aberto ou executado automaticamente.

## 7. Segurança e auditoria

Sessão revalidada dentro da transação em leituras sensíveis e mutações. Gatilhos auditam inclusões, alterações e exclusões; há eventos explícitos para `consulta_detalhe`, `anexo_visualizacao` e `anexo_download`, com o usuário identificado pelo servidor e sem copiar conteúdo. Logs registram método, rota, status e tempo. Sem novos níveis de acesso: toda conta ativa acessa os mesmos dados.

## 8. Concorrência e idempotência

Cada atestado e CAT tem `versao`. Gravação com versão antiga devolve 409 `conflito_versao`; a tela avisa, mantém o que foi digitado e só recarrega quando o usuário pede. Não há mesclagem automática. A chave de idempotência cobre o conteúdo exato, inclusive a confirmação de sobreposição.

## 9. Rascunhos e reautenticação

- Ao expirar a sessão, os formulários não salvos ficam somente em memória, sem PIN nem token.
- Voltam apenas se o **mesmo usuário** entrar; qualquer outra conta, o “Sair” e o fechamento os descartam.
- Nada é reenviado sozinho. **Retomar formulário** busca a situação atual antes; se o registro mudou, o salvamento fica bloqueado até carregar a versão atual.
- Fora do escopo: formulários de usuários/PIN, assistente de importação e fila de anexos.

## 10. Testes

Novos: `tests/test_records_api.py` e `tests/test_records_ui_v2.py` (cliques em botões, API real por HTTPS, dois clientes). Ajustes em testes anteriores, por mudanças aprovadas, sem remover casos: versão do schema 11→12; busca por CPF por `POST`; módulo “ainda indisponível” trocado de Atestados para Relatórios.

Resultado em Linux (28/12/2026): três suítes completas seguidas com 372 testes aprovados (326 anteriores + 46 novos) e um aviso de depreciação do `TestClient`; dez processos independentes com os testes de concorrência, segurança, anexos, rascunhos e interface, 85 aprovados em cada; `pip check`, autoteste e `git diff --check` sem problemas.

## 11. Validação multiusuário, visual e desempenho

`scripts/validar-entrega3.py` (Linux/X11): backend e dois clientes em processos separados, banco temporário, mouse e teclado por XTEST. O seletor de arquivos do sistema não é automatizado. Cobre cadastro, edição concorrente, anexo, CAT, exclusão recusada, queda do servidor e sessão expirada.

Capturas em 1280×720, 1366×768, 1600×900 e 1920×1080: `/hd/projetos-empresa/capturas/entrega3/` (fora do repositório, dados fictícios, sem gerenciador de janelas). Isso **não** homologa o Windows. A tabela de atestados precisa de rolagem horizontal, como na estável.

`scripts/benchmark-atestados.py`, 2.000 atestados, loopback, Linux, Python 3.14.4, SQLite 3.46.1, p95 em ms, sem erros:

| Operação | 1 | 2 | 5 | 10 clientes |
|---|---|---|---|---|
| Lista de atestados | 48 | 91 | 555 | 1895 |
| Pesquisa/filtro | 51 | 117 | 635 | 1921 |
| Detalhe | 4 | 7 | 29 | 94 |
| Criação (meta 500) | 5 | 8 | 63 | 86 |
| Edição (meta 500) | 10 | 19 | 121 | 71 |
| Lista de CAT | 7 | 16 | 64 | 186 |
| Envio de 10 MiB | 140 | 211 | 428 | 902 |
| Download de 10 MiB | 109 | 179 | 360 | 968 |

As metas documentadas são preliminares; não há meta para a lista de atestados. Com 10 clientes pedindo a lista sem pausa ela chega a ~1,9 s: paginação fica para a Entrega 6.

## 12. Limitações e riscos residuais

- Sem homologação em Windows nem em escalas de 125% e 150%.
- A lista é carregada inteira e recarregada quando a revisão muda.
- Anexos ficam no banco sem criptografia própria; o banco cresce com eles.
- Certificados de desenvolvimento vencem em 20/01/2027.
- Quem tem conta ativa vê todos os dados clínicos (decisão vigente).

## 13. Como iniciar

```bash
.venv/bin/python -m app.backend.server --certfile certificados-dev/server.pem --keyfile certificados-dev/server.key
```

```bash
SST_SERVER_URL=https://127.0.0.1:8002 SST_CA_BUNDLE=certificados-dev/ca.pem .venv/bin/python main.py
```

## 14. Roteiro de homologação manual (somente dados fictícios)

Homologação aprovada em 29/12/2026, já com o formulário da Entrega 3.1. Mantido como referência de regressão.

Faça uma cópia do banco de homologação antes (a primeira execução o migra para o schema 12). Use duas contas e duas janelas.

1. Criar atestado com CID, médico e observação; conferir lista, filtros e busca.
2. Tentar período sobreposto: **Revisar** não grava; confirmar grava um só.
3. Abrir o mesmo atestado nas duas janelas, salvar em uma e depois na outra: conflito, texto mantido.
4. **Salvar e anexar**: PDF, imagem, colar imagem, visualizar, salvar no PC, remover. Recusar arquivo de outro tipo e maior que 10 MiB.
5. Criar CAT pendente, emitir com número e data, anexar; tentar excluir o atestado com CAT.
6. Parar o servidor, salvar, religar e salvar de novo: um único registro.
7. Deixar a sessão expirar com formulário preenchido; entrar com a mesma conta e retomar. Repetir entrando com outra conta: nada aparece.
8. Sair com formulário não salvo: deve pedir confirmação.
9. Conferir que renomear unidade ou cargo não altera atestados antigos.

## Revisão pela Entrega 3.1

A Entrega 3 foi aprovada funcionalmente pelo responsável, com pedidos de usabilidade tratados na [Entrega 3.1](ENTREGA3_1.md). Ela substitui os botões **Salvar e anexar** e **Anexos** (§2 e §14, passo 4) pelo formulário integrado e leva o schema a 13. As duas foram aprovadas em 29/12/2026 e versionadas juntas.
