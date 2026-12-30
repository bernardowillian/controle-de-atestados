# Plano de Implementação — Controle de Atestados 2.0

Organizado em 7 entregas incrementais. Cada entrega contém critérios objetivos de aceitação, testes, dependências e condições para avançar. Nenhuma implementação foi realizada nesta etapa de documentação.

A suíte de 149 testes da v1.1.0 é preservada como referência de regressão, adaptada quando necessário, e acrescida de testes específicos da arquitetura multiusuário.

## Ambiente de desenvolvimento (Entrega 1)

A Entrega 1 deverá ser implementada e testada inicialmente no computador de desenvolvimento:

- Não alterar o servidor Ubuntu da empresa.
- Utilizar banco exclusivamente de desenvolvimento.
- Utilizar dados fictícios.
- Utilizar configurações independentes de produção.
- Permitir testes HTTP exclusivamente em loopback no ambiente local.
- Validar HTTPS com certificado de teste confiável antes da conclusão da entrega.
- Nunca desabilitar a validação TLS no cliente.
- Não expor a API na rede externa.
- Não acessar bancos operacionais existentes.

A implantação no servidor da empresa ocorrerá em uma etapa posterior.

---

## Entrega 1 — Fundação do backend e primeiro fluxo cliente-servidor autenticado

**Objetivo:** Colocar o backend FastAPI/Uvicorn rodando, com SQLite acessado exclusivamente por ele, e permitir que o cliente desktop se autentique com todas as proteções fundamentais de autenticação. Implementar e testar inicialmente no computador de desenvolvimento (banco de desenvolvimento, dados fictícios, loopback).

### Escopo

- Estrutura do projeto backend em `/opt/controle-de-atestados/`.
- Servidor Uvicorn (processo único) com FastAPI.
- API REST versionada em `/api/v1/`.
- Conexão com SQLite em modo WAL, foreign keys, busy timeout, `BEGIN IMMEDIATE` (reaproveitado de `app/database/connection.py`).
- **Proteções de autenticação (parte desta entrega):**
  - Hash scrypt com salt individual por conta.
  - Proteção contra tentativas excessivas de login.
  - Tokens opacos, revogáveis e com expiração.
  - Armazenamento somente do hash dos tokens no servidor.
  - Tokens mantidos em memória no cliente inicialmente.
  - Identificação individual do usuário.
  - Auditoria de autenticação e gerenciamento de contas.
  - Revogação de sessões após desativação ou redefinição do PIN.
  - Impedimento de desativação da última conta ativa.
  - Troca obrigatória de PIN após redefinição por outro usuário.
  - Criação segura da primeira conta, sem credenciais padrão embutidas.
  - Proibição de registro de credenciais e tokens nos logs.
- Cliente HTTP no desktop com operações de rede fora da thread principal do Tk; atualizações de widgets na thread principal da interface.
- Docker Compose independente das demais aplicações.
- Caddy reverse proxy HTTPS em `10.1.10.6:8445` apontando para `127.0.0.1:8002`.

### Critérios de aceitação

- Backend inicializa e responde em `/api/v1/` no servidor.
- Cliente desktop consegue conectar via HTTPS e autenticar um usuário.
- Token opaco é recebido e mantido em memória no cliente.
- Falha de credencial retorna erro adequado sem expor PIN nem indicar se a conta existe.
- Arquivo SQLite só é aberto pelo processo backend.
- Primeira conta criada sem credenciais padrão embutidas.
- Tentativas excessivas de login são bloqueadas.
- Auditoria registra eventos de autenticação e gerenciamento de contas.
- Última conta ativa não pode ser desativada.

### Testes

- Testes de unidade do backend (conexão, WAL, transações).
- Testes de autenticação (login válido, inválido, PIN inválido, conta inexistente sem vazamento).
- Teste de integração cliente-servidor (conexão HTTPS, recebimento de token).
- Teste de que o arquivo SQLite não é acessado diretamente pelo cliente.
- Teste de bloqueio por tentativas excessivas de login.
- Teste de criação da primeira conta sem credenciais padrão.
- Teste de impedimento de desativação da última conta ativa.

### Dependências

- Computador de desenvolvimento com Python e ferramentas de build.
- Banco exclusivamente de desenvolvimento; dados fictícios.
- Portas 8002 (localhost) e 8445 (Caddy) disponíveis no ambiente de teste local.

### Condição para avançar

- Primeiro fluxo autenticado cliente-servidor funcionando com todas as proteções de autenticação, no ambiente de desenvolvimento.

---

## Entrega 2 — Cadastros e importação de funcionários

**Objetivo:** Expor os cadastros de unidades, cargos, funcionários e médicos pela API, e permitir importação de funcionários a partir de planilhas XLS/XLSX.

### Escopo

- Endpoints CRUD de unidades, cargos e médicos (reaproveitado de `app/services/cadastros.py` e `app/services/medicos.py`).
- Endpoints CRUD de funcionários com validação de CPF (reaproveitado).
- Importação de funcionários: leitura local da planilha no cliente, envio de prévia e aplicação via API (reaproveitado de `app/services/employee_import.py`).
- Identificador imutável por usuário para auditoria.
- Controle de versão individual por registro editável.

### Critérios de aceitação

- Listar, criar, editar e inativar unidades, cargos, funcionários e médicos pela API.
- Validação de CPF e unicidade aplicadas pelo servidor.
- Importação de planilha com prévia e confirmação, preservando cadastros existentes.
- Auditoria registra o ator (usuário autenticado) em cada operação.

### Testes

- Testes de unidade dos serviços de cadastro adaptados ao backend.
- Testes de endpoints CRUD (200, 400, 404, 409).
- Teste de importação de planilha com CPF duplicado e conflito.
- Teste de auditoria com identificador do usuário.

### Dependências

- Entrega 1 concluída.

### Condição para avançar

- Cadastros e importação funcionando pela API com auditoria de ator.

---

## Etapa complementar 2.1 — Consolidação, interface e experiência

Não é uma oitava entrega. Consolida a Entrega 2 antes da Entrega 3: correções de auditoria, padrão visual reutilizável e 15 melhorias de uso. Registro em [ENTREGA2_1.md](ENTREGA2_1.md). Visual aprovado em 28/12/2026; `PADRAO_VISUAL.md` é obrigatório nas Entregas 3 a 7. **Entregas 2 e 2.1 encerradas** com homologação manual aprovada em 28/12/2026. A Entrega 3 aguarda orientação do responsável.

---

## Entrega 3 — Atestados, CATs, anexos e concorrência

**Objetivo:** Expor atestados, CATs e anexos pela API, com controle de sobreposição, versão individual por registro e idempotência.

### Escopo

- Endpoints de atestados: listar, criar, editar, excluir (reaproveitado de `app/services/atestados.py`).
- Controle de sobreposição de afastamentos com `OverlapError` (409 em conflito).
- Controle de versão individual por registro editável para evitar sobrescritas concorrentes.
- Endpoints de CATs (reaproveitado de `app/services/cats.py`).
- Endpoints de anexos BLOB: upload/download multipart, limite 10 MiB, validação de assinatura e SHA-256 (reaproveitado de `app/services/anexos.py`).
- Idempotência em operações reenviáveis após falha de conexão.
- Confirmação de salvamento na interface somente após resposta do servidor.
- Preservação de rascunhos em caso de falha de comunicação.

### Critérios de aceitação

- Criar/editar atestado com detecção de sobreposição.
- Exclusão bloqueada quando houver CAT vinculada.
- Upload e download de anexo com validação de tipo e tamanho.
- Duplo envio (idempotência) não duplica registros.
- Rascunho preservado no cliente após falha de rede.

### Testes

- Teste de sobreposição concorrente (duas gravações simultâneas).
- Teste de versão otimista / controle de versão por registro.
- Teste de upload de anexo inválido (extensão, tamanho, assinatura).
- Teste de idempotência (mesma operação reenviada).
- Teste de exclusão bloqueada por CAT vinculada.

### Dependências

- Entrega 2 concluída.

### Condição para avançar

- Atestados, CATs, anexos e concorrência funcionando com controle de versão e idempotência.

---

## Entrega 4 — Visão Geral, relatórios e exportações

**Situação em 29/12/2026:** escopo ampliado aprovado pelo responsável (23 requisitos), implementada, testada e **encerrada** com homologação em Linux (funcional e, após a 4.1, visual). Ver [ENTREGA4.md](ENTREGA4.md), que prevalece sobre o texto preliminar abaixo.

**Objetivo:** Redesenhar a tela de Visão Geral e expor relatórios agregados pelo servidor.

### Escopo

- Endpoints de Visão Geral: filtro por período (data inicial/final), atalhos mês atual/anterior, unidade, funcionário, cargo.
- Quantidade de funcionários afastados no período.
- Quantidade de dias de afastamento dentro do período, consolidação de sobrepostos sem dupla contagem.
- Distinção entre dias de afastamento e declarações de comparecimento.
- Tabela organizada para conferência.
- Exportação Excel (reaproveitado de `app/services/relatorios.py`).
- Preservação dos indicadores operacionais da tela atual (`app/services/overview.py`, `app/views/overview.py`).
- Redesenho da interface de Visão Geral no cliente (CustomTkinter/Tk preservado).

### Critérios de aceitação

- Visão Geral filtra por período, unidade, funcionário e cargo.
- Contagem de afastados e dias no período corretas, sem dupla contagem em sobreposição.
- Exportação Excel gerada com os dados filtrados.
- Indicadores do dashboard preservados.

### Testes

- Teste de agregação de dias com períodos sobrepostos.
- Teste de filtro por unidade/funcionário/cargo.
- Teste de exportação Excel com conteúdo esperado.
- Teste de desempenho da filtragem (meta preliminar: até 300 ms).

### Dependências

- Entrega 3 concluída.

### Condição para avançar

- Visão Geral e exportações funcionando com agregações no servidor.

---

## Entrega 4.1 — Refinamento visual

**Situação em 29/12/2026:** autorizada após a homologação funcional da Entrega 4; 29 requisitos implementados, testados e **homologados**. Entregas 4 e 4.1 versionadas juntas. A Entrega 5 não foi iniciada e não está autorizada. Ver [ENTREGA4_1.md](ENTREGA4_1.md).

---

## Entrega 5 — Infraestrutura, segurança de armazenamento, automação de backups e implantação

> **Superado.** O escopo aprovado da Entrega 5 passou a ser: infraestrutura preparada e testada
> em isolamento, backup **manual** criptografado, configurações, recuperação administrativa e
> armazenamento convencional, **sem** automação de backup, criptografia de armazenamento ou
> implantação. Ver [ENTREGA5.md](ENTREGA5.md). O texto original fica como registro.

**Objetivo:** Consolidar infraestrutura, automação de backups, criptografia de armazenamento e implantação no servidor. Homologação das proteções de segurança.

### Escopo

- Backups criptografados automatizados, incluindo banco operacional e contas de acesso (reaproveitado de `app/services/backups.py`).
- Cópia externa em dispositivo físico independente.
- Validação periódica de restauração.
- Proteção de arquivos temporários (`/armazenamento2/controle-de-atestados/tmp/`).
- Estudo de volume criptografado dedicado à aplicação no HD (sem alterar volumes das outras aplicações).
- Verificação de montagem do armazenamento antes de iniciar o serviço.
- Implantação no servidor Ubuntu 22.04 (Docker Compose + Caddy).
- Configuração de backups automáticos e cópia externa.
- Homologação das proteções de segurança (sessões, tokens, lockout, auditoria).

### Critérios de aceitação

- Backup automático executado e verificável.
- Restauração validada periodicamente.
- Serviço não inicia se armazenamento HD não estiver montado.
- Backups automáticos ativos e cópia externa configurada.
- Proteções de segurança homologadas no servidor.

### Testes

- Teste de backup e restore no servidor.
- Teste de expiração e revogação de token.
- Teste de bloqueio por tentativas excessivas.
- Teste de impedimento de desativação da última conta.
- Teste de montagem de armazenamento.

### Dependências

- Entrega 4 concluída.
- Infraestrutura do servidor (HD montado, Caddy, Docker Compose).

### Condição para avançar

- Backups, sessões e proteções de segurança funcionando no servidor.

---

## Entrega 6 — Homologação Windows, testes simultâneos e desempenho

**Objetivo:** Validar o cliente Windows, concorrência de múltiplos usuários e metas preliminares de desempenho.

### Escopo

- Empacotamento do cliente Windows (PyInstaller, fluxo já validado na v1.1.0).
- Homologação no Windows com autoteste do executável (reaproveitado de `app/services/selftest.py`, `main.py --self-test`).
- Testes simultâneos de múltiplos usuários conectados ao backend.
- Medição de desempenho contra metas preliminares:
  - Navegação em cache: até 50 ms.
  - Consulta de funcionários: até 200 ms.
  - Abertura de formulário em cache: até 250 ms.
  - Filtragem da Visão Geral: até 300 ms.
  - Salvamento sem anexos: até 500 ms.
  - Painel após autenticação: até 700 ms.
- Validação de certificados HTTPS nos clientes Windows e Python (sem desabilitar TLS).

### Critérios de aceitação

- Cliente Windows instala e roda sem Python no computador de destino.
- Múltiplos usuários simultâneos operam sem corromper o SQLite.
- Tempos de resposta dentro das metas preliminares (ou documentados com justificativa).
- Verificação TLS ativa em clientes.

### Testes

- Suíte de 149 testes adaptada (regressão).
- Testes de concorrência simultânea.
- Testes de desempenho (medição real das metas preliminares).
- Teste de instalação Windows silenciosa (reaproveitado do workflow `windows.yml`).

### Dependências

- Entrega 5 concluída.
- Computador Windows de homologação.

### Condição para avançar

- Homologação aprovada: cliente Windows, simultaneidade e desempenho válidos.

---

## Entrega 7 — Empacotamento, release e implantação

**Objetivo:** Gerar release, instalar no servidor de produção e colocar em operação.

### Escopo

- Build do instalador Windows (Inno Setup, fluxo já validado na v1.1.0 via `scripts/build-installer.ps1`).
- Release com notas de versão.
- Implantação no servidor Ubuntu 22.04 (Docker Compose + Caddy).
- Configuração de backups automáticos e cópia externa.
- Treinamento de usuários (Cintia, RH, estagiárias).
- Aviso de que dados reais dependem de aprovação de segurança e infraestrutura.

### Critérios de aceitação

- Instalador Windows gerado (assinado ou não, conforme v1.1.0).
- Release publicada com documentação.
- Serviço rodando em produção no Ubuntu 22.04.
- Backups automáticos ativos e cópia externa configurada.
- Usuários treinados e contas individuais criadas.

### Testes

- Teste de instalação em estação Windows de destino.
- Teste de backup/restore em ambiente de produção (homologação prévia).
- Teste de acesso simultâneo de usuários reais (dados fictícios até aprovação).

### Dependências

- Entrega 6 concluída.
- Aprovação de segurança e infraestrutura para dados reais.

### Condição para avançar

- Aprovação final para operação com dados reais (quando aplicável).

---

## Resumo do plano

| Entrega | Foco | Saída esperada |
|---------|------|----------------|
| 1 | Backend + autenticação (proteções completas) | API rodando, cliente autenticado via HTTPS, proteções de login ativas |
| 2 | Cadastros + importação | CRUD de catálogos e funcionários pela API |
| 3 | Atestados/CATs/anexos + concorrência | Documentos e anexos pela API, controle de versão e idempotência |
| 4 | Visão Geral + relatórios | Agregações por período, exportação Excel |
| 5 | Infraestrutura + backups + implantação | Backups automáticos, criptografia de armazenamento, produção no servidor |
| 6 | Homologação Windows + simultaneidade + desempenho | Cliente Windows validado, múltiplos usuários, metas de desempenho |
| 7 | Release + implantação | Instalador, release, produção em operação |

## Preservação dos testes existentes

- Os 149 testes da v1.1.0 são referência de regressão.
- Testes de regras de negócio puro (`app/services/dates.py`, `text_rules.py`, `atestados.py`, `cadastros.py`, etc.) são preservados e adaptados para rodar contra o backend.
- Novos testes são acrescentados para: autenticação multiusuário, concorrência, idempotência, endpoints de API, backup/restauração no servidor, sessões e tokens.

## Situação da Entrega 3

**Encerrada** em 29/12/2026, com homologação manual em Linux aprovada ([ENTREGA3.md](ENTREGA3.md)). A Entrega 4 não foi iniciada.

## Situação da Entrega 3.1

Refinamento da Entrega 3. **Encerrada** em 29/12/2026, com homologação manual em Linux aprovada ([ENTREGA3_1.md](ENTREGA3_1.md#17-encerramento-e-aprovação)), e versionada junto com a Entrega 3. A Entrega 4 não foi iniciada e aguarda autorização.

## Situação em 30/12/2026

Entregas 1 a 5 concluídas e homologadas em Linux. Entrega 6 (Windows, desempenho e falhas reais)
não iniciada; Entrega 7 (release e implantação) não iniciada. Pendências no
[checkpoint](CHECKPOINT_ENTREGA5.md#pendências).
