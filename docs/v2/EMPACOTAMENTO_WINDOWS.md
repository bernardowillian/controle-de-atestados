# Empacotamento do cliente V2 (experimental)

Instalador para validação técnica. **Não é o instalador definitivo nem homologação Windows.**

## Referência de compilação

| Item | Valor |
|---|---|
| Python | 3.14.10 x64 (mesma série do desenvolvimento, 3.14.4, e do servidor, 3.14.10) |
| Cliente | `requirements-client.txt` (versões fixas) |
| Compilação | `requirements-build.txt` (PyInstaller 6.22.3) |
| Testes | `requirements-test.txt` |
| Instalador | Inno Setup 6, `installer/GauchaControleV2.iss` |
| Executor | GitHub Actions `windows-2022`, workflow `Compilar Windows` (manual) |

O instalador 1.1.0 (`installer/GauchaControle.iss`) fica apenas como registro; nenhum script
o usa. Para manter a v1, use `main`, `maintenance/1.x` ou a tag `v1.1.0`.

## Compilar

Primeira compilação aprovada em 31/12/2026 (execução 52952588939, commit `96956ff`).

No GitHub: **Actions → Compilar Windows → Run workflow**, ramo `develop/v2`; ou

```bash
gh workflow run windows.yml --ref develop/v2
```

O artefato traz o instalador, `SHA256.txt`, `build-info.json` (commit, versão, ambiente,
arquitetura, Python) e a lista de módulos empacotados. Retenção: 14 dias. O repositório é
público: **nunca** coloque em `installer/config/` nada que não possa ser público.

Numa estação Windows, com um ambiente criado só com `requirements-build.txt`:

```powershell
./scripts/build-windows.ps1 -Config installer/config/experimental/cliente.json -Ca CAMINHO\ca.pem
./scripts/build-installer.ps1
```

## Configuração de conexão

`cliente.json` (sem PIN, token ou chave; campos extras são recusados):

```json
{"formato": 1, "ambiente": "homologacao",
 "servidor_url": "https://SERVIDOR:PORTA", "certificado_ca": "ca.pem"}
```

| Local no Windows | Uso | Na atualização |
|---|---|---|
| `{app}\config\` | distribuído pelo instalador | substituído |
| `%LOCALAPPDATA%\GauchaControle\V2\<ambiente>\` | ajuste técnico, com precedência | preservado |

No ajuste técnico, copie também o certificado da CA para a mesma pasta. O executável
instalado ignora as variáveis `SST_*`. No código-fonte continuam valendo `SST_SERVER_URL` e
`SST_CA_BUNDLE`, além de `SST_CLIENT_CONFIG` (arquivo) e `SST_CLIENT_ENVIRONMENT`.

## Separação de ambientes

1. O pacote leva o ambiente carimbado (`build-info.json`); configuração de outro é recusada.
2. Só a CA da configuração é confiável; cada ambiente deve ter a sua.
3. O servidor declara o ambiente em `/api/v1/health` (`SST_ENVIRONMENT`); o cliente confere
   antes de enviar o PIN, junto com o contrato da API (`app/compat.py`).

Homologação e produção têm `AppId`, pasta, atalhos e nome de arquivo diferentes.

## Limites da compilação experimental

- Aponta para `https://127.0.0.1:8445` e traz uma CA descartável, cuja chave some com o
  executor: instala e abre, mas **não conecta** a nenhum servidor até receber a configuração
  de homologação.
- Não é assinado: Defender/SmartScreen podem alertar. Não desative proteções.
- O ambiente temporário (commodore com proxy HTTPS isolado, backend em loopback, banco
  sintético, CA própria, sem tocar no Caddy) fica para o Prompt 19.6.
- Atualizações podem deixar em `_internal` arquivos de versões anteriores.

## Dados locais

- Versão 1: detectada pelo instalador; desinstalada só se a pessoa pedir (nunca no modo
  silencioso). Dados, documentos e backups permanecem. Não há migração do banco.
- Limpeza opcional (`--limpar-dados-v1`, `--limpar-dados-v2`): apaga somente arquivos de
  nome conhecido, com confirmação (duas para a v1); links e itens desconhecidos ficam.
- Anexos abertos usam cópias temporárias de nome neutro. São apagadas após 10 minutos, na
  abertura seguinte, no login/logout ou ao fechar. Arquivo travado por outro programa fica
  para depois; se o sistema for fechado logo após abrir, a cópia permanece até a próxima
  execução.
