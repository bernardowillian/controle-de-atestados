# Arquitetura — Controle de Atestados 2.0

## Visão geral

Aplicação desktop CustomTkinter/Tk (cliente) comunicando-se com um backend centralizado Python/FastAPI/Uvicorn por API REST sobre HTTPS. O SQLite permanece como banco de dados operacional, acessado **exclusivamente pelo backend**. Não são introduzidos ORM nem PostgreSQL sem necessidade comprovada.

## Decisões arquiteturais aprovadas (resumo)

As definições a seguir são decisões aprovadas pelo responsável pelo projeto e não aparecem como pendentes:

- Preservar a aplicação desktop CustomTkinter/Tk, identidade visual, navegação e otimizações RC10–RC13.
- Backend Python com FastAPI e Uvicorn, inicialmente um único processo Uvicorn.
- Manter SQLite, acessado exclusivamente pelo backend, sem ORM nem PostgreSQL.
- SQLite em modo WAL, conexões independentes por operação, transações curtas, foreign keys e busy timeout.
- `BEGIN IMMEDIATE` nas operações de gravação apropriadas.
- Nenhuma fila de gravação inicialmente; nenhuma sincronização offline.
- Controle de versão individual por registro editável para evitar sobrescritas concorrentes.
- Revisão global para invalidação de caches, não como único controle de concorrência por registro.
- Idempotência persistente para operações sujeitas a reenvio.
- Confirmação de salvamento somente após resposta positiva do servidor.
- Preservação de rascunhos em caso de falha de comunicação.
- API REST versionada em `/api/v1/`; comunicação HTTPS pela rede interna.
- Operações HTTP fora da thread principal do Tk; atualizações de widgets exclusivamente na thread principal.
- A v2.0 começará com uma base operacional nova; não há migração de bancos nem contas da v1.1.0.
- Não haverá módulo separado de vale-alimentação, integração com ponto nem com Gaúcha Gestão.

## Componentes

### Cliente (desktop, preservado)

- Tecnologia: CustomTkinter 5.2.2 + Tk nativo (mesma identidade visual e otimizações RC10–RC13).
- Entrada: `main.py` → `app/views/main_window.py` (`MainWindow`).
- Navegação, telas, formulários sob demanda, rascunhos, `FastScrollFrame`, `FullClickComboBox`, cache por revisão de auditoria — preservados de `app/views/`.
- Camada de serviço adaptada para cliente HTTP, com operações de rede **fora da thread principal do Tk** e atualizações de widgets **exclusivamente na thread principal da interface**.
- Cache em memória de tabelas de referência (unidades, cargos, médicos, funcionários, CID), invalidadas por revisão global do servidor.
- Carregamento sob demanda e agregações no servidor para evitar transferência de registros inteiros.

### Servidor (Ubuntu Server 22.04 LTS)

- Processo: Uvicorn (inicialmente um único processo) executando FastAPI.
- API REST versionada: `/api/v1/`.
- Banco de dados: SQLite em `/armazenamento2/controle-de-atestados/data/controle.db`, acessado exclusivamente pelo backend.
- Modo WAL, conexões independentes por operação, transações curtas, foreign keys ativas, `busy timeout`.
- `BEGIN IMMEDIATE` mantido nas operações de gravação apropriadas (reaproveitado de `app/database/connection.py`).
- Controle de versão individual por registro editável para evitar sobrescritas concorrentes.
- Revisão global para invalidação de caches (não como único controle de concorrência por registro).
- Código, configurações, scripts e ferramentas em `/opt/controle-de-atestados/` (SSD).
- Dados persistentes no HD: `/armazenamento2/controle-de-atestados/`.

### Proxy reverso

- Caddy instalado no servidor, terminando HTTPS em `10.1.10.6:8445`.
- Backend publicado exclusivamente em `127.0.0.1:8002` no host (não exposto diretamente à internet).
- Não utilização de Cloudflare Tunnel nem Ngrok.

## Fluxo de dados (texto)

```
[Cliente desktop CustomTkinter/Tk]
        | HTTPS (rede interna)
        v
[Caddy Reverse Proxy] 10.1.10.6:8445
        | HTTP localhost
        v
[FastAPI + Uvicorn] 127.0.0.1:8002
        | SQLite (WAL, conexão por operação)
        v
[/armazenamento2/controle-de-atestados/data/controle.db]  (HD)
```

## Reaproveitamento do código existente (referências reais)

| Camada | Arquivos existentes | Aproveitamento na v2.0 |
|--------|---------------------|------------------------|
| Banco / esquema / migrações | `app/database/connection.py` (SCHEMA, `connect`, `initialize`, migrações v1→v8, `next_record_id`) | Integral, adaptado para acesso exclusivo pelo backend |
| Regras de afastamento / sobreposição | `app/services/atestados.py` (`save_record`, `OverlapError`, `period`, `monthly_days`, `status`) | Integral (lógica), com gravação via API |
| Cadastros | `app/services/cadastros.py` (unidades, cargos, funcionários, CPF) | Integral (lógica), com gravação via API |
| CATs | `app/services/cats.py` (`list_cats`, `save_cat`) | Integral (lógica), com gravação via API |
| Anexos BLOB | `app/services/anexos.py` (assinatura, SHA-256, limite 10 MiB) | Integral (validação), leitura/gravação via HTTP multipart |
| CID-10 | `app/services/cid.py` (`import_catalog`, `search_cid`, `manual_code`) | Integral, endpoint de consulta |
| Médicos | `app/services/medicos.py` (`list_doctors`, `save_doctor`, `HomonymError`) | Integral, catálogo remoto |
| Datas | `app/services/dates.py` (`end_date`, `count_days`, `expected_return`) | Integral (puro, sem banco) |
| Relatórios / exportação | `app/services/relatorios.py` (`report`, `export_excel`, `export_pdf`) | Adaptação: agregações no servidor |
| Dashboard / Visão Geral | `app/services/dashboard.py`, `app/services/overview.py` | Adaptação: endpoints agregados |
| Importação funcionários | `app/services/employee_import.py` | Leitura local no cliente; aplicação via API |
| Auditoria | `app/services/audit.py` + triggers do banco | Adaptado: ator vem do usuário autenticado |
| Backup / restore | `app/services/backups.py` (snapshot, criptografia, verificação) | Adaptado para execução no servidor |
| Interface | `app/views/*` (18 módulos) | Integral, adaptada para cliente HTTP assíncrono |
| Armazenamento / permissões | `app/services/storage.py`, `app/paths.py` | Adaptado para Linux/servidor |

## O que não está na v2.0 (restrições de escopo)

- Nenhum módulo separado de vale-alimentação.
- Nenhuma integração com sistema de ponto.
- Nenhuma integração com Gaúcha Gestão.
- Nenhuma sincronização offline.
- Nenhuma fila de gravação inicialmente.
- Nenhuma hierarquia complexa de permissões.

## Pendências de validação (implantação, não decisão de negócio)

- Portas, firewall e configuração definitiva de rede precisam ser revalidados durante a implantação (ver `INFRAESTRUTURA.md`).
- O uso de dados reais depende de aprovação de segurança e autorização da empresa (condição obrigatória).
- Retenção, LGPD e autorização de acesso a dados médicos estão pendentes de definição pela empresa.

## Entrega 3 (implementada)

Atestados, CATs e anexos seguem o mesmo caminho tela → `ApiClient` → rotas → serviço do backend → SQLite. Anexos permanecem como BLOB. Detalhes em [ENTREGA3.md](ENTREGA3.md).

## Entrega 3.1 (implementada)

- Seletores (`record_selector.py`), diálogo de colunas (`columns_dialog.py`) e anexos integrados (`attachments_v2.py`) são componentes da interface sobre o mesmo `ApiClient`.
- Personalização de tabelas em `SmartTable`, somente na memória da janela, por sessão.
- Importação do CID: tela de Configurações → API → `app/services/cid.py`, em transação única.
- Prévia do CID: a API devolve todos os registros classificados; `cid_preview.py` pesquisa, filtra e pagina na memória da estação.
- Schema 13. Detalhes em [ENTREGA3_1.md](ENTREGA3_1.md).

## Entrega 4 (implementada)

- Regras de agregação em um único módulo do servidor (`app/services/gestao.py`), sobre um snapshot de leitura; o cliente só apresenta.
- Exportações montadas em memória pelo servidor (`app/services/exportacao.py`), protegidas por assinatura do conteúdo gerado.
- Sem tabelas novas: schema 13. Diagrama em [ENTREGA4.md §3](ENTREGA4.md#3-arquitetura).

## Entrega 4.1 (implementada)

- Somente apresentação: `app/views/page.py` reúne a página rolável e os painéis. API, regras, sessões, auditoria e schema inalterados.

## Entrega 5 (implementada, sem implantação)

- **Backup:** `services/sstbackup.py` (formato 3), `backend/backup_snapshot.py` (instantâneo pela
  API do SQLite e validação), `backend/backup_service.py` (uma operação por vez, vinculada à
  sessão que a pediu), `client/backup_flow.py` e `views/backup_v2.py`; ferramenta técnica
  `backend/backup_admin.py`. Substitui, na v2, o `services/backups.py` citado acima.
- **Schema 14:** tabelas `backups` (histórico e estado) e `preferencias` (por usuário).
- **Sistema:** `backend/routes/system.py`, `preference_service.py`, `recovery.py`,
  `health.py` (`/health/ready`), `services/operational_time.py` (America/Sao_Paulo).
- **Implantação:** `deploy/`, descrita em [IMPLANTACAO_SERVIDOR.md](IMPLANTACAO_SERVIDOR.md).
