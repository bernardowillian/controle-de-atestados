# Matriz de rastreabilidade — Entrega 6

30/12/2026 · base `ffdb056` · redação oficial em [REQUISITOS_APROVADOS_ENTREGA6.md](REQUISITOS_APROVADOS_ENTREGA6.md) · análise em [DIAGNOSTICO_ENTREGA6.md](DIAGNOSTICO_ENTREGA6.md).

**IT** atendido com validação suficiente · **IV** implementado, falta validar · **PI** parcial · **NI** não atendido · **HP** depende de homologação presencial · **ID** depende da implantação · **PE** sem evidência para classificar.

IT não significa homologado no Windows: vale para o ambiente da evidência (Linux). Em requisitos de restrição, IT significa "respeitado até agora". Nenhum requisito recebeu ID ou PE como classe principal; dependências de implantação aparecem como complemento.

## Evidências compartilhadas

| Ref. | Evidência | Natureza |
|---|---|---|
| E1 | Árvore `ffdb056`; relatório da Entrega 5 (584 aprovados); 584 **coletados** nesta sessão | histórico + sessão |
| E2 | `tests/` (arquivos `test_*`); 95 executados nesta sessão: `test_delivery5_backup`, `test_v2_security`, `test_records_api`, `test_client_http`, `test_release_paths` | automatizado; os demais só histórico |
| E3 | `app/client/` (`http.py`, `config.py`, `worker.py`), `app/views/main_window.py` (saúde, rascunhos, revisão), `test_client_*`, `test_login_ui`, `test_entrega4_1_ui` | código + testes |
| E4 | `app/client/intents.py`, `app/backend/idempotency.py` | código + testes |
| E5 | `app/backend/auth_service.py`, `security.py`, `dependencies.py`, `routes/`, controle de versão em `records_service.py`/`catalog_service.py` | código + testes |
| E6 | `app/backend/backup_service.py`, `app/client/backup_flow.py`, `app/views/backup_v2.py`, `test_delivery5_backup/ui` | código + testes + homologação Linux |
| E7 | `app/services/sstbackup.py`, `backup_snapshot.py`, `backup_admin.py`, `test_full_restore`, `test_large_backup`, BACKUP_RESTAURACAO.md | código + testes + homologação Linux |
| E8 | `records_service.list_atestados/list_cats`, `services/atestados.py` | inspeção desta sessão |
| E9 | `ClientConfig.verify` (nunca desativa TLS), `backend/server.py` (só loopback), `dev_certs.py` | inspeção |
| E10 | `scripts/benchmark-*.py`; ENTREGA3 §11, 3_1 §13, 4 §10, 4_1 §9; RELATORIO_ENTREGA5 itens 53-54 | **histórico**, não repetido |
| E11 | `attachments_v2.py`, `reports_v2.py`, `image_preview.py`, `backup_flow.open_folder` | inspeção |
| E12 | PADRAO_VISUAL.md; capturas em `/hd/projetos-empresa/capturas/`; homologação manual Linux | manual |
| E13 | `app/database/connection.py`, `backend/audit.py` | código + testes |
| E14 | `installer/GauchaControle.iss`, `.github/workflows/windows.yml`, `scripts/build-*.ps1` (todos da 1.1.0) | inspeção; não executado |
| E15 | Verificação desta sessão: git, hashes dos bancos protegidos, backup preventivo | sessão |
| E16 | `scripts/validar-entrega3*.py`, `validar-entrega5.py`; registro de homologação em ENTREGA5.md | histórico |
| E17 | `deploy/`, `routes/health.py`, `scripts/testar-infraestrutura.py`, `test_delivery5_system` | código; infraestrutura histórica |
| E18 | Buscas desta sessão: sem `verify=False`, `eval`, `shell=True`, `pickle` ou chaves versionadas | sessão |
| E19 | `backend/recovery.py`, `cli.py`, RECUPERACAO_ADMINISTRATIVA.md, homologação Linux | código + testes + manual |
| E20 | `services/storage.py` (permissões só POSIX), `startup_log.py` | inspeção |
| E21 | Análise de importações desta sessão (cliente v2 e backend) | sessão |
| E22 | `requirements*.txt`, `deploy/requirements-server.txt`, `pip check`, coleta do pytest | sessão |
| E23 | `scripts/synthetic_data.py`, `gerar-planilhas-sinteticas.py`, `preparar-homologacao-entrega5.py` | código |

## 6.1 — WIN

| ID | Classe | Evidência | Lacuna ou validação | Dependência | Próxima ação |
|---|---|---|---|---|---|
| WIN-01 | HP | E14 | Cliente v2 nunca executado em Windows | INS-11 | Compilar v2 e validar em Windows 10 e 11 |
| WIN-02 | HP | E12 | Capturas só em Linux/Xvfb | INS-40 | Roteiro nas 4 resoluções |
| WIN-03 | HP | E12 | 100/125/150% nunca testados | INS-40 | Homologar escalas; revisar DPI se falhar |
| WIN-04 | HP | E12 | Padrão homologado só no Linux | — | Comparar com capturas de referência |
| WIN-05 | HP | E12; E2 | Janelas, menus e tabelas não vistos no Windows | — | Roteiro WIN |
| WIN-06 | HP | E11 | Diálogos nativos substituídos nos testes | — | Abrir/salvar no Windows |
| WIN-07 | PI | E11 | Só há visualizador interno de imagem; PDF apenas por "Baixar"; nada abre no aplicativo padrão | Decisão D2 | Confirmar interpretação e, se preciso, implementar abertura |
| WIN-08 | PI | E11; E2 | Exporta PDF/Excel; não há ação de abrir o arquivo | Decisão D2 | Mesma decisão de WIN-07; validar no Excel |
| WIN-09 | IV | E11 | Sem teste dirigido a caminhos com acentos e espaços no Windows | INS-40 | Teste automatizado e roteiro |
| WIN-10 | HP | E14 | PrivilegesRequired=lowest não exercitado com a v2 | INS-23 | Testar com conta comum |
| WIN-11 | HP | E9 | Sem HTTPS por rede local nem CA instalada em Windows | INS-25, INS-38 | Preparar CA e testar |
| WIN-12 | IV | E3; E11; E2 | Tratamento testado só no Linux | — | Cenários no Windows |
| WIN-13 | HP | E12 | Depende do gerenciador de janelas do Windows | — | Roteiro WIN |
| WIN-14 | IT | E1; E2 | Revalidar após alterações da Entrega 6 | — | Regressão Linux a cada etapa |

## 6.2 — PERF

| ID | Classe | Evidência | Lacuna ou validação | Dependência | Próxima ação |
|---|---|---|---|---|---|
| PERF-01 | NI | E10 | Benchmarks existem; não reproduzidos na Entrega 6 | — | Reproduzir antes de otimizar |
| PERF-02 | PI | E10 | Gargalos descritos na Entrega 4; disco no backup é hipótese | PERF-01 | Perfilar backend, SQLite, HTTPS e tela |
| PERF-03 | PI | E10 | p50/p95 parciais; p99 e recursos não sistemáticos | — | Ampliar a coleta dos scripts |
| PERF-04 | PI | E10 | Só 2.000 e 10.000; faltam 500, 25.000, 50.000 | — | Gerar massas sintéticas |
| PERF-05 | PI | E10 | 1/2/5/10 medidos em algumas operações e massas | PERF-04 | Completar a tabela de cenários |
| PERF-06 | NI | — | Sem registro de planos de execução | PERF-01 | EXPLAIN QUERY PLAN das consultas principais |
| PERF-07 | NI | E13 | Nenhuma revisão de índices com benefício medido | PERF-06 | Só criar índice com ganho medido |
| PERF-08 | PI | E8 | Listas carregam todo o histórico e filtram em Python | PERF-02 | Avaliar filtro/paginação no servidor |
| PERF-09 | IV | E8; E2 | Preservar em qualquer otimização; listas principais sem paginação | — | Testes de equivalência de resultados |
| PERF-10 | PI | E7; E10 | WAL e snapshot; contenção sob backup persiste | PERF-20 | Medir e reduzir |
| PERF-11 | IT | E3; E4; E5; E13 | Manter ao otimizar | — | Regressão |
| PERF-12 | IV | E10 | Sem reavaliação nas metas da E6 | — | Medir navegação (meta 300 ms) |
| PERF-13 | IV | E10 | Filtro acima da meta a partir de 5 clientes | PERF-08 | Medir contra 500 ms |
| PERF-14 | IV | E10 | Otimizado na 4.1; concorrência com 10.000 acima de 1 s | PERF-08 | Medir contra metas |
| PERF-15 | PI | E10 | PDF 10.000 em ~15,6 s (meta 15 s) e 503 com 5+ clientes | PERF-01 | Otimizar ou justificar |
| PERF-16 | IV | E3; E11 | Responsividade medida só no Linux | — | Medir no Windows |
| PERF-17 | IT | E3; E6 | Progresso em backup e exportação, homologado no Linux | — | Manter |
| PERF-18 | IV | E3; E4 | Bloqueio por ocupado; debounce não verificado em todas as buscas | — | Testar cliques e buscas consecutivas |
| PERF-19 | IT | E12 | Restrição vigente | — | Manter |
| PERF-20 | NI | E10 | p95 até ~4,5 s durante backup; causa não comprovada | PERF-01 | Instrumentar disco, CPU e travas |
| PERF-21 | NI | E10 | +3% a +11% com 5 clientes, não investigada | PERF-01 | Repetir A/B no mesmo ambiente |
| PERF-22 | NI | E10 | Nenhuma redução implementada | PERF-20 | Decidir após diagnóstico |
| PERF-23 | IT | E6; E7 | Restrição vigente | — | Testes de restauração após mudanças |
| PERF-24 | PI | E10 | RAM e temporários medidos; CPU não | — | Completar medição |
| PERF-25 | PI | Doc oficial; E10 | Metas ainda sem medição completa | PERF-04 | Tabela meta x medido |
| PERF-26 | NI | E10 | Sem antes/depois da E6 | PERF-01 | Fixar linha de base |
| PERF-27 | PI | E2 (test_cid_performance) | Só o CID tem proteção de desempenho | PERF-22 | Testes de regressão relevantes |
| PERF-28 | IT | E1; E2 | 584 coletados nesta sessão; aprovação integral é histórica | — | Suíte completa ao fim de cada etapa |
| PERF-29 | IT | E15 | Nenhum banco protegido alterado | — | Usar cópias e dados sintéticos |
| PERF-30 | NI | — | Relatório final não elaborado | PERF-25 | Relatório de capacidade |

## 6.3 — MULTI

| ID | Classe | Evidência | Lacuna ou validação | Dependência | Próxima ação |
|---|---|---|---|---|---|
| MULTI-01 | PI | E10; E16 | 2 clientes reais; 5 e 10 só em carga | — | Cenários funcionais com 5 e 10 |
| MULTI-02 | IV | E5; E16 | Não validado com 5/10 | — | Incluir no teste prolongado |
| MULTI-03 | IT | E5; E16 | — | — | Regressão |
| MULTI-04 | IT | E5 | Versão obrigatória nas mutações testadas | — | Regressão |
| MULTI-05 | IT | E5; E3 | — | — | Regressão |
| MULTI-06 | IV | E5 | Cobertura concorrente não mapeada por cadastro | — | Matriz por entidade |
| MULTI-07 | IV | E5; E2 | Anexos e CAT concorrentes parcialmente cobertos | — | Testes dirigidos |
| MULTI-08 | IT | E4; E5 | — | — | Regressão |
| MULTI-09 | IV | E3; E16 | Interrupção simulada em loopback | INS-38 | Testar em rede local |
| MULTI-10 | IV | E3 | Indisponibilidade prolongada não medida | — | Cenário de 30+ min |
| MULTI-11 | IV | E3; E4 | — | — | Incluir no roteiro |
| MULTI-12 | IT | E3; E2 | — | — | Regressão |
| MULTI-13 | IT | E4 | — | — | Regressão |
| MULTI-14 | IV | E4; E3 | Chaves só em memória; reinício do cliente exige conferência manual | — | Validar e documentar |
| MULTI-15 | IV | E3 | — | — | Medir laço da tela em falhas |
| MULTI-16 | IV | E3 | Saúde a cada 15 s, sem recuo; carga com 10 clientes não medida | — | Medir requisições em queda |
| MULTI-17 | IV | E5; E2 | Vários usuários simultâneos não exercitados | — | Cenário dirigido |
| MULTI-18 | IV | E5; E2 | Sem carga simultânea | — | Cenário dirigido |
| MULTI-19 | IT | E5; E2 | — | — | Regressão |
| MULTI-20 | IT | E5; E2 | — | — | Regressão |
| MULTI-21 | IT | E3; E2 | — | — | Regressão |
| MULTI-22 | IT | E5; E13 | — | — | Regressão |
| MULTI-23 | IV | E3; E16 | Atualização só na tela visível | — | Validar com 3+ clientes |
| MULTI-24 | IV | E3; E2 | Histórico de backups entre clientes não dirigido | — | Cenário dirigido |
| MULTI-25 | IV | E3 | — | — | Testar durante atualização |
| MULTI-26 | IV | E3; E10 | Não observado em uso prolongado | MULTI-27 | Observar no teste longo |
| MULTI-27 | NI | — | Nenhum teste de 2 h | Etapas anteriores estáveis | Criar roteiro automatizado |
| MULTI-28 | NI | E10 (só pico no backup) | Sem monitoramento contínuo | MULTI-27 | Coletar RSS, threads, conexões |
| MULTI-29 | NI | — | Sem série temporal | MULTI-28 | Analisar tendência |
| MULTI-30 | IV | E2; E17 | Reinício isolado testado em parte | — | Cenários dirigidos |
| MULTI-31 | PI | E7; E2 | Integridade verificada em backup/restauração, não após estresse | MULTI-27 | quick_check e foreign_key_check ao fim |
| MULTI-32 | NI | — | Relatório não elaborado | MULTI-27 | Documentar |

## 6.4 — ROB

| ID | Classe | Evidência | Lacuna ou validação | Dependência | Próxima ação |
|---|---|---|---|---|---|
| ROB-01 | IV | E6 | Verificação prévia e erro 28; disco cheio só simulado | — | Volume descartável pequeno |
| ROB-02 | IV | E6; E11 | ENOSPC tratado, só simulado | ROB-33 | Mídia pequena real |
| ROB-03 | IV | E6; E2 | Linux testado e homologado | ROB-33 | Testar somente leitura no Windows |
| ROB-04 | HP | E6 | Remoção só simulada | Pendrive físico | Homologar |
| ROB-05 | IT | E6; E2 | Resto .parte não é apresentado como backup | — | Regressão |
| ROB-06 | IT | E6 | .parte, fsync e renomeação | Pendrive (FAT/exFAT) | Confirmar em mídia real |
| ROB-07 | IT | E6; E2 | POSIX: rename após checagem tem janela teórica | — | Registrar como risco baixo |
| ROB-08 | IV | E6 | Sem teste dirigido a acentos/espaços | WIN-09 | Testes e roteiro |
| ROB-09 | IV | E6; E2 | Falha simulada, não de rede real | INS-43 | Testar em LAN |
| ROB-10 | PI | E6 | Matar o app deixa .parte no destino, sem limpeza posterior; sem teste | — | Teste e tratamento |
| ROB-11 | IV | E6; E2 | Partida marca "interrompido"; sem reinício com serviço real | — | Cenário com processo real |
| ROB-12 | PI | E6; E2 | Expiração tratada; pendência perdida ao fechar o app | ROB-14 | Persistir pendência |
| ROB-13 | IT | E6; E2 | — | — | Regressão |
| ROB-14 | NI | E3 (main_window._pending_backups só em memória) | Não há recuperação após reiniciar | Decisão D3 | Projetar persistência sem dados sensíveis |
| ROB-15 | IT | E6; E4; E2 | — | — | Regressão |
| ROB-16 | IT | E6; E5; E2 | — | — | Regressão |
| ROB-17 | IT | E7; E2 | — | — | Não alterar o formato |
| ROB-18 | IT | E7; E2 | — | — | Regressão |
| ROB-19 | IT | E7; E2 | — | — | Regressão |
| ROB-20 | IV | E7; E10 | Falta teste que restaure cópia feita sob gravação e compare | — | Teste dirigido |
| ROB-21 | PI | E6 | Servidor limpa na partida; destino não limpa após encerramento | ROB-10 | Tratar restos .parte |
| ROB-22 | IV | E6; E18 | Revisão de logs histórica | REV-10 | Varredura na revisão |
| ROB-23 | IT | E6; E7 | Servidor POSIX 0700/0600 | REV-11 | Regressão |
| ROB-24 | PI | E6 | Falha de destino aparece no histórico como "Cancelado" | Decisão D4 | Distinguir o motivo |
| ROB-25 | IT | E6; E2 | Linux | WIN-12 | Validar no Windows |
| ROB-26 | IT | E6; E2 | — | — | Regressão |
| ROB-27 | PI | E6; E13 | Histórico pode mostrar "cancelado"/"expirado" para cópia falha ou salva | ROB-14, ROB-24 | Alinhar estados |
| ROB-28 | IT | E6; E2 | Uma operação por vez | — | Regressão |
| ROB-29 | IT | E6; E12 | Restrição vigente | — | Manter |
| ROB-30 | IV | E7; E10 | Restauração em 2.000/10.000 medida; não repetida na E6 | PERF-04 | Restaurar vários volumes |
| ROB-31 | IT | E7 (test_full_restore); E16 | Dados fictícios | — | Regressão |
| ROB-32 | IT | E7; E2 | — | — | Regressão |
| ROB-33 | HP | — | Sem Windows/pendrive | INS-11 | Roteiro presencial |
| ROB-34 | PI | E7 doc | Falta procedimento por tipo de falha e de mídia removível | ROB-33 | Completar BACKUP_RESTAURACAO |
| ROB-35 | IT | E1; E15 | Mantido nesta sessão | — | Manter |

## 6.5 — REV

| ID | Classe | Evidência | Lacuna ou validação | Dependência | Próxima ação |
|---|---|---|---|---|---|
| REV-01 | IV | E5 | Revisão formal pendente | — | Auditar |
| REV-02 | IV | E5 | Idem | — | Auditar |
| REV-03 | IV | E5 (rotas com dependência de sessão) | Só conferência por amostragem das declarações | — | Teste automático de todas as rotas |
| REV-04 | IV | E5; E18 | SQL com f-string usa nomes internos; revisar todos | — | Auditar |
| REV-05 | IT | E9; E2; E18 | — | — | Regressão |
| REV-06 | IT | E19 | — | — | Regressão |
| REV-07 | IV | E18 | Repositório sem chaves; instalador v2 não existe | INS-15 | Inspecionar o pacote gerado |
| REV-08 | IV | E4; E5 | Revisão pendente | — | Auditar |
| REV-09 | PI | SEGURANCA.md | Retenção, base legal e acesso clínico pendentes | Empresa | Registrar decisões |
| REV-10 | IV | E18; E2 | Varredura histórica | — | Repetir varredura |
| REV-11 | PI | E20 | POSIX restrito; ACLs Windows não verificadas | ID | Revisar no Windows e no servidor |
| REV-12 | IV | E3 | Cliente v2 sem banco; módulos v1 ainda no código | INS-14 | Inspecionar perfil após uso |
| REV-13 | IT | E2 (test_records_api); anexo_rules | — | — | Regressão |
| REV-14 | IV | E11; E2 | Fórmulas e nomes testados; abertura ainda indefinida | WIN-07 | Revisar junto |
| REV-15 | IV | E3; E6 | Temporários e sessão não auditados em conjunto | — | Auditar |
| REV-16 | IV | E13 | Revisão pendente | — | Auditar esquema |
| REV-17 | IV | E13; E5 | Idem | — | Auditar |
| REV-18 | IT | E2 (migrações); relatório E5 | Repetir se o esquema mudar | — | Manter |
| REV-19 | PI | E13 (recusa schema diferente) | Cliente não verifica compatibilidade com o servidor | INS-35 | Contrato de versão |
| REV-20 | IV | E13; E2 | — | — | Testes de histórico |
| REV-21 | PI | E5; E4 | Sessões, tentativas e idempotência limpas; auditoria sem retenção | Decisão D7 | Definir retenção |
| REV-22 | IV | E21 | Revisão pendente | — | Auditar |
| REV-23 | PI | E21 | 24 módulos fora do alcance do cliente/backend (parte usada por selftest/testes) | — | Classificar antes de remover |
| REV-24 | IV | E3; E13 | Revisão pendente | — | Auditar |
| REV-25 | PI | E22 | pip check ok; faixas abertas; Python 3.14 local, 3.12 no CI, 3.14.10 no servidor | INS-11 | Fixar versões |
| REV-26 | NI | — | Sem verificação de vulnerabilidades | Autorizar ferramenta | Rodar auditor de dependências |
| REV-27 | NI | — | Sem inventário de licenças | — | Gerar inventário |
| REV-28 | PI | E22 | Aviso identificado: StarletteDeprecationWarning (httpx no TestClient); só testes | Decisão D5 | Avaliar httpx2 ou manter |
| REV-29 | IT | E1; E15 | Restrição vigente | — | Manter |
| REV-30 | IV | E13 | Abrangência não revisada | — | Auditar |
| REV-31 | IT | E17; E2 | Servidor real é Entrega 7 | — | Regressão |
| REV-32 | IV | E17; E2 | — | — | Conferir saídas |
| REV-33 | IV | E17 (44 verificações históricas) | Não repetido; não equivale a reinício real | — | Repetir em ambiente isolado |
| REV-34 | IT | E17; E2 | Montagem real é ID | — | Regressão |
| REV-35 | IV | docs/v2 | docs/WINDOWS.md e HOMOLOGACAO.md descrevem a v1 | INS-49 | Atualizar |
| REV-36 | PI | DIAGNOSTICO §7 | Só classificação preliminar | REV-01..34 | Consolidar |
| REV-37 | NI | — | Nenhum crítico/alto de segurança confirmado até aqui; revisão incompleta | REV-36 | Tratar se surgir |
| REV-38 | NI | — | Sem correções ainda | REV-37 | Teste por correção |
| REV-39 | IT | E1; E12 | Restrição vigente | — | Manter |
| REV-40 | NI | — | Relatório final | REV-36 | Documentar |
| REV-41 | IT | E15 | Nada alterado em produção | — | Manter |
| REV-42 | IT | E1 | Nenhuma mudança estrutural | — | Manter |

## 6.6 — INS

| ID | Classe | Evidência | Lacuna ou validação | Dependência | Próxima ação |
|---|---|---|---|---|---|
| INS-01 | PI | E14 (AppId) | Detecção implícita do Inno; sem aviso ou tratamento da v1.1.0 | Decisão D1 | Definir fluxo |
| INS-02 | IV | E14 | Desinstalador v1 existe; não homologado fisicamente | INS-40 | Testar |
| INS-03 | IV | E14 | Executáveis/atalhos; resíduos não conferidos | INS-40 | Testar |
| INS-04 | NI | E14 | Sem limpeza opcional com confirmação | Decisão D1 | Implementar |
| INS-05 | IV | E14 (teste no CI) | Execução do CI não conferida | INS-11 | Validar |
| INS-06 | IT | E3 | Cliente v2 não lê banco v1 | — | Manter |
| INS-07 | PI | E3 | Não há configuração persistida no cliente | INS-25 | Arquivo de configuração preservado |
| INS-08 | PI | E14 | Instalador atual é o da 1.1.0 | INS-16 | Criar v2 |
| INS-09 | IV | E3 | — | INS-40 | Testar |
| INS-10 | HP | — | Sem instalador v2 | INS-11 | Homologar |
| INS-11 | PI | E14 | Workflow gera o pacote 1.1.0; nunca executado para a v2 | Commit/push (D6) | Adaptar e executar |
| INS-12 | IT | E1 | — | — | Manter |
| INS-13 | IV | E14 (PyInstaller) | tzdata e recursos não verificados no executável v2 | INS-11 | Autoteste do binário |
| INS-14 | PI | E14; E21 | Selftest arrasta módulos v1 | REV-23 | Enxugar o pacote |
| INS-15 | IV | E14 (--exclude-module) | Conteúdo não inspecionado | INS-11 | Listar o pacote |
| INS-16 | NI | E14 | Versão 1.1.0 fixa; sem ambiente | — | Parametrizar |
| INS-17 | IV | E14 (ico) | Conferir no Windows | INS-40 | Validar |
| INS-18 | PI | E14 | SHA-256 sim; commit não | — | Gravar commit |
| INS-19 | PI | docs/WINDOWS.md | Procedimento da v1 | INS-11 | Reescrever |
| INS-20 | IV | E14 | MinVersion 10, x64 | INS-40 | Validar |
| INS-21 | IV | E14 | — | INS-40 | Validar |
| INS-22 | PI | E14; E20 | Executável e logs no perfil; sem local de configuração | INS-25 | Definir |
| INS-23 | HP | E14 | — | INS-40 | Validar |
| INS-24 | PI | E14 | Só mensagens padrão do Inno | INS-33 | Testar restrições |
| INS-25 | NI | E3 (config só por variável de ambiente) | Instalador não distribui URL nem CA | Endereço do servidor de homologação | Arquivo de conexão + CA pública |
| INS-26 | NI | E3 | Padrão fixo 127.0.0.1:8445 | INS-25 | Idem |
| INS-27 | NI | E14; login_v2 | Sem instaladores distintos; aviso "dados fictícios" fixo | INS-16 | Identificar ambiente |
| INS-28 | NI | E3 | Cliente não confere o ambiente do servidor | INS-27 | Recusar ambiente divergente |
| INS-29 | NI | E3 | Sem meio técnico persistente | INS-25 | Arquivo editável por técnico |
| INS-30 | NI | — | Não há duas versões v2 | INS-08 | Testar atualização |
| INS-31 | PI | E3 | Preferências no servidor (ok); configuração local inexistente | INS-25 | Completar |
| INS-32 | PI | E14 (CloseApplications) | Não testado | INS-30 | Testar com app aberto |
| INS-33 | NI | — | Sem cenários | INS-30 | Testar |
| INS-34 | NI | — | Sem documento | INS-33 | Escrever |
| INS-35 | NI | E3 | Sem verificação de compatibilidade | REV-19 | Implementar mensagem |
| INS-36 | HP | — | Sem assinatura; alertas possíveis | INS-11 | Registrar comportamento |
| INS-37 | IT | E14 | Sem atualizador automático | — | Manter |
| INS-38 | NI | E17; E9 | Backend só aceita loopback; falta proxy TLS e certificado da LAN; local a definir | Decisão D8 | Preparar ambiente |
| INS-39 | PI | E23 | Geradores sintéticos existem; faltam documentos de teste do roteiro | INS-38 | Montar massa |
| INS-40 | HP | — | — | INS-11 | Homologar |
| INS-41 | HP | WIN-01..14 | Roteiro ainda não escrito | INS-51 | Executar |
| INS-42 | HP | — | — | ROB-33 | Executar |
| INS-43 | HP | — | — | INS-38 | Executar |
| INS-44 | HP | — | — | INS-38 | Executar |
| INS-45 | HP | — | — | Cintia | Agendar |
| INS-46 | NI | — | Sem modelo de registro | INS-45 | Criar formulário |
| INS-47 | NI | — | — | INS-46 | Classificar |
| INS-48 | NI | — | Ainda sem sugestões (regra vigente) | INS-47 | Submeter |
| INS-49 | PI | docs/WINDOWS.md; docs/HOMOLOGACAO.md | Guias da v1 | INS-08 | Escrever guia v2 |
| INS-50 | NI | — | Sem guia do funcionário | UI estável | Escrever |
| INS-51 | PI | docs/v2/HOMOLOGACAO.md; ENTREGA5 | Sem roteiro Windows v2 | — | Escrever |
| INS-52 | NI | — | — | Homologação | Executar |
| INS-53 | NI | — | — | Autorização | Remover após uso |
| INS-54 | PI | Matriz, diagnóstico, checkpoint | Consolidação final pendente | Todas | Manter atualizado |
| INS-55 | IT | E15 | Preservados nesta sessão | — | Manter |
| INS-56 | NI | — | Só após homologação | INS-52 | Aguardar |
| INS-57 | IT | E15 | Nada implantado | — | Manter |

## Totais

| Frente | IT | IV | PI | NI | HP | ID | PE | Total |
|---|---:|---:|---:|---:|---:|---:|---:|---:|
| 6.1 WIN | 1 | 2 | 2 | 0 | 9 | 0 | 0 | 14 |
| 6.2 PERF | 6 | 6 | 10 | 8 | 0 | 0 | 0 | 30 |
| 6.3 MULTI | 10 | 16 | 2 | 4 | 0 | 0 | 0 | 32 |
| 6.4 ROB | 17 | 9 | 6 | 1 | 2 | 0 | 0 | 35 |
| 6.5 REV | 10 | 19 | 8 | 5 | 0 | 0 | 0 | 42 |
| 6.6 INS | 5 | 9 | 15 | 19 | 9 | 0 | 0 | 57 |
| **Total** | **49** | **61** | **43** | **37** | **20** | **0** | **0** | **210** |
