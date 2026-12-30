# Diagnóstico inicial — Entrega 6

30/12/2026 · Prompt 19 · nenhuma alteração funcional. Detalhe por requisito:
[MATRIZ_REQUISITOS_ENTREGA6.md](MATRIZ_REQUISITOS_ENTREGA6.md).

## 1. Resumo executivo

- O sistema (cliente, backend, backup, sessões, conflitos, idempotência) está implementado e homologado **no Linux**. O maior volume de trabalho restante não é funcional.
- **A v2 ainda não pode ser entregue a uma estação Windows.** Instalador e workflow são os da 1.1.0, o cliente só se configura por variáveis de ambiente e o backend só aceita loopback.
- Há lacunas confirmadas no backup (confirmação pendente em memória, restos `.parte`, motivo no histórico) e no desempenho (listas sem paginação no servidor, latência sob backup não investigada).
- A revisão preliminar não encontrou problema de segurança crítico ou alto confirmado. A auditoria formal e a verificação de dependências **não foram feitas**.

## 2. Estado atual e checkpoint anterior

| Item | Verificado nesta sessão |
|---|---|
| Branch / HEAD | `develop/v2` em `ffdb0564ea6955a05092b181436024a32fd84bbd`, igual ao remoto (`ls-remote`) |
| `main` / `v1.1.0^{commit}` | `96b32b7`, local e remoto |
| Árvore inicial | somente `REQUISITOS_APROVADOS_ENTREGA6.md` não rastreado; sem stash |
| Backup da Entrega 5 | presente; `SHA256SUMS` conferido |
| Documento oficial | 210 IDs, sem duplicidade; SHA-256 `ee1ab30f…de79b30` |
| Testes | 584 coletados; 95 direcionados aprovados |
| Schema | 14 no código |

Sem divergências em relação ao [CHECKPOINT_ENTREGA5.md](CHECKPOINT_ENTREGA5.md). O hash do
commit de encerramento, ausente nele por autorreferência, é `ffdb056` (manifesto
`POS-VERSIONAMENTO.md`). Aprovação integral dos 584, homologação manual, multiusuário,
infraestrutura isolada e benchmarks são **resultados históricos**, não repetidos.

## 3. Totais

| Frente | IT | IV | PI | NI | HP | ID | PE | Total |
|---|---:|---:|---:|---:|---:|---:|---:|---:|
| 6.1 Windows | 1 | 2 | 2 | 0 | 9 | 0 | 0 | 14 |
| 6.2 Desempenho | 6 | 6 | 10 | 8 | 0 | 0 | 0 | 30 |
| 6.3 Multiusuário | 10 | 16 | 2 | 4 | 0 | 0 | 0 | 32 |
| 6.4 Backup | 17 | 9 | 6 | 1 | 2 | 0 | 0 | 35 |
| 6.5 Revisão/segurança | 10 | 19 | 8 | 5 | 0 | 0 | 0 | 42 |
| 6.6 Instalação | 5 | 9 | 15 | 19 | 9 | 0 | 0 | 57 |
| **Total** | **49** | **61** | **43** | **37** | **20** | **0** | **0** | **210** |

Parte dos NI são atividades que só existem no fim (relatórios, homologação, backup definitivo),
não funcionalidades ausentes.

## 4. Principais evidências

Código e testes de sessões, versão de registro, idempotência e backup; homologação manual
Linux (47/47); restauração integral; 95 testes desta sessão (backup, segurança, registros,
cliente HTTP, caminhos); benchmarks históricos de 2.000 e 10.000 atestados. Índice completo na
matriz (E1–E23).

## 5. Lacunas confirmadas por inspeção

1. **Empacotamento 1.1.0:** `installer/GauchaControle.iss`, `windows.yml` e `build-installer.ps1` fixam a versão e o nome 1.1.0, com o mesmo `AppId`. Um instalador v2 gerado assim atualizaria a v1.1.0 por cima.
2. **Configuração do cliente:** só `SST_SERVER_URL` e `SST_CA_BUNDLE`; padrão `127.0.0.1:8445`. Não há arquivo de configuração, separação de ambientes nem checagem de versão cliente/servidor.
3. **Homologação em rede:** `backend/server.py` recusa endereço fora de loopback. Será preciso proxy TLS (como o previsto em `deploy/`) e certificado com o endereço da LAN; os certificados de desenvolvimento só cobrem loopback.
4. **Anexos e exportações:** o PDF anexado não abre pelo aplicativo (apenas "Baixar"); exportações não oferecem abrir.
5. **Backup:** pendência de registro só em memória; `.parte` permanece no destino se o processo morrer; falha de destino aparece como "Cancelado".
6. **Listas de atestados e CATs:** todo o histórico é lido e filtrado em Python a cada consulta.
7. **Documentos de instalação e uso:** `docs/WINDOWS.md` e `docs/HOMOLOGACAO.md` descrevem a v1.

## 6. Hipóteses a investigar

- Latência sob backup causada por disco (HDD) — não comprovada.
- Regressão de +3% a +11% com 5 clientes: pode ser ruído de medição.
- A suíte pode falhar no Windows: nunca rodou lá com a v2; `scripts/test-windows.py` isola uma lista de arquivos Tk anterior às telas novas; há testes que assumem POSIX. O limite de 20 min do job pode não bastar.
- Divergência de Python: 3.14.4 local, 3.14.10 no servidor, 3.12 no workflow.
- `tzdata` e demais dados no executável (o código tem recuo se `tzdata` faltar).

## 7. Riscos por gravidade (preliminar)

Não é certificação de segurança nem de conformidade com a LGPD.

| Gravidade | Problema |
|---|---|
| Crítica | nenhum confirmado |
| Alta (segurança) | nenhum confirmado |
| Alta (entrega, não é falha de segurança) | instalador com identidade da v1.1.0; cliente sem configuração distribuível; sem ambiente HTTPS em rede para homologar |
| Média | dependências sem verificação de vulnerabilidades; procedência do CID-10 só por HTTP; qualquer conta ativa gera backup e, se habilitado, importa CID (condiz com "mesmas permissões", decisão pendente); retenção e acesso clínico sem definição (LGPD); cliente sem proteção contra apontar para o ambiente errado; confirmação de backup perdida ao fechar |
| Baixa | módulos v1 no pacote; licenças sem inventário; auditoria sem retenção; permissões de arquivo só POSIX; janela teórica entre checagem e renomeação do backup no Linux |
| Informativa | banco sem criptografia em repouso (decisão aceita); grupo `docker` equivale a administrador; `cli:recuperacao` não identifica a pessoa |

## 8. Pendências conhecidas (item 7 do prompt)

| # | Pendência | Situação | Componentes | Risco | Ação futura |
|---|---|---|---|---|---|
| 1 | Escalas 125%/150% | aplica-se | telas CustomTkinter | layout cortado | Windows físico |
| 2 | Pendrive: falha e remoção | aplica-se (só simulado) | `backup_flow.py` | cópia perdida | Windows físico |
| 3 | Confirmação pendente após sessão expirada | **confirmada no código** | `main_window._pending_backups` | cópia válida sem registro | decisão D3 |
| 4 | Latência sob backup | aplica-se, não remedida | snapshot, cifragem, disco | lentidão e 503 | instrumentar |
| 5 | Regressão com 5 clientes | não investigada | listas e painel | desconhecido | repetir A/B |
| 6 | Depreciação `httpx` | confirmada: `StarletteDeprecationWarning` no `TestClient` | testes | quebra em versão futura | decisão D5 |
| 7 | Procedência do CID | aplica-se | catálogo | dado não autenticado | obter canal ou aceite antes de dados reais |
| 8 | Infraestrutura reservada | aplica-se | `deploy/` | — | Entrega 7 |
| 9 | Empacotamento e identificadores antigos | **confirmada** | `.iss`, workflow | sobrescrever a v1.1.0 | decisão D1 |

Os certificados de desenvolvimento antigos vencem em 20/01/2027 (dado documental).

## 9. Dependências

- **Técnicas:** configuração do cliente → instalador → CI → Windows físico. Diagnóstico de desempenho → otimização → teste de 2 h.
- **GitHub Actions:** WIN e INS-10/11/13–18; exige commit e push autorizados e conferência de cota.
- **Windows físico:** os 20 HP, pendrive, escalas, Defender/SmartScreen.
- **Cintia:** INS-45 a INS-48 e validação de uso.
- **Entrega 7:** servidor, montagem real, certificados e chaves definitivos, rede.

## 10. Dimensionamento e sequência proposta

A divisão preliminar tinha o empacotamento em quinto. Proponho antecipá-lo: é a maior lacuna,
condiciona a homologação e um primeiro build no Windows revela cedo incompatibilidades que
afetariam o resto. O teste prolongado e a revisão de segurança vêm depois das mudanças de
código, para não serem refeitos.

| Etapa | Objetivo e requisitos | Depende de | Atividades | Encerra quando | Esforço |
|---|---|---|---|---|---|
| 19.1 Cliente distribuível | INS-01–08, 11–18, 25–29, 35; WIN-07/08; REV-19 | D1, D2, D6, D8 | configuração, identidade v2, ambiente, versão, instalador; build inicial no CI; checagem de dependências (REV-26) | instalador v2 gerado no CI com testes verdes | **Alto**: muitos NI e ambiente nunca exercitado |
| 19.2 Backup | ROB-01–32, 34 | D3, D4 | persistir pendência, tratar `.parte`, motivos, testes de interrupção | ROB sem PI/NI, exceto físicos | **Médio**: lacunas localizadas |
| 19.3 Desempenho | PERF-01–30 | 19.2 (mesmo código de backup) | linha de base, perfil, backup, 5 clientes, listas | metas medidas ou desvios justificados | **Alto/indeterminado**: depende do diagnóstico |
| 19.4 Multiusuário | MULTI-01–32 | 19.2, 19.3 | cenários dirigidos e teste de 2 h com monitoramento | relatório sem travamento ou crescimento | **Médio**: base pronta, falta roteiro longo |
| 19.5 Revisão e segurança | REV-01–42 | código estável | auditoria, licenças, correções aprovadas | nenhum crítico/alto aberto | **Médio**, sobe se houver achados |
| 19.6 Homologação | WIN, ROB-33, INS-09/10/19–24, 30–34, 36–51 | 19.1–19.5, D8, Cintia | ambiente temporário, guias, roteiro, execução | roteiro executado e registrado | **Médio** em preparo; agenda externa |
| 19.7 Encerramento | INS-46–48, 52–56 | 19.6 | ajustes, regressão, backup e versionamento | aprovação do responsável | **Indeterminado**: depende dos achados |

Sem correção de segurança urgente identificada, nenhuma etapa precisa passar à frente por
gravidade. Se 19.1 ficar grande demais, o build inicial no CI pode ser separado.

**Sem alteração prevista:** formato `.sstbackup`, controle de versões, idempotência,
autenticação, padrão visual e arquitetura SQLite/FastAPI.

## 11. Decisões que dependem de aprovação

| # | Decisão |
|---|---|
| D1 | A v2 substitui a v1.1.0 (mesmo `AppId`) ou instala como produto separado? Como tratar os dados locais (INS-01–04)? |
| D2 | WIN-07/08 exigem abrir pelo próprio sistema no aplicativo padrão, ou basta salvar e abrir manualmente? |
| D3 | Persistir a confirmação pendente no cliente (só identificador, hash, tamanho e conta)? |
| D4 | Distinguir "falha no destino" de "cancelado" no histórico pode exigir mudança de schema ou API. Autorizar? |
| D5 | Depreciação do `httpx`: adotar `httpx2` nos testes ou manter registrado? |
| D6 | Commit e push em `develop/v2` para compilar no Actions. |
| D7 | Retenção de auditoria e de dados clínicos (empresa). |
| D8 | Onde rodará o backend de homologação e com qual proxy/certificado, sem tocar no Caddy do host. |
| D9 | Instalar ferramenta de auditoria de dependências (envia a lista de pacotes a serviço externo). |

**Ambiguidades registradas:** a de D2; "preservar os 584 testes" (PERF-28) é entendido como não
remover nem enfraquecer, podendo o total crescer. Nenhum requisito foi alterado.

## 12. Verificações e limitações

| Comando | Resultado |
|---|---|
| `git status`, `rev-parse`, `ls-remote` | §2 |
| `sha256sum -c SHA256SUMS` (backup da Entrega 5) | OK |
| `pytest --collect-only` | 584 coletados em 1,6 s, 1 aviso |
| `xvfb-run -a pytest -q` nos 5 arquivos de E2, com `basetemp`, `TMPDIR` e `LOCALAPPDATA` descartáveis | 95 aprovados, 1 aviso, 39,98 s |
| `pip check` | sem conflitos |
| Buscas por padrões inseguros e análise de importações | E18, E21 |

Não executados: suíte completa, benchmarks, testes prolongados, falhas de backup além das
automatizadas, homologação, auditoria exaustiva, compilação Windows. A inspeção foi dirigida;
nem todo arquivo foi lido. Classificações IV refletem isso.
