# Gaúcha – Controle de Atestados 1.0.0

Para o instalador e o roteiro de testes, consulte [HOMOLOGACAO.md](HOMOLOGACAO.md).

## Pacote portátil de homologação (Windows x64)

1. Baixe o artefato GauchaControle-Windows-x64 da execução bem-sucedida do workflow Compilar Windows, na aba Actions do repositório. Pode ser necessário entrar na sua conta GitHub.
2. Extraia todos os arquivos do ZIP para uma pasta local. Não execute dentro do ZIP.
3. Abra GauchaControle.exe com o argumento --homologacao para testar. Mantenha a pasta _internal junto ao executável.
4. Crie a conta local no primeiro acesso. Use apenas dados fictícios.
5. Teste todos os módulos e as operações de backup e restauração.

Não é necessário instalar Python. O pacote ainda não é um instalador e não possui assinatura digital. Se o Windows ou a política da empresa bloquear a execução, solicite avaliação ao responsável de TI; não desative as proteções.

Os dados ficam fora do pacote, no perfil do usuário. Execução normal: %LOCALAPPDATA%\SSTControl\Producao\dados\controle.db. Com --homologacao: %LOCALAPPDATA%\SSTControl\Desenvolvimento\dados\controle.db.
A conta de acesso está em seguranca.db na mesma pasta.
Substituir a pasta do programa não remove os dados. Faça backup antes de atualizar.

## Compilação local alternativa

Em Windows x64 com Python 3.12 instalado, na raiz do repositório:

    py -3.12 -m venv .venv
    .\.venv\Scripts\Activate.ps1
    python -m pip install -r requirements-build.txt
    python -m pytest -q
    .\scripts\build-windows.ps1

Resultado em dist\GauchaControle. A automação executa testes e um autoteste do binário em um banco temporário, incluindo autenticação, relatórios, anexos e backup. Não substitui a homologação visual no Windows 10 e 11.

## Antes de produção

Não introduza dados reais neste pacote. A empresa deve validar o armazenamento, ACLs, criptografia do disco, backups, política de acesso, retenção e restauração. O PIN de seis dígitos sem bloqueio e backups sem senha são preferências de desenvolvimento e oferecem proteção limitada. O instalador candidato está disponível após compilação bem-sucedida; a homologação de segurança permanece pendente.
