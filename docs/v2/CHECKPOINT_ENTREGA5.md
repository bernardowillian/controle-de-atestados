# Checkpoint — encerramento da Entrega 5

30/12/2026. **A Entrega 6 não foi iniciada** e depende de definição de escopo e autorização.

## Contexto e estado

| Item | Valor |
|---|---|
| Repositório | `https://github.com/bernardowillian/controle-de-atestados` |
| Branch de desenvolvimento | `develop/v2` |
| Commit homologado anterior (base) | `49ed3cefb9cc5bca45976d5f01fa0e1cb0f22a7b` |
| Versão em desenvolvimento / estável | `2.0.0.dev1` / `v1.1.0` (`main` em `96b32b7`) |
| Schema | 14 (era 13): tabelas `backups` e `preferencias` |

O hash do commit deste encerramento não aparece aqui (seria autorreferência); ver `git log` e o
manifesto complementar do backup.

## Escopo implementado

Backup manual criptografado (`.sstbackup` 3) com histórico centralizado; restauração técnica em
pasta separada; Configurações em quatro abas e preferências por usuário; recuperação
administrativa de acesso; fuso `America/Sao_Paulo`; verificações de saúde; correção da perda de
bloqueios do SQLite; e arquivos de implantação em `deploy/`, testados apenas em isolamento.
Detalhes: [ENTREGA5.md](ENTREGA5.md) e [RELATORIO_ENTREGA5.md](RELATORIO_ENTREGA5.md).

Decisão mantida: banco em armazenamento convencional, **sem** criptografia em repouso e sem
mudança em discos ou partições; arquivos de backup **obrigatoriamente** criptografados.

## Homologação e testes

- Manual, pelo responsável, em Linux: **47/47**, avaliações do Backup e visuais aprovadas,
  auditoria conferida, nenhum defeito ([registro](ENTREGA5.md#registro-da-homologação-manual)).
- Requisitos: 35 homologados no Linux, 34 implementados e testados, 4 aguardando homologação,
  12 parcialmente validados e 5 dependentes da implantação
  ([matriz](ENTREGA5.md#matriz-de-rastreabilidade-90-requisitos)).
- Automatizados: 584 ([resultado da consolidação](RELATORIO_ENTREGA5.md#consolidação)).
- Ambiente: não é homologação de Windows nem autorização de implantação ou de dados reais.

## Bancos (locais, fora do Git)

| Banco | Schema | Uso |
|---|---|---|
| `data-v2/entrega4/controle.db` | 13 | Homologado nas Entregas 4 e 4.1. **Não** abrir com este código |
| `data-v2/entrega5/controle.db` | 14 | Principal da Entrega 5 (Backup, Configurações, multiusuário) |
| `data-v2/entrega5-restauracao/controle.db` | 14 | Restaurado do backup; restauração, recuperação e regressão. Não substitui o principal |

Chaves em `data-v2/entrega5/chaves/` (descartáveis, de teste); certificados em
`certificados-dev-entrega5/` (até 29/12/2027). Nada disso é versionado nem entra nos backups de
código.

## Inicialização (desenvolvimento)

```bash
cd /hd/projetos-empresa/controle-de-atestados
SST_BACKUP_PUBLIC_KEY=data-v2/entrega5/chaves/chave-backup-publica.pem .venv/bin/python -m app.backend.server --database data-v2/entrega5/controle.db --certfile certificados-dev-entrega5/server.pem --keyfile certificados-dev-entrega5/server.key
```

```bash
cd /hd/projetos-empresa/controle-de-atestados
SST_SERVER_URL=https://127.0.0.1:8002 SST_CA_BUNDLE=certificados-dev-entrega5/ca.pem .venv/bin/python main.py
```

Acrescentar `SST_CID_IMPORT_ENABLED=1` ao backend só quando for importar o CID-10.

## Backup e recuperação

- Backup: módulo Backup do aplicativo. Verificar e restaurar:
  [BACKUP_RESTAURACAO.md](BACKUP_RESTAURACAO.md).
- Acesso perdido: [RECUPERACAO_ADMINISTRATIVA.md](RECUPERACAO_ADMINISTRATIVA.md).
- Implantação futura: [IMPLANTACAO_SERVIDOR.md](IMPLANTACAO_SERVIDOR.md).

## Limitações conhecidas

- Sem Windows, pendrive físico, escalas, servidor, rede interna ou reinício real.
- O backup degrada o p95 das consultas simultâneas em bancos grandes; uma medição teve cópias
  com 503 antes da repetição no cliente (causa provável, não comprovada: disco).
- `cli:recuperacao` não identifica o operador do terminal.
- Pendência de registro de backup (sessão expirada) fica só em memória.
- Cancelamento por falha no destino aparece como “Cancelado”; avisos não consideram feriados.
- Qualquer conta ativa gera backup e, se habilitado, importa o CID.
- Procedência do CID-10 sem canal autenticado.
- Gravações históricas em bancos de homologação (09:38, 10:51, 14:00:30 e 16:18:45) seguem sem
  causa comprovada.
- O enunciado integral dos 90 requisitos não está no repositório; vale a descrição da matriz.

## Pendências

**Entrega 6**

- Aplicativo no Windows: resoluções, visual, escalas de 125% e 150%.
- Diálogos nativos de salvamento e Abrir pasta no Windows.
- Pendrive físico, remoção durante o salvamento e falhas reais de armazenamento e transferência.
- Desempenho com volumes elevados e impacto do backup sobre operações simultâneas.
- Regressões dos benchmarks (5 clientes: +3% a +11% sobre `49ed3ce`, não investigada).
- Avaliar persistir a confirmação pendente do histórico após fechar o cliente.

**Entrega 7**

- Implantação no servidor, releases identificadas por commit, atualização e reversão.
- Montagem real do armazenamento e recusa de partida sem ela.
- Reinicialização real, supervisão prolongada e diagnóstico no servidor.
- Certificados e chaves de backup e recuperação definitivos.
- Rede local, portas, regras de acesso e validação final da infraestrutura.
- Confirmar origem e versão do CID-10 antes da produção.

**Aguardando decisão ou aprovação:** revisão dos documentos (INF-16, INT-04, VAL-10); quem
pode importar CID e gerar backup; MON-06 depende do servidor.

## Backups do código-fonte

Em `/hd/projetos-empresa/backups/controle-de-atestados/`:
`entrega5-pre-20261229-154834/`, `entrega5-interrupcao-20261229-172539/`,
`entrega5-pre-consolidacao-20261230-112524/` e `entrega5-homologada-<data-hora>/` (o mais
recente com esse prefixo). Cada um traz `RECONSTRUCAO.md` e `SHA256SUMS`.

## Retomada na Entrega 6

1. Ler este documento e a matriz; conferir `git status` e o HEAD remoto de `develop/v2`.
2. Obter o enunciado e a autorização da Entrega 6.
3. Trabalhar em cópias dos bancos; preservar os três listados acima.
4. Começar pela lista “Entrega 6”, priorizando Windows e o impacto do backup.
