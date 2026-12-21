# Segurança — Controle de Atestados 2.0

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
