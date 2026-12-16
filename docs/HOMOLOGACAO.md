# Gaúcha – Controle de Atestados 1.1.0

Versão 1.0.0 preparada para distribuição. Não introduzir dados reais até concluir a homologação funcional, recuperação de backup e aprovação de segurança pela empresa.

## Instalação

1. Baixe o artefato GauchaControle-Instalador-Windows-x64 da execução bem-sucedida do GitHub Actions. Extraia o ZIP e copie o arquivo GauchaControle-Setup-1.1.0-x64.exe para o computador autorizado.
2. Abra o instalador. Siga as instruções em português e escolha se deseja o atalho na área de trabalho.
3. Abra o programa pelo menu Iniciar ou pelo atalho. Crie a conta local com PIN de seis dígitos.
4. Não é necessário instalar Python ou ter internet para usar o programa.
5. O instalador não é assinado digitalmente. Se o Windows ou a política da empresa impedir a execução, solicite avaliação da TI. Não desative as proteções.

A instalação padrão é por usuário em %LOCALAPPDATA%\Programs\GauchaControle. O banco e a conta ficam em %LOCALAPPDATA%\SSTControl\Producao\dados. O instalador não os apaga ao atualizar ou desinstalar. Faça backup antes de atualizar.

## Roteiro de testes

- Abrir e fechar; conferir resolução, rolagem e menu recolhível.
- Criar conta, errar senha e entrar com a senha correta.
- Cadastrar unidade, cargo, funcionário e atestado fictícios.
- Testar busca dinâmica, períodos, CAT, relatórios XLSX e PDF.
- Adicionar PDF/imagem fictícia, salvar cópia e verificar anexos.
- Criar e verificar backups com e sem senha. Restaurar e conferir os registros.
- Conferir auditoria e diagnóstico.
- Fechar e reabrir. Confirmar persistência.
- Reinstalar a mesma versão; verificar preservação dos registros. Desinstalar apenas se autorizado; reinstalar e conferir os dados.
- Comunicar versão do Windows, resolução e eventual erro sem enviar dados pessoais.

## Liberação para produção

O instalador é candidato, não uma homologação de segurança. A empresa deve aprovar proteção do dispositivo e do perfil Windows, criptografia de disco, permissões, backups, retenção, acesso e restauração. PIN curto sem bloqueio e backup sem senha oferecem proteção limitada; banco e anexos não têm criptografia própria. Até essa aprovação, somente dados fictícios.

## Se o painel não abrir após entrar

Use o atalho Gaúcha - Controle de Atestados, não o arquivo Setup.
Se a versão anterior ficou aberta em segundo plano, finalize apenas GauchaControle.exe no Gerenciador de Tarefas antes de instalar a atualização. Não remova a pasta de dados nem as credenciais.

O log local fica em %LOCALAPPDATA%\SSTControl\Desenvolvimento\logs\inicializacao.log.
Ele registra etapas, tipos de exceção e posições no código, sem senhas nem conteúdo dos registros.
Envie somente as linhas da tentativa com falha, sem outros dados pessoais.

## Padronização de formulários

Teste cadastro com letras minúsculas e acentos, CPF digitado e colado, campos obrigatórios e condições da CAT. Dados antigos permanecem preservados até edição; não há mesclagem automática.

## Desenvolvimento RC4

Validar primeiro no Linux. A compilação Windows está desativada para pushes; use somente ao concluir as melhorias. Criar backup antes de atualizar. Testar importação oficial do CID-10, busca por descrição e código, médico novo dentro do atestado, cartão de confirmação, navegação preservando o formulário e restauração de backups antigos e novos.

## RC7

No Linux, valide seleção CID em buscas sucessivas, remoção e cancelamento. Copie imagem fictícia e cole por botão e Ctrl+V; valide ausência de imagem e duplicidade. Teste observações CAT, anexos separados e restauração. Instale xclip ou wl-clipboard conforme a sessão gráfica. Não gerar instalador nesta etapa.

## RC8

Testar filtros combinados com busca, unidades sem documentos, concluir anexos e salvar no PC, exclusão de atestado fictício com anexos/CID, proteção de atestado com CAT vinculada e alteração do nome da conta com senha correta e incorreta. Validar novo login. Sem build Windows.

## RC9

Validar modais aprovados, seleção de CAT de qualquer motivo, exclusão de cadastros sem vínculos, situação Excluído em cadastros vinculados e bloqueio de novos vínculos. Com dados fictícios, confirmar contagem, cancelamento e exclusão completa de funcionário com CAT emitida, CID e anexos. Conferir outros funcionários intactos e restauração do backup. Sem build Windows.

## RC10

Comparar primeira abertura e retornos aos módulos. Confirmar formulário criado sob demanda, retomar rascunho, atualização de dados após mudanças em outro módulo e restauração de backup. Verificar indicador de carregamento e tempos em logs/inicializacao.log. Sem build Windows.

## RC11

Validar indicadores compactos, calendário em meses diferentes, barras sobrepostas e períodos que cruzam semanas/meses, comparecimentos sem afastamento, tooltip, retornos consecutivos, CATs pendentes, documentos sem anexos, atualização após salvar e após restaurar. Medir navegação via log. Sem build Windows.

## RC12 — Desempenho

Fechar o sistema, iniciar separadamente com python main.py e comparar tempos do log local. Testar primeira abertura e retorno aos módulos, rolagem com mouse e barra em páginas e modais, busca CID e seletores grandes. Executar pytest -q --durations=15 separadamente. Não gerar instalador.

## RC13 — Desempenho validado

RC13-native1 aprovada na medição física Windows: painel após login 335 ms, primeira abertura dos módulos 74–226 ms, navegação em cache 4–18 ms. Suíte Linux/Xvfb: 123 aprovados em 13,88 s. Windows CI: 121 aprovados, 2 ignorados e autoteste do executável aprovado. A versão integrada inclui correção da criação do log (regressão a validar). Ainda realizar a homologação funcional e de segurança antes de dados reais. Compilação do instalador exclusivamente manual, não disparada nesta etapa.

## Liberação 1.0.0

Teste com o executável `--homologacao` antes de abrir normalmente. Confira a pasta de produção separada, crie a conta de produção somente após aprovação, importe somente o catálogo CID conferido, valide backup protegido e restauração em uma base de homologação. Não restaure backups de teste em produção. Limite de 10 MiB por anexo; sem teto total nem tamanho fixo de novos backups. Monitorar espaço livre e validar recuperação acima de 128 MiB com e sem senha. Cópias antigas continuam compatíveis; versões antigas não abrem backups criptografados SSTBACKUP2. O PIN local não substitui proteção do Windows, controle de acesso, criptografia de disco e política de retenção. Nenhum dado da empresa acompanha o pacote.

## Atualização 1.1.0

Crie e verifique um backup na versão instalada, feche o programa e execute o novo instalador no mesmo usuário/pasta, sem desinstalar. Abra com o mesmo login e confira registros, anexos, CIDs e CATs existentes. Teste duplo clique em imagens de atestado e CAT, zoom e retorno à lista; PDFs permanecem disponíveis por Salvar no PC. Em homologação, importe uma planilha fictícia XLS/XLSX com CPFs novos e existentes; confira unidade, NAO INFORMADO quando autorizado, conflitos, repetição da importação e preservação integral de atestados/anexos. Em produção, use as planilhas autorizadas localmente, após revisar a prévia e a distribuição das unidades.

Conferir importação com cabeçalhos Descrição cargo e Descrição Dpto, incluindo uma lotação não mapeada que deve permanecer pendente. A coluna Unidade explícita tem prioridade. Não inferir vínculo atual por departamento de afastamento ou aposentadoria.
