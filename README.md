# Gaúcha – Controle de Atestados

Versão 0.4.1 | Controle de atestados | Ubuntu / Windows | Português (Brasil)

Aplicativo desktop offline para o setor de Segurança do Trabalho. Esta versão é um **protótipo de desenvolvimento, exclusivamente para dados fictícios**. Não possui autenticação, criptografia do banco ou controles de auditoria completos. Não usar com dados reais antes da homologação de segurança.

## Executar no Windows

Instale Python 3.12 (64 bits) e Git no computador de desenvolvimento. No PowerShell:

```powershell
git clone https://github.com/bernardowillian/controle-de-atestados.git
cd controle-de-atestados
py -3.12 -m venv .venv
.\.venv\Scripts\python.exe -m pip install -r requirements-dev.txt
.\.venv\Scripts\python.exe main.py
```

Não é necessário ativar o ambiente virtual. O banco de testes é criado em `%LOCALAPPDATA%\SSTControl\Desenvolvimento\dados\controle.db`, fora do repositório. Não há envio de dados para a internet.

## Executar no Ubuntu

No terminal, com Python, Git, venv e Tkinter da mesma versão do Python instalados:

```bash
git clone https://github.com/bernardowillian/controle-de-atestados.git
cd controle-de-atestados
python3 -m venv .venv
source .venv/bin/activate
python -m pip install -r requirements-dev.txt
python -m pytest -q
python main.py
```

Se Tkinter estiver ausente, instale o pacote python3-tk ou o pacote específico da versão do Python (por exemplo, python3.14-tk se disponível na distribuição). A base inicial foi validada no Ubuntu com Python 3.14. O banco fica em `~/.local/share/SSTControl/Desenvolvimento/dados/controle.db`.

## Testes

```powershell
.\.venv\Scripts\python.exe -m pytest -q
```

Os testes usam pastas temporárias, não o banco local.

## Escopo da versão

- Janela principal, tema verde/laranja e navegação.
- Dashboard com contagens do banco local, sem dados simulados.
- Estrutura SQLite inicial, versionamento de esquema e regras de datas.
- Cadastros de unidades, cargos e funcionários com busca, edição, situação ativa/inativa e validação de CPF.
- Cadastre unidades e cargos antes dos funcionários. Selecione um registro para editar; desmarque Ativo para inativar. Não há exclusão física.
- Atestados: selecione o funcionário, informe início e dias ou término, tipo, motivo e observações. O retorno é uma previsão em dias corridos, não uma confirmação de retorno.
- Documentos sem afastamento em dias podem ter duração opcional em minutos. Declaração de comparecimento não gera dias de afastamento; regras de acompanhamento devem ser validadas com SST/RH.
- A lista permite busca e edição, preservando unidade/cargo da época do lançamento (não há histórico retroativo de lotações). Sobreposições exigem confirmação e os dias coincidentes não são somados duas vezes no painel.
- O indicador de dias do mês inclui todos os dias registrados no mês, inclusive futuros, por funcionário. A migração do esquema 1 para 2 preserva os registros existentes; faça uma cópia do banco de testes com o aplicativo fechado antes de atualizar.
- Telas dos demais módulos identificadas como não implementadas.

Próximas etapas: proteção de dados, backups, homologação e instalador.

## Ajustes de usabilidade (0.3.1)

- Formulário e histórico de atestados separados por botões. Selecionar um documento no histórico abre a edição.
- Busca de funcionários mostra resultados enquanto se digita, por nome (sem distinguir acentos) ou CPF. Clique em um resultado ou pressione Enter se houver uma única correspondência; nenhum funcionário é salvo sem seleção.
- O campo de dias identifica a barra de uma data e muda para data de término. Exemplo: 14/12/2026 a 30/03/2027 = 107 dias corridos, retorno previsto 31/03/2027.
- Tratamento de rolagem Linux/X11 e rolagem da tabela; Shift + roda do mouse para rolagem horizontal da tabela.
- Sem alteração no esquema SQLite.

## Navegação e espaço de trabalho (0.3.2)

- Clique em **Recolher menu** para esconder a barra lateral. O botão continua disponível como **Mostrar menu**.
- Clique em **Tela cheia (F11)** ou pressione F11 para alternar o modo de tela cheia. Pressione Esc para sair desse modo.
- As duas opções são independentes e não recriam a tela atual: dados em edição, filtros e seleção permanecem.
- O aplicativo inicia com o menu visível e em janela normal. O modo tela cheia usa o gerenciador de janelas do sistema, sem alterar permanentemente as configurações da barra de tarefas.
- Sem mudanças no banco ou nas dependências.

## CAT e relatórios (0.4.0)

- Controle interno de CAT vinculada a documento com motivo ocupacional; não emite nem transmite a CAT ao eSocial. Atestados vinculados não podem mudar para motivo não ocupacional.
- Registre a CAT como pendente ou emitida, com número e data de emissão quando emitida. Selecione uma linha para editar.
- Relatórios filtram documentos cujo período intersecta as datas escolhidas. Dias por linha são recortados ao intervalo; total consolidado elimina sobreposição por funcionário. CATs vinculadas são contadas independentemente da emissão.
- Exportação XLSX e PDF para local escolhido. CPF opcional (desmarcado por padrão); observações clínicas não exportadas. Use exclusivamente dados fictícios nesta versão.
- Atualize dependências com python -m pip install -r requirements-dev.txt. Sem alteração do esquema SQLite.

## Busca de atestados para CAT (0.4.1)

- Resultados visíveis à direita enquanto se digita; pesquisa por nome, CPF, ID do atestado, unidade, cargo, data ou motivo. Somente documentos com motivo ocupacional aparecem.
- Clique em um resultado ou pressione Enter quando houver uma única correspondência. O seletor original continua disponível; não há seleção automática ao digitar.
- Durante a edição, o vínculo do atestado permanece bloqueado. Novo / limpar libera uma nova seleção.
- Sem mudanças no banco de dados ou nas dependências.

## Privacidade

O repositório contém apenas código e documentação. Nunca incluir CPF real, documentos médicos, banco, backups, logs ou credenciais, mesmo em repositório privado. O SQLite padrão não cifra arquivos. Antes da produção, definir proteção do disco e dos backups, autenticação, auditoria, controle de acesso, retenção e restauração. A paleta é uma aproximação aprovada para a interface; o logotipo oficial ainda não foi disponibilizado.
