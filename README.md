# Gaúcha – Controle de Atestados

Versão 1.1.0 | Controle de atestados | Ubuntu / Windows | Português (Brasil)

Aplicativo desktop offline para o setor de Segurança do Trabalho. O código-fonte utiliza ambiente de desenvolvimento; o executável Windows 1.0.0 utiliza pasta de produção separada. A utilização de dados reais depende da aprovação de segurança e homologação operacional da empresa. Possui autenticação local e backups com criptografia opcional, mas o banco operacional continua sem criptografia própria e a auditoria é local e alterável por quem controla os arquivos. Não usar com dados reais antes da homologação de segurança.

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
xvfb-run -a -s "-screen 0 1600x900x24" python -m pytest -q
python main.py
```

Para os testes gráficos no Ubuntu, instale `xvfb` e `xauth` se necessário. Se Tkinter estiver ausente, instale o pacote python3-tk ou o pacote específico da versão do Python (por exemplo, python3.14-tk se disponível na distribuição). A base inicial foi validada no Ubuntu com Python 3.14. O banco fica em `~/.local/share/SSTControl/Desenvolvimento/dados/controle.db`.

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

## Segurança e backup (0.5.0)

- Primeiro acesso cria uma única conta local em seguranca.db (separada do banco operacional). Senhas com scrypt e salt; tentativas incorretas não bloqueiam o acesso a partir da v0.5.2. Não existe senha padrão. Não há recuperação automática da senha de acesso.
- Configurações permite alterar senha e consultar os últimos 300 eventos de auditoria. Triggers registram inclusão, alteração e exclusão nas tabelas de negócio; login, logout, exportações e backups também são registrados. Não há conteúdo clínico ou CPF no log. A auditoria não é inviolável.
- Backup manual com criptografia opcional usando AES-256-CTR com HMAC-SHA256 (encrypt-then-MAC) e chaves distintas derivadas por scrypt; arquivos antigos Fernet continuam legíveis; senha independente de pelo menos 6 caracteres quando informada (desde 0.5.3). A conta local não é incluída. Desde 0.6.0, anexos internos integram o banco e o backup. Sem limite fixo para novos backups. Restauração valida integridade, versão e esquema e salva cópia anterior automaticamente com a mesma proteção do arquivo restaurado. Restaurar também restaura a auditoria; a cópia anterior preserva o histórico substituído.
- A migração 2 para 3 cria auditoria e mantém cadastros. Antes de atualizar, feche o aplicativo e copie o banco fictício. Instale as novas dependências.
- Banco operacional e exportações continuam sem criptografia própria. Antes de dados reais, exigir conta Windows individual, permissões de arquivo, proteção do disco e dos backups externos, bloqueio de sessão e política de retenção. Backup automático periódico e proteção do banco ainda pendentes.

## Senha numérica de acesso (0.5.1)

- Novas contas e alterações de senha exigem exatamente seis dígitos ASCII, incluindo zeros à esquerda. Não há PIN padrão.
- Contas existentes mantêm a senha anterior até que seja alterada em Configurações. A partir da v0.5.2, não há bloqueio por tentativas incorretas.
- A senha de backup continua independente e, desde 0.5.3, é opcional (6 a 256 caracteres quando informada).
- PIN de seis dígitos é uma opção provisória de desenvolvimento e não protege contra ataque offline ao arquivo de credenciais. Reavaliar antes da produção.

## Acesso sem bloqueio (0.5.2)

- Sem limite de tentativas nem espera obrigatória; a senha correta continua exigida.
- Bloqueios antigos são limpos na primeira tentativa após a atualização, sem apagar credenciais ou dados.
- Falhas de login continuam registradas na auditoria pela interface.
- A retirada do bloqueio reduz a proteção contra adivinhação do PIN. Somente dados fictícios até a homologação de segurança.

## Backup com senha opcional (0.5.3)

- Deixe a senha e a confirmação vazias para criar uma cópia sem senha. Quando preenchida, a senha exige no mínimo seis caracteres; senhas maiores continuam aceitas.
- Backups sem senha não são criptografados. O checksum SHA-256 detecta corrupção acidental, mas não autentica o arquivo. Importe somente arquivos de origem confiável.
- Backups criptografados antigos continuam compatíveis com a senha original. A cópia automática anterior à restauração usa a mesma proteção e senha do arquivo restaurado.
- Não há mudança no login, no esquema SQLite nem nas dependências. Use somente dados fictícios até a homologação de segurança.

## Anexos de atestados (0.6.0)

- Salvar e anexar abre o gerenciador após gravar o atestado. Para documentos existentes, selecione o atestado no histórico e clique em Anexos do registro.
- PDF, JPG/JPEG e PNG; até 10 MiB por arquivo, sem teto total de conteúdo no banco. Verificação básica de assinatura de arquivo, checksum e duplicidade por atestado. Não é antivírus nem validação completa do documento.
- Arquivos são copiados ao SQLite, sem depender do original. Salvar cópia permite abrir em leitor externo; não abre arquivos automaticamente. Remoção exige confirmação e registra auditoria, mas não apaga cópias anteriores.
- Migração do esquema 3 para 4 preserva registros; backups da v0.5.x com esquema 3 são migrados ao restaurar. Backups novos incluem os anexos. O limite histórico de 128 MiB foi removido na versão 1.0.0.
- Sem novas dependências. Banco e anexos internos não possuem criptografia própria. Use apenas dados fictícios até homologação da proteção do dispositivo e do armazenamento.

## Diagnóstico e armazenamento (0.7.0)

- Configurações: verificação de integridade SQLite, vínculos, hashes de anexos, tamanho do banco e espaço livre. Não substitui testes de restauração.
- Backup: verificação do arquivo, senha e compatibilidade sem substituir dados. Arquivos sem senha têm checksum, não autenticidade criptográfica.
- Linux/POSIX: pasta dedicada de dados em modo 0700, arquivos internos em 0600; recusa links simbólicos no último componente e arquivos internos com múltiplos hard links. Cópias automáticas pré-restauração ficam em pasta privada. Não altera permissões de pastas externas escolhidas para exportação.
- Windows: arquivos ficam no perfil local. ACLs e criptografia de disco dependem da configuração da empresa; não são verificadas ou alteradas automaticamente pelo aplicativo.
- Sem mudança no esquema, dependências, login ou senha de backup. Banco e anexos não têm criptografia própria. Backup automático periódico ainda pendente.
- Não autoriza dados reais: homologar Windows, proteção do dispositivo, ACLs, cópias externas, restauração, retenção e autorização de acesso com a empresa antes de produção.

## Pacote Windows x64 (0.9.0)

- Workflow Compilar Windows executa os testes, gera um pacote portátil com PyInstaller e roda um autoteste do executável isolado dos dados do usuário.
- Após uma execução bem-sucedida, baixe o artefato GauchaControle-Windows-x64 na aba Actions, extraia tudo e execute GauchaControle.exe. Mantenha _internal junto ao executável.
- Consulte [instruções de homologação](docs/WINDOWS.md). Pacote de desenvolvimento sem assinatura digital; não é instalador nem autorização de uso com dados reais.

## Instalador Windows (1.0.0-rc3)

- O workflow Compilar Windows gera também o instalador Inno Setup em português, por usuário, sem exigência de administrador por padrão.
- O instalador cria atalhos, permite desinstalação pelo Windows e não apaga a pasta de dados. O workflow testa instalação silenciosa, autoteste, reinstalação e desinstalação com verificação de preservação de arquivo fictício.
- Após execução bem-sucedida, baixe GauchaControle-Instalador-Windows-x64 nos artefatos. Consulte [roteiro de homologação](docs/HOMOLOGACAO.md).
- Candidato de testes não assinado digitalmente, sem autorização para dados reais.

## Privacidade

O repositório contém apenas código e documentação. Nunca incluir CPF real, documentos médicos, banco, backups, logs ou credenciais, mesmo em repositório privado. O SQLite padrão não cifra arquivos. Antes da produção, definir proteção do disco e dos backups, autenticação, auditoria, controle de acesso, retenção e restauração. A paleta é uma aproximação aprovada para a interface; o logotipo oficial ainda não foi disponibilizado.

## Correção da transição de login (1.0.0-rc3)

- Login e painel na mesma janela principal, sem raiz oculta; autoteste visual de primeiro acesso, senha incorreta, retorno e visibilidade do painel.
- Registro local de inicialização e erros, sem conteúdo clínico ou credenciais, em `logs/inicializacao.log` na pasta de desenvolvimento.
- Atualize sobre a instalação anterior; dados e conta preservados. Consulte HOMOLOGACAO.md para diagnóstico.

## Padronização de formulários (1.0.0-rc3)

- Novos registros e edições: nomes, matrículas, observações, números CAT e novos usuários em maiúsculas sem acentos. Senhas e arquivos não são transformados. Dados antigos não são reescritos em massa; cadastros equivalentes são bloqueados e devem ser conciliados manualmente. Buscas e filtros textuais toleram acentos e maiúsculas/minúsculas. Filtros de unidade/cargo agrupam variantes de grafia equivalentes, sem mesclar IDs.
- CPF com máscara progressiva, colagem e limite de 11 dígitos, preservando validação e zeros à esquerda.
- Campos obrigatórios com asterisco e cor vermelha; emissão de CAT e duração de afastamento marcadas conforme a situação. Sem mudança no esquema.


## Etapa de desenvolvimento local (1.0.0-rc4)

- Compilação Windows somente manual (`workflow_dispatch`); não gera instalador a cada push. Homologar no Ubuntu antes da build final.
- Novo módulo Médicos: nome, CRM e UF obrigatórios, especialidade opcional, situação ativa/inativa; CRM único por UF.
- Atestados: médico e CID-10 opcionais. Cadastro de médico em modal, preservando os campos preenchidos; descrição CID e identificação do médico preservadas como snapshot.
- Dicionário local CID-10: obtenha o arquivo oficial `CID10CSV.zip` (DATASUS, versão 2008) em https://www2.datasus.gov.br/cid10/V2008/downloads/CID10CSV.zip e importe pelo modal. A tabela ainda não é distribuída com o código; depois da importação a consulta funciona offline. Pesquisa por código (com/sem ponto) e termos da descrição. Não sugere diagnósticos. Códigos sem nenhuma descrição na fonte não são importados. Não inclui atualizações posteriores da CID-10 automaticamente.
- Após salvar, o cartão permite Continuar (editar o mesmo registro, sem duplicá-lo) ou Limpar progresso (iniciar outro). Formulários permanecem em memória ao alternar módulos; seleção de outro registro, fechamento e restauração não preservam rascunhos.
- Banco migra do esquema 4 para 5; registros antigos permanecem com CID e médico vazios. Backups v3/v4 são migrados na restauração; novos backups incluem médicos e catálogo.
- CID é dado sensível, não exportado nos relatórios gerais. Registrar somente se informado e se houver autorização/base legal apropriada; somente dados fictícios até homologação de segurança.


## RC5 — Médico por nome e CID manual

- Apenas nome obrigatório; o identificador interno distingue homônimos. A confirmação permite reutilizar cadastro existente ou criar outro profissional. CRM/UF/especialidade históricos preservados, não exigidos na interface.
- CID manual pode ser cadastrado mesmo com catálogo vazio, código e descrição conferida obrigatórios, origem manual identificada. Sintaxe CID-10 e códigos-base CID-11 aceitos; não é validação clínica nem cobertura completa de CID-11. Importações não sobrescrevem entradas manuais.
- Vários CIDs por atestado, sem multiplicar afastamentos. Código e descrição históricos mantidos por vínculo. Banco migra para esquema 6; backups v3–v5 são migrados.
- Fonte alternativa de CSV: https://www.wandersonepidemiologista.com/en/cid10 . Baixe CID-10-CATEGORIAS.CSV e CID-10-SUBCATEGORIAS.CSV; compacte os dois em CID10CSV.zip antes de importar. Fonte externa não validada integralmente neste ambiente.
- Build Windows continua manual. Testes com dados fictícios.

## RC6 — Usabilidade de formulários

- Observações do atestado são o último campo de preenchimento, depois do CID e médico e antes das ações de salvar. Fundo cinza #E0E3E2, borda #929A96 e texto escuro para aumentar a distinção do formulário.
- Seletores readonly dos cadastros, atestados, CAT, relatórios e modais abrem ao clicar no texto, fundo ou seta. Campos desabilitados permanecem bloqueados; campos editáveis mantêm a digitação. Suporte a teclado nos seletores readonly.
- Sem migração de banco ou novas dependências. Build Windows continua exclusivamente manual; homologar no Ubuntu.


## RC7 — Seleção múltipla de CID, clipboard e documentos da CAT

- Dicionário permite marcar/desmarcar códigos com clique ou espaço, mantendo a seleção ao pesquisar outros termos. A lista à direita permite remover códigos; Confirmar seleção aplica o conjunto e Cancelar preserva o formulário anterior.
- Atestados e CAT: janela de anexos permite colar imagens reais da área de transferência por Ctrl+V ou botão Colar imagem. Converte para PNG sem metadados, sem criar arquivo temporário de imagem. Não importa links, texto ou listas de caminhos.
- Pillow >=11.2.1; Linux precisa de xclip (X11) ou wl-clipboard (Wayland) para a leitura de imagem. Windows usa o clipboard nativo. A origem precisa oferecer dados de imagem, não apenas link.
- CAT: observações opcionais normalizadas e anexos separados dos do atestado. Salvar e anexar ou abrir anexos de uma CAT existente. Auditoria, diagnóstico e backups incluem ambos. Limites mantidos: 10 MiB por arquivo, sem teto total desde 1.0.0; imagem colada até 25 megapixels.
- Migração do esquema 6 para 7, backups anteriores preservados na restauração. Compilação Windows exclusivamente manual. Homologar com dados fictícios.


## RC8 — Filtros, exclusão de atestado e nome da conta

- Anexos: Concluir encerra a janela; arquivos são gravados ao adicionar/colar. Salvar no PC exporta uma cópia sem retirar o anexo do banco.
- Busca textual preservada. Filtros combináveis nos históricos de atestados e CAT, cadastros e médicos, seleção de funcionário/atestado e origem no dicionário CID. Unidades/cargos incluem cadastrados e valores históricos; filtros comparam grafias normalizadas. Relatórios mantêm seus filtros e ganham limpeza.
- Excluir atestado disponível na edição com confirmação. Exclui anexos próprios e vínculos CID na mesma transação, mantém catálogo CID e funcionário, registra auditoria. Bloqueia exclusão de qualquer atestado com CAT vinculada. Backups anteriores não são alterados. IDs de atestados não são reutilizados enquanto presentes na auditoria.
- Configurações: alteração do nome da conta mediante senha atual, sem alterar senha. Atualiza o usuário da sessão; auditoria anterior preservada.
- Sem alteração de esquema ou dependências. Build Windows continua manual.


## Experimento de interface — rc8-modal1

Branch isolada `experimento/layout-modais`, derivada da RC8. O experimento foi aprovado e incorporado à main na RC9. Nenhuma alteração de banco, dependências ou workflow de compilação.

- Funcionários, unidades, cargos, médicos, atestados e CAT: listas e filtros como tela principal. Novo cadastro e Editar selecionado abrem um modal com rolagem; duplo clique ou Enter sobre a linha também abre a edição. Selecionar uma linha com clique simples não altera o formulário.
- Voltar à lista (ou fechar pelo X) mantém o formulário em memória; Retomar formulário reabre o progresso. Abrir outro registro pede confirmação se existir formulário retido. Continuar após salvar mantém a edição; Limpar progresso fecha o formulário e retorna à lista.
- Atestados: retirados somente os filtros de unidade/cargo do seletor de funcionários no formulário. Histórico continua com filtros. Busca de funcionário e seleção permanecem.
- Modais internos de CID, médico, anexos e confirmação utilizam o editor como pai; o foco modal retorna ao formulário ao fechá-los.
- Testar com dados fictícios. Usar o mesmo banco de desenvolvimento é possível porque o esquema continua 7, mas alterações nos registros são compartilhadas entre branches; faça backup antes de experimentar.


## RC9 — Interface aprovada e exclusões

- Layout de listas e modais aprovado, integrado à main.
- CAT: sem filtros de unidade/cargo dentro do modal; todos os atestados podem ser vinculados, independentemente do motivo. A escolha cabe à operadora responsável; não implica enquadramento legal automático nem transmissão oficial. Filtros da lista mantidos.
- Médicos, unidades e cargos: exclusão física sem vínculos; com vínculos, situação Excluído, sem novos vínculos ou edição do cadastro excluído. Identificação histórica preservada. Unidades/cargos usam vínculos atuais e correspondência normalizada do nome histórico (o esquema anterior não guardava IDs históricos desses catálogos). Nomes de unidades/cargos excluídos mas retidos continuam reservados pela unicidade.
- Funcionário: confirmação com contagem de atestados, CATs e anexos; exclusão definitiva em uma transação, inclusive CATs emitidas e vínculos de CID. Catálogos compartilhados, auditoria, backups anteriores e cópias exportadas não são apagados. A empresa deve aprovar a retenção de documentos antes da exclusão real.
- Migração de esquema 7 para 8, compatibilidade de restauração de backups anteriores. Backup antes de atualizar. Nenhuma dependência nova. Build Windows somente manual.

## RC10 — Desempenho da navegação

- Formulários dos seis módulos de cadastro são construídos sob demanda, apenas na primeira abertura, mantendo rascunhos na sessão. Listas são carregadas primeiro.
- Reutilização de listas e formulários em memória: só atualizar ao retornar se houver nova revisão de auditoria ou mudança de data. Restauração de backup invalida o cache. Relatórios, backup, configurações e painel continuam consultados ao abrir.
- Indicador estático de carregamento antes da montagem; conteúdo revelado após processamento do layout. Sem threads de Tkinter, sem percentual artificial. Consultas extensas ainda podem ocupar a interface durante a execução.
- Evita reconstruir opções de filtros inalteradas e consultas ao banco a cada tecla na lista de médicos; inserção de resultados nos seletores em lote.
- Log local de duração de navegação em ms (inicializacao.log), sem conteúdo dos registros. Sem alteração de esquema ou dependências. Compilação Windows manual.

## RC11 — Visão geral operacional

- Indicadores compactos, quatro por linha quando há espaço, com adaptação à largura. Indicadores mensais referem-se ao mês atual; o calendário pode navegar independentemente entre meses.
- Calendário mensal em Canvas nativo, com faixas inclusivas, divisão entre semanas/meses, cores de situação, rolagem e detalhes ao passar o mouse. Comparecimentos aparecem em cinza, sem contabilizar afastamento. Nome, unidade/cargo histórico, tipo/motivo e período; não exibe CPF, CID ou observações clínicas.
- Retornos previstos hoje e próximos sete dias, unindo afastamentos sobrepostos ou consecutivos, CATs pendentes e documentos sem anexo (todos os períodos). Retorno é previsão, não liberação médica; ausência de anexo não indica irregularidade.
- Painel reaproveitado em memória, cabeçalhos fixos e sem indicador de espera em listas já atualizadas. Alterações auditadas, mudança de data e restauração invalidam o cache; botão Atualizar painel força consulta. Sem dependências nem migração de banco. Build Windows manual.

## RC12 — Desempenho, sem novas funcionalidades

- Importação dos módulos de tela sob demanda; rotinas de backup e diagnóstico não são importadas no login. Mantém o scrypt e todas as regras de segurança.
- Rolagem nativa Tk/ttk na página e nos editores, sem os bindings globais por CTkScrollableFrame. Estrutura interna do editor criada apenas no primeiro uso. Cards do painel usam frames e rótulos nativos (bordas retas), preservando valores e layout.
- Seletores só reconstroem menus nativos quando abertos e valores mudaram. Filtros leem opções uma vez por renderização. Busca CID filtra e limita resultados via SQLite (descrições normalizadas na gravação). Tabelas compartilhadas evitam redesenho idêntico.
- Diagnóstico de tempos em logs/inicializacao.log: importações, janela, banco, login (sem tempo de digitação), estrutura do painel, painel exibido, navegação, construção de formulário e exibição do modal. Sem conteúdo de prontuários ou credenciais.
- Para medir a abertura, execute `python main.py` separadamente de `python -m pytest -q --durations=15`. Não há build Windows nesta etapa, nem alterações no esquema ou dependências. Ganhos reais devem ser medidos em Linux e Windows; não há promessa de latência específica.


## Experimento RC13-native1 — Renderização nativa

Branch experimento/desempenho-nativo, derivada da RC12. Mantém regras de negócio, esquema 8, autenticação, dependências e funcionalidades. Substitui frames, labels e botões estáticos por Tk nativo; campos de entrada, seletores, caixas de seleção, textos editáveis e janelas continuam CustomTkinter. A paleta é mantida; bordas, fontes no Linux e dimensões podem diferir. A escala dos widgets nativos é obtida na inicialização do interpretador Tk.

Evita desmontar e remontar o contêiner durante o indicador de espera. Log de montagem, layout, mapeamento de modal e retorno ao ciclo idle, além dos tempos RC12. Tempo de navegação em cache não equivale ao tempo de pintura do compositor. Benchmark isolado: python scripts/benchmark-ui.py (três rodadas de widgets fictícios, sem acessar o banco de produção).

O experimento foi integrado à main como RC13 após homologação de desempenho no Windows. O workflow comparativo permanece na branch experimental.


## RC13 — Homologação de desempenho

- RC13-native1: 123 testes aprovados em Linux/Xvfb (13,88 s); 121 aprovados e 2 ignorados no GitHub Actions Windows, com autoteste do executável aprovado.
- Medições no computador Windows de homologação: banco 3 ms, autenticação 193 ms, painel após login 335 ms, primeira navegação 74–226 ms, navegação em cache 4–18 ms, criação + exibição de modal de atestado 210 ms e de cadastro 101 ms. A operadora de desenvolvimento confirmou a fluidez visual. Não são garantias de latência para outros computadores ou bases maiores.
- No Ubuntu/Wayland, o benchmark Tk puro apresentou cerca de 5,2 s de layout contra 2,1 ms no Xvfb; forte evidência de gargalo no ambiente gráfico. Usar Xvfb para a suíte automatizada; não há migração de tecnologia.
- Inclui correção da criação do log no primeiro acesso do Windows e teste de regressão, ainda a validar na versão integrada. Sem alteração de esquema/dependências ou liberação para dados reais. Build de instalador continua manual; nenhuma build disparada na integração.

## 1.0.0 — Preparação da distribuição

O executável Windows inicia em `%LOCALAPPDATA%\SSTControl\Producao` (conta, banco, log e backups preventivos). Não importa automaticamente bases de teste. O código-fonte e o executável com `--homologacao` continuam em Desenvolvimento. O instalador não remove a base operacional. O catálogo CID deve ser importado uma vez usando o ZIP conferido, sem copiar a base de desenvolvimento. Não redistribuímos o catálogo sem confirmar os direitos. O autoteste agora restaura todas as 11 tabelas operacionais e compara conteúdo, anexos, auditoria e conta local separada. Limite de 10 MiB por arquivo; sem teto total de anexos ou tamanho fixo para novos backups. Monitorar espaço livre. O backup substitui a base, preserva uma cópia anterior e não inclui credenciais ou arquivos externos. O instalador permanece condicionado à homologação e é compilado somente por ação manual.

### Capacidade de anexos e backups 1.0.0

Novos backups usam snapshot SQLite em disco e leitura/escrita em blocos de 1 MiB. Arquivos protegidos usam o formato SSTBACKUP2 (AES-256-CTR + HMAC-SHA256 sobre cabeçalho e ciphertext, com chaves distintas derivadas por scrypt); sem senha mantém o formato PLAIN1 e checksum SHA-256. Formato Fernet SSTBACKUP1 antigo continua importável dentro de seu limite histórico de 128 MiB. Versões anteriores não leem SSTBACKUP2. Antes da restauração, valida-se a autenticação/checksum e o esquema; nenhum dado é aplicado se houver corrupção. Cópias temporárias privadas no disco local são removidas ao concluir ou tratar falhas, mas uma interrupção abrupta pode deixar temporários; proteção de disco e ACLs continuam necessárias. Espaço livre suficiente para o snapshot, arquivo de backup e, na restauração, a cópia preventiva e arquivos transacionais é necessário. Bancos maiores podem demorar e a interface ainda aguarda o término da operação. Testes de regressão criam 140 MiB de anexos fictícios, com e sem senha, e recuperam ambos os tipos de anexos em outra base. Sem alteração de esquema ou dependências.

### Ícone Windows

A compilação da versão 1.0.0 utiliza `app/assets/GauchaControle.ico` como recurso do executável e do instalador. Adicione o ICO autorizado conforme `app/assets/README.md` antes de disparar o workflow manual. O atalho e o menu Iniciar herdam o ícone do executável. Nenhuma alteração nos dados ou dependências.

## 1.1.0 — Importação de funcionários e visualização de imagens

Atualização sobre 1.0.0: mesmo AppId do instalador, pasta de produção, esquema 8 e formato de backup. Fazer backup antes de atualizar. Anexos JPG/PNG podem ser vistos no próprio sistema por duplo clique ou Visualizar, com ajuste e zoom, sem extrair para disco. PDF continua com Salvar no PC. Importação local XLS/XLSX: Nome e CPF obrigatórios, Unidade/Cargo/Matrícula opcionais. Selecionar a unidade quando não há coluna Unidade; em arquivos mistos preencher a coluna Unidade por linha. Se não há cargo, autorizar NAO INFORMADO. Cód Emp não é matrícula. Conferir prévia, novos cadastros apenas, CPFs existentes e conflitos preservados, nenhuma exclusão. Unidade/cargo novos só são criados para linhas novas válidas. Não incluir planilhas de funcionários no repositório. Dependência xlrd para XLS legado. Build manual após testes.

O importador aceita o cabeçalho Descrição cargo dos relatórios de folha. Descrição Dpto identifica arquivos com várias lotações; os departamentos conhecidos são mapeados para unidades operacionais explícitas. Os demais ficam pendentes até informar Unidade na planilha (essa coluna tem prioridade). Não deduzir unidade ou situação funcional pelo cargo ou por afastamento. Nenhum dado real é incluído nos testes ou repositório.

## Desenvolvimento 2.0 (branch `develop/v2`)

Versão cliente-servidor em desenvolvimento na branch `develop/v2`, **sem homologação Windows nem autorização para produção ou dados reais**. As Entregas 1 a 3.1 foram homologadas manualmente em Linux. A Entrega 3 (atestados, CATs e anexos pela API) está descrita em [docs/v2/ENTREGA3.md](docs/v2/ENTREGA3.md).

A [Entrega 3.1](docs/v2/ENTREGA3_1.md) acrescenta seletores, anexos no próprio formulário, personalização de tabelas e a importação do CID-10 em Configurações. Ela leva o banco ao **schema 13**, que versões anteriores não abrem: migre uma cópia, como descrito nesse documento. As Entregas 3 e 3.1 foram aprovadas em 29/12/2026.

A [Entrega 4](docs/v2/ENTREGA4.md) acrescenta a Visão geral com indicadores, calendário e gráficos, e o módulo Relatórios com exportação em Excel e PDF, sem mudança de schema. O funcionamento foi homologado manualmente em Linux; a [Entrega 4.1](docs/v2/ENTREGA4_1.md) refinou o visual dessas duas telas. O resultado das duas foi homologado em 29/12/2026 ([checkpoint](docs/v2/CHECKPOINT_ENTREGA4_1.md)). A Entrega 5 não foi iniciada até essa data.

A [Entrega 5](docs/v2/ENTREGA5.md) acrescenta o backup manual criptografado, as quatro abas de Configurações, a recuperação administrativa de acesso, o horário operacional de Brasília e a preparação da [implantação no servidor](docs/v2/IMPLANTACAO_SERVIDOR.md), **sem implantar**. Leva o banco ao **schema 14** (migre uma cópia). Homologada manualmente em Linux em 30/12/2026 ([checkpoint](docs/v2/CHECKPOINT_ENTREGA5.md)); Windows e produção não homologados.
