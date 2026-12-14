# Roadmap

- 0.1.0: fundação, tema, esquema e dashboard inicial.
- 0.2.0: cadastro de unidades, cargos, funcionários e validação de CPF.
- 0.3.0: registro e consulta de atestados, cálculo inclusivo de dias, documentos sem afastamento (horas/comparecimento), histórico de lotação e detecção de sobreposição.
- 0.4.0: CAT e relatórios com filtros e exportação.
- 0.5.0: autenticação, auditoria, proteção de dados e backups; revisar armazenamento de anexos e retenção.
- 0.6.0: anexos internos e backup integrado.
- 0.7.0: diagnóstico, verificação não destrutiva de backups e permissões POSIX.
- 0.9.0: workflow de compilação Windows x64, autoteste do executável, pacote portátil e homologação manual.
- 1.0.0-rc1: instalador Windows por usuário, autoteste de instalação e roteiro de homologação.
- 1.0.0: homologação de segurança e funcional no Windows, instalador e manual de uso.

## Decisões pendentes

- Validar tipos de documento e regras de acompanhamento/comparecimento com SST/RH.
- Confirmar manual de marca e obter logotipo autorizado.
- Definir requisitos de proteção de dados, destino seguro de backup e política de retenção.
- O painel da v0.3.0 une intervalos por funcionário dentro do mês; validar se relatórios precisarão de dias úteis ou efetivamente trabalhados.
- Validar nomenclatura dos indicadores e datas de retorno em função de escalas.
- A v0.3.0 registra a lotação atual no lançamento e preserva o snapshot nas edições. Lotação retroativa e segurança de produção continuam pendentes. A v0.6.0 armazena anexos no SQLite e inclui os arquivos no backup. A v0.4.0 oferece CAT interna vinculada a atestado e relatórios exportáveis; não contempla CAT sem atestado nem transmissão oficial.
