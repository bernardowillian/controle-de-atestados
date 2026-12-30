# Recuperação administrativa de acesso

Uso excepcional, quando ninguém consegue entrar. No dia a dia, outra pessoa redefine o PIN no
módulo **Usuários**.

Executar em terminal interativo no servidor, com o usuário dono do banco:

```bash
docker exec -it <contêiner> python -m app.backend.cli recuperar-acesso --login LOGIN
```

Em desenvolvimento: `.venv/bin/python -m app.backend.cli recuperar-acesso --login LOGIN --database CAMINHO`.

O comando mostra a conta, pede o login de novo como confirmação e solicita o PIN provisório
duas vezes, sem eco. Em uma única transação: grava o novo hash, exige a troca no próximo
acesso, revoga as sessões, apaga a idempotência da conta, libera somente os bloqueios dessa
conta e registra `recuperacao_de_acesso` (ator `cli:recuperacao`) na auditoria, sem o PIN.

Recusa: entrada que não seja um terminal; usuário do sistema diferente do dono do banco;
conta inexistente ou desativada (não é reativada); PIN fora das regras; confirmação
divergente. Cancelar (Ctrl+C) não altera nada.

Não existe rota HTTP, conta oculta, PIN universal nem senha mestra. **Fronteira de confiança:**
quem administra o sistema operacional (ou pertence ao grupo `docker`) já tem acesso aos dados
e a esta ferramenta; o controle sobre essas pessoas é administrativo, e a auditoria no banco
não é imutável perante elas.

## Rastreabilidade e homologação

O ator `cli:recuperacao` identifica a origem da operação, **não** a pessoa que usou o terminal.
Quem executou deve ser registrado por controle administrativo (ou pelos logs do sistema
operacional, quando houver). Procedimento homologado em Linux em 30/12/2026, em banco restaurado
([registro](ENTREGA5.md#registro-da-homologação-manual)).
