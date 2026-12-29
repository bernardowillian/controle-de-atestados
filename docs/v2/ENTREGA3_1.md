# Entrega 3.1 — Refinamento operacional e personalização de tabelas

Situação: **Encerrada: homologação manual em Linux aprovada integralmente pelo responsável em 29/12/2026**, junto com a Entrega 3. Versionada em `develop/v2` sobre `f5514da1734cdd9bb9a2717724ab28f7304fd000`. Não há homologação Windows, implantação em produção nem autorização para dados reais. Registro da aprovação: [§17](#17-encerramento-e-aprovação).

## 1. Origem

A Entrega 3 foi aprovada funcionalmente, com pedidos de usabilidade. O responsável aprovou 16 itens (UX31-01 a UX31-16) e, em adendo, a ativação **parcial** de Configurações, somente com a seção CID-10.

A melhoria da **importação da planilha de funcionários foi adiada a pedido do responsável** e não faz parte desta entrega.

## 2. Matriz dos 16 itens

| Item | Descrição | Situação |
|---|---|---|
| UX31-01 | Importação do catálogo CID-10 oficial | Implementado e testado |
| UX31-02 | Anexos opcionais integrados ao formulário | Implementado e testado |
| UX31-03 | Retirada de "Salvar e anexar" e "Anexos" | Implementado e testado |
| UX31-04 | Modal de seleção de funcionário | Implementado e testado |
| UX31-05 | Reorganização visual do formulário | Implementado e testado |
| UX31-06 | Modal de seleção de atestado na CAT | Implementado e testado |
| UX31-07 | Observação automática na CAT | Implementado e testado |
| UX31-08 | Observação complementar da CAT no atestado | Implementado e testado |
| UX31-09 | Compartilhamento de anexos atestado ↔ CAT | Implementado e testado |
| UX31-10 | Mostrar/ocultar colunas | Implementado e testado |
| UX31-11 | Mover e redimensionar colunas | Implementado e testado |
| UX31-12 | Personalização independente por sessão | Implementado e testado |
| UX31-13 | Redefinir colunas | Implementado e testado |
| UX31-14 | Coluna de situação da CAT | Implementado e testado |
| UX31-15 | Filtro por situação da CAT | Implementado e testado |
| UX31-16 | Padronização e limpeza visual | Implementado; conferido em capturas |

"Testado" significa teste automatizado aprovado em Linux. Não significa homologação.

## 3. Catálogo CID-10

**Arquivo localizado:** `/hd/projetos-empresa/materiais/cid10-controle-de-atestados/CID10CSV.zip` (fora do repositório).

| Dado | Valor |
|---|---|
| SHA-256 | `f0ac9693307afb03eb9ea2e006fd3132685d6bc92779d2b4419f296941e62b41` |
| Conteúdo | `CID-10-CATEGORIAS.CSV` e `CID-10-SUBCATEGORIAS.CSV`, ISO-8859-1, separador `;` |
| Linhas / códigos válidos / repetidos / inválidas | 14.496 / 14.233 / 263 / 0 |
| Versão | Nomes e colunas do DATASUS CID-10 **V2008** |
| Data do arquivo | 14/12/2026, mesmo dia do commit `098770b`, que criou o dicionário |

**Procedência, com ressalva:** o ZIP foi montado localmente (metadados de Linux), portanto **não é o download original**, e a URL exata de onde as tabelas vieram **não foi confirmada**. O código e o README citam `https://www2.datasus.gov.br/cid10/V2008/downloads/CID10CSV.zip` e, como alternativa, `https://www.wandersonepidemiologista.com/en/cid10`. O arquivo foi reutilizado como está; nada foi baixado. Antes de uso real, recomenda-se baixar do DATASUS e comparar pela prévia.

**Autorização:** a importação pela tela vem **desligada**. A administração técnica liga com `SST_CID_IMPORT_ENABLED=1` no servidor. Não há novo perfil: com a chave ligada, qualquer conta ativa pode importar, e o autor fica na auditoria. A linha de comando (`python -m app.backend.cli importar-cid`) continua disponível.

**Procedimento pela tela:** Configurações → CID-10 → Selecionar arquivo → informar fonte e versão (opcionais) → Gerar prévia (não grava) → Importar → confirmar.

**Regras:**
- códigos cadastrados manualmente nunca são sobrescritos;
- códigos ausentes do arquivo não são apagados;
- descrições divergentes de códigos importados são atualizadas; os atestados já gravados guardam a descrição da época;
- tabela com menos de 10.000 códigos é recusada;
- se o catálogo ou o arquivo mudar entre a prévia e a confirmação, é preciso gerar a prévia de novo;
- a gravação é uma única transação; a confirmação é idempotente.

**Limite pela tela:** o ZIP segue em base64 dentro do limite geral de 2 MiB por requisição, o que dá cerca de **1,4 MiB** de arquivo (o atual tem 278 KiB). Acima disso, usar a linha de comando.

## 4. Formulário de atestado e anexos

- Seções agrupadas em duas colunas: identificação e afastamento à esquerda; CID, médico, observações e documentos à direita. Prioridade para 1366×768.
- Documentos são **opcionais** e escolhidos antes de salvar (Adicionar ou Colar).
- **Um único Salvar** grava o registro, envia os documentos pendentes e aplica as remoções marcadas.
- Não há mensagem de sucesso total enquanto houver operação pendente. Se algo falhar depois de o registro existir, a tela informa **salvamento parcial**, mantém as pendências e um novo Salvar repete só o que falta, sem duplicar.
- Arquivo movido, alterado ou excluído depois de selecionado gera aviso antes do envio.
- O rascunho recuperado após expiração da sessão inclui os documentos pendentes (somente em memória).
- A barra de CID, médico e observações segue as regras da Entrega 3.

## 5. Seletores

- **Funcionário** (atestado): nome, CPF, unidade, cargo e situação; pesquisa por nome ou CPF; filtros de unidade e cargo.
- **Atestado** (CAT): mesma estrutura, com os atestados que podem receber CAT.
- Enter, duplo clique ou **Selecionar** confirmam; Esc cancela. São desenhadas até 500 linhas; a pesquisa considera a lista inteira.

## 6. Observações, CAT e compartilhamento

- **Uma fonte para cada texto.** A observação do atestado é gravada no atestado; a complementar, na CAT. A outra tela apenas exibe, em caixa de leitura. Nada é copiado no banco.
- Com várias CATs, o atestado mostra cada uma com tipo, situação e observação.
- Os documentos do atestado aparecem na CAT como **compartilhados**, sem segunda cópia. Enviar à CAT um arquivo já presente no atestado devolve 409 `anexo_compartilhado`.
- **Exclusão e preservação:** remover um documento do atestado vinculado a CAT pede confirmação, porque ele deixa de aparecer na CAT. O atestado com CAT continua não podendo ser excluído. A CAT não é excluída pelo aplicativo.

**Situação da CAT** (coluna e filtro em Atestados), sempre com marca e texto, não só cor: **Não vinculada** (neutra), **Pendente** (laranja), **Emitida** (verde). Havendo alguma CAT pendente, vale "Pendente". O cálculo usa uma consulta agrupada, sem uma consulta por linha.

Comportamento já existente: em atestados antigos, nome e CPF vêm do cadastro atual; unidade, cargo e médico são preservados como histórico.

## 7. Personalização de tabelas

- Vale para todas as tabelas do componente compartilhado (`SmartTable`).
- **Colunas**: mostrar, ocultar (sempre resta uma), mover e **Redefinir**. Também é possível arrastar o cabeçalho para mover e a borda para redimensionar.
- Fica **somente em memória**, por sessão. Sair, expirar a sessão ou fechar volta ao padrão. Não há preferência gravada em disco nem no servidor, e uma estação não afeta outra.

## 8. Banco e API

- **Schema 13:** tabela `cid_importacoes` (`migrate_v12_to_v13`, também aplicada ao restaurar backups antigos). Nenhuma tabela existente muda.
- **Um banco migrado para 13 não abre no código da Entrega 3** (conferido: ele recusa). Para preservar o banco anterior, migre apenas uma cópia.
- Rotas novas: `GET /api/v1/cid/status`, `POST /api/v1/cid/import/previa`, `POST /api/v1/cid/import` (403 `importacao_desabilitada`, 409 `previa_desatualizada`).
- `POST /api/v1/atestados/pesquisa` aceita `cat`; a lista traz `cat_situacao`.
- O detalhe do atestado traz `cats`; o da CAT traz `atestado` (observações e anexos). Cada leitura é auditada.
- O cliente continua sem acesso direto ao SQLite.

### Prévia consultável (correção final da homologação, 29/12/2026)

**Ressalva do responsável:** depois de "Gerar prévia" com o `CID10CSV.zip`, os totais apareciam (14.233 válidos, todos novos), mas a tabela ficava vazia, pedindo para gerar a prévia.

**Causa:** a rota de prévia devolvia só totais e amostras de até 100 divergências, conflitos com manuais e inválidos, e a tela listava apenas essas amostras. Sem ocorrências, não havia linha alguma, e o texto fixo de tabela vazia continuava visível. A captura `03-cid-previa` de `final2/` já mostrava isso e foi aprovada por engano na inspeção do assistente.

**Correção:**
- a prévia passou a devolver `registros`, com todos os registros classificados (formato em [API.md](API.md#entrega-31-implementado));
- a tela mostra situação, código, descrição no arquivo, descrição no catálogo, linha (`cat.` ou `sub.`) e motivo; o registro selecionado aparece por extenso abaixo da tabela;
- situações: Novo, Já existente, Descrição divergente, Conflito com manual, Duplicado no arquivo, Inválido e Ausente (mantido);
- filtro inicial **Registros válidos** (novos, existentes, divergentes e conflitos com manuais); há também Todos, Precisam de atenção e um por situação;
- pesquisa por começo do código (com ou sem ponto) ou por palavras da descrição, sem diferenciar acentos;
- 100 registros por página, com total e número de páginas; a tabela nunca recebe os 14 mil de uma vez;
- uma única transferência por prévia; pesquisa, filtro e páginas são resolvidos na memória da estação, sem novas chamadas nem gravações;
- cada estado tem o próprio texto: sem prévia, gerando, sem resultado, falha, descartada, arquivo trocado, expirada e importada;
- com a prévia aberta, o quadro de estado do catálogo e o texto de instrução ficam ocultos, para a tabela caber em 1366×768; voltam ao descartar, falhar, expirar ou importar.

As regras de importação, a autorização e a confirmação não mudaram: confirmar grava o arquivo inteiro, seja qual for a página, o filtro ou a pesquisa.

## 9. Testes

- Antes das alterações (cópia do backup): 372 aprovados. Os casos anteriores foram mantidos; onde os widgets mudaram, o teste foi reescrito para o fluxo equivalente.
- Novos: `tests/test_delivery31_api.py` (16) e `tests/test_delivery31_ui.py` (12), com `tests/cid_support.py`. Total: **400**.
- Antes da correção da prévia: três suítes com 400 aprovados em cada e dez repetições com 124 em cada.
- Correção da prévia: 8 testes novos, `tests/test_cid_preview_ui.py` (7, acionando os botões da tela) e 1 caso de API. O defeito foi reproduzido antes da correção (0 linhas onde se esperavam 100). Total: **408**.
- Três suítes completas seguidas com o código final: **408 aprovados em cada** (205, 205 e 201 s), com o mesmo aviso de depreciação.
- Autoteste, `pip check`, `git diff --check`, `git fsck` (só objetos soltos), varredura de dados sensíveis (só credenciais fictícias de teste) e roteiro multiusuário: aprovados.
- Dez repetições dos testes da importação e dos componentes afetados: **132 aprovados em cada** (103 a 120 s por rodada), com o mesmo aviso.
- `pip check`, autoteste, `git diff --check`, `git fsck` e varredura de dados sensíveis nas linhas novas: sem problemas. A única ocorrência da varredura é uma senha fictícia de teste.
- Inspeção **estática** para Windows: sem módulos ou caminhos exclusivos de Unix no aplicativo. Os roteiros de validação (XTEST) só funcionam em Linux. Isso não substitui teste no Windows.

## 10. Migração 12 → 13

Testada somente em cópias:
- cópia do banco de homologação da Entrega 3: integridade ok, nenhuma chave estrangeira quebrada, todas as tabelas anteriores idênticas linha a linha, anexo com o mesmo SHA-256, segunda execução sem efeito, original inalterado;
- 35 bancos gerados pelos testes do código da Entrega 3 (25 atestados, 2 CATs, 7 anexos no total): mesmo resultado em todos.

Backup e restauração com documentos próprios e compartilhados, CATs e CID é coberto por teste automatizado, com conferência de SHA-256.

## 11. Validação multiusuário

`scripts/validar-entrega3_1.py multiusuario`: servidor e dois clientes em processos separados, mouse e teclado por XTEST (inclusive arraste de cabeçalho), banco temporário. **Aprovada** depois dos ajustes visuais: importação do CID vista pela segunda estação, clique repetido sem duplicar, anexos compartilhados sem cópia, situação da CAT refletida na outra estação, preferências independentes, conflito de edição e queda do servidor durante o envio. Sem dados sensíveis no log. O seletor de arquivos do sistema não é automatizado.

`scripts/validar-entrega3.py` está superado, mas **não deve ser apagado**: o script novo importa a infraestrutura dele.

## 12. Validação visual

Capturas em 1280×720, 1366×768, 1600×900 e 1920×1080, com dados fictícios, em `/hd/projetos-empresa/capturas/entrega3_1-retomada/`. O conjunto atual é **`final2/`** (29 estados × 4). `final/` foi inspecionado por inteiro; `final2/` foi comparado pixel a pixel com ele e as telas que mudaram de conteúdo foram reinspecionadas.

Corrigido durante a inspeção: botão Remover cortado; coluna CAT fora da tela e depois com valores trocados; caixa de leitura com aparência editável; coluna Estado cortada; seletor de CID com poucos resultados; dicionário descentralizado; "Aguardando salvamento" truncado; mensagem de erro encoberta pelo diálogo.

Aceito como está: nomes de arquivo longos são cortados na coluna; em 1280×720 o seletor de CID mostra cerca de 5 resultados; a tabela de atestados precisa de rolagem horizontal.

**Prévia do CID:** `/hd/projetos-empresa/capturas/entrega3_1-previa-cid/final2/`, 19 estados × 4 resoluções (76), com mouse e teclado reais (`scripts/validar-previa-cid.py`). Há prévia preenchida, pesquisa, filtros, páginas, detalhe, reimportação, inválidos, ausente, colunas, expirada, descartada e falha. 1600×900 e 1920×1080 foram inspecionadas em `final2/`; 1366×768 e 1280×720 em `final/`, e a comparação pixel a pixel mostra em `final2/` apenas o horário e o texto "Vale a linha" dos duplicados. As pastas `r1` a `r5` são rodadas intermediárias.

Em 1366×768 cabem cerca de 10 linhas e, em 1280×720, cerca de 7; descrições longas são cortadas na coluna e aparecem inteiras no detalhe. A tabela compartilhada não foi alterada nesta correção, por isso os outros módulos não foram recapturados.

Capturas em Linux, sem gerenciador de janelas. **Não homologam o Windows.**

## 13. Desempenho

Linux, 8 CPUs, Python 3.14.4, SQLite 3.46.1, loopback com HTTPS, 2.000 atestados fictícios, sem erros. Uma execução de cada script.

`scripts/benchmark-entrega3_1.py`, ms:

| Operação | n | Mediana | p95 |
|---|---|---|---|
| Prévia da importação CID | 5 | 167 | 176 |
| Importação CID em base vazia | 1 | 202 | — |
| Prévia + reimportação sem mudanças | 3 | 399 | 430 |
| Estado do catálogo | 20 | 8 | 10 |
| Consulta do CID sem filtro (limitada pela API) | 20 | 12 | 16 |
| Lista de funcionários (612) | 20 | 11 | 14 |
| Lista de atestados com situação da CAT | 20 | 51 | 70 |
| Detalhe com 5 anexos | 20 | 6 | 7 |
| CID + lista + detalhe, 2 clientes | 6 | 127 | 149 |
| CID + lista + detalhe, 5 clientes | 15 | 454 | 635 |
| CID + lista + detalhe, 10 clientes | 30 | 1772 | 2157 |
| Tela: atualizar lista de atestados | 20 | 166 | 191 |
| Tela: filtrar por CAT e voltar | 20 | 100 | 117 |
| Tela: abrir e fechar formulário | 20 | 25 | 35 |
| Tela: abrir seletor de funcionários (612) | 20 | 99 | 124 |
| Tela: pesquisar no seletor | 20 | 3 | 4 |
| Tela: ocultar, mover, alargar e redefinir | 20 | 137 | 145 |
| Tela: abrir seletor de atestados (2.000) | 20 | 156 | 177 |

**Prévia consultável, catálogo completo** (14.496 registros, resposta de 1,61 MiB em JSON; nova execução do mesmo script, 1366×768, sem erros), ms:

| Operação | Mediana | p95 |
|---|---|---|
| Rota de prévia | 191 | 200 |
| Tela: gerar a prévia até a primeira página | 407 | 446 |
| Tela: aplicar filtro e desenhar | — | 6 |
| Tela: mudar de página | — | 5 |
| Tela: pesquisar | — | 11 |
| Tela: trocar de filtro | — | 7 |

A rota passou de 176 para 200 ms no p95 pelo envio dos registros. Medido em loopback; numa rede lenta, pesa a transferência de 1,61 MiB, feita uma vez por prévia.

`scripts/benchmark-atestados.py`, p95 em ms, Entrega 3 → 3.1:

| Operação | 1 | 2 | 5 | 10 clientes |
|---|---|---|---|---|
| Lista de atestados | 48→49 | 91→83 | 555→544 | 1895→1908 |
| Pesquisa/filtro | 51→54 | 117→124 | 635→624 | 1921→2119 |
| Detalhe | 4→4 | 7→7 | 29→18 | 94→91 |
| Criação (meta 500) | 5→5 | 8→9 | 63→67 | 86→112 |
| Edição (meta 500) | 10→9 | 19→16 | 121→50 | 71→249 |
| Lista de CAT | 7→7 | 16→12 | 64→60 | 186→196 |
| Envio de 10 MiB | 140→158 | 211→204 | 428→498 | 902→867 |
| Download de 10 MiB | 109→117 | 179→137 | 360→391 | 968→837 |

**Edição com 10 clientes:** o p95 subiu em relação ao número registrado na Entrega 3 (71 ms). Repeti: 243 ms na 3.1 e, rodando o código da Entrega 3 hoje na mesma máquina, 199 ms. Portanto os 71 ms foram uma execução favorável; a diferença real nesta comparação é de cerca de 25% na cauda, com medianas iguais (20–21 ms) e abaixo da meta de 500 ms. A leitura do detalhe agora inclui as CATs vinculadas, o que pode contribuir; não isolei a causa.

## 14. Limitações e riscos residuais

- Sem homologação em Windows, nem em escalas de 125% e 150%.
- Procedência exata do ZIP do CID não confirmada (§3).
- Com a importação habilitada, qualquer conta ativa pode atualizar o catálogo.
- A lista de atestados continua carregada inteira: ~2 s no p95 com 10 clientes sem pausa. Paginação é da Entrega 6.
- Anexos no banco, sem criptografia própria; certificados de desenvolvimento vencem em 20/01/2027.
- Preferências de tabela se perdem a cada sessão, por decisão.

## 15. Preparar a homologação

**Situação em 29/12:** a cópia `data-v2/entrega3_1` já foi criada e usada na homologação, e tem o CID importado. Para conferir a correção, **não recrie a cópia**: encerre servidor e clientes (Ctrl+C) e inicie de novo com os comandos 4 a 7. Os passos 1 a 3 valem só para uma preparação do zero.

Todos os comandos na raiz do projeto. O banco da Entrega 3 **não é alterado**: só a cópia é migrada.

1. Encerrar o servidor e os clientes de desenvolvimento (Ctrl+C nos terminais deles). Conferir:

```bash
pgrep -af "app.backend.server|main.py"
```

2. e 3. Criar a cópia consistente em um diretório independente (o comando para se ele já existir):

```bash
mkdir data-v2/entrega3_1 && .venv/bin/python -c "import sqlite3; o=sqlite3.connect('file:data-v2/entrega3/controle.db?mode=ro',uri=True); d=sqlite3.connect('data-v2/entrega3_1/controle.db'); o.backup(d); print(d.execute('PRAGMA user_version').fetchone()[0], d.execute('PRAGMA integrity_check').fetchone()[0])" && cp -n data-v2/entrega3/idempotencia.secret data-v2/entrega3_1/
```

Resultado esperado: `12 ok`.

4. e 5. Iniciar o servidor **apontando para a cópia**; a primeira execução a migra para o schema 13:

```bash
SST_CID_IMPORT_ENABLED=1 .venv/bin/python -m app.backend.server --database data-v2/entrega3_1/controle.db --certfile certificados-dev/server.pem --keyfile certificados-dev/server.key
```

6. e 7. Primeiro e segundo clientes, cada um em um terminal (o mesmo comando), com contas diferentes:

```bash
SST_SERVER_URL=https://127.0.0.1:8002 SST_CA_BUNDLE=certificados-dev/ca.pem .venv/bin/python main.py
```

8. Importar o CID em **Configurações → CID-10**, escolhendo `/hd/projetos-empresa/materiais/cid10-controle-de-atestados/CID10CSV.zip`.

9. Ver as capturas:

```bash
xdg-open /hd/projetos-empresa/capturas/entrega3_1-retomada/final2
```

## 16. Roteiro de homologação manual (somente dados fictícios)

**Homologação manual de 29/12/2026 (Linux):** o responsável aprovou os itens do roteiro, com **uma ressalva**, a prévia do CID sem registros. A correção está na §3 e **foi aprovada na conferência final do mesmo dia** ([§17](#17-encerramento-e-aprovação)). O roteiro fica como referência de regressão.

### Conferência da correção da prévia

| Passo | Ação | Esperado |
|---|---|---|
| P1 | Configurações → Selecionar `CID10CSV.zip` → Gerar prévia | Tabela preenchida, "1–100 de 14233 • página 1 de 143". No banco já importado, "Já existente"; em banco sem catálogo, "Novo" |
| P2 | Próxima e Anterior | Muda o intervalo mostrado |
| P3 | Pesquisar `diabetes`, depois `E10.0`, depois `zzzz` | Resultados, um registro e a mensagem de nenhum resultado |
| P4 | Filtros "Duplicados no arquivo" e "Precisam de atenção" | 263 duplicados; linha e motivo informados |
| P5 | Clicar numa linha | Descrições por extenso abaixo da tabela |
| P6 | Descartar seleção | Tabela esvaziada com "Prévia descartada" |
| P7 | Gerar de novo, deixar um filtro ativo e confirmar | A confirmação informa o total do arquivo; no banco já importado, 0 novos e nada duplicado |

### Roteiro geral

| Item | Ação | Esperado |
|---|---|---|
| 01 | Configurações → CID-10: gerar prévia, conferir que nada mudou, importar | Totais informados; a segunda estação encontra os códigos |
| 02 | Novo atestado sem anexo; outro com PDF e imagem | Um único Salvar grava tudo |
| 03 | Procurar "Salvar e anexar" e "Anexos" | Não existem |
| 04 | Selecionar funcionário: pesquisar, filtrar, Enter e duplo clique | Preenche unidade e cargo |
| 05 | Preencher o formulário em 1366×768 | Campos legíveis e botões acessíveis sem sobreposição |
| 06 | Controle de CAT → Nova: selecionar atestado | Modal com pesquisa e filtros |
| 07 | Conferir a observação ao escolher o atestado | Aparece automaticamente, somente leitura |
| 08 | Escrever a observação complementar, salvar e abrir o atestado | Aparece no atestado, somente leitura |
| 09 | Ver na CAT os documentos do atestado; reenviar o mesmo arquivo | Compartilhado; reenvio recusado |
| 10 | Ocultar e mostrar colunas | Aplica na hora |
| 11 | Arrastar cabeçalho e borda | Move e redimensiona |
| 12 | Personalizar em uma estação; sair e entrar | A outra não muda; volta ao padrão |
| 13 | Redefinir colunas | Volta ao padrão |
| 14 | Conferir a coluna CAT sem CAT, pendente e emitida | Texto, marca e cor corretos |
| 15 | Filtrar por situação da CAT | Lista coerente |
| 16 | Percorrer as telas | Identidade visual preservada, sem sobras |

Regressões principais: conflito ao salvar o mesmo registro nas duas estações; período sobreposto; parar o servidor durante o envio e salvar de novo (sem duplicar); sessão expirada e **Retomar formulário**; exclusão de atestado com CAT recusada; renomear unidade não altera atestados antigos; CPF repetido no cadastro continua recusado.

## 17. Encerramento e aprovação

Aprovação final do responsável em **29/12/2026**, com dados fictícios, em Linux. Ela **não** equivale a homologação Windows nem a autorização de implantação em produção.

### Os 16 requisitos

Descrições na [matriz](#2-matriz-dos-16-itens).

| Requisito | Resultado |
|---|---|
| UX31-01 | Aprovado |
| UX31-02 | Aprovado |
| UX31-03 | Aprovado |
| UX31-04 | Aprovado |
| UX31-05 | Aprovado |
| UX31-06 | Aprovado |
| UX31-07 | Aprovado |
| UX31-08 | Aprovado |
| UX31-09 | Aprovado |
| UX31-10 | Aprovado |
| UX31-11 | Aprovado |
| UX31-12 | Aprovado |
| UX31-13 | Aprovado |
| UX31-14 | Aprovado |
| UX31-15 | Aprovado |
| UX31-16 | Aprovado |

### Homologação final da correção do CID-10

| # | Teste do responsável | Resultado |
|---|---|---|
| 1 | Selecionar o arquivo CID10CSV.zip | Aprovado |
| 2 | Gerar a prévia e visualizar os códigos na tabela | Aprovado |
| 3 | Navegar entre as páginas | Aprovado |
| 4 | Pesquisar por código e descrição | Aprovado |
| 5 | Filtrar registros por situação | Aprovado |
| 6 | Clicar em uma linha e visualizar os detalhes completos | Aprovado |
| 7 | Descartar a prévia e gerar novamente | Aprovado |
| 8 | Confirmar a importação com um filtro ativo | Aprovado |
| 9 | Verificar que a reimportação não gera duplicidades | Aprovado |
| 10 | Consultar os códigos pelo dicionário no formulário de atestados | Aprovado |

**10/10 aprovados. Observações do responsável: nenhuma.**

### Resultados de referência

408 testes em cada uma de três suítes completas; 132 em cada uma de dez repetições dirigidas; multiusuário, visual nas quatro resoluções, migração 12→13, autoteste e `pip check` aprovados.

### Ocorrência não esclarecida

O arquivo `data-v2/entrega3_1/controle.db`, em uso pelo servidor do responsável, teve a data de modificação alterada às 09:38 de 29/12, sem registro novo datado depois das 09:10. A verificação de integridade passou, mas **a origem da alteração não foi determinada**.

As pendências das próximas entregas estão em [MELHORIAS_PENDENTES.md](MELHORIAS_PENDENTES.md#pendências-após-o-encerramento-das-entregas-3-e-31).
