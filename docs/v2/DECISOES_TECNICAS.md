# Decisões Técnicas — Controle de Atestados 2.0

Este documento registra as **decisões aprovadas**, as **recomendações técnicas**, as **metas preliminares**, as **pendências de validação** e as **funcionalidades futuras**. Não é código; é referência para a implementação.

> **Revisão da Entrega 5.** As decisões 67 (subpastas do HD), 78 (backups automatizados) e 82
> (estudo de volume criptografado) e a recomendação de criptografia de disco foram
> **substituídas** pelas decisões ao final deste documento.

## Decisões aprovadas (arquitetura)

1. Preservar a aplicação desktop CustomTkinter/Tk.
2. Preservar identidade visual, navegação e otimizações RC10–RC13.
3. Backend Python com FastAPI e Uvicorn; inicialmente um único processo Uvicorn.
4. Manter SQLite, acessado exclusivamente pelo backend.
5. Reaproveitar os serviços e regras de negócio existentes (`app/services/`).
6. Não introduzir ORM nem PostgreSQL sem necessidade comprovada.
7. SQLite em modo WAL, conexões independentes por operação, transações curtas, foreign keys e busy timeout.
8. Manter `BEGIN IMMEDIATE` nas operações apropriadas.
9. Não implementar fila de gravação inicialmente.
10. Controle de versão individual por registro editável para evitar sobrescritas concorrentes.
11. Revisão global para invalidação de caches, não como único controle de concorrência por registro.
12. API REST versionada em `/api/v1/`.
13. Comunicação HTTPS pela rede interna.
14. Cliente HTTP com operações de rede fora da thread principal do Tk.
15. Atualizações dos widgets exclusivamente na thread principal da interface.
16. Cache em memória, carregamento sob demanda e agregações no servidor.
17. Não implementar sincronização offline.
18. Confirmar salvamentos na interface somente após confirmação do servidor.
19. Preservar rascunhos em caso de falha de comunicação.
20. Implementar idempotência nas operações que possam ser reenviadas após falhas de conexão.

## Decisões aprovadas (usuários e autenticação)

21. Todos os usuários terão permissões operacionais iguais.
22. Todos poderão acessar informações médicas, CID, observações e anexos.
23. Qualquer usuário autenticado poderá criar e gerenciar outras contas operacionais.
24. Contas individuais, inclusive para estagiárias, cadastradas diretamente na versão 2.0.
25. Autenticação por login e PIN de exatamente seis dígitos ASCII.
26. Não desenvolver hierarquias complexas nem permissões personalizadas nesta versão.
27. Reaproveitar algoritmo scrypt para armazenamento de PINs com salt individual por conta.
28. Proteção contra tentativas excessivas de autenticação.
29. Sessões com tokens opacos, revogáveis e com expiração.
30. Armazenamento somente do hash dos tokens no servidor.
31. Tokens mantidos em memória no cliente inicialmente.
32. Identificação individual do usuário para auditoria.
33. Não permitir consulta de PINs existentes.
34. Redefinição de PIN com troca obrigatória no próximo acesso.
35. Revogação de sessões após desativação ou redefinição de credenciais.
36. Impedir desativação da última conta ativa.
37. Criação segura da primeira conta, sem credenciais padrão embutidas.
38. Proibição de registro de credenciais e tokens nos logs técnicos.
39. Auditoria de autenticação e de operações de gerenciamento de contas.

### Complemento (Entrega 2.1)

- PIN do responsável (política definitiva de 28/12/2026): criar usuário, alterar login, ativar, desativar, redefinir PIN de outra conta e alterar o próprio. Mudar só o nome não pede. Quem decide é o servidor, pelo registro gravado. Ver [SEGURANCA.md](SEGURANCA.md).
- Estado do botão Salvar: habilitado só com alterações válidas; `ActionButton` preserva o estado pedido durante o carregamento (causa do defeito achado na homologação).
- Identidade visual aprovada em 28/12/2026; obrigatória nas Entregas 3 a 7.
- Unidades que diferem apenas por espaços em torno de separadores são equivalentes; nada é unificado automaticamente.
- Padrão visual único em [PADRAO_VISUAL.md](PADRAO_VISUAL.md), sobre CustomTkinter/Tk, com ícones próprios.

## Decisões aprovadas (banco de dados)

40. A versão 2.0 começará com uma base operacional nova.
41. Não será necessário migrar bancos operacionais antigos da v1.1.0.
42. Não implementar consolidação de múltiplos bancos.
43. Preservar o esquema existente e evoluí-lo incrementalmente.
44. Preservar regras de negócio, relacionamentos e integridade referencial.
45. Manter anexos em BLOB no SQLite.
46. Manter limite individual de 10 MiB por anexo.
47. Não estabelecer limite total arbitrário de anexos.
48. Preservar importação de funcionários XLS/XLSX.
49. Preservar mecanismos de auditoria existentes, adaptando a identificação do ator ao usuário autenticado.

## Decisões aprovadas (Visão Geral)

50. Redesenhar a tela existente de Visão Geral (não criar módulo separado de vale-alimentação).
51. Atender Técnica em Segurança do Trabalho e responsável do RH.
52. Filtro por data inicial e final.
53. Atalhos para mês atual e anterior.
54. Filtro por unidade, funcionário e cargo.
55. Quantidade de funcionários afastados no período.
56. Quantidade de dias de afastamento dentro do período.
57. Consolidação de períodos sobrepostos sem dupla contagem.
58. Distinção entre dias de afastamento e declarações de comparecimento.
59. Tabela organizada para conferência.
60. Exportação Excel.
61. Preservação dos indicadores operacionais relevantes da tela atual.
62. Não implementar cálculo automático de desconto de vale-alimentação, integração com ponto ou integração com Gaúcha Gestão nesta versão.

## Decisões aprovadas (infraestrutura)

63. Servidor Ubuntu Server 22.04.5 LTS existente (Intel Xeon E5-2620, 6 núcleos físicos/12 threads, 7,7 GiB RAM, SSD ~240 GB, HD ~1 TB, IP `10.1.10.6`).
64. Docker e Docker Compose instalados; Caddy instalado.
65. Não interferir nas aplicações existentes (ERP Contratos e Gaúcha Gestão).
66. SSD: `/opt/controle-de-atestados/` (código, configurações, scripts, ferramentas).
67. HD: `/armazenamento2/controle-de-atestados/data/`, `/armazenamento2/controle-de-atestados/backups/`, `/armazenamento2/controle-de-atestados/logs/`, `/armazenamento2/controle-de-atestados/tmp/`.
68. Toda informação operacional persistente no HD.
69. Impedir inicialização do serviço caso o armazenamento esperado não esteja montado.
70. Backend publicado exclusivamente em `127.0.0.1:8002` no host.
71. Caddy HTTPS em `10.1.10.6:8445`.
72. Não expor diretamente a API à internet.
73. Não utilizar Cloudflare Tunnel nem Ngrok.
74. Validar certificados HTTPS nos clientes Windows e Python, sem desabilitar a verificação TLS.

## Decisões aprovadas (segurança e backups)

75. Reaproveitar mecanismo existente de snapshot, criptografia, verificação e restauração (`app/services/backups.py`).
76. Adaptar execução para o servidor.
77. Incluir banco operacional e contas de acesso em estratégia consistente de backup.
78. Automatizar backups criptografados.
79. Prever cópia externa em dispositivo físico independente.
80. Validar periodicamente a restauração.
81. Proteger arquivos temporários.
82. Estudar volume criptografado dedicado à aplicação no HD, sem alterar ou formatar volumes das outras aplicações.
83. Não considerar a auditoria SQLite imutável.
84. Impedir alterações arbitrárias da auditoria pela API.

## Separção de responsabilidades (decisão aprovada)

- **Gerenciamento de contas operacionais:** criação, edição, inativação e redefinição de PIN de usuários (disponível a qualquer usuário autenticado nesta versão).
- **Administração técnica do servidor:** inicialização, parada, backups, restore, Caddy, Docker, montagem de armazenamento (fora do escopo da aplicação; responsabilidade de infraestrutura).

## Riscos residuais (registro explícito — não são decisões pendentes)

1. **PIN de seis dígitos:** espaço de busca reduzido (1.000.000 combinações), vulnerável a tentativa excessiva se a proteção de lockout falhar; não substitui proteção de rede e controle de acesso.
2. **Acesso clínico integral:** todos os usuários operacionais podem ver CID, observações e anexos médicos; não há diferenciação de acesso clínico nesta versão.
3. **Gerenciamento de contas por qualquer usuário:** qualquer usuário autenticado pode criar/desativar contas, incluindo outras com acesso a dados sensíveis.

> A utilização de dados reais depende de **aprovação de segurança e autorização da empresa** (condição obrigatória).

## Recomendações técnicas (não aprovadas como decisão obrigatória)

- Estudar criptografia de disco e ACLs no servidor para proteger o arquivo SQLite (fora do escopo do código).
- Considerar rotação de tokens e HTTPS com HSTS na Caddy.
- Avaliar limitar o gerenciamento de contas a um perfil responsável em versão futura, após homologação.
- Considerar log de acesso a anexos e CID separado do log técnico (sem conteúdo clínico).

## Metas preliminares de desempenho (não resultados medidos)

| Operação | Meta preliminar |
|----------|-----------------|
| Navegação em cache | até 50 ms |
| Consulta de funcionários | até 200 ms |
| Abertura de formulário em cache | até 250 ms |
| Filtragem da Visão Geral | até 300 ms |
| Salvamento sem anexos | até 500 ms |
| Painel após autenticação | até 700 ms |

## Pendências de validação (implantação, não decisão de negócio)

- Portas, firewall e configuração definitiva de rede revalidados durante a implantação.
- Retenção, LGPD e autorização de acesso a dados médicos a definir pela empresa.
- Medição real de desempenho em homologação (as metas acima são propostas).
- Validação de backup e restauração no servidor Ubuntu 22.04.

## Funcionalidades futuras (fora do escopo v2.0)

- Módulo separado de vale-alimentação.
- Cálculo automático de desconto de vale-alimentação.
- Integração com sistema de ponto.
- Integração com Gaúcha Gestão.
- Sincronização offline.
- Fila de gravação no backend.
- Hierarquias complexas de permissões e separação de acesso clínico.
- PostgreSQL ou ORM (apenas se necessidade comprovada).

## Referências ao código existente

- Esquema e migrações: `app/database/connection.py`
- Regras de negócio: `app/services/atestados.py`, `cadastros.py`, `cats.py`, `medicos.py`, `cid.py`, `relatorios.py`, `overview.py`, `dashboard.py`, `employee_import.py`, `anexos.py`
- Autenticação e sessão: `app/services/auth.py`, `app/services/session.py`
- Auditoria: `app/services/audit.py` + triggers do banco
- Backup: `app/services/backups.py`
- Armazenamento: `app/services/storage.py`, `app/paths.py`
- Interface: `app/views/main_window.py`, `overview.py`, `atestados.py`, `cadastros.py`, `cats.py`, `relatorios.py`, `medical.py`, `anexos.py`, `editor_modal.py`, `employee_import.py`, `filters.py`, `form_fields.py`, `fast_scroll.py`, `native_widgets.py`, `report_widgets.py`, `progress.py`, `image_preview.py`, `security.py`
- Versão atual: `app/__init__.py` (`__version__ = "1.1.0"`)

## Decisões de implementação da Entrega 3

- Anexos continuam em BLOB; integridade por SHA-256 e conferência por `app.backend.verify_attachments`.
- Envio em corpo binário com cabeçalhos, sem `multipart` (evita dependência nova).
- Histórico: unidade, cargo, médico e descrição do CID ficam no registro; nome e CPF vêm do cadastro atual.
- Rascunhos somente em memória, devolvidos apenas ao mesmo usuário.
- CPF não trafega em URL: pesquisa por `POST`.

## Decisões de implementação da Entrega 3.1

- CID: importação pela tela desligada por padrão (`SST_CID_IMPORT_ENABLED`), sem criar perfil novo; prévia assinada; códigos manuais preservados.
- Observações com fonte única (atestado ou CAT), exibidas na outra tela sem cópia.
- Documentos do atestado compartilhados com a CAT por referência; arquivo repetido é recusado.
- Preferências de tabela apenas em memória.
- Schema 13 somente para registrar a procedência das importações do CID.
- Prévia do CID: transferência única de todos os registros, com pesquisa e páginas de 100 no cliente; o servidor não guarda estado de prévia.

## Decisões de implementação da Entrega 4

- Agregação em Python sobre um snapshot, em vez de várias consultas SQL: uma só definição das regras para indicadores, listas, gráficos e relatórios. Custo proporcional ao histórico (medições em [ENTREGA4.md §10](ENTREGA4.md#10-desempenho)).
- União de intervalos por funcionário; grupos por unidade e cargo históricos não são somáveis.
- Calendário e gráficos desenhados em `tk.Canvas`, sem biblioteca gráfica nova.
- Exportação recusada quando a assinatura do resultado muda, em vez de exportar dados diferentes dos conferidos.
- Atualização automática com sessão passiva, para não manter a sessão viva sozinha.
- CPF fora das telas de relatório; no arquivo, só por opção explícita.

## Decisões de implementação da Entrega 4.1

- Uma única rolagem vertical por página (`app/views/page.py`); calendário e gráficos com altura natural, sem rolagem própria.
- Vínculos de roda e teclado numa marca própria de cada página, nunca `bind_all`; removidos com a tela.
- Calendário desenha todas as faixas (fim do limite de 4 por semana). Limite teórico do X11 para alturas acima de cerca de 32 mil px, não alcançável no volume previsto.
- Um `Canvas` por gráfico, em vez de um só para os três.
- Seções recolhem sem destruir os componentes: valores preservados e nenhuma consulta. Estado válido só na sessão, sem gravação em disco.
- Nenhuma biblioteca nova.

## Decisões de implementação da Entrega 5

- Armazenamento convencional; sem SQLCipher, criptografia de campos, LUKS ou partições.
- Docker Compose com `network_mode: host` e `restart: "no"`; a supervisão é só do systemd.
- Formato `.sstbackup` 3: RSA-3072-OAEP + AES-256-GCM em blocos (construção STREAM).
- Uma operação de backup por vez, sem fila; "concluído" depende da confirmação do cliente.
- Operação presa a uma sessão encerrada é liberada quando outra pessoa pede o backup; o arquivo
  já salvo continua registrável pela mesma conta.
- Preferências centralizadas no banco, por identificador imutável do usuário: acompanham a conta
  em qualquer computador e não se misturam entre servidores. Colunas continuam por sessão.
- Restauração e recuperação de acesso só por comando no servidor; nenhuma rota HTTP.
- Fuso operacional `America/Sao_Paulo`; auditoria e sessões continuam em UTC.
