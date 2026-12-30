# Requisitos aprovados — Entrega 6

**Situação documental: 210 requisitos aprovados com redação integral disponível.** Os 54 textos anteriormente faltantes foram fornecidos pelo usuário na mensagem de complementação. As decisões complementares permanecem registradas conforme as fontes disponíveis, sem garantia de transcrição integral das discussões antigas.

## 6.1 — Compatibilidade Windows

Aprovados (redação integral fornecida pelo usuário na complementação):

- WIN-01 — Compatibilidade com Windows 10 e 11 de 64 bits.
- WIN-02 — Validação nas resoluções 1366×768, 1600×900, 1920×1080 e 2560×1440.
- WIN-03 — Escalonamento do Windows em 100%, 125% e 150%.
- WIN-04 — Preservação integral do padrão visual aprovado nas entregas anteriores.
- WIN-05 — Validação das janelas, formulários, tabelas e menus.
- WIN-06 — Validação dos diálogos nativos de abertura e salvamento de arquivos.
- WIN-07 — Abertura de anexos PDF, JPG e PNG pelos aplicativos padrão do Windows.
- WIN-08 — Exportação e abertura de relatórios PDF e Excel.
- WIN-09 — Compatibilidade com caminhos contendo espaços, acentos e caracteres especiais.
- WIN-10 — Funcionamento com uma conta comum do Windows, sem privilégios administrativos durante o uso diário.
- WIN-11 — Validação da comunicação HTTPS e dos certificados confiáveis.
- WIN-12 — Tratamento adequado de erros de conexão, permissões e arquivos indisponíveis.
- WIN-13 — Validação da minimização, maximização, redimensionamento e restauração das janelas.
- WIN-14 — Preservação da compatibilidade com Linux.

## 6.2 — Desempenho e otimização

Aprovados (redação integral fornecida pelo usuário na complementação):

### Diagnóstico e medição

- PERF-01 — Reproduzir os benchmarks anteriores antes de realizar otimizações.
- PERF-02 — Identificar gargalos no backend, banco SQLite, comunicação HTTPS e interface.
- PERF-03 — Medir tempos p50, p95, p99, erros e consumo de recursos.
- PERF-04 — Utilizar cenários sintéticos de 500, 2.000, 10.000, 25.000 e 50.000 atestados.
- PERF-05 — Avaliar operações com 1, 2, 5 e 10 usuários simultâneos.
### Banco de dados e backend

- PERF-06 — Revisar consultas SQL e planos de execução.
- PERF-07 — Otimizar índices somente quando houver benefício comprovado.
- PERF-08 — Eliminar consultas repetitivas e carregamentos desnecessários.
- PERF-09 — Preservar paginação, filtros e consistência dos resultados.
- PERF-10 — Reduzir contenção de leitura e gravação sem comprometer a integridade transacional.
- PERF-11 — Preservar autenticação, auditoria, idempotência e regras de segurança.
### Interface e experiência do usuário

- PERF-12 — Otimizar carregamento e navegação entre módulos.
- PERF-13 — Otimizar pesquisas, filtros e atualização das tabelas.
- PERF-14 — Otimizar indicadores, calendário e gráficos da Visão geral.
- PERF-15 — Otimizar consultas e geração de relatórios PDF e Excel.
- PERF-16 — Manter a interface responsiva durante operações demoradas.
- PERF-17 — Exibir indicadores de progresso ou processamento quando necessário.
- PERF-18 — Evitar requisições duplicadas provocadas por cliques ou pesquisas consecutivas.
- PERF-19 — Preservar integralmente o padrão visual homologado.
### Backup e concorrência

- PERF-20 — Investigar o aumento de latência durante a geração de backups.
- PERF-21 — Investigar as regressões de desempenho observadas com cinco clientes simultâneos.
- PERF-22 — Reduzir o impacto do backup sobre consultas e gravações.
- PERF-23 — Preservar a consistência e a criptografia dos backups durante qualquer otimização.
- PERF-24 — Avaliar consumo de memória, CPU e armazenamento temporário durante backups.
### Validação e prevenção de regressões

- PERF-25 — Adotar as metas de desempenho propostas, documentando desvios e suas causas.
- PERF-26 — Comparar resultados antes e depois das otimizações no mesmo ambiente.
- PERF-27 — Criar testes automatizados para prevenir regressões relevantes de desempenho.
- PERF-28 — Preservar os 584 testes automatizados existentes.
- PERF-29 — Não modificar bancos de homologação ou produção durante benchmarks.
- PERF-30 — Documentar resultados, limitações, capacidade observada e recomendações para implantação.

## 6.3 — Estabilidade multiusuário

Aprovados:

- MULTI-01 — Validar acesso simultâneo com 2, 5 e 10 usuários.
- MULTI-02 — Validar cadastros e edições simultâneas de registros independentes.
- MULTI-03 — Validar conflitos de edição do mesmo registro.
- MULTI-04 — Impedir sobrescrita silenciosa de alterações realizadas por outro usuário.
- MULTI-05 — Apresentar mensagens claras e preservar alterações locais elegíveis em caso de conflito.
- MULTI-06 — Validar concorrência nos cadastros de funcionários, unidades, cargos e médicos.
- MULTI-07 — Validar concorrência em atestados, CATs e anexos.
- MULTI-08 — Impedir registros duplicados decorrentes de concorrência, respeitando as regras de negócio.
- MULTI-09 — Validar interrupções temporárias da conexão com o servidor.
- MULTI-10 — Validar indisponibilidade prolongada do backend.
- MULTI-11 — Validar retomada das operações após restabelecimento da conexão.
- MULTI-12 — Preservar formulários elegíveis conforme as regras de rascunho existentes.
- MULTI-13 — Impedir duplicação de operações quando a resposta do servidor for perdida.
- MULTI-14 — Preservar a segurança das operações com resultado desconhecido e permitir sua confirmação ou repetição segura.
- MULTI-15 — Manter a interface responsiva durante falhas de comunicação.
- MULTI-16 — Evitar tentativas de reconexão excessivas que sobrecarreguem o servidor.
- MULTI-17 — Validar expiração de sessões com vários usuários ativos.
- MULTI-18 — Validar alteração e recuperação de PIN durante operações simultâneas.
- MULTI-19 — Validar desativação de contas com sessões abertas.
- MULTI-20 — Garantir que o encerramento de uma sessão não prejudique os demais usuários.
- MULTI-21 — Preservar isolamento de preferências e rascunhos entre contas.
- MULTI-22 — Preservar autenticação, auditoria e validação de permissões em operações concorrentes.
- MULTI-23 — Validar atualização dos registros compartilhados após alterações realizadas por outros usuários.
- MULTI-24 — Validar atualização dos indicadores, calendário e histórico de backups.
- MULTI-25 — Preservar filtros, seleção e personalização das tabelas durante atualizações, quando aplicável.
- MULTI-26 — Evitar atualizações excessivas que prejudiquem o desempenho ou interrompam a edição de formulários.
- MULTI-27 — Executar testes prolongados de utilização simultânea por pelo menos duas horas.
- MULTI-28 — Monitorar consumo de memória, conexões, threads e recursos do backend e dos clientes.
- MULTI-29 — Verificar ausência de crescimento anormal de recursos e travamentos.
- MULTI-30 — Validar encerramento normal e reinicialização isolada de clientes e backend.
- MULTI-31 — Executar testes de integridade dos bancos após cenários de concorrência e falhas.
- MULTI-32 — Documentar evidências, limitações e resultados, preservando todos os testes anteriores.

Não aprovados: nenhum.

Observações: Nenhuma

## 6.4 — Robustez do backup

Aprovados:

- ROB-01 — Validar falta de espaço no armazenamento temporário do servidor.
- ROB-02 — Validar falta de espaço no destino selecionado pelo usuário.
- ROB-03 — Validar destinos sem permissão de gravação ou somente leitura.
- ROB-04 — Validar remoção inesperada do pendrive durante a transferência e gravação.
- ROB-05 — Impedir que arquivos incompletos sejam apresentados como backups válidos.
- ROB-06 — Utilizar gravação temporária e finalização segura do arquivo, quando suportado pelo destino.
- ROB-07 — Impedir a sobrescrita ou perda de backups válidos em caso de falha.
- ROB-08 — Tratar nomes de arquivos e caminhos com espaços, acentos e caracteres permitidos pelo sistema operacional.
- ROB-09 — Validar interrupções de rede durante a geração e transferência do backup.
- ROB-10 — Validar encerramento inesperado do aplicativo durante a operação.
- ROB-11 — Validar interrupção e reinicialização do backend durante a operação.
- ROB-12 — Tratar expiração de sessão durante a geração, transferência e confirmação do backup.
- ROB-13 — Diferenciar arquivo salvo e verificado de operação confirmada no histórico central.
- ROB-14 — Permitir recuperação segura de confirmações pendentes após reinicialização do aplicativo.
- ROB-15 — Impedir duplicação de registros no histórico durante novas tentativas de confirmação.
- ROB-16 — Preservar a autenticação e a vinculação da operação ao usuário responsável.
- ROB-17 — Preservar o formato criptografado e o mecanismo de recuperação já implementados.
- ROB-18 — Validar arquivos truncados, corrompidos e adulterados.
- ROB-19 — Validar tentativas de restauração com chave incorreta.
- ROB-20 — Validar consistência de backups gerados durante operações simultâneas de leitura e gravação.
- ROB-21 — Garantir limpeza segura de arquivos temporários após falhas, cancelamentos e reinicializações.
- ROB-22 — Impedir exposição de dados clínicos, credenciais ou chaves em logs e mensagens de erro.
- ROB-23 — Preservar as restrições de acesso aos arquivos temporários e materiais criptográficos.
- ROB-24 — Apresentar mensagens claras e específicas para os diferentes tipos de falha.
- ROB-25 — Preservar progresso real e responsividade da interface durante a operação.
- ROB-26 — Preservar o último backup válido quando uma nova tentativa falhar ou for cancelada.
- ROB-27 — Garantir consistência entre indicadores, histórico e auditoria das operações.
- ROB-28 — Validar concorrência entre usuários que solicitam backups simultaneamente.
- ROB-29 — Preservar o padrão visual e a política de backup manual já homologados.
- ROB-30 — Executar restaurações completas em ambientes isolados com diferentes volumes de dados.
- ROB-31 — Comparar registros, relacionamentos, anexos, usuários, configurações e auditoria após restauração.
- ROB-32 — Validar invalidação de sessões e demais mecanismos de segurança após restauração.
- ROB-33 — Homologar gravação, cancelamento e remoção inesperada de pendrive em Windows físico.
- ROB-34 — Documentar procedimentos de recuperação de falhas e limitações do armazenamento removível.
- ROB-35 — Preservar todos os testes existentes e não modificar bancos operacionais ou backups históricos.

Não aprovados: nenhum.

Observações: Nenhuma

## 6.5 — Revisão técnica e segurança

Aprovados:

- REV-01 — Revisar os mecanismos de autenticação, armazenamento de PINs e proteção contra tentativas excessivas de acesso.
- REV-02 — Revisar criação, expiração, revogação e isolamento das sessões.
- REV-03 — Verificar autenticação e autorização em todos os endpoints protegidos da API.
- REV-04 — Revisar validação de entradas, consultas parametrizadas e proteção contra injeção SQL.
- REV-05 — Verificar a validação obrigatória dos certificados HTTPS, sem mecanismos inseguros de contorno.
- REV-06 — Revisar recuperação administrativa de acesso, garantindo ausência de senhas mestras ou acessos ocultos.
- REV-07 — Verificar ausência de credenciais, tokens e chaves privadas incorporados ao código ou instalador.
- REV-08 — Revisar mecanismos de idempotência, controle de versões e proteção contra repetição indevida de operações.
- REV-09 — Revisar o tratamento de dados pessoais e clínicos considerando os princípios aplicáveis da LGPD.
- REV-10 — Verificar ausência de informações sensíveis desnecessárias em logs, mensagens de erro e diagnósticos.
- REV-11 — Revisar permissões dos arquivos do banco, anexos, backups e arquivos temporários.
- REV-12 — Verificar ausência de bancos operacionais ou dados clínicos persistentes indevidos no cliente.
- REV-13 — Revisar validação de tipo, tamanho, conteúdo e integridade dos anexos.
- REV-14 — Revisar abertura e exportação de documentos, incluindo proteção contra caminhos inseguros e injeção de fórmulas em planilhas.
- REV-15 — Verificar descarte adequado de arquivos temporários e informações de sessões encerradas.
- REV-16 — Revisar esquema, relacionamentos, restrições e integridade referencial do SQLite.
- REV-17 — Revisar transações, tratamento de falhas e comportamento em operações concorrentes.
- REV-18 — Validar migrações de esquema em cópias isoladas, preservando registros e relacionamentos.
- REV-19 — Verificar compatibilidade entre versões do cliente, backend e esquema do banco.
- REV-20 — Garantir que alterações cadastrais não comprometam o histórico dos atestados e CATs.
- REV-21 — Revisar limpeza de registros técnicos temporários sem comprometer dados operacionais ou auditoria.
- REV-22 — Revisar organização do código, responsabilidades dos módulos e separação entre cliente e servidor.
- REV-23 — Identificar código obsoleto, duplicações relevantes e componentes comprovadamente inutilizados.
- REV-24 — Revisar tratamento de exceções, fechamento de conexões, arquivos, threads e demais recursos.
- REV-25 — Verificar dependências Python, versões, compatibilidade e consistência do ambiente.
- REV-26 — Verificar vulnerabilidades conhecidas nas dependências utilizadas.
- REV-27 — Revisar licenças das bibliotecas, ícones e demais recursos distribuídos com o sistema.
- REV-28 — Investigar o aviso de depreciação do httpx identificado nos testes anteriores.
- REV-29 — Evitar atualizações indiscriminadas de dependências ou refatorações sem benefício comprovado.
- REV-30 — Revisar abrangência, consistência e rastreabilidade dos registros de auditoria.
- REV-31 — Revisar verificações de saúde do backend, banco de dados e armazenamento.
- REV-32 — Validar diagnósticos técnicos sem exposição de informações sensíveis.
- REV-33 — Revisar mecanismos de supervisão, reinicialização e recuperação do serviço em ambiente isolado.
- REV-34 — Validar proteções contra inicialização indevida quando o armazenamento obrigatório estiver indisponível.
- REV-35 — Revisar documentação técnica, configuração, implantação e recuperação administrativa.
- REV-36 — Classificar os problemas encontrados por gravidade, impacto e evidência técnica.
- REV-37 — Corrigir problemas críticos e de gravidade alta antes da implantação definitiva.
- REV-38 — Criar testes de regressão para os problemas efetivamente corrigidos.
- REV-39 — Preservar funcionalidades homologadas, padrão visual e todos os testes automatizados existentes.
- REV-40 — Documentar problemas corrigidos, riscos residuais, limitações e recomendações.
- REV-41 — Não modificar infraestrutura de produção, sistemas existentes ou bancos operacionais durante a revisão.
- REV-42 — Não realizar mudanças estruturais relevantes sem justificativa técnica e aprovação prévia.

Não aprovados: nenhum.

Observações: Nenhuma

## 6.6 — Empacotamento, instalação e homologação

Aprovados (requisitos iniciais fornecidos na complementação e requisitos complementares recuperados da aprovação anterior):

- INS-01 — Detectar instalações anteriores do sistema.
- INS-02 — Permitir a desinstalação segura da versão v1.1.0.
- INS-03 — Remover executáveis, atalhos e registros da instalação anterior.
- INS-04 — Permitir a limpeza dos dados e configurações locais mediante confirmação explícita.
- INS-05 — Preservar documentos e backups por padrão.
- INS-06 — Não realizar migração automática do banco local da versão 1 para a versão 2.
- INS-07 — Permitir a atualização de futuras versões do cliente sem perda das configurações necessárias.
- INS-08 — Disponibilizar um desinstalador próprio para a versão 2.
- INS-09 — Garantir que a desinstalação de um cliente não afete o banco central ou os demais usuários.
- INS-10 — Validar os procedimentos de instalação, atualização e desinstalação em Windows real.

Requisitos complementares aprovados:

- INS-11 — Gerar o executável e o instalador Windows em ambiente Windows nativo pelo GitHub Actions.
- INS-12 — Manter o desenvolvimento principal no Ubuntu, sem exigir máquina virtual.
- INS-13 — Distribuir o cliente com todas as dependências necessárias, sem instalação manual do Python.
- INS-14 — Garantir que o instalador contenha somente os componentes necessários ao cliente.
- INS-15 — Excluir do pacote bancos operacionais, segredos, chaves privadas e ferramentas administrativas do backend.
- INS-16 — Identificar corretamente versão, arquitetura, fabricante e ambiente do aplicativo.
- INS-17 — Preservar a identidade visual institucional, ícones e recursos oficiais do projeto.
- INS-18 — Gerar checksum SHA-256 e identificação do commit correspondente a cada instalador.
- INS-19 — Documentar o procedimento reproduzível de geração dos instaladores.
- INS-20 — Disponibilizar instalação compatível com Windows 10 e 11 de 64 bits.
- INS-21 — Permitir criação de atalhos na área de trabalho e no menu Iniciar.
- INS-22 — Utilizar diretórios apropriados do Windows para executáveis e configurações locais.
- INS-23 — Garantir utilização cotidiana sem privilégios administrativos.
- INS-24 — Tratar permissões de instalação e apresentar mensagens claras quando houver restrições.
- INS-25 — Distribuir a configuração pública de conexão HTTPS e o certificado público da CA necessários ao ambiente.
- INS-26 — Dispensar configuração manual de IP, porta ou certificado pelos usuários operacionais.
- INS-27 — Diferenciar claramente instaladores e ambientes de homologação e produção.
- INS-28 — Impedir conexão inadvertida de um cliente de homologação ao ambiente de produção.
- INS-29 — Permitir alteração técnica da configuração de conexão sem expor segredos ou desativar a validação HTTPS.
- INS-30 — Validar atualização sobre uma instalação existente da versão 2.
- INS-31 — Preservar configurações locais necessárias e preferências centralizadas durante atualizações.
- INS-32 — Tratar tentativas de atualização enquanto o aplicativo estiver em execução.
- INS-33 — Validar interrupção, cancelamento e falhas durante instalação ou atualização.
- INS-34 — Documentar recuperação de instalações malsucedidas e retorno a uma versão compatível.
- INS-35 — Apresentar mensagens claras quando houver incompatibilidade entre cliente e servidor.
- INS-36 — Avaliar alertas do Windows Defender e SmartScreen sem desativar mecanismos de proteção.
- INS-37 — Manter atualizações manuais por instalador, sem implementar atualizador automático nesta entrega.
- INS-38 — Preparar ambiente temporário de homologação com backend e banco de dados isolados.
- INS-39 — Utilizar dados fictícios e documentos de teste durante a homologação presencial.
- INS-40 — Validar instalação, atualização e desinstalação em computador Windows físico.
- INS-41 — Executar o roteiro de compatibilidade Windows aprovado na Entrega 6.1.
- INS-42 — Executar testes de backup em pendrive, exportação e abertura de documentos.
- INS-43 — Validar comunicação HTTPS pela rede local entre clientes e backend de homologação.
- INS-44 — Validar utilização simultânea de clientes em Windows e Ubuntu.
- INS-45 — Realizar homologação operacional com a participação da Cintia, conforme sua disponibilidade.
- INS-46 — Registrar sugestões, dificuldades de utilização e necessidades operacionais identificadas.
- INS-47 — Classificar sugestões entre defeitos, melhorias essenciais e funcionalidades futuras.
- INS-48 — Submeter melhorias adicionais à aprovação antes de ampliar o escopo.
- INS-49 — Elaborar guia de instalação, atualização e desinstalação para Windows.
- INS-50 — Elaborar guia simplificado de utilização destinado aos funcionários.
- INS-51 — Elaborar roteiro de homologação técnica e operacional com registro dos resultados.
- INS-52 — Executar regressão completa após correções decorrentes da homologação.
- INS-53 — Remover o ambiente temporário de homologação dos computadores envolvidos após sua utilização, mediante autorização.
- INS-54 — Consolidar documentação, evidências, matriz de requisitos e pendências.
- INS-55 — Preservar código-fonte, instaladores históricos e backups das entregas anteriores.
- INS-56 — Realizar backup definitivo e versionamento da Entrega 6 somente após aprovação da homologação.
- INS-57 — Não realizar implantação definitiva nem alterar a infraestrutura de produção antes da Entrega 7.

Não aprovados: nenhum.

Observações: Nenhuma

## Complementações, critérios e decisões

Esta seção registra informações disponíveis na consolidação anterior e nas mensagens de planejamento. Não constitui transcrição integral das mensagens antigas nem acrescenta requisitos. A redação original das complementações anteriores às aprovações disponíveis não pôde ser conferida integralmente.

### Compatibilidade Windows

Windows 10 e 11 de 64 bits; resoluções 1366×768, 1600×900, 1920×1080 e 2560×1440; escalas 100%, 125% e 150%. Preservar compatibilidade Ubuntu e padrão visual. Homologação em computador físico, sem máquina virtual.

### Desempenho — metas e cenários registrados na consolidação anterior

| Atestados sintéticos | Usuários simultâneos |
|---:|---|
| 500 | 1 e 2 |
| 2.000 | 1, 2 e 5 |
| 10.000 | 1, 2, 5 e 10 |
| 25.000 | 5 e 10 |
| 50.000 | 10 (exploratório) |

| Operação em utilização normal | Meta p95 |
|---|---:|
| Navegação | 300 ms |
| Pesquisas, filtros, listagens, paginação e operações cadastrais | 500 ms |
| Visão Geral e relatórios | 1 s |
| Excel com 10.000 registros | 5 s |
| PDF com 10.000 registros | 15 s |

Medir p50, p95, p99, erros e recursos; comparar antes e depois no mesmo ambiente; separar estresse de utilização normal; justificar desvios. Não sacrificar segurança ou integridade. Para backup, priorizar integridade, progresso e responsividade. Não usar bancos operacionais nos benchmarks. Preservar os 584 testes existentes.

### Multiusuário

Testes prolongados de pelo menos duas horas, em ambiente isolado. Preservar controle de conflitos, idempotência, sessões, rascunhos e preferências. Não introduzir funcionamento offline, sincronização local ou mudanças estruturais sem aprovação. O contexto anterior registra preferência por controle otimista de conflitos, sem bloqueios exclusivos ou infraestrutura adicional; a mensagem original dessa discussão não está disponível integralmente.

### Backup

Trecho da mensagem de planejamento disponível: “Conforme definimos na Entrega 5, permaneceremos com backup manual, sem agendamento automático, sem armazenamento em nuvem, sem exclusão automática de backups antigos, sem senha adicional para a geração cotidiana e com restauração exclusivamente administrativa.”

“Também não haverá alteração nas partições ou criptografia integral dos discos do servidor.”

Estados propostos na mensagem de planejamento: Backup concluído (arquivo salvo, integridade verificada e histórico atualizado); Confirmação pendente (arquivo salvo e verificado, mas o histórico ainda não foi atualizado); Falha na geração do backup; Backup cancelado. Uma falha ou cancelamento não deverá invalidar o último backup concluído anteriormente. Persistência de confirmações pendentes sem armazenamento indevido de dados clínicos ou credenciais. Testes com arquivos fictícios e dispositivos de homologação. Limitação: não é possível garantir integridade física de pendrive defeituoso ou removido antes da conclusão efetiva da gravação.

### Revisão técnica e segurança

Classificação apresentada no planejamento: crítica (correção obrigatória), alta (correção obrigatória), média (avaliar e priorizar), baixa (avaliar), informativa (documentar). Nenhum problema crítico ou alto conhecido deverá permanecer sem tratamento na versão destinada à implantação. Revisão não equivale a certificação de segurança ou conformidade integral com a LGPD.

Decisões mantidas: SQLite centralizado; login e PIN de seis dígitos; mesmas permissões para usuários operacionais; recuperação administrativa separada; armazenamento convencional sem alteração de partições; backups criptografados; HTTPS pela rede local; acesso externo e integração ERP fora do escopo; implantação definitiva somente na Entrega 7.

### Empacotamento e homologação

Desenvolvimento Ubuntu, compilação Windows nativa no GitHub Actions, homologação presencial preferencialmente com Cintia, backend temporário isolado e dados fictícios. A versão antiga não foi utilizada operacionalmente pela Cintia. Limpeza de dados locais somente após verificação e autorização; preservar documentos e backups por padrão; sem migração automática. Preservar histórico do código e instaladores anteriores.

Homologação técnica: instalação, desinstalação, HTTPS, compatibilidade Windows, resoluções e escalas, abertura de documentos, exportação PDF/Excel, backup em pendrive, recuperação de falhas e atualização do cliente. Homologação operacional: facilidade de utilização, cadastro de atestados e CATs, consultas, campos, relatórios, navegação, adequação à rotina e sugestões da Cintia. Permitir utilização espontânea e avaliar sugestões antes de ampliar escopo.

Ressalvas registradas no planejamento (não são novos requisitos): não foi proposta aquisição de certificado comercial de assinatura de código; possíveis alertas SmartScreen; disponibilidade e limites do GitHub Actions ainda precisam ser verificados; local do backend temporário ainda a definir; commit/push intermediário para compilação sujeito a autorização separada.

### Decisão posterior sobre execução

O usuário concordou em dividir a execução em etapas. Prompt 19 exclusivamente para consolidação e diagnóstico inicial, sem alteração funcional. Classificar evidências existentes, lacunas, dependências e esforço; compartilhar evidências entre requisitos sem eliminar nenhum. A divisão posterior em subprompts é preliminar e depende do diagnóstico. Checkpoints persistentes, testes direcionados e backups preventivos proporcionais ao risco; consolidação definitiva somente após homologação. Não iniciar desenvolvimento ou implantação nesta recuperação documental.

## Conferência final

| Frente | Aprovados | Redação integral recuperada | Lacunas |
|---|---:|---:|---:|
| 6.1 | 14 | 14 | 0 |
| 6.2 | 30 | 30 | 0 |
| 6.3 | 32 | 32 | 0 |
| 6.4 | 35 | 35 | 0 |
| 6.5 | 42 | 42 | 0 |
| 6.6 | 57 | 57 | 0 |
| **Total** | **210** | **210** | **0** |

Fontes: 156 textos das mensagens de aprovação disponíveis nesta conversa e 54 textos integrais fornecidos pelo usuário na mensagem de complementação. Conferência estrutural: 210 identificadores esperados, 210 presentes, nenhuma duplicidade e nenhum marcador de lacuna de requisito. Os 156 textos anteriores foram preservados sem alteração; os 54 textos complementares foram incorporados literalmente. A redação integral de todas as discussões e complementações antigas não pôde ser conferida de forma independente. Nenhuma nova aprovação é necessária. Documento destinado à consolidação e ao diagnóstico inicial do Prompt 19, sem autorização de implementação.
