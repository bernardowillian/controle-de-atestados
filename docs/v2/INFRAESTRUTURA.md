# Infraestrutura — Controle de Atestados 2.0

## Servidor existente da empresa

| Item | Especificação |
|------|---------------|
| Sistema operacional | Ubuntu Server 22.04.5 LTS |
| Processador | Intel Xeon E5-2620 |
| Núcleos / threads | 6 físicos / 12 threads |
| Memória RAM | 7,7 GiB |
| SSD | ~240 GB |
| HD | ~1 TB |
| IP interno | `10.1.10.6` |
| Docker | Instalado |
| Docker Compose | Instalado |
| Caddy | Instalado |
| Aplicações existentes | ERP Contratos, Gaúcha Gestão |

**Restrição:** não interferir nas aplicações existentes (ERP Contratos e Gaúcha Gestão).

## Distribuição de diretórios

### SSD — `/opt/controle-de-atestados/`
- Código, configurações, scripts e ferramentas da aplicação.
- Imagens e camadas de execução Docker ficam na infraestrutura existente do Docker.

### HD — `/armazenamento2/controle-de-atestados/`
Toda informação operacional persistente deverá permanecer no HD:

| Diretório | Finalidade |
|-----------|------------|
| `/armazenamento2/controle-de-atestados/data/` | Banco de dados SQLite operacional (`controle.db`) |
| `/armazenamento2/controle-de-atestados/backups/` | Backups criptografados e cópias pré-restauração |
| `/armazenamento2/controle-de-atestados/logs/` | Logs do backend, Caddy e aplicação |
| `/armazenamento2/controle-de-atestados/tmp/` | Arquivos temporários (protegidos) |

## Portas e rede

| Serviço | Endpoint | Observação |
|---------|----------|------------|
| Backend (FastAPI/Uvicorn) | `127.0.0.1:8002` | Publicado exclusivamente no localhost do host |
| Caddy reverse proxy HTTPS | `10.1.10.6:8445` | Terminação TLS; acesso pela rede interna |
| API diretamente | Não exposta | Não expor diretamente à internet |
| Túnel externo | Não utilizado | Não Cloudflare Tunnel nem Ngrok |

**Validação de certificados:** HTTPS deve ser validado nos clientes Windows e Python, sem desabilitar a verificação TLS.

**Pendência:** portas, firewall e configuração definitiva precisam ser revalidados durante a implantação.

## Requisitos de inicialização

- Impedir inicialização do serviço caso o armazenamento esperado (`/armazenamento2/controle-de-atestados/`) não esteja montado.
- Toda informação operacional persistente no HD; código no SSD.

## Docker Compose

- Orquestração independente das demais aplicações da empresa.
- Não compartilhar volumes, redes nem portas com ERP Contratos nem Gaúcha Gestão.

## Estudo de segurança de armazenamento (pendente)

- Estudar volume criptografado dedicado à aplicação no HD.
- Sem alterar ou formatar os volumes das outras aplicações.

## Risco de hardware

O HD apresentou **SMART PASSED**, mas possui **80.991 horas de funcionamento**. Registrar o risco de falha e a necessidade de backup independente em dispositivo físico separado (ver `SEGURANCA.md`).

## Referências ao código existente

- Caminho do banco local na v1.1.0: `app/database/connection.py` (`connect`, `initialize`) e `app/paths.py` (`database_path`).
- Conta de acesso separada: `app/services/auth.py` (`account_path` → `seguranca.db`).
- Backup existente: `app/services/backups.py` (snapshot, criptografia, verificação, restauração).
- Armazenamento/permissões: `app/services/storage.py`.
