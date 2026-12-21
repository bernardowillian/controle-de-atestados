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
