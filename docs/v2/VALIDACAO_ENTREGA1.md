# Validação corretiva da Entrega 1

## Ponto de partida e escopo

Em 21/12/2026, o checkout estava em `develop/v2` no commit `e9286f7866dac5a3f3eec9d0b39df614704ef1ad`. O diff inicial dos 19 arquivos rastreados continha 1.377 inserções e 510 exclusões. Backend, cliente, telas, documentação da entrega, scripts e testes adicionais já estavam fora do índice. Os três históricos locais foram consultados seletivamente. Nenhum foi incorporado ao projeto.

Foram reaproveitados a arquitetura FastAPI/Uvicorn, TLS, as migrações incrementais, os serviços transacionais de contas, os limites de scrypt, a estrutura de idempotência, o fluxo das telas e as suítes anteriores. A revisão anterior registrou uma passagem com 202 casos, duas falhas intermitentes no gerenciamento de usuários e um caso de inicialização concorrente instável. A etapa interrompida terminou com 199 aprovados, três falhas e um aviso em 40,43 s. A validação abaixo usa bancos e identidades sintéticos, sem implantação.

## Diagnóstico das três falhas

1. O teste de proxy esperava atravessar um salto que não fazia parte da lista confiável. Com par TCP local confiável e apenas loopback na lista, a cadeia termina para a aplicação em `10.0.0.1`. O teste agora verifica esse limite e mantém a expectativa `203.0.113.10` numa segunda topologia, explicitamente autorizada. Também cobre par externo, prefixo adulterado, cabeçalho duplicado, malformado ou longo.
2. As duas parametrizações da recuperação falhavam na mesma asserção de tabelas não vazias. A preparação apenas listava `idempotencia`. O teste passou a gravar uma mutação real com chave e manteve a exigência de dados em todas as tabelas. Corrigiu-se também a referência residual à versão 9.
3. No caso sem senha, verifica-se a recusa explícita e a ausência de arquivo antes de executar a recuperação criptografada. Nos dois casos o teste compara dados, contas, tentativas, auditoria anterior e anexos, verifica integridade e FKs, exige revogação de sessões do snapshot, rejeita tokens de origem e destino e exige idempotência vazia. A sessão nova é validada por login. A cópia prévia também é verificada.

## Matriz do pedido original

As linhas referem-se à cópia de trabalho local. A [política efetiva](SEGURANCA.md) detalha a semântica de cada limite.

| Critério | Evidência | Avaliação |
|---|---|---|
| 1 e 2. Inicialização e login assíncrono | `main.py:11`, `tests/test_client_ui_v2.py:359` | O script real entra no mainloop sem exigir autenticação prévia. Teste via runpy, interação com Tk e HTTPS, fechamento antes e depois do login. |
| 3 a 5. Intermitência e repetições | `app/client/worker.py:38`, `app/views/main_window.py:167`, `app/database/connection.py:360` | Corrigidos riscos observáveis. Ver execuções abaixo. A causa exclusiva do timeout histórico não foi demonstrada. |
| 6. Autorização e revogação | `app/backend/auth_service.py:313,361,407,765,793`, `tests/test_v2_security.py:101,144,209` | Leitura por snapshot e revalidação de sessão, ator, estado, hora e credenciais sob lock nas escritas. Corridas controladas por eventos, auditoria concorrente e proteção da última conta em `tests/test_backend_users.py:113`. |
| 7 e 8. SQLite e scrypt | `app/database/connection.py:107,327,360`, `app/backend/security.py:74`, `tests/test_v2_security.py:101,187,238,254` | Schema 10, WAL, FKs, tempo de espera mantido. Verificação fora da escrita, vagas limitadas, sessão com atualização espaçada, erros sanitizados. |
| 9. Bloqueios e origem | `app/backend/auth_service.py:89,138,182,506`, `app/backend/dependencies.py:21`, `tests/test_backend_config.py:131`, `tests/test_v2_security.py:168` | Loopback e proxy reconhecido sem bloqueio coletivo por endereço. Controles por conta e por combinação permanecem. Topologia Caddy ainda teórica. |
| 10. Idempotência | `app/backend/idempotency.py:42,109,149`, `app/views/users_v2.py:303`, `tests/test_v2_security.py:35,82`, `tests/test_client_ui_v2.py:399` | Repetição simultânea, outro processo, 409, falha pós-confirmação, auditoria única, rollback, expiração e rejeição de replay indevido. |
| 11 e 12. Recuperação e sigilo | `app/services/backups.py:110,190,243`, `app/services/full_restore_smoke.py:39`, `tests/test_v2_security.py:197,226` | Criptografia exigida na saída e entrada com material de autenticação. Imagem saneada antes da publicação. Restauração operacional online fora do escopo. |
| 13. Cobertura real | `tests/test_client_ui_v2.py:359,399,437`, `tests/test_client_http.py:456,487`, `tests/test_login_ui.py` | 149 casos de referência e 77 adicionais, sendo 53 herdados da implementação e 24 acrescentados nesta revisão. Os 22 casos de navegação legada usam uma cópia de `app/views/main_window.py` do commit `e9286f7`. A única diferença é a remoção da linha em branco excedente no fim do arquivo, mantendo uma quebra de linha final. Os nove casos específicos de UI v2 incluem o executor, e o teste de login de referência também usa a v2. |
| 14. Compatibilidade | `scripts/test-windows.py`, `scripts/build-windows.ps1`, `app/services/selftest.py`, `installer/GauchaControle.iss:2,19,27` | Revisão estática concluída. Python 3.12.16 compilou em memória 119 fontes no Linux. Windows, PyInstaller e Inno Setup ainda dependem de execução própria. |
| 15. Documentação | [Contratos](API.md), [configuração e execução](ENTREGA1.md), [segurança](SEGURANCA.md), [homologação](HOMOLOGACAO.md) | Atualizados para esta entrega. A implantação e as entregas seguintes permanecem pendentes. |

## Falhas intermediárias e causas observáveis

- O primeiro recorte da recuperação, proxy e anexos passou em 20 casos. Durante a otimização da reautenticação, um recorte do backend teve 38 aprovados e uma falha em 10,29 s. O retorno antecipado em bloqueio pulava a terceira auditoria. O código agora evita a verificação cara e passa pela decisão transacional que registra a recusa. O teste que exige três eventos permaneceu intacto. Os recortes seguintes passaram em 18, 12 e 19 casos.
- O arquivo de segredo anterior era criado vazio em POSIX e reaberto em modo exclusivo. O resultado era um segredo apenas em memória. A abertura exclusiva agora escreve 32 bytes, valida o arquivo e recusa truncamento. Um novo processo conseguiu reconhecer o mesmo pedido.
- As closures da rede retinham a janela e callbacks de widgets. O executor recebe somente o trabalho, e a thread Tk verifica os futuros e seus donos. O transporte fecha após a última chamada. O token e a geração são capturados juntos. Chamadas enfileiradas ou respostas tardias não podem usar ou limpar outra sessão. O health não envia Bearer e não agenda nova verificação durante login ou logout. A janela pode fechar antes da conclusão da rede. O processo ainda pode esperar pelas threads até os timeouts HTTP.
- O primeiro autoteste em fonte retornou OK, mas o Tcl apontou comandos de DPI e aparência já destruídos. O fechamento da raiz passou a cancelar temporizadores do próprio interpretador e liberar registros do CustomTkinter 5.2.2. O autoteste posterior retornou OK com saída de diagnóstico vazia. O caminho congelado simulado no Linux também retornou OK sem carregar backend. Revalidar a limpeza dos trackers se a versão de CustomTkinter mudar.
- A ativação inicial do WAL podia encontrar ocupação antes das migrações. A correção restringe a repetição ao PRAGMA com SQLITE_BUSY. As migrações preservam a conferência de versão dentro da transação. O histórico não isolou o erro intermitente inicial a uma única instrução.

## Ensaios Linux

Ambiente Linux 7.0.0-48-generic, Python 3.14.4, SQLite 3.46.1, pytest 9.2.0, FastAPI 0.168.3, Starlette 1.11.2, httpx 0.29.0, Uvicorn 0.58.0 e CustomTkinter 5.2.2. `pip check` não encontrou inconsistências.

```bash
xvfb-run -a -s "-screen 0 1600x900x24" .venv/bin/python -m pytest -q --durations=25
xvfb-run -a -s "-screen 0 1600x900x24" .venv/bin/python -m pytest -q --durations=25 tests/test_backend_database.py::test_concurrent_initialize_on_new_database tests/test_client_ui_v2.py
.venv/bin/python scripts/benchmark-v2.py --samples 7
xvfb-run -a -s "-screen 0 1600x900x24" .venv/bin/python scripts/benchmark-ui.py
```

Uma execução preliminar teve 226 aprovados em 58,99 s. Como a correção dos temporizadores foi feita durante esse ensaio, ele fica fora das três execuções finais. O recorte de dez casos passou em dez processos independentes antes da correção de temporizadores e em mais dez depois dela. Na série final, os tempos foram 7,03 / 7,58 / 8,16 / 7,45 / 7,91 / 7,01 / 7,02 / 7,62 / 6,86 / 7,01 s. Nenhum aviso nos recortes. As repetições se sobrepuseram a parte das medições e das suítes, com bases e displays separados.

| Execução completa final | Aprovados | Falhas | Ignorados | Avisos | Tempo |
|---|---:|---:|---:|---:|---:|
| 1 | 226 | 0 | 0 | 1 | 63,13 s |
| 2 | 226 | 0 | 0 | 1 | 57,61 s |
| 3 | 226 | 0 | 0 | 1 | 57,22 s |

O aviso em todas as execuções completas foi StarletteDeprecationWarning sobre o uso de httpx pelo TestClient do FastAPI. Não houve aviso de concorrência Tk. Não foram suprimidos avisos nem ampliados timeouts para obter aprovação. A amostra reduz a incerteza sobre intermitência, sem excluir novas corridas.

## Desempenho em loopback HTTPS

Cada célula de latência apresenta mediana / p95 em ms. A coluna anterior reproduz a referência da implementação inicial. As medições sequenciais completaram sem erro. O p95 usa o índice arredondado sobre a amostra ordenada. Com uma única amostra ele coincide com o valor observado.

| Operação | n atual | Anterior | Atual |
|---|---:|---:|---:|
| Inicialização Uvicorn TLS | 3 | 196,92 / 207,61 | 20,86 / 20,89 |
| Primeiro health TLS | 1 | 17,69 / 17,69 | 17,00 / 17,00 |
| Health reutilizando conexão | 7 | 1,62 / 2,12 | 1,63 / 2,31 |
| Login | 7 | 84,35 / 96,94 | 85,93 / 99,98 |
| Sessão | 14 | 2,86 / 3,18 | 3,56 / 4,35 |
| Contas | 14 | 4,27 / 10,63 | 7,16 / 13,57 |
| Auditoria | 14 | 4,52 / 5,66 | 4,45 / 5,83 |
| Logout | 1 | 3,57 / 3,57 | 4,35 / 4,35 |

A inicialização antiga incluía o encerramento da instância anterior em duas medições. O script agora separa as fases. Não se pode atribuir essa diferença a uma aceleração do backend. A listagem de contas ficou mais lenta na amostra com revalidação transacional. A carga concorrente local impede atribuir causalidade isolada.

Cada cliente distinto fez login, consulta de sessão, listagem de contas, consulta de auditoria e logout em sete rodadas sincronizadas. A medição inclui handshake e espera pelo semáforo.

| Clientes | Ciclos | Mediana | p95 | Erros |
|---:|---:|---:|---:|---:|
| 2 | 14 | 134,54 ms | 174,49 ms | 0 |
| 5 | 35 | 226,08 ms | 324,79 ms | 0 |
| 10 | 70 | 350,99 ms | 560,65 ms | 0 |

Pico RSS conjunto de servidor e clientes de 159,7 MiB. Não se observou erro de lock ou saturação nessas rodadas. A saturação forçada do semáforo e a resposta controlada a erro SQLite têm testes separados. No benchmark gráfico sintético, as medianas de três renderizações foram 268,3 ms em CustomTkinter e 67,3 ms em Tk nativo. O teste com transporte bloqueado confirmou processamento de eventos e fechamento antes da liberação da rede. Esses números não medem o painel em uma estação Windows.

## Estado da entrega

A revisão técnica e a homologação manual local foram aprovadas. Em 21/12/2026, o responsável pelo projeto confirmou a aprovação de todos os testes manuais, incluindo autenticação, gerenciamento de usuários, dois clientes simultâneos, revogação de sessões, auditoria e resiliência.

Com o schema v10, a Entrega 1 está concluída no escopo local de desenvolvimento. As três execuções consecutivas aprovaram 226 testes cada. As duas séries de estabilidade somaram 200 casos sem falhas (2 × 10 processos × 10 casos).

Não houve homologação Windows ou na rede corporativa, publicação de versão ou implantação no servidor da empresa. O uso de dados reais permanece proibido. A Entrega 2 aguarda autorização.
