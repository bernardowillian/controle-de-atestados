# Requisitos — Controle de Atestados 2.0

Baseado na auditoria técnica da v1.1.0 e nas decisões arquiteturais aprovadas. Este documento lista requisitos funcionais e não funcionais. Não é implementação.

## Usuários e autenticação (decisões aprovadas)

- Contas individuais para Cintia, RH e eventuais estagiárias, cadastradas diretamente na versão 2.0.
- Todos os usuários terão **permissões operacionais iguais** nesta versão.
- Todos poderão acessar informações médicas, CID, observações e anexos.
- Qualquer usuário autenticado poderá criar e gerenciar outras contas operacionais.
- Autenticação por login e **PIN de exatamente seis dígitos ASCII**.
- Não desenvolver hierarquias complexas nem permissões personalizadas nesta versão.
- Diferenciar gerenciamento de contas operacionais da administração técnica do servidor.

## Requisitos funcionais por domínio

### Cadastros
- Unidades, cargos e funcionários com busca, edição, ativação/inativação e validação de CPF (reaproveitado de `app/services/cadastros.py`).
- Importação de funcionários a partir de planilhas XLS/XLSX (reaproveitado de `app/services/employee_import.py`), com prévia e aplicação apenas de novos cadastros, preservando existentes.
- Médicos com nome, CRM, UF e especialidade (reaproveitado de `app/services/medicos.py`).

### Atestados
- Registro de atestados médicos, odontológicos, de acompanhamento, comparecimento e outro.
- Seleção de funcionário, início e dias ou término, tipo, motivo, CID, médico e observações.
- Detecção de afastamentos sobrepostos com controle de versão individual por registro (evitar sobrescritas concorrentes).
- Documentos sem afastamento em dias podem ter duração opcional em minutos; declaração de comparecimento não gera dias de afastamento.

### CATs
- Controle interno de CAT vinculada a atestado (não transmite ao eSocial).
- Tipo inicial, reabertura ou óbito; situação pendente ou emitida com número e data.

### Anexos
- Anexos em BLOB no SQLite (PDF, JPG, JPEG, PNG), limite individual de 10 MiB, sem limite total arbitrário.
- Validação de assinatura de arquivo, SHA-256 e duplicidade (reaproveitado de `app/services/anexos.py`).

### Visão Geral (redesenho)

A tela deverá atender tanto à Técnica em Segurança do Trabalho quanto à responsável do RH.

- Filtro por data inicial e final.
- Atalhos para mês atual e mês anterior.
- Filtro por unidade.
- Filtro por funcionário.
- Filtro por cargo.
- Quantidade de funcionários afastados no período.
- Quantidade de dias de afastamento dentro do período.
- Consolidação de períodos sobrepostos **sem dupla contagem**.
- Distinção entre dias de afastamento e declarações de comparecimento.
- Tabela organizada para conferência.
- Exportação Excel.
- Preservação dos indicadores operacionais relevantes da tela atual (`app/services/overview.py`, `app/views/overview.py`).

### Relatórios e exportações
- Relatórios por período com filtros de unidade, funcionário, cargo, tipo, motivo e situação de CAT.
- Exportação Excel e PDF (reaproveitado de `app/services/relatorios.py`).
- CPF opcional nas exportações; observações clínicas não exportadas por padrão.

### Backup e auditoria
- Backups criptografados automatizados, incluindo banco operacional e contas de acesso.
- Cópia externa em dispositivo físico independente.
- Validação periódica de restauração.
- Auditoria de operações de gerenciamento de contas e acesso a informações sensíveis.
- Não registrar PINs, tokens ou conteúdo clínico nos logs técnicos.

## Requisitos não funcionais

### Desempenho (metas preliminares, não resultados medidos)
- Navegação em cache: até 50 ms.
- Consulta de funcionários: até 200 ms.
- Abertura de formulário em cache: até 250 ms.
- Filtragem da Visão Geral: até 300 ms.
- Salvamento sem anexos: até 500 ms.
- Painel após autenticação: até 700 ms.

### Arquitetura
- API REST versionada em `/api/v1/`.
- Comunicação HTTPS pela rede interna.
- Cliente HTTP com operações de rede fora da thread principal do Tk.
- Atualizações dos widgets exclusivamente na thread principal da interface.
- Cache em memória, carregamento sob demanda e agregações no servidor.
- Não implementar sincronização offline.
- Confirmar salvamentos na interface somente após confirmação do servidor.
- Preservar rascunhos em caso de falha de comunicação.
- Implementar idempotência nas operações que possam ser reenviadas após falhas de conexão.

### Banco de dados
- Versão 2.0 começará com uma base operacional nova.
- Não será necessário migrar bancos operacionais antigos da v1.1.0.
- Não implementar consolidação de múltiplos bancos.
- Preservar o esquema existente e evoluí-lo incrementalmente.
- Manter anexos em BLOB no SQLite.
- Manter limite individual de 10 MiB por anexo.
- Preservar mecanismos de auditoria existentes, adaptando a identificação do ator ao usuário autenticado.

### Infraestrutura
- Servidor Ubuntu Server 22.04.5 LTS existente.
- Docker e Docker Compose instalados; Caddy instalado.
- Não interferir nas aplicações existentes (ERP Contratos e Gaúcha Gestão).
- Toda informação operacional persistente no HD (`/armazenamento2/controle-de-atestados/`).
- Código e ferramentas no SSD (`/opt/controle-de-atestados/`).
- Impedir inicialização do serviço caso o armazenamento esperado não esteja montado.

### Segurança (proteções aprovadas)
- Reaproveitar algoritmo scrypt para armazenamento de PINs com salt individual por conta.
- Proteção contra tentativas excessivas de autenticação.
- Sessões com tokens opacos, revogáveis e com expiração.
- Armazenamento somente do hash dos tokens no servidor.
- Tokens mantidos em memória no cliente inicialmente.
- Identificação individual do usuário para auditoria.
- Não permitir consulta de PINs existentes.
- Redefinição de PIN com troca obrigatória no próximo acesso.
- Revogação de sessões após desativação ou redefinição de credenciais.
- Impedir desativação da última conta ativa.
- Criação segura da primeira conta, sem credenciais padrão embutidas.
- Proibição de registro de credenciais e tokens nos logs técnicos.
- Não considerar a auditoria SQLite imutável; impedir alterações arbitrárias da auditoria pela API.

## O que não será implementado nesta versão

- Módulo separado de vale-alimentação.
- Cálculo automático de desconto de vale-alimentação.
- Integração com sistema de ponto.
- Integração com Gaúcha Gestão.
- Sincronização offline.
- Fila de gravação.
- Hierarquias complexas de permissões.

## Pendências de validação (não são decisões de negócio)

- Uso de dados médicos reais depende de aprovação de segurança e autorização da empresa (condição obrigatória).
- Portas, firewall e configuração definitiva de rede precisam ser revalidados durante a implantação.
- Retenção, LGPD e autorização de acesso a dados médicos estão pendentes de definição pela empresa.

## Situação após a Entrega 3

Requisitos de Atestados, CATs e Anexos implementados conforme a matriz de [ENTREGA3.md](ENTREGA3.md#2-matriz-de-equivalência-com-a-v110). Visão Geral, relatórios e backup continuam pendentes.

## Entrega 3.1

Os 16 itens de usabilidade (UX31-01 a UX31-16) foram aprovados pelo responsável; a matriz está em [ENTREGA3_1.md](ENTREGA3_1.md#2-matriz-dos-16-itens). Configurações foi ativado **parcialmente**, só com CID-10. A melhoria da importação de funcionários foi adiada a pedido do responsável. Entregas 3 e 3.1 encerradas em 29/12/2026, com os 16 itens e a correção da prévia do CID aprovados em Linux.

## Entrega 4

Os 23 requisitos (VG-01 a VG-11 e REL-01 a REL-12) foram aprovados pelo responsável em 29/12/2026; a matriz está em [ENTREGA4.md](ENTREGA4.md#1-matriz-dos-23-requisitos). Ficaram fora: eSocial, controle de ponto, Gaúcha Gestão, cálculo de absenteísmo e melhoria da importação de funcionários. Implementados, testados e **homologados** em 29/12/2026 (aprovação integral após a Entrega 4.1).

## Entrega 4.1

Após a homologação **funcional** da Entrega 4, o responsável não aprovou o visual da Visão geral e dos Relatórios. Os 29 requisitos UX4-01 a UX4-29 foram aprovados integralmente em 29/12/2026; a matriz está em [ENTREGA4_1.md](ENTREGA4_1.md#8-requisitos). Não mudam regras de negócio, contratos de API, exportações nem schema. Implementados, testados e **homologados** em 29/12/2026.

## Entrega 5

Os 90 requisitos (INF, BKP, CFG, SEG, MON, REC, INT e VAL) e sua situação estão na matriz de [ENTREGA5.md](ENTREGA5.md#matriz-de-rastreabilidade-90-requisitos). Implementada em 29 e 30/12/2026; homologação manual em Linux aprovada em 30/12/2026, com situação individual por requisito (nem todos homologados). SEG-01 a SEG-04 valem na redação definitiva: armazenamento convencional, com permissões do Linux, sem criptografia do banco, do disco ou de volume; criptografia obrigatória nos arquivos de backup e HTTPS. Ficam superadas as propostas anteriores de backup automático, criptografia de HD, volume criptografado, alteração de partições e nuvem.
