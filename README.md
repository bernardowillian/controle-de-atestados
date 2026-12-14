# Gaúcha – Controle de Atestados

Versão 0.1.0 | Fundação técnica | Windows | Português (Brasil)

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

## Testes

```powershell
.\.venv\Scripts\python.exe -m pytest -q
```

Os testes usam pastas temporárias, não o banco local.

## Escopo da versão

- Janela principal, tema verde/laranja e navegação.
- Dashboard com contagens do banco local, sem dados simulados.
- Estrutura SQLite inicial, versionamento de esquema e regras de datas.
- Telas dos demais módulos identificadas como não implementadas.

Próximas etapas: cadastros de unidades, cargos e funcionários; lançamento de atestados; CAT; relatórios; proteção de dados, backups, homologação e instalador.

## Privacidade

O repositório contém apenas código e documentação. Nunca incluir CPF real, documentos médicos, banco, backups, logs ou credenciais, mesmo em repositório privado. O SQLite padrão não cifra arquivos. Antes da produção, definir proteção do disco e dos backups, autenticação, auditoria, controle de acesso, retenção e restauração. A paleta é uma aproximação aprovada para a interface; o logotipo oficial ainda não foi disponibilizado.
