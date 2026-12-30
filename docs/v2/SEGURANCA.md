# Segurança — Controle de Atestados 2.0

> **Revisão da Entrega 5.** Valem a seção "Entrega 5" ao final e
> [BACKUP_RESTAURACAO.md](BACKUP_RESTAURACAO.md). Estão **superadas** as propostas de backup
> automatizado, cópia externa programada, volume ou disco criptografado, alteração de partições
> e armazenamento em nuvem.

## Autenticação e contas (decisões aprovadas)

- Contas individuais para Cintia, RH e eventuais estagiárias, cadastradas diretamente na versão 2.0.
- Todos os usuários têm permissões operacionais iguais nesta versão.
- Todos podem acessar informações médicas, CID, observações e anexos.
- Qualquer usuário autenticado pode criar e gerenciar outras contas operacionais.
- Autenticação por login e **PIN de exatamente seis dígitos ASCII**.
- Não há hierarquias complexas nem permissões personalizadas nesta versão.

## Proteções de autenticação (parte da Entrega 1 — decisões aprovadas)

1. **Hash scrypt com salt individual por conta** (reaproveitado de `app/services/auth.py`).
2. **Proteção contra tentativas excessivas de autenticação** (bloqueio/espera após falhas repetidas).
3. **Sessões com tokens opacos, revogáveis e com expiração.**
4. **Armazenamento somente do hash dos tokens no servidor** (não armazenar tokens em texto claro).
5. **Tokens mantidos em memória no cliente inicialmente.**
6. **Não permitir consulta de PINs existentes** (apenas validação de hash).
7. **Redefinição de PIN com troca obrigatória no próximo acesso.**
8. **Revogação de sessões após desativação ou redefinição de credenciais.**
9. **Impedir desativação da última conta ativa** (sempre manter ao menos uma conta operacional).
10. **Identificador imutável por usuário** para auditoria (não reutilizar IDs de usuários desativados).
11. **Preservação do histórico de usuários desativados** (não excluir contas; marcar como inativas).
12. **Auditoria das operações de gerenciamento de contas** e de acesso a informações sensíveis.
13. **Não registrar PINs, tokens ou conteúdo clínico nos logs técnicos** (mesmo princípio de `app/services/audit.py` e `app/services/startup_log.py`).
14. **Criação segura da primeira conta, sem credenciais padrão embutidas.**
15. **Erros de autenticação não permitem identificar facilmente quais contas existem** (resposta genérica para usuário ou senha incorretos).
16. **Erros não expõem caminhos internos, consultas SQL, credenciais ou informações clínicas.**

## Separação de responsabilidades (decisão aprovada)

- **Gerenciamento de contas operacionais:** criação, edição, inativação e redefinição de PIN de usuários (disponível a qualquer usuário autenticado nesta versão).
- **Administração técnica do servidor:** inicialização, parada, backups, restore, Caddy, Docker, montagem de armazenamento (fora do escopo da aplicação; responsabilidade de infraestrutura).
- **Endpoints de restauração de backup** não ficam disponíveis para usuários operacionais; são de responsabilidade da administração técnica.

## Backup e restauração

- Reaproveitar o mecanismo existente de snapshot, criptografia, verificação e restauração (`app/services/backups.py`), adaptado para execução no servidor.
- Incluir **banco operacional e contas de acesso** em uma estratégia consistente de backup.
- Automatizar backups criptografados.
- Prever **cópia externa em dispositivo físico independente**.
- Validar periodicamente a **restauração** (não apenas criar backups).
- Proteger **arquivos temporários** (`/armazenamento2/controle-de-atestados/tmp/`).
- Estudar **volume criptografado dedicado à aplicação no HD**, sem alterar ou formatar volumes das outras aplicações.

## Auditoria

- Não considerar a auditoria SQLite imutável (arquivo sob controle do servidor).
- **Impedir alterações arbitrárias da auditoria pela API** (apenas inserção via triggers e operações de servidor; nenhuma endpoint permite editar/excluir linhas de `auditoria`).
- A auditoria registra ator, ação, entidade e registro_id; sem CPF, senha ou conteúdo clínico (princípio de `app/services/audit.py`).

## Dados médicos e anexos

- Anexos em BLOB no SQLite, limite individual de 10 MiB, validação de assinatura e SHA-256 (`app/services/anexos.py`).
- Todos os usuários operacionais podem acessar CID, observações e anexos médicos nesta versão (risco documentado abaixo).
- Não registrar conteúdo clínico nos logs técnicos.

## Riscos residuais (registro explícito — não são decisões pendentes)

1. **PIN de seis dígitos:** espaço de busca reduzido (1.000.000 combinações), vulnerável a tentativa excessiva se a proteção de lockout falhar; não substitui proteção de rede e controle de acesso.
2. **Acesso clínico integral:** todos os usuários operacionais podem ver CID, observações e anexos médicos de qualquer funcionário; não há diferenciação de acesso clínico nesta versão.
3. **Gerenciamento de contas por qualquer usuário:** qualquer usuário autenticado pode criar ou desativar contas, incluindo contas com acesso a dados sensíveis.

> A utilização de dados reais depende de **aprovação de segurança e autorização da empresa** (condição obrigatória).

## Pendências de retenção, LGPD e autorização

- Política de retenção de atestados, CATs, anexos e CID a definir pela empresa.
- Adequação à LGPD para dados médicos a validar.
- Autorização de acesso a dados médicos por usuários operacionais a ser formalmente aprovada.

## Risco de hardware

O HD apresentou **SMART PASSED**, mas possui **80.991 horas de funcionamento**. Isso eleva o risco de falha do disco; a cópia externa independente e a validação periódica de restauração são críticas.

## Política efetiva da Entrega 1

Os itens de infraestrutura, automação e acesso clínico acima são metas da plataforma. A entrega local cobre autenticação, contas e leitura de auditoria. Os parâmetros e comandos estão em [ENTREGA1.md](ENTREGA1.md).

### Cadastros e importação (Entrega 2)

Mutações exigem `Idempotency-Key` e revalidam a sessão dentro da transação, antes de gravar ou repetir uma resposta. O responsável vem sempre da sessão. As respostas guardadas para replay contêm identificadores, versões e resumos, sem CPF. A prévia da importação não devolve CPF e o arquivo da planilha não sai do cliente. O corpo das requisições é limitado a 2 MiB. A exclusão de funcionário com histórico é recusada.

`GET /funcionarios?busca=` aceita CPF. O cliente v2 não usa o parâmetro e o backend não registra a query string, mas um proxy reverso a registraria: tratar antes da implantação.

### Sessão e concorrência

O processo Uvicorn usa WAL, chaves estrangeiras e conexões independentes. A inicialização repete somente o pedido de WAL em caso de SQLITE_BUSY, dentro do orçamento de 10 s. A versão é conferida novamente depois de obter o lock de cada migração. O servidor de desenvolvimento limita a concorrência do Uvicorn a 64. Para scrypt há duas vagas por padrão, com espera de até 3 s por derivação. Saturação devolve 503. O semáforo é local ao processo. Não multiplicar workers sem revisar esse limite e o cache de sessões.

O login e a reautenticação comparam a credencial fora do lock de escrita. Após BEGIN IMMEDIATE o backend confere novamente o horário, a sessão, o digest do token, a conta, a obrigatoriedade de troca, a credencial e o bloqueio aplicável. Uma mudança de credencial invalida a verificação anterior. Uma revogação já confirmada impede a escrita. Se a escrita obteve o lock e foi autorizada primeiro, a revogação seguinte não desfaz o efeito. O logout só revoga a sessão apresentada. A troca do próprio PIN mantém essa sessão e revoga as demais. A redefinição administrativa e a desativação revogam todas as sessões da conta alvo.

O GET de sessão devolve a projeção autorizada na leitura. Listagens de contas e auditoria ainda revalidam no mesmo snapshot de leitura da consulta. Uma leitura autorizada pode terminar depois de uma revogação posterior. A identificação para triggers usa ContextVar por requisição, restaurado no bloco finally.

A validade máxima é 8 h e a inatividade é de 30 min. O backend registra atividade em memória e persiste ao atingir 5 s desde a última gravação. Reiniciar pode antecipar a expiração pelo intervalo ainda não persistido. A autorização verifica a inatividade mesmo quando o registro ainda existe. A limpeza global usa o vencimento absoluto ou a retenção de revogações de até sete dias para não excluir prematuramente uma sessão ativa em memória.

### Origem e bloqueios

O bloqueio começa em 5 falhas da combinação conta e origem, 10 da conta entre origens ou 20 da origem comum a várias contas. O atraso começa em 30 s e dobra até 900 s. A resposta 429 inclui Retry-After. A confirmação do PIN usa contadores separados por responsável e por responsável com origem. O sucesso de uma conta não zera o contador compartilhado da origem externa. Login inexistente também consome verificação scrypt fictícia e tentativas. A limpeza descarta contadores desbloqueados antigos após 24 h e prioriza remover os mais antigos sem bloqueio sob pressão de capacidade (20 mil linhas por padrão). Se só restarem bloqueios ativos, a transação que excederia a capacidade é recusada.

Loopback, origem desconhecida e o endereço reconhecido do próprio proxy em modo confiável não impõem bloqueio coletivo. Permanecem os limites de conta, conta com origem e processamento. Uma rede NAT externa ainda pode compartilhar o limite de origem. Verificar a topologia antes da implantação.

Uvicorn roda com `proxy_headers=False`. A aplicação usa o par TCP e ignora X-Forwarded-For por padrão. No futuro, se Caddy for a única entrada, restringir o backend ao proxy, habilitar `SST_TRUST_PROXY_HEADERS=1` e definir `SST_TRUSTED_PROXIES=127.0.0.1` somente se esse for o par observado. Não permitir clientes diretos com o mesmo endereço confiável. No [reverse_proxy do Caddy](https://caddyserver.com/docs/caddyfile/directives/reverse_proxy#defaults), manter a política padrão de ignorar valores encaminhados pelo cliente externo. Uma topologia com proxies adicionais exige revisão explícita de cada salto.

Com um único cabeçalho de até 2048 caracteres e no máximo 16 entradas não vazias, a aplicação percorre da direita para a esquerda até o primeiro IP não confiável. Para `203.0.113.10, 10.0.0.1`, a origem é `10.0.0.1` salvo confiança explícita nesse salto. Nesse caso é `203.0.113.10`. Prefixos à esquerda do cliente não participam. Duplicidade, excesso, IP inválido no trecho examinado ou ausência de cliente identificável levam ao par TCP. Nenhum Caddy foi configurado nesta etapa.

### Idempotência de contas

A UI gera um UUID por intenção para criar, editar, desativar e redefinir PIN. Criar, mudar login ou situação, desativar e redefinir PIN enviam o PIN de confirmação. A mesma tentativa manual com conteúdo idêntico após erro de transporte ou 5xx mantém a chave na sessão, inclusive ao reconstruir a tela. A comparação local usa HMAC com segredo efêmero. PINs são limpos do formulário após a resposta. Alterar os campos, inclusive os PINs, define outra intenção. Uma resposta definitiva encerra a intenção. A UI não repete automaticamente nem persiste chaves ao sair. Após reiniciar o cliente ou perder a sessão, conferir o resultado antes de reenviar.

A API admite clientes sem chave, sem deduplicação nesse caso. O escopo combina ID do responsável, método, rota com alvo e SHA-256 da chave. O servidor identifica o conteúdo canônico por HMAC-SHA256. O segredo aleatório de 32 bytes fica em `idempotencia.secret` junto ao banco, fora do Git e do arquivo de backup, com modo 0600 em POSIX. Restringir o diretório e as ACLs, inclusive no Windows. Como alternativa, injetar `SST_IDEMPOTENCY_SECRET` de alta entropia por gestão de segredos. Manter o mesmo segredo entre reinícios. Um arquivo truncado é recusado. A perda ou rotação do segredo impede reconhecer conteúdo anterior durante a retenção. O comprometimento simultâneo do segredo e do banco expõe o PIN curto a adivinhação offline.

A tabela contém metadados, HMAC, status e a projeção pública de conta, que inclui nome e login. Não contém o corpo, PIN, token ou Authorization. A autorização (e, quando exigida, a confirmação por PIN) precede o replay. Conteúdo divergente com chave vigente retorna 409. A resposta original não é uma consulta do estado atual. Efeito, auditoria e registro são confirmados juntos. A limpeza remove expirados ao iniciar e gravar, e a busca verifica a validade. Após 24 h não há garantia de deduplicação. A capacidade padrão de 20 mil registros válidos impede novas gravações com chave até liberar espaço (503 e rollback). Login, logout e troca do próprio PIN seguem suas regras de sessão.

### Confirmação por PIN (política definitiva, 28/12/2026)

O PIN atual do responsável é exigido para criar usuário, alterar login, ativar, desativar, redefinir PIN de outra conta e alterar o próprio. Mudar só o nome e as operações do dia a dia usam a sessão revalidada. O servidor decide pela comparação com o registro gravado, na própria transação, e o bloqueio por tentativas vale para todas as operações confirmadas. Isso elimina a brecha da primeira versão da 2.1, em que uma sessão aberta permitia criar uma conta conhecida e assumir as demais. Detalhes na [Entrega 2.1](ENTREGA2_1.md#6-política-de-confirmação-por-pin).

### Recuperação local

Realizar a recuperação com o serviço parado e cópias protegidas. O código não coordena restauração online. Snapshots com contas, sessões, tentativas ou idempotência exigem criptografia na criação e na leitura. O formato atual usa scrypt, AES-CTR e HMAC. A senha aceita 6 a 256 caracteres. Usar uma senha longa, aleatória e independente dos PINs.

A validação confere versão, estrutura, integridade, referências e hashes dos anexos. Uma base com contas recusa imagem sem conta ativa. A cópia de segurança anterior usa a mesma senha. O procedimento prepara a imagem temporária com evento de restauração, revogação de todas as sessões ainda ativas e exclusão da idempotência antes de publicar via SQLite backup. Preserva contas, histórico de auditoria, tentativas e dados operacionais do snapshot. Reautenticar e reconciliar operações pendentes antes de reenviar. A leitura de formatos antigos e o modo sem senha para bases sem material de autenticação servem à regressão. A v2 começará vazia, sem fluxo operacional de importação da v1.

## Entrega 3

- Sessão revalidada na transação; leituras de detalhe, visualização e download auditadas sem conteúdo.
- Anexos: extensão e assinatura conferidas, nomes restritos, 10 MiB por arquivo, SHA-256.
- CPF fora de URLs (`POST .../pesquisa`); `GET /funcionarios` recusa busca numérica.
- Rascunhos de sessão expirada só em memória, sem PIN nem token, apenas para o mesmo usuário.
- Limites: sem criptografia própria dos anexos; todas as contas ativas veem os mesmos dados.

## Entrega 3.1

- Importação do CID: exige sessão e chave administrativa no servidor; limites de tamanho; o ZIP é lido em memória, sem extrair para disco; auditada com autor e SHA-256. Com a chave ligada, qualquer conta ativa importa.
- Leituras de CATs e do atestado de origem nos detalhes são auditadas.
- Preferências de tabela não contêm dados de registros e são descartadas ao sair.
- A prévia do CID não grava e não fica guardada no servidor; na estação, é descartada ao sair ou perder a sessão.
- Antes de produção: confirmar a procedência e a integridade do ZIP do CID e definir quem pode importar (Entrega 5).
- Sem novos níveis de acesso, sem mudança na política de PIN nem no TLS.

## Entrega 4

- Consultas de gestão e exportações exigem sessão válida, revalidada antes da entrega; sem níveis de acesso novos.
- Filtros no corpo da requisição, validados no servidor e usados somente em memória (sem SQL montado com entrada do usuário).
- Sem CID, observação clínica ou conteúdo de anexo nas respostas de gestão. CPF no arquivo apenas por opção explícita, registrada na auditoria (`_com_cpf`).
- Textos nunca viram fórmula no Excel.
- Auditoria de consultas e exportações sem o conteúdo; registra a geração, não o salvamento.
- No logout ou perda da sessão, resultados são descartados e respostas pendentes ignoradas.
- O arquivo salvo na estação contém dados pessoais e sai do controle do sistema.

## Encerramento das Entregas 4 e 4.1

Alterações de origem não comprovada nos bancos de homologação seguem como item de investigação (infraestrutura e segurança, Entrega 5). Não há falha de segurança comprovada. Fatos e hipóteses em [CHECKPOINT_ENTREGA4_1.md](CHECKPOINT_ENTREGA4_1.md#ocorrências-nos-bancos).

## Entrega 5

- **Armazenamento convencional** (SQLite e arquivos com permissões Linux, padrão do ERP
  Contratos, sem permissões abertas): pasta de dados 700, arquivos 600, processo com `umask 077`,
  contêiner sem root, sem capacidades e com raiz somente leitura. Não há criptografia do banco,
  disco ou volume.
- **Criptografia obrigatória** apenas nos arquivos de backup (chave pública no servidor, privada
  fora dele) e no HTTPS. Chaves de backup, TLS e idempotência são distintas.
- **Temporários:** instantâneo em claro só durante a cifragem; apagados ao concluir, cancelar,
  expirar e na inicialização. Apagamento físico irrecuperável não é garantido.
- **Backup:** operação e download só para quem pediu (outra conta recebe 404); sem URL pública
  nem token em URL; sessão revalidada durante a transferência.
- **Recuperação de acesso:** [RECUPERACAO_ADMINISTRATIVA.md](RECUPERACAO_ADMINISTRATIVA.md).
- **Certificados de desenvolvimento:** novos em `certificados-dev-entrega5/` (CA nova, pois a
  anterior vence em 20/01/2027 junto com o servidor); fora do Git.
- **Riscos residuais:** acesso físico ao disco; administrador do sistema ou membro do grupo
  `docker`; perda da chave privada ou da frase torna os backups irrecuperáveis; o pendrive sai da
  empresa apenas com conteúdo cifrado, mas sua perda reduz as cópias disponíveis.

### Defeito de integridade corrigido em 30/12/2026

`private_file` abria e fechava o banco só para ajustar permissões. No Linux, fechar qualquer
descritor de um arquivo libera **todos** os bloqueios POSIX do processo sobre ele; outro processo
podia então apagar o WAL em uso. O defeito existia também no checkpoint `49ed3ce` e foi
reproduzido com dois processos. A função passou a usar `mknod`, `lstat` e `chmod`, sem abrir
arquivos existentes, e há teste de regressão. Não há prova de que ele explique as gravações
históricas.

### Rastreabilidade da recuperação administrativa

A auditoria registra o ator `cli:recuperacao`, sem identificar nominalmente o operador do
terminal. Limitação conhecida, registrada na homologação de 30/12/2026 e não alterada.
