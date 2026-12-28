# Entrega 2.1 — Consolidação técnica, interface e experiência do usuário

## 1. Situação

Etapa complementar entre as Entregas 2 e 3. Não altera o plano de sete entregas.

**Encerrada: homologação manual aprovada pelo responsável em 28/12/2026**, incluindo as correções finais da [seção 11](#11-correções-pós-homologação-211). Versionada em `develop/v2` junto com a Entrega 2, sobre `5c4f2b8`. Schema v11, sem mudança nesta etapa. Sem tag, release ou instalador.

Não há homologação Windows, implantação corporativa nem aprovação para uso de dados reais.

### Quem confirmou o quê

| Origem | Resultado |
|--------|-----------|
| Testes automatizados | 326 aprovados em três suítes completas consecutivas; 1.050 verificações direcionadas (105 casos em 10 processos independentes) |
| Validação pelo agente de desenvolvimento | Operação funcional com servidor e cliente em processos separados; inspeção visual em 1280×720, 1366×768, 1600×900 e 1920×1080 no Linux (o modal de PIN, acrescentado depois, só a 1366×768) |
| Homologação pelo responsável | Primeiro a identidade visual e a interface; depois as correções do botão **Salvar** e da política de PIN |

- Antes das alterações da 2.1 e antes das correções finais foram feitas cópias verificadas do código-fonte em `/hd/projetos-empresa/backups/controle-de-atestados/`, fora do repositório, sem bancos nem certificados.

## 2. Matriz das 15 melhorias

| # | Melhoria | Situação | Onde | Evidência |
|---|----------|----------|------|-----------|
| 1 | Formulários: alterado, rascunho e resultado desconhecido | Implementada e validada. Recuperação após expiração da sessão **pendente** (Entrega 3) | `catalogs_v2.py`, `intents.py` | `test_ux_v21.py`, `test_catalog_ui_v2.py` |
| 2 | Continuar ou encerrar após salvar | Implementada e validada | `catalogs_v2.py`, `users_v2.py` | `test_ux_v21.py` |
| 3 | Política de confirmação por PIN | Revisada após a homologação ([seção 6](#6-política-de-confirmação-por-pin)) | `user_service.py`, `dialogs.py`, `users_v2.py` | `test_pin_policy.py`, `test_v2_security.py` |
| 4 | Tela de usuários com modais | Implementada e validada | `users_v2.py` | `test_client_ui_v2.py` |
| 5 | Menu lateral recolhível integrado | Implementada e validada | `sidebar.py` | `test_ux_v21.py` |
| 6 | Barra superior enxuta, **Sair** vermelho | Implementada e validada | `main_window.py` | `test_ux_v21.py`, capturas |
| 7 | Paleta semântica centralizada | Implementada e validada | `theme.py`, `ui.py` | capturas |
| 8 | Diálogos padronizados | Implementada e validada | `dialogs.py` | `test_ux_v21.py` |
| 9 | Tabelas: cabeçalho, seleção, estado | Implementada e validada | `ui.py` (`SmartTable`) | capturas |
| 10 | Linhas alternadas e estado vazio | Implementada e validada | idem | `test_ux_v21.py` |
| 11 | Largura de colunas e rolagem | Implementada e validada; na importação a coluna **Motivo** ainda exige rolagem | idem | capturas |
| 12 | Modais dimensionados pelo conteúdo | Implementada e validada | `ui.py` (`FormModal`) | `test_ux_v21.py` |
| 13 | Mensagens em português por situação | Implementada e validada | telas v2, `rules.py` | testes de interface e importação |
| 14 | Resoluções e tela cheia | Homologada no Linux (1280×720 a 1920×1080 também em Xvfb); **Windows não verificado** | — | [seção 8](#8-resultados) |
| 15 | Ícones locais consistentes | Implementada e validada em Linux | `icons.py` | capturas |

## 3. Correções da auditoria

| Item | Correção |
|------|----------|
| `MATRIZ / COZINHA` e `MATRIZ/COZINHA` | `rules.unit_key` ignora espaços ao redor de `/`, `\` e `|`. Criar ou renomear para um nome equivalente é recusado (`nome_duplicado`). A importação reconhece a unidade existente. |
| Duplicados que já existiam | Nada é unificado nem excluído. A tela de Unidades destaca os equivalentes, e a importação recusa a escolha ambígua. |
| Mensagens de linha inválida | Todos os problemas da linha são informados, com o nome do campo. CPF distingue dígitos iguais de dígito verificador errado. |
| Falha após confirmar a importação | Mensagem e diálogo **Resultado desconhecido**, inclusive para erro 5xx, com a orientação de reenvio. |
| Documentação divergente | Atualizados os contratos de contas, a idempotência, as regras de unidade, o reenvio e o aviso sobre o inventário preliminar da API. |
| Certificados de desenvolvimento | Verificados e **não renovados**: cadeia válida, nomes `localhost`, `127.0.0.1` e `::1`, **vencem em 20/01/2027**. A validação TLS segue ativa. |

**Resolver duplicados antigos com segurança:** transferir os funcionários para a unidade que será mantida (editando cada um) e depois inativar ou renomear a outra. Vínculos históricos de atestados não são reescritos.

## 4. Formulários e rascunhos

| Estado | Comportamento |
|--------|---------------|
| Vazio ou aberto sem alteração | Fecha sem aviso. |
| Alterado | Fechar ou trocar de registro guarda o rascunho; **Retomar formulário (n)** o recupera. |
| Salvo | Só após a confirmação do servidor. |
| Resultado desconhecido | O rascunho fica pendente. Alterar um cadastro novo e reenviar pede confirmação, porque o envio anterior pode ter sido gravado. |

- Rascunhos ficam **somente em memória**, separados por usuário, sessão, módulo e registro. Nada é gravado em disco e não há sincronização offline.
- Há confirmação apenas quando algo será realmente descartado: **Limpar progresso**, **Sair**, fechar o aplicativo ou cancelar um modal de usuário alterado.
- Expiração ou revogação da sessão descarta os rascunhos. Ver [melhorias pendentes](MELHORIAS_PENDENTES.md).

Depois de salvar um cadastro novo: **Continuar cadastrando** (formulário em branco, nova intenção) ou **Encerrar cadastros**. Depois de editar: **Continuar editando** (dados e versão do servidor) ou **Concluir edição**.

## 5. Usuários

A tela mostra título, descrição, **Novo usuário**, **Editar selecionado**, **Atualizar lista**, pesquisa por nome ou login e a tabela. Clicar numa linha abre a edição. O identificador interno não aparece.

- **Novo:** nome, login, PIN inicial e confirmação. A conta nasce ativa. Ao salvar, o modal **Confirmar operação** pede o PIN do responsável.
- **Editar:** nome, login, situação e **Redefinir PIN**. Mudar login ou situação pede o PIN do responsável; mudar só o nome, não. Na própria conta, o botão abre a troca do próprio PIN.
- A troca obrigatória de PIN continua acessível e bloqueia o restante do sistema.

## 6. Política de confirmação por PIN

Política definitiva, aprovada em 28/12/2026. Substitui a primeira versão da 2.1, que só confirmava a redefinição.

| Operação | PIN atual do responsável |
|----------|--------------------------|
| Consultar usuários e registros; cadastros e operações do dia a dia | Não |
| Editar somente o nome de um usuário | Não |
| Criar usuário | Sim |
| Alterar login, ativar ou desativar | Sim |
| Nome junto com login ou situação | Sim, para a operação inteira |
| Redefinir PIN de outra conta | Sim |
| Alterar o próprio PIN | Sim (PIN atual) |

- O **servidor** decide o que mudou, comparando com o registro gravado, dentro da mesma transação. O cliente não informa se a confirmação é necessária.
- Sem o PIN: `403 confirmacao_obrigatoria` na edição; `400` onde o campo é obrigatório no contrato. PIN errado: `401 confirmacao_invalida`, sem derrubar a sessão.
- Reenvio com a mesma chave exige o mesmo pedido, inclusive o PIN, e a autorização é refeita antes do replay.
- O PIN vai só na requisição. O modal apaga o campo ao fechar; nada entra em rascunho, log ou arquivo.

**Brecha eliminada:** numa sessão aberta, já não é possível criar uma conta com PIN conhecido, trocar logins nem desativar contas sem o PIN de quem está logado.

### Contrato

`POST /users` e `DELETE /users/{id}` voltam a exigir `confirmacao_pin`, como na Entrega 1. `PUT /users/{id}` passa a aceitá-lo como opcional e o exige quando login ou situação mudam. A importação ganhou o campo opcional `erro_leitura` por linha. Cliente e servidor precisam ser atualizados juntos.

## 7. Arquitetura

Sem arquitetura paralela. O cliente continua sem acesso ao SQLite, usa apenas a API por HTTPS validado e faz rede fora da thread do Tk.

| Arquivo novo | Responsabilidade |
|--------------|------------------|
| `app/views/ui.py` | `ActionButton`, `Tooltip`, `SmartTable`, `FormModal`, estilos ttk |
| `app/views/dialogs.py` | Diálogos modais padronizados |
| `app/views/sidebar.py` | Menu lateral |
| `app/views/icons.py` | Ícones vetoriais próprios, desenhados com Pillow |

No backend, operações de conta com PIN usam `run_authorized_mutation`; a edição só de nome usa `run_session_mutation` (parâmetro `require_key=False`, para manter o contrato de contas sem chave). Os cadastros continuam exigindo `Idempotency-Key`. O padrão visual está em [PADRAO_VISUAL.md](PADRAO_VISUAL.md).

## 8. Resultados

Resultados da primeira versão da 2.1. Os do código final estão na [seção 11](#11-correções-pós-homologação-211).

Comando: `xvfb-run -a -s "-screen 0 1600x900x24" .venv/bin/python -m pytest -q --durations=25`.

| Verificação | Resultado |
|-------------|-----------|
| Referência antes das mudanças | 277 aprovados |
| Suíte final, execução 1 | 303 aprovados, 109,40 s |
| Suíte final, execução 2 | 303 aprovados, 107,72 s |
| Suíte final, execução 3 | 303 aprovados, 108,85 s |
| Concorrência, autenticação e ciclo de vida da interface, 10 processos independentes | 71 aprovados em cada um (53 casos fora do filtro) |
| `pip check` | sem dependências quebradas |
| `main.py --self-test` | OK |
| Sintaxe para Python 3.12 (143 arquivos) | OK |
| Bancos de desenvolvimento e homologação | inalterados (SHA-256 antes e depois) |

São 26 testes a mais que os 277: 17 de interface (`test_ux_v21.py`), 4 de importação e 5 casos novos de revogação de sessão. Há um aviso, já existente: depreciação do `TestClient` do Starlette com `httpx`.

**Testes alterados pela regra aprovada**, sem reduzir a cobertura: o bloqueio por tentativas passou a ser exercitado pela redefinição de PIN; o contrato antigo com `confirmacao_pin` agora é recusado; a revogação antes da transação é testada tanto pelo caminho com PIN quanto pelo caminho só com sessão; chamadas do cliente seguem as novas assinaturas.

### Capturas

Em [`capturas_entrega2_1/`](capturas_entrega2_1/), a 1366×768, com dados fictícios. Foram também geradas e inspecionadas as mesmas telas a 1280×720, 1600×900 e 1920×1080. O Xvfb não tem gerenciador de janelas: os modais aparecem sem barra de título, e a maximização não foi exercitada.

A inspeção encontrou e levou à correção de: última coluna das tabelas cortada, títulos de coluna truncados, contorno preto nos modais com foco, campos de login sem rótulo quando focados e motivo da importação ilegível sem rolagem.

## 9. Limitações e riscos residuais

1. Quem usar uma sessão aberta ainda consegue alterar nomes e cadastros em nome de quem está logado. Bloquear o computador ao se afastar.
2. Rascunhos se perdem quando a sessão expira, é revogada ou o aplicativo fecha.
3. Windows não homologado: apenas verificação estática. Ícones, tema `clam`, fontes e escala de 125% ou 150% precisam ser vistos em um Windows real.
4. Maximização e restauração de janela não são cobertas pelos testes automatizados (o Xvfb não tem gerenciador de janelas).
5. Em janelas próximas de 1024 px de largura, tabelas podem exigir rolagem horizontal.
6. Os certificados de desenvolvimento vencem em 20/01/2027.
7. Permanecem os riscos da [Entrega 2](ENTREGA2.md#riscos-residuais), inclusive listagem acima da meta com 10 clientes.

## 10. Roteiro de homologação manual

Roteiro aprovado pelo responsável em 28/12/2026. Mantido como referência de regressão.

Somente dados fictícios, banco `data-v2/entrega2/`, duas janelas (A e B). Comandos na [Entrega 2, seção 11](ENTREGA2.md#11-ambiente-local); reiniciar o servidor para carregar o código novo.

1. **Menu:** recolher e expandir pelo botão do menu; conferir dicas no menu compacto; navegar nos dois estados com um formulário preenchido.
2. **Barra superior:** indicador de conexão, nome, **Tela cheia** (e F11), **Sair** vermelho.
3. **Sem aviso indevido:** abrir um cadastro, não alterar e fechar.
4. **Rascunho:** alterar, voltar à lista, abrir outro registro, **Retomar formulário**. Conferir que nada se misturou.
5. **Descarte:** **Limpar progresso** pede confirmação; Esc na confirmação não descarta.
6. **Após salvar:** testar os dois botões ao criar e ao editar.
7. **Usuários:** criar, pesquisar e editar; o PIN é pedido conforme a [seção 6](#6-política-de-confirmação-por-pin).
8. **PIN:** redefinir o PIN da conta de B (pede o seu PIN); B volta ao login e troca o PIN. Alterar o próprio PIN.
9. **Unidades:** criar `Matriz / Cozinha` e tentar `Matriz/Cozinha`: recusado.
10. **Importação:** conferir motivo da linha selecionada e as pendências.
11. **Queda de conexão:** parar o servidor e salvar; o digitado permanece e a mensagem informa a situação. Religar e salvar sem duplicar.
12. **Resoluções:** maximizar, restaurar, redimensionar e, no Windows, testar a escala configurada.
13. **Sair com rascunho:** pede confirmação; o usuário seguinte não vê rascunhos.

## 11. Correções pós-homologação (2.1.1)

### Botão Salvar desabilitado

**Relato:** em Médicos, **Salvar** ficava cinza mesmo com alterações; excluir um registro o liberava, até o salvamento seguinte.

**Reprodução** no código homologado: novo formulário habilitado; após o primeiro salvamento, desabilitado; editar e retomar o rascunho não reabilitava; após uma exclusão, habilitado; após salvar de novo, desabilitado.

**Causa raiz:** `save()` desabilitava o botão (`_set_busy(True)`) e só depois chamava `loading()`, que memorizava "desabilitado" como estado anterior. Ao terminar, `_set_busy(False)` habilitava e `loading(None)` restaurava o estado memorizado, desfazendo a habilitação. A exclusão não usa `loading()`, por isso "consertava". O mesmo padrão existia nos modais de usuário. Rascunho, idempotência e validação não participavam do defeito.

**Por que os testes não pegaram:** chamavam `save()` direto, sem clicar no botão.

**Correção, no componente compartilhado** (`ActionButton`): texto e estado pedidos durante o carregamento passam a valer quando ele termina.

**Regra de habilitação**, agora explícita em médicos, funcionários, unidades, cargos, usuários e CID manual:

| Situação | Salvar |
|----------|--------|
| Novo cadastro preenchido corretamente, edição ou rascunho com alterações válidas | Habilitado |
| Após resposta perdida | Habilitado, para o reenvio com a mesma intenção |
| Obrigatório vazio ou inválido (o motivo aparece abaixo do formulário) | Desabilitado |
| Edição sem alterações, gravação em andamento | Desabilitado |
| Registro alterado por outra pessoa | Desabilitado até **Carregar versão atual** |

Também corrigido: se a lista não recarregasse após salvar, o formulário podia voltar aos valores antigos.

**Módulos:** médicos, funcionários, unidades e cargos (`catalogs_v2.py`), usuários (`users_v2.py`) e CID (`cid_v2.py`).

### Testes acrescentados

- `test_save_button.py`: clica no botão. Sete médicos seguidos, edições sucessivas, rascunho retomado, exclusão seguida de edição, os quatro cadastros, rascunhos em módulos diferentes, validação, falha de conexão, resposta perdida sem duplicar, conflito de versão, cliques repetidos, componente, modais de usuário e de PIN, CID.
- `test_pin_policy.py`: criação sem, com PIN errado e certo; só o nome; login, situação e combinações; desativação, redefinição e troca do próprio PIN; a brecha anterior; reenvio; revogação na edição só de nome; sessão revogada durante a confirmação; concorrência com a última conta ativa e auditoria.
- `test_backend_users.py`, `test_backend_auth.py` e `test_v2_security.py` voltaram às versões do checkpoint, com a cobertura original da confirmação.

### Validação funcional em display virtual

Servidor real em outro processo, banco temporário, dados fictícios, mouse e teclado gerados no X11: sete médicos salvos pelo clique, rascunho retomado e salvo, edições sucessivas, exclusão, novos salvamentos sem outra exclusão, cancelamento do modal de PIN, PIN incorreto e criação confirmada. Nenhum erro no servidor. Capturas [do rascunho](capturas_entrega2_1/18_salvar_rascunho_retomado.png) e [do modal de PIN](capturas_entrega2_1/19_confirmar_pin.png).

### Resultados do código final

| Verificação | Resultado |
|-------------|-----------|
| Três suítes completas consecutivas | 326 aprovados em cada (133,09 s, 132,92 s e 136,05 s) |
| Formulários, autenticação, concorrência e ciclo de vida, 10 processos independentes | 105 aprovados em cada |
| `pip check` | sem dependências quebradas |
| `main.py --self-test <arquivo>` | OK |
| Sintaxe para Python 3.12 (145 arquivos) | OK |

São 23 testes a mais que os 303: 16 do botão Salvar e do modal, e 7 casos de política de PIN, além dos 5 de revogação de sessão no caminho sem PIN, que saíram de `test_v2_security.py` e passaram para `test_pin_policy.py`. Permanece o aviso de depreciação do `TestClient` do Starlette.

## 12. Roteiro das duas correções

Aprovado pelo responsável em 28/12/2026. Dados fictícios; reiniciar servidor e cliente.

1. **Médicos:** cadastrar dois, com **Continuar cadastrando**.
2. Editar um: **Salvar** cinza; alterar o nome: verde. Salvar, **Continuar editando**, alterar e salvar de novo.
3. Alterar sem salvar, **Voltar à lista**, abrir **Novo médico**, voltar, **Retomar formulário** e salvar.
4. Excluir um registro, editar outro e salvar duas vezes.
5. Repetir os passos 2 e 3 em Unidades, Cargos e Funcionários.
6. **Usuários:** criar (pede seu PIN; testar cancelar e PIN errado).
7. Editar só o nome (não pede). Alterar o login, desativar e reativar (pede).
8. Redefinir o PIN de outra conta e alterar o próprio.
