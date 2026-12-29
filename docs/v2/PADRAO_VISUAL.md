# Padrão visual do cliente 2.0

**Referência obrigatória para as Entregas 3 a 7.** Identidade visual aprovada pelo responsável em 28/12/2026.

Os novos módulos reutilizam os componentes existentes e a mesma linguagem visual. Um componente novo entra de forma centralizada, seguindo este padrão. Não criar estilos paralelos nem mudar o visual sem necessidade.

## Preservação obrigatória

- Paleta semântica aprovada.
- Menu lateral retrátil e barra superior simplificada, com **Sair** vermelho.
- Ícones padronizados.
- Tabelas com linhas alternadas.
- Modais compactos e diálogos padronizados.
- Gerenciamento de rascunhos.
- Componentes reutilizáveis.
- Estados de carregamento e validação.
- Fluxos de salvamento e edição (continuar ou encerrar).

Valores em `app/theme.py`; componentes em `app/views/`.

## Cores

| Uso | Cor | Onde |
|-----|-----|------|
| Marca, menu lateral | `#096B2A` | `brand`, `sidebar` |
| Criar, salvar, confirmar | `#128338` | `primary` |
| Editar, consultar | `#2563A6` | `blue` |
| Atualizar e ações auxiliares | `#64748B` | `slate` |
| Atenção, pendência, item de menu ativo | `#F5A000` | `accent` |
| Excluir, desativar, descartar, cancelar, sair | `#B91C1C` | `danger` |
| Fundo da janela / superfícies | `#F3F6F2` / `#FFFFFF` | `background`, `surface` |
| Texto | `#25303D` | `text` |

Ajustes de tom: o texto secundário usa `#556275`, mais escuro que o slate, para manter contraste AA; os tons de hover são versões mais escuras de cada cor. A cor nunca é o único identificador: botões têm texto e situações têm símbolo (`● Ativo`, `○ Inativo`, `× Excluído`).

## Botões (`ActionButton`)

| `kind` | Aparência | Uso |
|--------|-----------|-----|
| `create` | verde | criar, salvar, confirmar, entrar |
| `edit` | azul | editar, consultar, escolher |
| `aux` | slate | atualizar, retomar, desfazer |
| `warning` | laranja, texto escuro | redefinir PIN, ação em massa |
| `danger` | vermelho | excluir, descartar, sair |
| `cancel` | branco com texto e borda vermelhos | cancelar |
| `neutral` | branco | voltar, fechar, tela cheia |

Todos têm foco visível, acionamento por Enter, estado desabilitado e `loading(texto)` durante uma operação. Botão só com ícone exige dica (`tooltip`).

## Ícones

`icons.icon(master, nome, cor, tamanho)`. Desenhados no próprio projeto, sem fonte, arquivo externo ou serviço. Não usar emojis. Um ícone novo é uma entrada em `SHAPES`.

## Diálogos (`dialogs`)

`confirm`, `discard`, `notify`, `show` e `ask_pin` (PIN do responsável, pedido só quando a operação exige). Não usar `messagebox` nativo nas telas v2 (o seletor de arquivos continua nativo). Esc e o X devolvem a opção de cancelamento; o foco inicial fica na opção segura. Fechar nunca confirma uma ação destrutiva.

## Tabelas (`SmartTable`)

Declarar colunas como `(id, título, largura mínima, peso)`. Peso zero não recebe sobra. A coluna nunca fica menor que o título; o conteúdo é medido uma vez, na primeira carga. `populate(linhas, tags)` aplica o zebrado; usar `muted` para inativo e `attention` para pendência. Informar o texto de estado vazio.

Na Entrega 3.1: o botão **Colunas** abre a personalização (mostrar, mover, redefinir), e o cabeçalho pode ser arrastado; o que o usuário ajusta vale só na sessão. Situações usam marca e texto além da cor (`○ Não vinculada`, pendente em laranja, emitida em verde). Para escolher um registro em lista grande, usar `RecordSelector`, não lista suspensa. Conteúdo vindo de outro registro aparece em caixa de leitura sem borda. Listas grandes em tabela são paginadas (100 por página), com pesquisa, filtro, total e texto próprio para cada estado vazio. Padrão aprovado pelo responsável em 29/12/2026.

## Formulários

- `FormModal`: largura conforme a complexidade (760 para funcionário, 500 para os demais), altura pelo conteúdo, ações no rodapé, rolagem só quando necessária.
- Comparar com os valores carregados para decidir se há alteração; abrir não é alterar.
- Rascunho por registro, só em memória. Nunca guardar PIN.
- **Salvar** habilitado só com alterações válidas. Ligar os campos com `ui.watch(sync_save, ...)`, mostrar o motivo quando inválido e testar clicando no botão.
- Informar sucesso apenas com a resposta do servidor. Em resultado desconhecido, manter o digitado e a mesma intenção de idempotência.
- Marcar obrigatórios com `*`.

## Mensagens

Português direto, dizendo o que aconteceu e o que fazer. Distinguir: sucesso, em andamento, validação, falha de conexão, resultado desconhecido, conflito de edição, sessão expirada e não permitido. Nunca mostrar SQL, rastreamento, token, PIN ou CPF desnecessário.

## Medidas

Menu expandido 228 px, compacto 60 px; linha de tabela 28 px; ícone 18 px (`SIZES`, `SPACING`, `FONTS`). Valores lógicos: usar `pixels()` em widgets Tk nativos.
