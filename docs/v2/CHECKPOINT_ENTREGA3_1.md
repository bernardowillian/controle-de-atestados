# Checkpoint de continuidade — Entrega 3.1

## Encerramento — 29/12/2026

Entregas 3 e 3.1 **aprovadas integralmente** (16 requisitos; correção do CID 10/10, sem observações) e versionadas juntas em `develop/v2`. [Registro](ENTREGA3_1.md#17-encerramento-e-aprovação). A Entrega 4 não foi iniciada. Backup final: `backups/controle-de-atestados/entrega3_e_3_1-homologada-20261229-1007/`.

As seções abaixo são histórico; as pendências de aprovação que citam estão superadas.

## Correção final da homologação — 29/12/2026

Homologação manual do responsável: itens aprovados, **uma ressalva** na prévia do CID (totais sem registros). Correção implementada e testada em Linux, **aguardando aprovação**; nada commitado.

- Backup antes da correção: `backups/controle-de-atestados/entrega3_1-pre-correcao-cid-20261229-0913/`, somas e bundle conferidos.
- Causa e correção: [ENTREGA3_1.md §3](ENTREGA3_1.md#3-catálogo-cid-10).
- Código: `cid.py`, `catalog_service.py`, `settings_v2.py`, novo `cid_preview.py`; testes e `scripts/validar-previa-cid.py`.
- Verificação: 3 suítes com 408 aprovados; 10 repetições com 132; multiusuário aprovado; 76 capturas em `capturas/entrega3_1-previa-cid/final2/`.
- Procedência exata do ZIP: ainda a confirmar antes de produção.
- **Próxima atividade:** aprovação final e autorização para versionar juntas as Entregas 3 e 3.1.

## Retomada concluída em 29/12/2026

A retomada pedida (Prompt 13.2) foi executada até o fim. A Entrega 3.1 está **implementada, testada e inspecionada em Linux, aguardando homologação manual**. Não está homologada, e nada foi commitado.

- Verificação inicial: backup da interrupção conferido, árvore idêntica ao backup, HEAD `f5514da` em `develop/v2`, nenhum processo de teste ativo.
- Reaproveitado: implementação, testes novos, roteiro multiusuário, investigação do CID.
- Refeito ou feito agora: capturas nas quatro resoluções, correções visuais, migração 12→13 em cópias, desempenho, multiusuário, três suítes (400 aprovados em cada), dez repetições (124 em cada), verificações e documentação.
- Ajustes depois da retomada: painel de anexos, ordem e valores da coluna CAT, caixa de leitura, dicionário e seletor de CID, mensagem de erro encoberta.
- Situação atual, matriz, resultados e preparação da homologação: [ENTREGA3_1.md](ENTREGA3_1.md). Relatório: [RELATORIO_ENTREGA3_1.md](RELATORIO_ENTREGA3_1.md).
- **Próxima atividade:** homologação manual pelo responsável e, depois, autorização para versionar juntas as Entregas 3 e 3.1.

O texto abaixo é o registro da interrupção de 28/12 e está **superado** quanto a situação e pendências.

---

## Registro da interrupção (28/12/2026)

Interrupção **temporária** pedida pelo responsável em **28/12/2026, por volta de 17:29 (-03)**.
A Entrega 3.1 **não está concluída nem homologada**. Nada foi commitado.

## 1. Git e backup

- Branch `develop/v2`, HEAD `f5514da1734cdd9bb9a2717724ab28f7304fd000` (igual a `origin/develop/v2`).
- `main` = `origin/main` = `96b32b7`. Sem commit, push, stash, tag ou release.
- Árvore com as alterações das Entregas 3 e 3.1 não versionadas (arquivos modificados e novos).
- Backup desta interrupção:
  `/hd/projetos-empresa/backups/controle-de-atestados/entrega3_1-interrupcao-20261228-1730/`
  (`HEAD.txt`, `status.txt`, `rastreados.patch`, `nao-rastreados.txt`, `fonte.tar.gz`,
  `historico.bundle`, `SHA256SUMS`).
- Backup anterior ao início da 3.1: `…/entrega3-homologada-20261228-165910/`.

## 2. Situação dos 16 itens

"Testado" significa teste automatizado aprovado. Nenhum item teve inspeção visual nem
homologação manual.

| Item | Descrição | Situação |
|---|---|---|
| UX31-01 | Importação do catálogo CID-10 oficial | Implementado e testado |
| UX31-02 | Anexos opcionais integrados ao formulário | Implementado e testado |
| UX31-03 | Retirada de "Salvar e anexar" e "Anexos" | Implementado e testado |
| UX31-04 | Modal de seleção de funcionário | Implementado e testado |
| UX31-05 | Reorganização visual do formulário | Implementado; **inspeção visual pendente** |
| UX31-06 | Modal de seleção de atestado na CAT | Implementado e testado |
| UX31-07 | Observação automática na CAT | Implementado e testado |
| UX31-08 | Observação complementar da CAT no atestado | Implementado e testado |
| UX31-09 | Compartilhamento de anexos atestado ↔ CAT | Implementado e testado |
| UX31-10 | Mostrar/ocultar colunas | Implementado e testado |
| UX31-11 | Mover e redimensionar colunas | Implementado e testado |
| UX31-12 | Personalização independente por sessão | Implementado e testado |
| UX31-13 | Redefinir colunas | Implementado e testado |
| UX31-14 | Coluna de situação da CAT | Implementado e testado; marcas sem inspeção visual |
| UX31-15 | Filtro por situação da CAT | Implementado e testado |
| UX31-16 | Padronização e limpeza visual | **Parcial**: falta inspecionar as capturas e corrigir o que aparecer |

Adendo §25 (Configurações com somente a seção CID-10): implementado e testado.

## 3. Catálogo CID localizado

- `/hd/projetos-empresa/materiais/cid10-controle-de-atestados/CID10CSV.zip` (14/12/2026, mesmo
  dia do commit `098770b`, que criou o dicionário). SHA-256
  `f0ac9693307afb03eb9ea2e006fd3132685d6bc92779d2b4419f296941e62b41`.
- `CID-10-CATEGORIAS.CSV` e `CID-10-SUBCATEGORIAS.CSV`, ISO-8859-1, separador `;`.
  A análise encontrou 14.496 linhas, 14.233 códigos válidos, 263 repetidos e nenhuma inválida.
- Nomes e colunas seguem o DATASUS CID-10 V2008. O ZIP foi montado localmente (Linux), então
  **não é o download original**, e a URL exata de origem não foi confirmada. O README cita
  `https://www2.datasus.gov.br/cid10/V2008/downloads/CID10CSV.zip` e uma alternativa.
- Foi reutilizado como está; nenhum download foi feito.

## 4. Schema e API

- Schema **13**: tabela `cid_importacoes` (`migrate_v12_to_v13`, aplicada também na restauração).
- Novas rotas: `GET /api/v1/cid/status`, `POST /api/v1/cid/import/previa`,
  `POST /api/v1/cid/import` (403 `importacao_desabilitada`, 409 `previa_desatualizada`).
- `POST /api/v1/atestados/pesquisa` aceita `cat`; a listagem traz `cat_situacao`.
- Detalhe do atestado traz `cats`; detalhe da CAT traz `atestado` (observações e anexos).
- Envio à CAT de arquivo já presente no atestado: 409 `anexo_compartilhado`.
- A importação pela tela fica **desligada** por padrão. A administração técnica habilita com
  `SST_CID_IMPORT_ENABLED=1`. Não há novo perfil de usuário.

## 5. Testes

Concluídos:

- Referência antes das alterações (cópia do backup): 372 aprovados.
- Suíte completa com o código atual da aplicação: **400 aprovados**, 1 aviso
  (`StarletteDeprecationWarning`), 187 s. Uma execução só.
- Novos: `tests/test_delivery31_api.py` (16) e `tests/test_delivery31_ui.py` (12), com
  `tests/cid_support.py`.
- Equivalências em `tests/test_records_ui_v2.py`: a escolha usa os novos seletores; o teste do
  diálogo de anexos virou `test_integrated_attachments_save_view_download_retry_remove`;
  `…_save_and_attach_and_paste` virou `…_paste_and_single_save`. Asserções de schema 12 → 13.

Não iniciados: três suítes completas consecutivas, dez repetições dos testes dirigidos,
`pip check`, autoteste, `git fsck`, varredura de dados sensíveis, inspeção estática de Windows.
`git diff --check` passou neste momento (repetir no final).

Backup/restauração com anexos próprios e compartilhados está coberto por teste automatizado.

## 6. Validação multiusuário

**Concluída e aprovada** (`scripts/validar-entrega3_1.py multiusuario`): servidor e dois
clientes em processos separados, mouse e teclado reais (XTEST, inclusive arrasto de cabeçalho),
banco temporário. Integridade ok, sem chaves estrangeiras quebradas, nenhum dado sensível no
log. O seletor de arquivos do sistema não é automatizado.

`scripts/validar-entrega3.py` está superado: seus cenários usam widgets removidos. A
infraestrutura dele (XTEST, servidor temporário) é importada pelo script novo; **não apagar**.

## 7. Capturas

- Pasta: `/hd/projetos-empresa/capturas/entrega3_1/`. Há somente **9 capturas, 1366×768**
  (`01` a `09`), **nenhuma inspecionada**.
- Uma primeira rodada gerou 56 arquivos parciais nas quatro resoluções. Eles foram **apagados
  pelo comando de repetição** antes da interrupção e precisam ser gerados de novo.
- A primeira rodada parou no seletor de atestados porque o roteiro pesquisava um funcionário com
  mais de um atestado. O roteiro já foi corrigido (usa "pessoa ficticia 01"), mas o trecho a
  partir da captura `10` ainda **não foi executado com sucesso**.
- Pendentes: capturas `10` em diante em 1366×768, todas as de 1280×720, 1600×900 e 1920×1080, e
  a inspeção de todas. Conferir também estado de carregamento de anexos e CAT.

## 8. Desempenho

Não iniciado. Referência anterior: `ENTREGA3.md` §11; script `scripts/benchmark-atestados.py`.

## 9. Defeitos encontrados e correções

- Restauração completa falhava com a tabela nova: ajustado `full_restore_smoke.py`.
- Falhas dos testes novos durante a escrita eram suposições erradas dos próprios testes.
- Falha na primeira validação multiusuário era corrida do roteiro (duas janelas digitando).

## 10. Pontos em aberto

- Nenhum defeito conhecido da aplicação; o visual ainda não foi conferido.
- Nome e CPF do funcionário em atestados antigos vêm do cadastro atual; unidade, cargo e médico
  são preservados como histórico. Registrar como comportamento existente na documentação.

## 11. Documentação pendente

Criar `docs/v2/ENTREGA3_1.md` e atualizar README, ENTREGA3, ARQUITETURA, REQUISITOS,
DECISOES_TECNICAS, PLANO_IMPLEMENTACAO, API, SEGURANCA, HOMOLOGACAO, PADRAO_VISUAL e
MELHORIAS_PENDENTES (inclusive o adiamento da melhoria de importação de funcionários e a
ativação parcial de Configurações). Depois, o relatório final de 37 itens e a matriz dos 16.

## 12. Processos e bancos de homologação

- Os processos iniciados pelo assistente (roteiro de capturas e `xvfb-run`) terminaram com a
  interrupção; nenhum segue ativo.
- Não foram tocados: servidor (PID 1625622) e cliente (PID 1658346) abertos pelo responsável;
  dois servidores antigos em diretórios `/tmp/sst-e3-…` e `/tmp/sst-bench-…` (PIDs 1464022 e
  1473213), já presentes no início da sessão; serviços de outros projetos.
- `data-v2/entrega3/controle.db` mudou durante a sessão pelo **uso do cliente do responsável**
  (gravação às 17:16:25, igual ao último acesso da sessão). Segue no schema 12 e íntegro. Os
  demais bancos estão idênticos.
- **Atenção:** reiniciar o servidor de homologação com este código **migra o banco para o schema
  13**, que a versão anterior não abre. Faça uma cópia antes, ou use um banco separado.

## 13. Retomada

Ler este documento, o Prompt 13 e o adendo (continuam válidos). Conferir o estado:

```bash
cd /hd/projetos-empresa/controle-de-atestados
```

```bash
git status --short && git rev-parse HEAD
```

```bash
(cd /hd/projetos-empresa/backups/controle-de-atestados/entrega3_1-interrupcao-20261228-1730 && sha256sum -c SHA256SUMS)
```

**Próxima atividade exata:** gerar as capturas nas quatro resoluções e inspecionar cada uma:

```bash
for r in 1366x768 1280x720 1600x900 1920x1080; do xvfb-run -a -s "-screen 0 ${r}x24" .venv/bin/python scripts/validar-entrega3_1.py telas --cid /hd/projetos-empresa/materiais/cid10-controle-de-atestados/CID10CSV.zip --saida /hd/projetos-empresa/capturas/entrega3_1; done
```

Depois: corrigir o visual, medir desempenho, fazer a validação final (§21), documentar e
entregar o relatório. Suíte completa:

```bash
xvfb-run -a -s "-screen 0 1600x900x24" .venv/bin/python -m pytest -q --durations=25
```
