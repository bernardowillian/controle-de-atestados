"""Identificação compartilhada por cliente e backend (sem dependências).

Três números independentes: a versão do aplicativo (`app.__version__`), o contrato da API
(abaixo) e o esquema interno do banco, que é assunto exclusivo do backend.
"""

SERVICE = "controle-de-atestados"
# Aumente somente quando um cliente antigo deixar de poder operar com o servidor novo.
API_CONTRACT = 1
ENVIRONMENTS = ("desenvolvimento", "homologacao", "producao")
