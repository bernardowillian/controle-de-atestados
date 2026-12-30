# Entrega 5 — infraestrutura, segurança, backup, configurações e recuperação

Situação em 30/12/2026: **implementada e homologada manualmente em Linux**
([registro](#registro-da-homologação-manual)). Não é homologação de Windows nem de produção;
nada foi implantado. Resultados e limitações: [relatório](RELATORIO_ENTREGA5.md) e
[checkpoint](CHECKPOINT_ENTREGA5.md).

Documentos da entrega: [implantação](IMPLANTACAO_SERVIDOR.md),
[backup e restauração](BACKUP_RESTAURACAO.md),
[recuperação administrativa](RECUPERACAO_ADMINISTRATIVA.md),
[infraestrutura](INFRAESTRUTURA.md), [segurança](SEGURANCA.md) e [API](API.md).

## Ambiente de homologação (`data-v2/entrega5/`)

> **Não inicie este código apontando para `data-v2/entrega4/controle.db`.** O código está no
> schema 14 e migraria o banco homologado. Use uma cópia ou um banco novo.

Todos os comandos são executados na raiz do projeto. Foram ensaiados em 30/12/2026 numa pasta
descartável (com outra porta e outras pastas), em terminal real.

### 1. Banco — escolha uma opção

**A. Cópia do banco da Entrega 4** (preserva seus registros). Feche antes o backend antigo.
A origem é só lida; a cópia é migrada de 13 para 14.

```bash
.venv/bin/python scripts/preparar-homologacao-entrega5.py --origem data-v2/entrega4/controle.db --destino data-v2/entrega5
```

As contas e os PINs são os mesmos da origem.

**B. Banco inteiramente sintético.** O comando pede nome, login e PIN.

```bash
.venv/bin/python -m app.backend.cli criar-primeira-conta --database data-v2/entrega5/controle.db
```

### 2. Chave de backup de teste

Pede uma frase de ao menos 12 caracteres. É uma chave **descartável**, não a de produção.

```bash
.venv/bin/python -m app.backend.backup_admin gerar-chave --saida data-v2/entrega5/chaves
```

### 3. Backend (terminal 1)

Os certificados da Entrega 5 valem até 29/12/2027 e têm CA própria.
`SST_CID_IMPORT_ENABLED=1` habilita a importação CID-10 só nesta execução; omita para testar a
recusa.

```bash
SST_BACKUP_PUBLIC_KEY=data-v2/entrega5/chaves/chave-backup-publica.pem SST_CID_IMPORT_ENABLED=1 .venv/bin/python -m app.backend.server --database data-v2/entrega5/controle.db --certfile certificados-dev-entrega5/server.pem --keyfile certificados-dev-entrega5/server.key
```

O backend usa a porta 8002: encerre o backend antigo antes.

### 4. Cliente e segundo cliente (terminais 2 e 3)

```bash
SST_SERVER_URL=https://127.0.0.1:8002 SST_CA_BUNDLE=certificados-dev-entrega5/ca.pem .venv/bin/python main.py
```

Repita o mesmo comando para o segundo cliente. A segunda conta é criada no módulo Usuários.

### 5. Dados fictícios (opcional, uma única vez por banco)

```bash
SST_CA_BUNDLE=certificados-dev-entrega5/ca.pem .venv/bin/python scripts/dados-entrega4.py --url https://127.0.0.1:8002 --usuario SEU_LOGIN
```

Se o banco foi copiado da Entrega 4 e já tem os cadastros "E4", o roteiro para sem alterar nada.

### 6. CID-10 por comando (alternativa à tela)

```bash
.venv/bin/python -m app.backend.cli importar-cid /hd/projetos-empresa/materiais/cid10-controle-de-atestados/CID10CSV.zip --database data-v2/entrega5/controle.db
```

### 7. Encerramento

`Ctrl+C` no terminal do backend; feche os clientes pela própria janela.

### 8. Verificação e restauração em pasta descartável

Troque `ARQUIVO.sstbackup` pelo arquivo salvo. A pasta de destino deve ser nova
(`data-v2/entrega5-restauracao` já contém o banco restaurado na homologação: preservar).

```bash
.venv/bin/python -m app.backend.backup_admin inspecionar ARQUIVO.sstbackup
```

```bash
.venv/bin/python -m app.backend.backup_admin verificar ARQUIVO.sstbackup --chave data-v2/entrega5/chaves/chave-recuperacao-privada.pem
```

```bash
.venv/bin/python -m app.backend.backup_admin restaurar ARQUIVO.sstbackup --chave data-v2/entrega5/chaves/chave-recuperacao-privada.pem --destino data-v2/entrega5-restaurado
```

### 9. Recuperação administrativa (no banco restaurado)

```bash
.venv/bin/python -m app.backend.cli recuperar-acesso --login SEU_LOGIN --database data-v2/entrega5-restaurado/controle.db
```

### Certificados novos, se necessário

```bash
.venv/bin/python scripts/gerar-certificados-dev.py --output certificados-dev-homologacao --days 365
```

## Roteiro de homologação manual

Roteiro proposto antes da homologação, mantido como referência. As caixas não foram marcadas
um a um: o que o responsável efetivamente testou está no registro abaixo.

### A. Backup

| # | Cenário | Pré-condições | Passos | Resultado esperado | Aprovação | Observações |
|---|---|---|---|---|---|---|
| A1 | Abrir o módulo e ver os indicadores | Backend e cliente abertos, sem backup anterior | Menu Backup | Indicadores com “—”, “Sem backup” e aviso de que nenhum backup foi concluído | ☐ | |
| A2 | Gerar e salvar | Chave pública configurada; pendrive opcional | Gerar e salvar backup; escolher o destino | Janela de salvamento com nome `Gaucha_Atestados_AAAA-MM-DD_HH-MM-SS.sstbackup`; etapas com progresso; painel com caminho, tamanho e verificação | ☐ | |
| A3 | Abrir pasta e histórico | Cenário anterior | Abrir pasta; Concluir | Gerenciador abre a pasta; histórico mostra Concluído, usuário e tamanho; situação “Em dia” | ☐ | |
| A4 | Cancelar | Banco com volume suficiente para a cópia durar | Gerar e, durante o progresso, Cancelar; repetir e clicar em Sair | Nenhum arquivo novo nem parcial; ao sair, diálogo “Backup em andamento” | ☐ | |
| A5 | Falha de destino | Pasta sem permissão de escrita, e um nome já existente | Tentar salvar em cada um | Mensagem em português; o arquivo existente não é sobrescrito | ☐ | |
| A6 | Demais módulos | Backup em andamento | Navegar, consultar e gravar | Uso normal; a cópia continua | ☐ | |

### B. Configurações

| # | Cenário | Pré-condições | Passos | Resultado esperado | Aprovação | Observações |
|---|---|---|---|---|---|---|
| B1 | Geral | Sessão aberta | Configurações > Geral | Empresa, departamento, horário de Brasília, conexão, HTTPS e ambiente, sem caminhos ou segredos | ☐ | |
| B2 | Preferências e reabertura | Duas contas | Menu recolhido e tela inicial Atestados; salvar; fechar e reabrir | A conta abre como escolhido; a outra mantém o padrão | ☐ | |
| B3 | Restaurar padrões | Cenário anterior | Restaurar padrões | Menu expandido e Visão Geral no próximo acesso | ☐ | |
| B4 | CID-10 habilitado | Backend com `SST_CID_IMPORT_ENABLED=1` | Selecionar o ZIP, gerar prévia, pesquisar, filtrar, confirmar | Prévia completa, confirmação explícita e totais atualizados | ☐ | |
| B5 | CID-10 desabilitado | Backend reiniciado sem a variável | Abrir a aba | Importação recusada; consulta dos códigos continua | ☐ | |
| B6 | Sobre o sistema | Sessão aberta | Abrir a aba | Versões do cliente e do servidor, compatibilidade, desenvolvimento e uso interno | ☐ | |

### C. Recuperação técnica

| # | Cenário | Pré-condições | Passos | Resultado esperado | Aprovação | Observações |
|---|---|---|---|---|---|---|
| C1 | Restaurar um backup | Arquivo gerado no grupo A e a frase da chave | Comandos 8 | Pasta nova com `controle.db`; banco em uso intocado | ☐ | |
| C2 | Conferir o restaurado | Cenário anterior | Subir o backend com `--database` do restaurado e entrar | Registros, anexos e usuários presentes; é preciso autenticar de novo | ☐ | |
| C3 | Arquivo adulterado | Cópia do backup | Alterar um byte da cópia e rodar `verificar` | Recusa; nenhum banco criado | ☐ | |
| C4 | Recuperação de acesso | Banco restaurado | Comando 9 | PIN provisório, troca obrigatória no acesso seguinte e PIN antigo recusado | ☐ | |

### D. Regressões

| # | Cenário | Pré-condições | Passos | Resultado esperado | Aprovação | Observações |
|---|---|---|---|---|---|---|
| D1 | Usuários | Banco de homologação | Cadastrar, editar, filtrar e consultar o que o módulo oferece | Comportamento igual ao homologado nas Entregas 2 a 4.1 | ☐ | |
| D2 | Funcionários | Banco de homologação | Cadastrar, editar, filtrar e consultar o que o módulo oferece | Comportamento igual ao homologado nas Entregas 2 a 4.1 | ☐ | |
| D3 | Unidades | Banco de homologação | Cadastrar, editar, filtrar e consultar o que o módulo oferece | Comportamento igual ao homologado nas Entregas 2 a 4.1 | ☐ | |
| D4 | Cargos | Banco de homologação | Cadastrar, editar, filtrar e consultar o que o módulo oferece | Comportamento igual ao homologado nas Entregas 2 a 4.1 | ☐ | |
| D5 | Médicos | Banco de homologação | Cadastrar, editar, filtrar e consultar o que o módulo oferece | Comportamento igual ao homologado nas Entregas 2 a 4.1 | ☐ | |
| D6 | Atestados | Banco de homologação | Cadastrar, editar, filtrar e consultar o que o módulo oferece | Comportamento igual ao homologado nas Entregas 2 a 4.1 | ☐ | |
| D7 | CATs | Banco de homologação | Cadastrar, editar, filtrar e consultar o que o módulo oferece | Comportamento igual ao homologado nas Entregas 2 a 4.1 | ☐ | |
| D8 | Anexos | Banco de homologação | Cadastrar, editar, filtrar e consultar o que o módulo oferece | Comportamento igual ao homologado nas Entregas 2 a 4.1 | ☐ | |
| D9 | Visão Geral | Banco de homologação | Cadastrar, editar, filtrar e consultar o que o módulo oferece | Comportamento igual ao homologado nas Entregas 2 a 4.1 | ☐ | |
| D10 | Relatórios | Banco de homologação | Cadastrar, editar, filtrar e consultar o que o módulo oferece | Comportamento igual ao homologado nas Entregas 2 a 4.1 | ☐ | |
| D11 | Exportações | Banco de homologação | Cadastrar, editar, filtrar e consultar o que o módulo oferece | Comportamento igual ao homologado nas Entregas 2 a 4.1 | ☐ | |

### E. Infraestrutura isolada (opcional; requer Docker e a imagem construída)

| # | Cenário | Pré-condições | Passos | Resultado esperado | Aprovação | Observações |
|---|---|---|---|---|---|---|
| E1 | Verificações automáticas | Pasta vazia em /tmp; porta livre | `docker build -f deploy/Dockerfile -t controle-de-atestados:e5-teste .` e `.venv/bin/python -u scripts/testar-infraestrutura.py --trabalho "$(mktemp -d /tmp/sst-infra-XXXXXX)"` | Todas as linhas `OK`: inicialização, saúde, logs, persistência, falha de armazenamento, HTTPS e recuperação | ☐ | |

## Registro da homologação manual

Testes manuais **executados e aprovados pelo responsável pelo projeto** em 30/12/2026, em Linux,
com dados fictícios. Não foram executados nem repetidos na consolidação.

### H.1 Preparação

Banco independente da Entrega 5; migração do schema 13 para o 14 com o banco anterior preservado;
geração das chaves de backup e recuperação; certificados de desenvolvimento; backend e cliente
iniciados; HTTPS com certificado validado.

### H.2 Backup (avaliação visual e funcional aprovada)

Gerado `Gaucha_Atestados_2026-12-30_10-53-43.sstbackup` em `~/Downloads/`: backup criptografado,
salvamento pelo diálogo nativo do Linux, verificação de tamanho e SHA-256, situação “em dia”,
registro no histórico centralizado com o responsável, Abrir pasta, Concluir, cancelamento do
diálogo sem comprometer o backup anterior e histórico compartilhado entre usuários. **Sem
homologação** de dispositivo USB físico nem do diálogo do Windows.

### H.3 Configurações — 8/8

Abas Geral, Preferências, CID-10 e Sobre aprovadas visualmente. Funcionais: (1) botão Salvar
habilitado após alteração; (2) salvamento sem erros; (3) menu lateral recolhido após novo login;
(4) abertura direta em Atestados; (5) preferências mantidas ao fechar e reabrir; (6) menu pode
ser expandido; (7) consulta ao dicionário CID-10; (8) pesquisa de códigos.

### H.4 Multiusuário — 8/8

(1) Acesso simultâneo; (2) preferências independentes; (3) histórico de backups compartilhado;
(4) indicadores compartilhados; (5) restauração dos padrões; (6) padrões mantidos após novo
login; (7) restauração isolada entre contas; (8) registros operacionais preservados.

### H.5 Restauração integral — 11/11

Comando `backup_admin restaurar` sobre o arquivo de H.2, com a chave privada (frase pedida de
forma oculta) e destino `data-v2/entrega5-restauracao`. Informado pelo comando: formato 3,
schema 14, `RSA-OAEP-SHA256+AES-256-GCM-STREAM`, blocos de 1.048.576 bytes, criação em
30/12/2026 13:54:02 UTC; banco com permissões 0600.

| Entidade | Qtde | Entidade | Qtde |
|---|---:|---|---:|
| Usuários | 3 | Atestados | 9 |
| Unidades | 21 | Vínculos de CID | 2 |
| Cargos | 70 | CATs | 4 |
| Médicos | 5 | Anexos | 3 |
| Funcionários | 340 | Anexos de CATs | 0 |
| Catálogo CID-10 | 14.233 | Auditoria | 646 |
| Importações CID-10 | 3 | Backups | 1 |
| Preferências | 0 | | |

O backup é anterior à personalização das preferências (por isso 0).

Aprovados: (1) integridade SQLite OK; (2) sem violação de chave estrangeira; (3) backend
iniciou; (4) login e PIN anteriores; (5) 340 funcionários; (6) 9 atestados; (7) 4 CATs;
(8) anexos abertos; (9) catálogo CID-10; (10) Visão geral; (11) relatórios.

### H.6 Recuperação administrativa — 10/10

`cli recuperar-acesso` somente no banco restaurado, com o backend em execução. Uma confirmação
de login incorreta cancelou a operação sem alterações. Após a confirmação correta: (1) comando
sem erros; (2) PIN provisório digitado de forma oculta; (3) sessão aberta revogada; (4) PIN
antigo recusado; (5) entrada com o provisório; (6) troca obrigatória; (7) novo PIN salvo;
(8) entrada com o novo PIN; (9) registros preservados; (10) outra conta funcionando.

### H.7 Auditoria do banco restaurado — aprovada

646 registros logo após a restauração do backup; 676 na consulta posterior à recuperação.

| ID | Horário UTC | Ação |
|---:|---|---|
| 670 | 14:17:14 | `recuperacao_de_acesso` |
| 671 | 14:17:14 | `sessoes_revogadas` |
| 672 | 14:17:36 | `login_falhou` |
| 673 | 14:17:39 | `login` |
| 674 | 14:17:56 | `pin_alterado` |
| 675 | 14:17:57 | `consulta_visao_geral` |
| 676 | 14:17:57 | `consulta_calendario` |

670 e 671 têm o ator `cli:recuperacao`; a conta recuperada é o usuário 1. A sequência é coerente
com H.6 e não há credenciais nos registros apresentados. **Limitação:** `cli:recuperacao`
identifica a origem da operação, não a pessoa que usou o terminal.

Conferência somente leitura na consolidação: os eventos acima existem como descritos; há um
677º registro (`logout`, 14:23:11 UTC), posterior à consulta.

### H.8 Regressão — 10/10

Visão geral; Atestados; CAT; Anexos; Funcionários; Unidades, cargos e médicos; Usuários;
Relatórios; personalização das tabelas; interface geral.

### H.9 Consolidado

Configurações 8/8, multiusuário 8/8, restauração 11/11, recuperação 10/10 e regressão 10/10:
**47/47**. Avaliações do Backup e visuais aprovadas; auditoria conferida. Defeitos encontrados e
correções durante a homologação manual: **zero**. Os 47 testes **não** equivalem à aprovação
integral dos 90 requisitos (ver a matriz).

## Matriz de rastreabilidade (90 requisitos)

Siglas: **B** = `tests/test_delivery5_backup.py`; **S** = `tests/test_delivery5_system.py`; **U** = `tests/test_delivery5_ui.py`; **I** = `scripts/testar-infraestrutura.py`; **M** = `scripts/validar-entrega5.py multiusuario`; **C** = capturas; **BS** = `backup_service.py`; **BV** = `backup_v2.py`; **SV** = `settings_v2.py`; **§H.n** = item do [registro da homologação](#registro-da-homologação-manual).

“Homologado no Linux” exige teste manual que tenha exercitado o requisito; não é homologação de Windows nem de produção. As descrições são as desta matriz; o enunciado integral dos 90 requisitos não está no repositório.

| Situação | Antes | Atual |
|---|---|---|
| Homologado no Linux | 0 | 35 |
| Implementado e testado | 63 | 34 |
| Aguardando homologação | 9 | 4 |
| Parcialmente validado | 13 | 12 |
| Dependente da implantação | 5 | 5 |
| **Total** | **90** | **90** |

- **Homologado no Linux (35):** BKP-01, BKP-02, BKP-04, BKP-05, BKP-06, BKP-07, BKP-08, BKP-09, BKP-13, BKP-14, BKP-15, BKP-17, BKP-24, BKP-25, CFG-01, CFG-02, CFG-03, CFG-04, CFG-05, CFG-06, CFG-07, CFG-08, CFG-09, CFG-11, CFG-14, CFG-16, SEG-03, SEG-06, SEG-07, REC-01, REC-02, REC-03, REC-04, VAL-06, VAL-07.
- **Implementado e testado (34):** INF-01, INF-02, INF-10, INF-13, INF-14, BKP-03, BKP-10, BKP-11, BKP-16, BKP-18, BKP-19, BKP-20, BKP-21, BKP-22, BKP-23, CFG-10, CFG-12, CFG-15, SEG-01, SEG-02, SEG-04, MON-01, MON-03, MON-04, MON-05, REC-05, INT-01, INT-02, INT-03, VAL-04, VAL-05, VAL-08, VAL-09, VAL-11.
- **Aguardando homologação (4):** INF-16, MON-06, INT-04, VAL-10.
- **Parcialmente validado (12):** INF-05, INF-06, INF-08, INF-09, INF-12, BKP-12, CFG-13, SEG-05, MON-02, VAL-01, VAL-02, VAL-03.
- **Dependente da implantação (5):** INF-03, INF-04, INF-07, INF-11, INF-15.

Coluna “Pendência”: entrega que trata o que ainda falta comprovar, mesmo em requisito já homologado no Linux; “Responsável” = depende de decisão ou aprovação.

### INF

| ID | Descrição | Situação anterior | Situação atual | Implementação | Testes automatizados | Homologação manual | Limitações | Pendência |
|---|---|---|---|---|---|---|---|---|
| INF-01 | Compose gerenciado pelo systemd | Implementado e testado | Implementado e testado | `deploy/compose.yaml`, `.service`, `supervisor.sh`; Unidade executa o supervisor, que acompanha o contêiner | I: unidade temporária reinicia e para o contêiner; `systemd-analyze verify` | Sem registro manual específico | Unidade exercitada em systemd de usuário, não no do servidor | Entrega 7 |
| INF-02 | network_mode: host, só loopback | Implementado e testado | Implementado e testado | `compose.yaml`; `SST_HOST=127.0.0.1` | I: escuta somente em loopback | Sem registro manual específico | — | — |
| INF-03 | Código em /opt/controle-de-atestados | Dependente da implantação | Dependente da implantação | `deploy/`, IMPLANTACAO; Caminho na unidade e no procedimento | Sem execução no servidor | Sem registro manual específico | Diretório não criado | Entrega 7 |
| INF-04 | Banco e anexos no HD | Dependente da implantação | Dependente da implantação | `compose.yaml`, `provisionar.sh`; Volume em /armazenamento2 | I com armazenamento descartável | Sem registro manual específico | HD real não usado | Entrega 7 |
| INF-05 | Recusar partida sem a montagem | Parcialmente validado | Parcialmente validado | `verificar-armazenamento.sh`; Confere montagem, UUID e marcador; bind sem criar pasta | I: montagem ausente e ponto não montado; S: não recria banco | Sem registro manual específico | Montagem real de /armazenamento2 não testada | Entrega 7 |
| INF-06 | Inicialização e recuperação automáticas | Parcialmente validado | Parcialmente validado | `supervisor.sh`, `.service`; Reage a morte, travamento e perda do armazenamento | I: quatro cenários de supervisor e reinício pelo systemd | Sem registro manual específico | Reinício real do servidor não testado | Entrega 7 |
| INF-07 | Configuração para o Caddy existente | Dependente da implantação | Dependente da implantação | `Caddyfile.trecho`; Bloco a acrescentar, sem opções globais | I: Caddy em contêiner isolado | Sem registro manual específico | Caddy real não tocado | Entrega 7 |
| INF-08 | 8445 (HTTPS) e 127.0.0.1:8002 | Parcialmente validado | Parcialmente validado | `Caddyfile.trecho`, `compose.yaml`; Portas fixadas | I em portas de teste | Sem registro manual específico | 8445 não verificada livre no servidor hoje | Entrega 7 |
| INF-09 | CA interna do Caddy com validação TLS | Parcialmente validado | Parcialmente validado | `Caddyfile.trecho`; `tls internal` | I: aceita com a CA, recusa sem ela e com nome errado | Sem registro manual específico | CA de produção será outra | Entrega 7 |
| INF-10 | America/Sao_Paulo só na aplicação | Implementado e testado | Implementado e testado | `operational_time.py`, `compose.yaml`; Fuso explícito no código e no contêiner | S: fronteiras; I: fuso do contêiner | Sem registro manual específico | — | — |
| INF-11 | Rede interna, sem Cloudflare/Tailscale | Dependente da implantação | Dependente da implantação | `Caddyfile.trecho`; Bind no IP interno e lista de redes | I: 403 fora da rede e sem rede definida | Sem registro manual específico | Topologia e faixa CIDR reais não confirmadas | Entrega 7 |
| INF-12 | Backup manual pelo app Windows no pendrive | Parcialmente validado | Parcialmente validado | BV; Janela nativa de salvamento | U e M (Linux) | Parcial — §H.2: somente Linux, sem pendrive homologado | Windows e pendrive real não testados | Entrega 6 |
| INF-13 | Sem privilégios, permissões e limites | Implementado e testado | Implementado e testado | `compose.yaml`, `provisionar.sh`, `server.py`; Usuário dedicado, somente leitura, sem capacidades, 1 GiB e 2 CPUs | I: usuário e limites aplicados; uso em repouso medido | Sem registro manual específico | Grupo docker equivale a administrador | — |
| INF-14 | Preservar serviços existentes | Implementado e testado | Implementado e testado | Nada alterado no servidor | Nenhum comando modificador executado | Sem registro manual específico | — | — |
| INF-15 | Implantação acompanhada via SSH | Dependente da implantação | Dependente da implantação | IMPLANTACAO_SERVIDOR.md; Procedimento escrito | Não executado | Sem registro manual específico | Depende de janela com o responsável | Entrega 7 |
| INF-16 | Documentação de infraestrutura | Aguardando homologação | Aguardando homologação | `docs/v2/`; Documentos novos e atualizados; planos antigos marcados como superados | Revisão | Sem registro manual específico | — | Responsável |

### BKP

| ID | Descrição | Situação anterior | Situação atual | Implementação | Testes automatizados | Homologação manual | Limitações | Pendência |
|---|---|---|---|---|---|---|---|---|
| BKP-01 | Módulo Backup no padrão 4.1 | Aguardando homologação | Homologado no Linux | BV; Indicadores, cópia e histórico | C: 4 resoluções | §H.2: avaliação visual e funcional do módulo | Windows não verificado | Entrega 6 |
| BKP-02 | Cópia completa | Implementado e testado | Homologado no Linux | `backup_snapshot.py`; Todas as tabelas persistentes e anexos (BLOB) | B: restauração compara todos os registros | §H.5: 340 funcionários, 9 atestados, 4 CATs, anexos e CID recuperados | Segredo de idempotência fica fora (regenerável) | — |
| BKP-03 | Geração só no backend | Implementado e testado | Implementado e testado | BS, `routes/system.py`; Cliente recebe o arquivo pela API | B, U | Sem registro manual específico | — | — |
| BKP-04 | Destino escolhido em janela nativa | Parcialmente validado | Homologado no Linux | BV; `asksaveasfilename` antes de gerar | U (diálogo substituído) | §H.2: salvamento pelo diálogo nativo do Linux | Diálogo nativo do Windows não verificado | Entrega 6 |
| BKP-05 | Nome automático `.sstbackup` | Implementado e testado | Homologado no Linux | BS; Data de Brasília, sem colisão | S: nome e colisões | §H.2: arquivo gerado com o nome padronizado | — | — |
| BKP-06 | Criptografia obrigatória | Implementado e testado | Homologado no Linux | `sstbackup.py`; RSA-3072 OAEP + AES-256-GCM em blocos | B: sem chave pública nada é gerado | §H.1–H.2: backup criptografado gerado por HTTPS com certificado validado | — | — |
| BKP-07 | Chave independente dos PINs | Implementado e testado | Homologado no Linux | `backup_admin.py`; Par próprio, privada com frase | B | §H.1 e §H.5: chaves próprias; restauração com a privada e a frase | Perda da chave ou da frase é irreversível | Entrega 7 |
| BKP-08 | Verificação automática de integridade | Implementado e testado | Homologado no Linux | BS, `backup_flow.py`; Banco antes de cifrar; tamanho e SHA-256 no destino | B, U: divergente, anexo corrompido | §H.2: tamanho e SHA-256 conferidos pelo aplicativo | O cliente não decifra | — |
| BKP-09 | Transferência por HTTPS | Implementado e testado | Homologado no Linux | `http.py`; TLS validado, em blocos | M, I (pelo Caddy) | §H.1–H.2: backup criptografado gerado por HTTPS com certificado validado | — | — |
| BKP-10 | Interface responsiva e progresso real | Implementado e testado | Implementado e testado | BV; Trabalho fora da thread da tela | U; desempenho: p95 do laço ~6 ms | Sem registro manual específico | Percentual só nas etapas mensuráveis | Entrega 6 |
| BKP-11 | Cancelamento seguro | Implementado e testado | Implementado e testado | BS, BV; Cancela e remove parciais; aviso ao sair | B, U, M | Parcial — §H.2: só o cancelamento do diálogo de salvamento | — | Entrega 6 |
| BKP-12 | Falhas de rede, servidor, espaço, dispositivo, integridade | Parcialmente validado | Parcialmente validado | BS, `backup_flow.py`; Mensagens prontas e limpeza | B, U | Sem registro manual específico | Disco cheio e pendrive removido simulados por erro do sistema | Entrega 6 |
| BKP-13 | Confirmação explícita | Aguardando homologação | Homologado no Linux | BV; Painel com caminho, tamanho e verificação | U, C | §H.2: confirmação, status e botão Concluir | Windows não verificado | Entrega 6 |
| BKP-14 | Abrir pasta | Aguardando homologação | Homologado no Linux | BV; Sem interpolação em shell | Sem teste que abra o gerenciador | §H.2: Abrir pasta | Gerenciador do Windows não verificado; sem teste automatizado que o abra | Entrega 6 |
| BKP-15 | Histórico centralizado | Implementado e testado | Homologado no Linux | BS; Tabela `backups`, paginada | B, U, M | §H.2 e §H.4: histórico centralizado e compartilhado | Cancelamento por falha no destino aparece como "Cancelado" | — |
| BKP-16 | Auditoria | Implementado e testado | Implementado e testado | BS; Solicitação, conclusão, falha e cancelamento | B | Sem registro manual específico | — | — |
| BKP-17 | Indicadores do último backup | Implementado e testado | Homologado no Linux | BS, BV; Data, responsável, tamanho, situação | S, C | §H.2 e §H.4: indicadores com responsável, compartilhados | — | — |
| BKP-18 | Avisos só no módulo Backup | Implementado e testado | Implementado e testado | BS, BV; Em dia, pendente, atrasado, nunca | S: fronteiras; C | Parcial — §H.2: só a situação “em dia” | Não considera feriados | — |
| BKP-19 | Operação multiusuário preservada | Implementado e testado | Implementado e testado | `backup_snapshot.py`; API de backup do SQLite | B, M, desempenho | Parcial — §H.4: acesso simultâneo, sem registro de cópia em andamento | Latência sobe durante a cópia (ver relatório) | Entrega 6 |
| BKP-20 | Controle de simultaneidade | Implementado e testado | Implementado e testado | BS; Uma operação ativa, idempotente | B, M | Sem registro manual específico | Quem pede durante outra cópia precisa esperar | — |
| BKP-21 | Limpeza de temporários | Implementado e testado | Implementado e testado | BS; Pasta 0700; limpeza no fim e na partida | B: reinício | Sem registro manual específico | Sem apagamento físico garantido | — |
| BKP-22 | Retenção externa manual | Implementado e testado | Implementado e testado | BV; Orientação de 30 dias | C | Sem registro manual específico | Depende do operador | — |
| BKP-23 | Sem agendamento ou nuvem | Implementado e testado | Implementado e testado | Nada implementado | Revisão do código | Sem registro manual específico | — | — |
| BKP-24 | Restauração só técnica | Implementado e testado | Homologado no Linux | `backup_admin.py`; Sem botão nem endpoint | B | §H.5: restauração integral por comando, 11/11 | — | — |
| BKP-25 | Recuperação documentada e testada | Implementado e testado | Homologado no Linux | BACKUP_RESTAURACAO.md; Restauração em pasta separada | B e ensaio dos comandos | §H.5: restauração integral por comando, 11/11 | Substituição do banco em produção não executada | Entrega 7 |

### CFG

| ID | Descrição | Situação anterior | Situação atual | Implementação | Testes automatizados | Homologação manual | Limitações | Pendência |
|---|---|---|---|---|---|---|---|---|
| CFG-01 | Módulo no padrão 4.1 | Aguardando homologação | Homologado no Linux | SV; Abas com rolagem única | U, C | §H.3: quatro abas aprovadas visualmente | Windows e escalas não verificados | Entrega 6 |
| CFG-02 | Quatro abas | Implementado e testado | Homologado no Linux | SV; Geral, Preferências, CID-10, Sobre | U: visíveis na 1ª visita; C | §H.3: quatro abas aprovadas visualmente | — | — |
| CFG-03 | Informações institucionais só leitura | Implementado e testado | Homologado no Linux | SV; Rótulos | U, C | §H.3: quatro abas aprovadas visualmente | — | — |
| CFG-04 | Conexão, HTTPS e ambiente | Implementado e testado | Homologado no Linux | SV, `routes/system.py`; Só afirma o que foi confirmado | U, C | §H.3: quatro abas aprovadas visualmente | — | — |
| CFG-05 | Menu lateral ao iniciar | Implementado e testado | Homologado no Linux | `preference_service.py`; Por usuário | U, S | §H.3: itens 3 e 4 | Vale no próximo acesso | — |
| CFG-06 | Tela inicial | Implementado e testado | Homologado no Linux | `preference_service.py`; Por usuário; inválida cai no padrão | U, S | §H.3: itens 3 e 4 | — | — |
| CFG-07 | Persistência individual | Implementado e testado | Homologado no Linux | `preferencias` (schema 14); No servidor, pelo id do usuário | S, U, M | §H.3 item 5 e §H.4: preferências individuais persistentes | — | — |
| CFG-08 | Restaurar padrões | Implementado e testado | Homologado no Linux | SV; Botão | U, S | §H.4: restauração dos padrões, isolada por conta | — | — |
| CFG-09 | Colunas por sessão | Implementado e testado | Homologado no Linux | inalterado; Sem mudança | Suítes das Entregas 3.1 e 4 | §H.8: personalização das tabelas | — | — |
| CFG-10 | Importação CID-10 preservada | Implementado e testado | Implementado e testado | SV, serviços existentes; Mesma prévia, filtros e confirmação | Testes anteriores e C (12.000 códigos fictícios) | Parcial — §H.3: só consulta e pesquisa; importação não exercitada | — | — |
| CFG-11 | Quantidade, origem, versão, última importação | Implementado e testado | Homologado no Linux | SV; Mostra "—" quando desconhecido | U, C | §H.3: quatro abas aprovadas visualmente | Catálogos antigos sem origem | — |
| CFG-12 | Importação desabilitada por padrão | Implementado e testado | Implementado e testado | `config.py`, API; `SST_CID_IMPORT_ENABLED` | S: recusa no servidor | Sem registro manual específico | Qualquer conta importa quando habilitada | Responsável |
| CFG-13 | Procedência do catálogo | Parcialmente validado | Parcialmente validado | BACKUP/SEGURANCA, relatório; Comparado ao ZIP público do DATASUS | Comparação: mesmas linhas | Sem registro manual específico | Fonte só em HTTP: autenticidade não provada | Entrega 7 |
| CFG-14 | Sobre com informações reais | Implementado e testado | Homologado no Linux | SV; Versões do cliente e do servidor | U, C | §H.3: quatro abas aprovadas visualmente | Versão ainda é de desenvolvimento | — |
| CFG-15 | Sem configuração sensível | Implementado e testado | Implementado e testado | `routes/system.py`; Só dados públicos | S | Parcial — §H.3: abas aprovadas; ausência de segredos verificada por teste | — | — |
| CFG-16 | Identidade visual | Aguardando homologação | Homologado no Linux | SV; Componentes compartilhados | C | §H.3: quatro abas aprovadas visualmente | Windows e escalas não verificados | Entrega 6 |

### SEG

| ID | Descrição | Situação anterior | Situação atual | Implementação | Testes automatizados | Homologação manual | Limitações | Pendência |
|---|---|---|---|---|---|---|---|---|
| SEG-01 | Permissões convencionais do Linux | Implementado e testado | Implementado e testado | `storage.py`, `server.py`, `provisionar.sh`; Arquivos 0600, pastas 0700, umask | S, I: pasta sem permissão | Sem registro manual específico | Padrão do ERP não reverificado hoje no servidor | — |
| SEG-02 | Armazenamento convencional | Implementado e testado | Implementado e testado | SQLite sem criptografia adicional | Revisão | Sem registro manual específico | Risco residual aceito: acesso físico ou privilegiado | — |
| SEG-03 | Só as chaves necessárias | Implementado e testado | Homologado no Linux | `backup_admin.py`, certificados; Backup, TLS e idempotência separadas | B | §H.1 e §H.5: chaves próprias; restauração com a privada e a frase | Chaves de produção não geradas | Entrega 7 |
| SEG-04 | Proteção de auxiliares | Implementado e testado | Implementado e testado | `storage.py`, BS; WAL/SHM/temporários restritos e limpos | S: WAL preservado; B: limpeza | Sem registro manual específico | Exportações salvas pelo usuário seguem o sistema dele | — |
| SEG-05 | Restrição de rede | Parcialmente validado | Parcialmente validado | `compose.yaml`, Caddy; Loopback e lista de redes | I | Sem registro manual específico | Rede real não testada | Entrega 7 |
| SEG-06 | Segurança existente preservada | Implementado e testado | Homologado no Linux | PIN, sessões, lockout, auditoria, idempotência | Suíte completa | §H.8: regressão 10/10 e §H.6: PIN e sessões | Bloqueio por tentativas e idempotência só em testes automatizados | — |
| SEG-07 | Certificados de desenvolvimento renovados | Implementado e testado | Homologado no Linux | `certificados-dev-entrega5/`; Nova CA e servidor até 29/12/2027, chaves 0600 | I, ensaio e `openssl` | §H.1: cliente e backend com os certificados novos | Os antigos seguem intactos; clientes precisam da nova CA | — |

### MON

| ID | Descrição | Situação anterior | Situação atual | Implementação | Testes automatizados | Homologação manual | Limitações | Pendência |
|---|---|---|---|---|---|---|---|---|
| MON-01 | Saúde de backend, banco e armazenamento | Implementado e testado | Implementado e testado | `health.py`; `/health` e `/health/ready` sem gravar | S, I: pouco espaço | Sem registro manual específico | Sem verificação pesada de integridade | — |
| MON-02 | Supervisão contínua | Parcialmente validado | Parcialmente validado | `supervisor.sh`; Laço de acompanhamento | I | Sem registro manual específico | Sem execução prolongada | Entrega 7 |
| MON-03 | Logs técnicos | Implementado e testado | Implementado e testado | backend, compose; Eventos e identificadores de correlação | I | Sem registro manual específico | — | — |
| MON-04 | Tamanho e retenção | Implementado e testado | Implementado e testado | `compose.yaml`; 10 MiB x 5 | I: rotação | Sem registro manual específico | Retenção por tamanho, não por data | — |
| MON-05 | Sem dados sensíveis nos logs | Implementado e testado | Implementado e testado | backend; Sem corpos nem cabeçalhos | I: sem PIN nem token; S | Sem registro manual específico | Varredura cobre PIN e token | — |
| MON-06 | Diagnóstico documentado | Aguardando homologação | Aguardando homologação | IMPLANTACAO_SERVIDOR.md; Comandos de consulta | Não executados no servidor | Sem registro manual específico | — | Entrega 7 |

### REC

| ID | Descrição | Situação anterior | Situação atual | Implementação | Testes automatizados | Homologação manual | Limitações | Pendência |
|---|---|---|---|---|---|---|---|---|
| REC-01 | Recuperação técnica de acesso | Implementado e testado | Homologado no Linux | `recovery.py`, `cli.py`; `recuperar-acesso` | S, I, M, ensaio | §H.6: recuperação administrativa, 10/10 | Exige terminal no servidor | — |
| REC-02 | PIN protegido | Implementado e testado | Homologado no Linux | `cli.py`; Entrada oculta, confirmação, nunca em argumento | S | §H.6 item 2: PIN provisório com digitação oculta | — | — |
| REC-03 | Revogar sessões | Implementado e testado | Homologado no Linux | `recovery.py`; Na mesma transação | S, M | §H.6 item 3: sessão revogada | — | — |
| REC-04 | Auditoria | Implementado e testado | Homologado no Linux | `recovery.py`; Evento sem PIN | S | §H.7: conferência da auditoria | O ator `cli:recuperacao` não identifica a pessoa que operou o terminal | Responsável |
| REC-05 | Sem senha mestra | Implementado e testado | Implementado e testado | Nenhum endpoint ou conta oculta | Revisão | Sem registro manual específico | — | — |

### INT

| ID | Descrição | Situação anterior | Situação atual | Implementação | Testes automatizados | Homologação manual | Limitações | Pendência |
|---|---|---|---|---|---|---|---|---|
| INT-01 | Investigar gravações | Implementado e testado | Implementado e testado | `scripts/investigar-gravacoes.py`; Reprodução e consulta somente leitura | Tabela no backup de interrupção | Sem registro manual específico | Horários 09:38, 10:51, 14:00 e 16:18 inconclusivos | — |
| INT-02 | Reproduzir gravações legítimas | Implementado e testado | Implementado e testado | idem; Banco descartável | idem | Sem registro manual específico | — | — |
| INT-03 | Corrigir o indevido comprovado | Implementado e testado | Implementado e testado | `storage.py`; Perda do WAL por cancelamento de locks | S: teste com segundo processo | Sem registro manual específico | Nenhum vínculo provado com as ocorrências antigas | — |
| INT-04 | Fatos, hipóteses e limitações | Aguardando homologação | Aguardando homologação | RELATORIO_ENTREGA5.md; Separados | Revisão | Sem registro manual específico | — | Responsável |

### VAL

| ID | Descrição | Situação anterior | Situação atual | Implementação | Testes automatizados | Homologação manual | Limitações | Pendência |
|---|---|---|---|---|---|---|---|---|
| VAL-01 | Inicialização e recuperação automática | Parcialmente validado | Parcialmente validado | Atividade de verificação (ver testes) | I | Sem registro manual específico | Contêiner e systemd de usuário | Entrega 7 |
| VAL-02 | Falhas de armazenamento | Parcialmente validado | Parcialmente validado | Atividade de verificação (ver testes) | I, S | Sem registro manual específico | Sem desmontar disco real | Entrega 7 |
| VAL-03 | HTTPS e restrições de rede | Parcialmente validado | Parcialmente validado | Atividade de verificação (ver testes) | I | Sem registro manual específico | Rede real ausente | Entrega 7 |
| VAL-04 | Backup sob concorrência | Implementado e testado | Implementado e testado | Atividade de verificação (ver testes) | B, M, desempenho | Sem registro manual específico | — | — |
| VAL-05 | Backups adulterados | Implementado e testado | Implementado e testado | Atividade de verificação (ver testes) | B | Sem registro manual específico | — | — |
| VAL-06 | Recuperação integral | Implementado e testado | Homologado no Linux | Atividade de verificação (ver testes) | B, ensaio | §H.5: restauração integral por comando, 11/11 | Dados fictícios de homologação | — |
| VAL-07 | Recuperação administrativa | Implementado e testado | Homologado no Linux | Atividade de verificação (ver testes) | S, M, I | §H.6: recuperação administrativa, 10/10 | — | — |
| VAL-08 | Fuso operacional | Implementado e testado | Implementado e testado | Atividade de verificação (ver testes) | S | Sem registro manual específico | — | — |
| VAL-09 | Preservar os 519 testes | Implementado e testado | Implementado e testado | `tests/`; Adaptações justificadas no relatório | 3 suítes e 10 repetições | Sem registro manual específico | 1 aviso conhecido | — |
| VAL-10 | Documentar implantação, manutenção, recuperação | Aguardando homologação | Aguardando homologação | `docs/v2/`; Três documentos e atualizações | Revisão | Sem registro manual específico | — | Responsável |
| VAL-11 | Não implantar | Implementado e testado | Implementado e testado | Nada implantado | Estado do repositório e do servidor | Sem registro manual específico | — | — |
