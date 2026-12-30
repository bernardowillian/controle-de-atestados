# Backup e restauração

## Rotina diária (operadora)

1. Conectar o pendrive.
2. Abrir **Backup** e clicar em **Gerar e salvar backup**.
3. Escolher o pendrive na janela de salvamento e aguardar a confirmação.
4. Ejetar o pendrive com segurança.

Não há senha diária. Cópias antigas (sugestão: manter cerca de 30 dias) são apagadas
manualmente. O sistema nunca sobrescreve um arquivo existente e não agenda nem envia cópias à
nuvem. Os avisos aparecem só no módulo Backup: **em dia** (concluído hoje), **pendente**
(nada hoje) e **atrasado** (última cópia há mais de três dias), pelo horário de Brasília.

"Concluído" significa que o arquivo foi salvo e conferido (tamanho e SHA-256) no destino e o
servidor foi avisado. Não significa que o arquivo continua no pendrive, nem que foi
restaurado: a prova de recuperação é o comando `verificar`, com a chave privada.

## Conteúdo

| Item | No arquivo |
|---|---|
| Cadastros, atestados, declarações, CATs, anexos, CID-10, usuários e hashes de PIN, preferências, auditoria, histórico de backups | Incluído |
| Sessões, tentativas de login, idempotência | Removidos ao gerar **e** ao restaurar |
| Segredo de idempotência (`idempotencia.secret`) | Fora; recriado sozinho |
| Chaves de backup, certificados TLS, arquivo de ambiente | Fora; guardados/refeitos à parte |

Depois de restaurar, todos precisam entrar de novo. O histórico restaurado vai até o instante
do instantâneo: a própria operação em andamento aparece como `expirado`.

## Falhas transitórias e sessão expirada

- Se a sessão expirar depois de o arquivo estar salvo e verificado, o cliente guarda o resultado
  **somente em memória** e, quando a mesma conta entrar de novo, mostra "Arquivo salvo, mas ainda
  não registrado", com **Registrar novamente**. O registro exige sessão válida. Sair pelo botão
  descarta a pendência; fechar o aplicativo também. O arquivo salvo continua válido.
- Banco momentaneamente ocupado (503) é repetido pelo cliente; o download só recomeça se nenhum
  byte tiver sido recebido.
- Sair do aplicativo durante a cópia pede confirmação e cancela.

## Formato `.sstbackup` (versão 3)

Nome `Gaucha_Atestados_AAAA-MM-DD_HH-MM-SS.sstbackup` (Brasília; sufixo `_2`, `_3` em
colisão). Cabeçalho público sem dados pessoais; uma chave AES-256 por arquivo, protegida por
RSA-3072 OAEP (SHA-256); conteúdo em blocos de 1 MiB com AES-256-GCM na construção STREAM (a
do formato `age`): alterar, reordenar, truncar ou acrescentar qualquer parte invalida o
arquivo, e nada decifrado é usado antes de a validação terminar. Biblioteca `cryptography`;
implementação em `app/services/sstbackup.py`. Os arquivos `SSTBACKUP2` (com senha) da versão
1.x não são lidos por esta ferramenta.

## Chaves

Gerar em um computador técnico, **não** no servidor:

```bash
python -m app.backend.backup_admin gerar-chave --saida PASTA_NOVA
```

- `chave-backup-publica.pem`: instalar no servidor (`SST_BACKUP_PUBLIC_KEY`). Sem ela nenhum
  backup é gerado; uma chave privada nesse caminho é recusada.
- `chave-recuperacao-privada.pem`: guardar fora do servidor e do pendrive, em duas cópias, com
  a frase (mínimo 12 caracteres) em outro lugar. **Perder a chave ou a frase torna os backups
  irrecuperáveis.** Não há recuperação alternativa.

**Identificação:** `inspecionar ARQUIVO` mostra `chave_id`; o histórico também o registra.
**Rotação:** gerar novo par em pasta nova, substituir a pública no servidor, gerar um backup e
verificá-lo com a nova privada. Guardar a privada antiga enquanto existir arquivo feito para
ela. **Verificação periódica recomendada:** mensalmente, `verificar` um backup do pendrive.

As chaves definitivas de produção ainda não foram geradas.

## Restauração (somente técnica)

```bash
python -m app.backend.backup_admin inspecionar ARQUIVO.sstbackup
python -m app.backend.backup_admin verificar ARQUIVO.sstbackup --chave PRIVADA.pem
python -m app.backend.backup_admin restaurar ARQUIVO.sstbackup --chave PRIVADA.pem --destino PASTA_VAZIA
```

`restaurar` confere autenticidade, versão do formato e do schema, estrutura, integridade,
relacionamentos, hashes de anexos e a existência de conta ativa; limpa estados transitórios,
audita e grava `PASTA_VAZIA/controle.db` (modo 600). Recusa pasta não vazia, link simbólico e
a pasta do banco operacional. **Nunca substitui o banco em uso.**

Depois, conferir a cópia antes de usá-la: iniciar um backend de teste apontando para ela (em
outra porta), entrar e olhar registros, anexos e contas.

## Substituição do banco operacional (futura, com autorização)

1. Avisar os usuários; `sudo systemctl stop controle-de-atestados`.
2. Preservar o atual, **com os auxiliares**, sem apagar:
   `sudo install -d -m 700 dados/anterior-AAAAMMDD` e mover para lá `controle.db`,
   `controle.db-wal` e `controle.db-shm` (os que existirem).
3. Copiar o `controle.db` recuperado para `dados/`; `chown SST_UID:SST_GID`, `chmod 600`.
   Manter `dados/.armazenamento`.
4. `sudo systemctl start controle-de-atestados`; conferir `health/ready`, login, contagens e um
   anexo.
5. **Reversão:** parar, mover o recuperado (e `-wal`/`-shm`) para outra pasta, devolver os três
   arquivos anteriores e iniciar.

O que foi registrado depois do instante do backup não está na cópia e precisa ser relançado.

## Situação da homologação

Geração, salvamento, histórico e restauração integral homologados em Linux em 30/12/2026
([registro](ENTREGA5.md#registro-da-homologação-manual)). Windows, pendrive físico, remoção do
dispositivo durante a cópia e substituição do banco em produção **não** foram testados.
