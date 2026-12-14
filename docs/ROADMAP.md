# Roadmap

- 0.1.0: fundação, tema, esquema e dashboard inicial.
- 0.2.0: cadastro de unidades, cargos, funcionários e validação de CPF.
- 0.3.0: registro e consulta de atestados, cálculo inclusivo de dias, documentos sem afastamento (horas/comparecimento), histórico de lotação e detecção de sobreposição.
- 0.4.0: CAT e relatórios com filtros e exportação.
- 0.5.0: autenticação, auditoria, proteção de dados e backups; revisar armazenamento de anexos e retenção.
- 1.0.0: homologação de segurança e funcional no Windows, instalador e manual de uso.

## Decisões pendentes

- Validar tipos de documento e regras de acompanhamento/comparecimento com SST/RH.
- Confirmar manual de marca e obter logotipo autorizado.
- Definir requisitos de proteção de dados, destino seguro de backup e política de retenção.
- Definir tratamento de dias de afastamento sobrepostos por funcionário e por período; não usar soma ingênua.
- Validar nomenclatura dos indicadores e datas de retorno em função de escalas.
- A v0.2.0 disponibiliza cadastros básicos para testes fictícios. O histórico de unidade/cargo dos atestados será preenchido no fluxo da v0.3.0; a edição de cadastros não altera snapshots já existentes.
