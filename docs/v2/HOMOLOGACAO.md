# Homologação — Controle de Atestados 2.0

## Objeto

Validar a versão 2.0 (cliente-servidor multiusuário) antes de colocar em operação. Não é implementação; é o roteiro de validação.

## Metas preliminares de desempenho (não resultados medidos)

As metas abaixo são **propostas**, não resultados medidos. Devem ser medidas em homologação.

| Operação | Meta preliminar |
|----------|-----------------|
| Navegação em cache | até 50 ms |
| Consulta de funcionários | até 200 ms |
| Abertura de formulário em cache | até 250 ms |
| Filtragem da Visão Geral | até 300 ms |
| Salvamento sem anexos | até 500 ms |
| Painel após autenticação | até 700 ms |

## Homologação Windows

- Cliente Windows empacotado (PyInstaller) instalado em estação de destino sem Python.
- Autoteste do executável isolado dos dados do usuário (`main.py --self-test`, reaproveitado de `app/services/selftest.py`).
- Fluxo de primeiro acesso: criação de conta, login com PIN de 6 dígitos, abertura do painel.
- Navegação entre telas (Visão Geral, Funcionários, Unidades, Cargos, Médicos, Atestados, CAT, Relatórios, Backup, Configurações).
- Instalação silenciosa do instalador Inno Setup (reaproveitado do workflow `.github/workflows/windows.yml`).
- Preservação de dados e conta em atualização/reinstalação.

## Testes simultâneos

- Múltiplos usuários (Cintia, RH, estagiárias) conectados ao backend ao mesmo tempo.
- Operações concorrentes sobre o mesmo atestado: verificação de controle de versão individual por registro (409 em sobrescrita concorrente).
- Sobreposição de afastamentos: detecção e retorno adequado.
- Upload e download de anexos simultâneos.
- Nenhuma corrupção do arquivo SQLite em uso concorrente.

## Desempenho

- Medir cada operação da tabela de metas preliminares em ambiente de homologação.
- Comparar com medições da v1.1.0 (banco 3 ms, autenticação 193 ms, painel após login 335 ms, primeira navegação 74–226 ms, navegação em cache 4–18 ms, documentadas em `docs/ROADMAP.md` RC13).
- Registrar desvios e justificativas; as metas são preliminares.

## Segurança e infraestrutura

- Verificação de certificados HTTPS nos clientes Windows e Python (sem desabilitar TLS).
- Backend acessível apenas via `127.0.0.1:8002`; Caddy termina TLS em `10.1.10.6:8445`.
- API não exposta diretamente à internet.
- Sem Cloudflare Tunnel nem Ngrok.
- Serviço não inicia se o armazenamento HD (`/armazenamento2/controle-de-atestados/`) não estiver montado.
- Backup criptografado executado e verificado; restauração validada.
- Cópia externa em dispositivo físico independente.

## Dados reais

**Não utilizar dados médicos reais antes da homologação de segurança e infraestrutura.** Até a aprovação da empresa, usar exclusivamente dados fictícios (mesmo princípio da v1.1.0, `README.md`). A autorização institucional para tratamento de dados médicos e a homologação de segurança são condições obrigatórias para utilização de dados reais.

## Pendências de validação

- Portas, firewall e configuração definitiva de rede revalidados durante a implantação.
- Retenção, LGPD e autorização de acesso a dados médicos a definir pela empresa.
- Medição real das metas de desempenho.
- Validação de backup e restauração no servidor Ubuntu 22.04.

## Risco de hardware

O HD apresentou **SMART PASSED**, mas possui **80.991 horas de funcionamento**. Validar recuperação de backup em disco separado antes de operação com dados reais.

## Recorte da Entrega 1

Em 21/12/2026, o responsável pelo projeto aprovou a homologação manual local da Entrega 1 com schema v10. Todos os cenários passaram, incluindo autenticação, gerenciamento de usuários, operação simultânea de dois clientes, revogação de sessões, auditoria e resiliência.

A [validação automatizada](VALIDACAO_ENTREGA1.md) registrou 226 testes aprovados em cada uma de três execuções consecutivas e 200 casos sem falhas nas repetições direcionadas de estabilidade. A entrega está concluída no escopo local de desenvolvimento. Windows e rede corporativa continuam pendentes de homologação. Não há autorização para usar dados reais.

### Roteiro para repetição local

A [seção 9 do roteiro local](ENTREGA1.md#9-roteiro-manual-de-verificação) detalha certificados, primeira conta, backend e cliente. Usar somente contas sintéticas. Em duas janelas, entrar com a mesma conta, trocar o PIN em uma e confirmar a recusa da próxima operação na outra. Repetir com desativação e redefinição por outra conta. Verificar que a última conta ativa continua protegida.

Interromper somente o backend sintético de teste durante a navegação. Conferir a mensagem de indisponibilidade, preservação dos campos não sensíveis, limpeza do PIN, ausência de repetição automática e possibilidade de fechar a janela. Restabelecer o backend e conferir a auditoria antes de reenviar. Testar CA incorreta, fechar antes de entrar e durante uma chamada. Não habilitar os módulos futuros.

### Windows pendente

Usar Python 3.12 x64 e executar `python scripts/test-windows.py` no ambiente de testes com dependências de desenvolvimento. O runner separa as raízes Tk dos arquivos gráficos em processos por caso. Validar DPI, fontes, foco, navegação, fechamento e o executável em estação isolada. Definir `SST_SERVER_URL` com origem HTTPS e `SST_CA_BUNDLE` com caminho absoluto da CA pública confiável no ambiente do processo. Distribuir somente o certificado público, sem chaves. Verificar ACLs e hostname. O cliente ignora proxies e variáveis TLS implícitas do ambiente HTTP.

O desktop usa `requirements.txt`, o ambiente de teste inclui `requirements-backend.txt`. O build exclui FastAPI, Uvicorn e app.backend e coleta os dados do certifi. O autoteste em fonte inclui HTTPS real em loopback e recuperação. O modo congelado verifica os serviços legados em diretório temporário e o ciclo da janela v2 sem subir servidor. Ainda é necessário testar TLS contra backend sintético externo ao pacote e executar o binário real.

O cliente identifica o desenvolvimento como `2.0.0.dev1`. O Inno Setup, o script de instalador e o workflow manual ainda têm nomes e metadados de 1.1.0. Não distribuir esses artefatos como v2. Antes de empacotar uma prévia, separar AppId, diretório, nome do arquivo e metadados de versão do canal estável. Nenhum instalador foi publicado ou homologado.

## Entregas 2 e 2.1

**Em 28/12/2026, o responsável pelo projeto aprovou a homologação manual local das Entregas 2 e 2.1**, com schema v11 e dados fictícios.

- Primeiro foram aprovados identidade visual, cores, ícones, organização das telas, diálogos, menu lateral e demais ajustes de interface.
- Na mesma data apareceram o defeito do botão **Salvar** e a revisão da política de PIN. As duas correções foram implementadas e depois aprovadas pelo responsável.

Resultados automatizados: 326 testes em três suítes consecutivas e 1.050 verificações direcionadas. Validação pelo agente de desenvolvimento: operação real com servidor e cliente em processos separados e inspeção visual em quatro resoluções no Linux. Detalhes na [Entrega 2.1](ENTREGA2_1.md).

A aprovação não abrange Windows (inclusive as escalas de tela), implantação corporativa, infraestrutura ou uso de dados reais. A recuperação de rascunhos após sessão expirada segue pendente.

## Entrega 3

**Aprovada pelo responsável em 29/12/2026** (Linux, dados fictícios), junto com a Entrega 3.1. [Roteiro](ENTREGA3.md#14-roteiro-de-homologação-manual-somente-dados-fictícios) mantido para regressão. Não substitui a homologação Windows.

## Entrega 3.1

Homologar junto com a Entrega 3, em **cópia** do banco (o schema 13 não abre no código anterior): [preparação](ENTREGA3_1.md#15-preparar-a-homologação) e [roteiro](ENTREGA3_1.md#16-roteiro-de-homologação-manual-somente-dados-fictícios). A validação em Linux não substitui essa conferência nem a homologação Windows.

**29/12/2026, homologação manual em Linux pelo responsável:** itens aprovados, com uma ressalva: a prévia da importação do CID-10 mostrava os totais e nenhum registro. **Correção aprovada no mesmo dia: 10/10 testes, sem observações** ([registro](ENTREGA3_1.md#17-encerramento-e-aprovação), [detalhes](ENTREGA3_1.md#3-catálogo-cid-10), [conferência](ENTREGA3_1.md#16-roteiro-de-homologação-manual-somente-dados-fictícios)).

A procedência exata do ZIP do CID **precisa ser confirmada antes do uso em produção**. Windows continua sem homologação.

## Entrega 4

Homologação **funcional** manual realizada pelo responsável em Linux, com dados fictícios: o funcionamento foi confirmado; o **visual não foi aprovado**, o que originou a Entrega 4.1. **Homologada integralmente em 29/12/2026**, junto com a 4.1 ([registro](ENTREGA4.md#15-encerramento-e-aprovação)). Roteiro original em [ENTREGA4.md §13 e §14](ENTREGA4.md#13-preparar-a-homologação).

## Entrega 4.1

**Homologação visual aprovada pelo responsável em 29/12/2026** (Linux, dados fictícios; [registro](ENTREGA4_1.md#14-encerramento-e-aprovação)). Windows continua sem homologação. Preparação e roteiro dos 29 requisitos em [ENTREGA4_1.md §12 e §13](ENTREGA4_1.md#12-preparar-a-homologação).

## Entrega 5

Roteiro em [ENTREGA5.md](ENTREGA5.md), em Linux e com dados fictícios. O item "cópia externa"
acima é atendido pelo backup manual em pendrive. Windows, escalas de 125% e 150%, instalador e
servidor real continuam pendentes.

**Aprovada pelo responsável em 30/12/2026** (47/47 nos cinco checklists, mais as avaliações do
Backup, visuais e da auditoria; [registro](ENTREGA5.md#registro-da-homologação-manual)). Não é
homologação definitiva de produção.
