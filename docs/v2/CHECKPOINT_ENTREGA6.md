# Checkpoint — Entrega 6

30/12/2026. **Diagnóstico (Prompt 19) concluído. Nenhuma implementação iniciada**; a próxima
etapa exige autorização expressa.

## Escopo autorizado até aqui

Inspeção, consultas, backup preventivo, testes direcionados isolados e documentos de
diagnóstico. Proibido: alterar código, testes, dependências, schema, workflows ou
infraestrutura; commit/push; tocar em `main`, `v1.1.0`, bancos e backups anteriores ou no
documento oficial.

## Estado inicial

`develop/v2` em `ffdb0564ea6955a05092b181436024a32fd84bbd` (= remoto); `main` em `96b32b7`;
único não rastreado: `REQUISITOS_APROVADOS_ENTREGA6.md` (SHA-256
`ee1ab30f926eaca0213701f5122867375e5413bdd2f4b7f0d594eeeb0de79b30`).

## Backup preventivo

`/hd/projetos-empresa/backups/controle-de-atestados/entrega6-inicio-20261230-140832/`
(bundle, fontes, requisitos, hashes dos três bancos protegidos, `SHA256SUMS`,
`RECONSTRUCAO.md`). Reconstrução conferida. Não contém bancos, chaves nem os documentos de
diagnóstico, criados depois.

## Documentos

- Oficial: [REQUISITOS_APROVADOS_ENTREGA6.md](REQUISITOS_APROVADOS_ENTREGA6.md)
- [MATRIZ_REQUISITOS_ENTREGA6.md](MATRIZ_REQUISITOS_ENTREGA6.md) — criado
- [DIAGNOSTICO_ENTREGA6.md](DIAGNOSTICO_ENTREGA6.md) — criado
- Este checkpoint — criado

## Progresso e resultados

Diagnóstico completo. 210 requisitos: IT 49, IV 61, PI 43, NI 37, HP 20. 584 testes
coletados; 95 executados e aprovados. Principais problemas: instalador ainda 1.1.0; cliente
sem configuração distribuível; backend só em loopback; confirmação de backup só em memória;
listas sem paginação no servidor. Sem crítico/alto de segurança confirmado (revisão
preliminar).

## Decisões

Aprovadas: as do documento oficial. Pendentes: D1–D9 (diagnóstico §11) e a sequência 19.1–19.7
(§10).

## Próxima atividade

Análise do relatório pelo ChatGPT e autorização do responsável. Se aprovada a sequência:
19.1 (cliente distribuível), começando por D1, D2, D6 e D8.

## Retomada

1. Ler este arquivo, o diagnóstico §5, §10 e §11; consultar a matriz só nos IDs da etapa.
2. `git status` e HEAD: devem constar `ffdb056` e quatro não rastreados em `docs/v2/`.
3. Não abrir os bancos de `data-v2/entrega4`, `entrega5` e `entrega5-restauracao`; usar cópias
   consistentes ou dados sintéticos.
4. Não implementar sem autorização.

---

# Prompt 19.1 — registro de execução (30/12/2026)

O texto acima é o registro histórico do Prompt 19. O Prompt 19.1 autorizou a implementação.

## Decisões aprovadas

| # | Decisão |
|---|---|
| D1 | A v2 tem `AppId` e identidade próprios e substitui a v1 por procedimento seguro; dados, documentos e backups antigos preservados por padrão |
| D2 | Abrir anexos e relatórios no aplicativo padrão, mantendo o salvar |
| D3 | Persistir confirmação pendente de backup (mínima, por conta e ambiente) — **19.2** |
| D4 | Diferenciar falha de cancelamento; mudança relevante de schema/API exige proposta — **19.2** |
| D5 | Investigar o aviso do `httpx`; sem adoção automática do `httpx2` |
| D6 | Commit e push só em `develop/v2`, para o build experimental do 19.1 |
| D7 | Retenção atual mantida; definição administrativa antes da implantação |
| D8 | Backend de homologação no commodore, com proxy HTTPS temporário e isolado, sem tocar no Caddy |
| D9 | Auditoria de dependências isolada; só nomes e versões públicas |
| PL-01 a PL-06 | Sequência 19.1–19.7; Python de referência; linha de base do backup antes do 19.2; build experimental; testes proporcionais; matriz progressiva |

## Blocos

| Bloco | Situação |
|---|---|
| A Proteção | Concluído. Backup `entrega6-19_1-pre-20261230-144221` (código, histórico, documentos); bancos protegidos com hashes conferidos antes e depois da regressão |
| B Python e auditoria | Concluído. Python 3.14.10 x64; Pillow com CVE-2026-137940 (média/baixa, sem correção, não aplicável) |
| C Configuração e ambientes | Concluído no Linux |
| D Abertura de documentos | Concluído no Linux; aplicativos reais do Windows pendentes |
| E Identidade e instalador | Preparado; compilação Windows no bloco G |
| F Testes | 621 aprovados no Ubuntu (584 anteriores + 37 novos) |
| G Build Windows | **Concluído** em 31/12 (execução 52952588939) |
| H Documentação | Concluída |

## Retomada

Ver [EMPACOTAMENTO_WINDOWS.md](EMPACOTAMENTO_WINDOWS.md). Conferir `git log`, `gh run list` e a
última seção deste arquivo. Não abrir os bancos protegidos. Não iniciar o 19.2 sem autorização.

## Commits e execuções

| Item | Registro |
|---|---|
| `4b120c6` | requisitos, diagnóstico e matriz da Entrega 6 (linha de base) |
| `f1aed60` | implementação do Prompt 19.1 |
| Execução 52807921254 | 17:58 UTC; 33 min na fila sem runner; cancelada a pedido |
| Execução 52813688544 | 18:31 UTC, commit `f1aed60`; sem runner após 17 min; deixada na fila |

GitHub Actions aparecia sem incidente aberto; a causa da fila não foi identificada.

## Evidências locais (não substituem o Windows)

Pacote PyInstaller Linux: autoteste aprovado por HTTPS e recusa de servidor de outro ambiente.
O ensaio revelou e levou a corrigir a falta de `PIL._tkinter_finder`. O instalador Inno Setup e
os scripts PowerShell **nunca foram executados**.

## Encerramento do Prompt 19.1 (31/12/2026)

| Execução | Commit | Resultado |
|---|---|---|
| 52813688544 | `f1aed60` | runner só após ~3h30; falhas no autoteste e em testes |
| 52950470668 | `597fb82` | compilação aprovada; 2 testes de rolagem falharam |
| 52952588939 | `96956ff` | **aprovada**: testes e compilação |

- Instalador: `GauchaControle2-Setup-2.0.0.dev1-homologacao-experimental-x64.exe`
- SHA-256: `c6130c495f7458487572bf79456b51f51ce3efae794fe73b4bca0ae6245e2a5e`
- Artefato `GauchaControle2-experimental-Windows-x64`, disponível até 14/01/2027
- `windows-2022`, Python 3.14.10, PyInstaller 6.22.3, Inno Setup 6.7.1

Correções descobertas pelo Windows: um 401 concorrente podia transformar o logout em sessão
expirada, mantendo rascunhos (defeito anterior, corrigido e testado); o autoteste fechava a
janela durante a inicialização; testes com premissas do Linux (recusa de conexão, roda do
mouse, resolução).

Pendente: homologação física, endereço e CA de homologação, instalador de produção.
Aviso do Actions: `actions/checkout@v4` e `setup-python@v5` usam Node 20, em descontinuação.

## Próxima atividade

Análise do relatório e autorização para o Prompt 19.2.
