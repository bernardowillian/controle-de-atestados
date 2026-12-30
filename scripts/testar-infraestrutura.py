"""Testes isolados da implantação (Entrega 5): Docker, supervisor, systemd e Caddy.

Usa apenas recursos próprios e descartáveis: projeto compose "e5-infra", portas
18002/18003/18445, armazenamento temporário em tmpfs e dados fictícios. Não toca
em serviços, bancos ou certificados existentes.

    .venv/bin/python scripts/testar-infraestrutura.py --trabalho PASTA_EM_TMPFS
"""
from __future__ import annotations

import argparse
import hashlib
import json
import os
import pty
import secrets
import select
import shutil
import subprocess
import sys
import time
from pathlib import Path

import httpx

RAIZ = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(RAIZ))
from app.services import sstbackup  # noqa: E402

DEPLOY = RAIZ / "deploy"
IMAGEM = "controle-de-atestados:e5-teste"
PORTA = 18002
LOGIN = "admin.teste"
UNIDADE = "e5-infra-teste"
RESULTADOS: list[tuple[str, bool, str]] = []


def rodar(*args, env=None, timeout=240, check=False):
    return subprocess.run(args, cwd=RAIZ, env=env, timeout=timeout, check=check,
                          capture_output=True, text=True)


def registrar(nome, ok, detalhe=""):
    RESULTADOS.append((nome, bool(ok), detalhe))
    print(f"{'OK ' if ok else 'FALHOU'} | {nome} | {detalhe}", flush=True)


def esperar(condicao, limite=90, passo=1.0):
    fim = time.time() + limite
    while time.time() < fim:
        try:
            valor = condicao()
        except Exception:
            valor = None
        if valor:
            return valor
        time.sleep(passo)
    return None


class Ambiente:
    def __init__(self, trabalho: Path):
        self.trabalho = trabalho
        self.armazenamento = trabalho / "armazenamento"
        self.pin = f"{secrets.randbelow(10**6):06d}"
        self.env = dict(os.environ, COMPOSE_PROJECT_NAME="e5-infra", SST_VERSAO="e5-teste",
                        SST_UID=str(os.getuid()), SST_GID=str(os.getgid()),
                        SST_DONO_CHAVES=str(os.getuid()),
                        SST_ARMAZENAMENTO=str(self.armazenamento), SST_PONTO_MONTAGEM="/tmp",
                        SST_PORT=str(PORTA), SST_AMBIENTE="homologacao",
                        SST_SAUDE_INTERVALO="3s", SST_SUPERVISAO_INTERVALO="2",
                        SST_LOG_TAMANHO="20k", SST_LOG_ARQUIVOS="2")

    def compose(self, *args, env=None, **kw):
        return rodar("docker", "compose", "-f", str(DEPLOY / "compose.yaml"), *args,
                     env=env or self.env, **kw)

    def id(self):
        return self.compose("ps", "-a", "-q", "backend").stdout.strip()

    def inspecionar(self, formato):
        return rodar("docker", "inspect", "-f", formato, self.id()).stdout.strip()

    def pronto(self, porta=PORTA):
        return httpx.get(f"http://127.0.0.1:{porta}/api/v1/health/ready", timeout=3).status_code == 200


def entrar(base, pin, **kw):
    cliente = httpx.Client(base_url=base + "/api/v1", timeout=30, trust_env=False, **kw)
    resposta = cliente.post("/auth/login", json={"username": LOGIN, "pin": pin})
    resposta.raise_for_status()
    cliente.headers["Authorization"] = "Bearer " + resposta.json()["token"]
    return cliente


def criar_unidade(cliente, nome):
    return cliente.post("/unidades", json={"nome": nome},
                        headers={"Idempotency-Key": secrets.token_hex(16)})


def nomes_de_unidades(cliente):
    return cliente.get("/unidades").text


def teste_imagem(amb):
    saida = rodar("docker", "run", "--rm", "--entrypoint", "sh", IMAGEM, "-c",
                  "find /opt -name '*.db' -o -name '*.pem' -o -name '*.key' -o -name '*.secret'; "
                  "ls /opt/controle-de-atestados; id -u").stdout.split()
    registrar("imagem sem banco, chaves ou segredos", saida == ["app", "10001"], " ".join(saida))
    carga = rodar("docker", "run", "--rm", "--entrypoint", "python", IMAGEM, "-c",
                  "import sys; import app.backend.server, app.backend.cli, app.backend.backup_admin;"
                  "print([m for m in sys.modules if 'tkinter' in m])")
    registrar("backend carrega sem bibliotecas gráficas", carga.stdout.strip() == "[]",
              (carga.stdout + carga.stderr[-200:]).strip())


def teste_montagem_ausente(amb):
    ausente = amb.trabalho / "nao-montado"
    env = dict(amb.env, SST_ARMAZENAMENTO=str(ausente))
    r = amb.compose("up", "-d", "--no-build", "backend", env=env)
    registrar("montagem ausente: compose recusa e não cria pasta",
              r.returncode != 0 and not ausente.exists(), r.stderr.strip().splitlines()[-1][:120])
    amb.compose("down", env=env)
    env = dict(amb.env, SST_PONTO_MONTAGEM=str(amb.trabalho))
    r = rodar("bash", str(DEPLOY / "verificar-armazenamento.sh"), env=env)
    registrar("verificação recusa ponto não montado", r.returncode == 1, r.stderr.strip()[:120])


def teste_sem_banco(amb):
    for pasta in ("dados", "chaves"):
        (amb.armazenamento / pasta).mkdir(parents=True, exist_ok=True, mode=0o700)
    r = amb.compose("run", "--rm", "--no-deps", "-T", "backend")
    criado = list((amb.armazenamento / "dados").iterdir())
    registrar("inicialização normal não cria banco", r.returncode != 0 and not criado,
              f"saída {r.returncode}, arquivos {len(criado)}")
    shutil.rmtree(amb.armazenamento)


def teste_provisionamento(amb):
    r = rodar("bash", str(DEPLOY / "provisionar.sh"), env=amb.env)
    base = amb.armazenamento / "dados"
    registrar("provisionamento explícito cria banco e marcador",
              r.returncode == 0 and (base / "controle.db").is_file()
              and (base / ".armazenamento").is_file(), (r.stdout + r.stderr).strip()[-150:])
    r = rodar("bash", str(DEPLOY / "provisionar.sh"), env=amb.env)
    registrar("segundo provisionamento é recusado", r.returncode == 1, r.stderr.strip()[:80])
    codigo = ("import os;from app.backend.config import Settings;"
              "from app.backend.user_service import create_first_account;"
              "create_first_account(Settings.from_env(),'Conta Ficticia',"
              f"'{LOGIN}',os.environ['PIN_TESTE'])")
    r = amb.compose("run", "--rm", "--no-deps", "-T", "-e", f"PIN_TESTE={amb.pin}",
                    "--entrypoint", "python", "backend", "-c", codigo)
    registrar("primeira conta fictícia", r.returncode == 0, r.stderr.strip()[-150:])
    privada, publica, _ = sstbackup.generate_key_pair("frase-descartavel-de-teste")
    chave = amb.armazenamento / "chaves" / "chave-backup-publica.pem"
    chave.write_bytes(publica)
    chave.chmod(0o640)
    (amb.trabalho / "privada.pem").write_bytes(privada)


def teste_ciclo(amb):
    r = amb.compose("up", "-d", "--no-build", "backend")
    registrar("subida do serviço pronto", r.returncode == 0 and esperar(amb.pronto),
              r.stderr.strip()[-100:])
    estado = esperar(lambda: amb.inspecionar("{{.State.Health.Status}}") == "healthy")
    registrar("healthcheck do contêiner saudável", estado)
    cfg = json.loads(amb.inspecionar("{{json .HostConfig}}"))
    usuario = amb.inspecionar("{{.Config.User}}")
    registrar("usuário sem privilégio e limites aplicados",
              usuario == f"{os.getuid()}:{os.getgid()}" and not cfg["Privileged"]
              and cfg["ReadonlyRootfs"] and cfg["CapDrop"] == ["ALL"]
              and cfg["Memory"] == 1024**3 and cfg["NanoCpus"] == 2 * 10**9
              and cfg["PidsLimit"] == 200 and cfg["NetworkMode"] == "host"
              and "docker.sock" not in amb.inspecionar("{{json .Mounts}}"),
              f"usuario={usuario} memoria={cfg['Memory']} cpus={cfg['NanoCpus']}")
    escuta = rodar("ss", "-tln").stdout
    linhas = [l.split()[3] for l in escuta.splitlines() if f":{PORTA}" in l]
    registrar("escuta somente em loopback", linhas == [f"127.0.0.1:{PORTA}"], str(linhas))
    base = f"http://127.0.0.1:{PORTA}"
    criado = criar_unidade(entrar(base, amb.pin), "Unidade Persistente")
    registrar("gravação pela API", criado.status_code == 201, criado.text[:80])
    for acao, comando in (("parar e iniciar", (("stop",), ("start",))),
                          ("reiniciar", (("restart",),)),
                          ("recriar o contêiner", (("up", "-d", "--no-build", "--force-recreate"),))):
        for passo in comando:
            amb.compose(*passo, "backend")
        ok = esperar(amb.pronto)
        presente = "PERSISTENTE" in nomes_de_unidades(entrar(base, amb.pin)).upper()
        registrar(f"persistência após {acao}", ok and presente)
    fuso = rodar("docker", "exec", amb.id(), "python", "-c",
                 "from datetime import datetime;print(datetime.now().astimezone().utcoffset())")
    registrar("fuso America/Sao_Paulo no contêiner", fuso.stdout.strip() == "-1 day, 21:00:00",
              fuso.stdout.strip())
    memoria = rodar("docker", "stats", "--no-stream", "--format", "{{.MemUsage}} {{.PIDs}}",
                    amb.id()).stdout.strip()
    registrar("uso em repouso medido", bool(memoria), memoria)


def teste_parada_limpa(amb):
    amb.compose("stop", "backend")
    codigo = amb.inspecionar("{{.State.ExitCode}}")
    logs = amb.compose("logs", "--tail", "20", "backend").stdout
    sobras = [p.name for p in (amb.armazenamento / "dados").glob("controle.db-*")]
    registrar("parada limpa", "backend_encerrado" in logs and not sobras,
              f"código {codigo}, arquivos WAL {sobras}")


def teste_recuperacao(amb):
    amb.compose("up", "-d", "--no-build", "backend")
    esperar(amb.pronto)
    novo = f"{(int(amb.pin) + 111) % 10**6:06d}"
    pid, fd = pty.fork()
    if pid == 0:
        os.chdir(RAIZ)
        os.execvpe("docker", ["docker", "compose", "-f", str(DEPLOY / "compose.yaml"), "exec",
                              "backend", "python", "-m", "app.backend.cli",
                              "recuperar-acesso", "--login", LOGIN], amb.env)
    saida, respostas = "", [("novamente:", LOGIN), ("PIN inicial", novo), ("Confirme", novo)]
    fim = time.time() + 60
    while time.time() < fim:
        if select.select([fd], [], [], 1)[0]:
            try:
                pedaco = os.read(fd, 1024).decode(errors="replace")
            except OSError:
                break
            if not pedaco:
                break
            saida += pedaco
        if respostas and respostas[0][0] in saida:
            time.sleep(0.5)
            os.write(fd, (respostas.pop(0)[1] + "\r").encode())
    _, status = os.waitpid(pid, 0)
    registrar("recuperação de acesso dentro do contêiner",
              os.waitstatus_to_exitcode(status) == 0 and novo not in saida,
              saida.strip().splitlines()[-1][:80])
    resposta = httpx.post(f"http://127.0.0.1:{PORTA}/api/v1/auth/login",
                          json={"username": LOGIN, "pin": novo})
    token = resposta.json().get("token", "")
    troca = httpx.post(f"http://127.0.0.1:{PORTA}/api/v1/auth/change-pin",
                       json={"pin_atual": novo, "novo_pin": amb.pin},
                       headers={"Authorization": "Bearer " + token})
    registrar("PIN provisório exige troca e é substituído",
              resposta.status_code == 200 and troca.status_code == 200,
              f"{resposta.status_code}/{troca.status_code} {troca.text[:80]}")


def _supervisor(amb, **extra):
    return subprocess.Popen(["bash", str(DEPLOY / "supervisor.sh")], cwd=RAIZ,
                            env=dict(amb.env, **extra), stdout=subprocess.PIPE,
                            stderr=subprocess.STDOUT, text=True)


def teste_supervisor(amb):
    def cenario(nome, provocar, restaurar=lambda: None):
        processo = _supervisor(amb)
        saudavel = esperar(lambda: amb.pronto()
                           and amb.inspecionar("{{.State.Health.Status}}") == "healthy")
        provocar()
        try:
            saida, _ = processo.communicate(timeout=90)
        except subprocess.TimeoutExpired:
            processo.terminate()
            saida, _ = processo.communicate(timeout=60)
        restaurar()
        parado = amb.inspecionar("{{.State.Running}}") == "false"
        registrar(nome, saudavel and processo.returncode == 1 and parado,
                  f"saída {processo.returncode}; {saida.strip().splitlines()[-1][:90]}")

    cenario("supervisor: processo morto de forma inesperada",
            lambda: rodar("docker", "kill", amb.id()))
    travar = ("import os,signal\n"
              "for p in filter(str.isdigit, os.listdir('/proc')):\n"
              "    c=open(f'/proc/{p}/cmdline','rb').read()\n"
              "    if b'app.backend.server' in c and b'docker-init' not in c: os.kill(int(p),signal.SIGSTOP)")
    cenario("supervisor: serviço travado (unhealthy)",
            lambda: rodar("docker", "exec", amb.id(), "python", "-c", travar))
    marcador = amb.armazenamento / "dados" / ".armazenamento"
    cenario("supervisor: armazenamento deixa de estar disponível",
            lambda: marcador.rename(marcador.with_suffix(".fora")),
            lambda: marcador.with_suffix(".fora").rename(marcador))
    processo = _supervisor(amb)
    esperar(amb.pronto)
    processo.terminate()
    processo.communicate(timeout=60)
    registrar("supervisor: parada pedida pelo systemd",
              processo.returncode == 0 and amb.inspecionar("{{.State.Running}}") == "false",
              f"saída {processo.returncode}")


def teste_systemd(amb):
    unidade = UNIDADE
    nomes = [k for k in amb.env if k.startswith(("SST_", "COMPOSE_"))]
    r = rodar("systemd-run", "--user", f"--unit={unidade}", "--property=Restart=always",
              "--property=RestartSec=2", f"--working-directory={RAIZ}",
              *[f"--setenv={k}={amb.env[k]}" for k in nomes], str(DEPLOY / "supervisor.sh"),
              env=amb.env)
    if r.returncode:
        registrar("systemd reinicia o serviço", False, r.stderr.strip()[:150])
        return
    try:
        esperar(amb.pronto)
        antes = amb.inspecionar("{{.State.StartedAt}}")
        rodar("docker", "kill", amb.id())
        voltou = esperar(lambda: amb.inspecionar("{{.State.StartedAt}}") != antes
                         and amb.pronto(), limite=120)
        reinicios = rodar("systemctl", "--user", "show", unidade, "-p", "NRestarts").stdout.strip()
        registrar("systemd reinicia o serviço após morte do processo", voltou, reinicios)
    finally:
        rodar("systemctl", "--user", "stop", unidade)
    registrar("systemctl stop encerra o contêiner",
              amb.inspecionar("{{.State.Running}}") == "false")
    # Mudam só o executável (ainda não existe /opt) e a dependência do docker.service:
    # o Docker desta máquina de desenvolvimento tem um ajuste próprio que exige /hd.
    copia = amb.trabalho / "controle-de-atestados.service"
    copia.write_text((DEPLOY / "controle-de-atestados.service").read_text()
                     .replace("/opt/controle-de-atestados/deploy/supervisor.sh", "/bin/true")
                     .replace("WorkingDirectory=/opt/controle-de-atestados", "WorkingDirectory=/tmp")
                     .replace("Requires=docker.service\n", "")
                     .replace("After=docker.service ", "After="))
    r = rodar("systemd-analyze", "verify", str(copia))
    meus = [l for l in r.stderr.splitlines() if "controle-de-atestados" in l]
    registrar("systemd-analyze verify da unidade", not meus, "; ".join(meus)[:200])


def teste_permissao(amb):
    dados = amb.armazenamento / "dados"
    dados.chmod(0o000)
    try:
        amb.compose("up", "-d", "--no-build", "--force-recreate", "backend")
        parou = esperar(lambda: amb.inspecionar("{{.State.Running}}") == "false", limite=30)
        registrar("pasta sem permissão: serviço não sobe", parou,
                  amb.compose("logs", "--tail", "3", "backend").stdout.strip()[-120:])
        r = rodar("bash", str(DEPLOY / "verificar-armazenamento.sh"), env=amb.env)
        registrar("pasta sem permissão: verificação recusa", r.returncode == 1,
                  r.stderr.strip()[:100])
    finally:
        dados.chmod(0o700)


def teste_logs(amb):
    amb.compose("up", "-d", "--no-build", "--force-recreate", "backend")
    esperar(amb.pronto)
    marcador = amb.armazenamento / "dados" / ".armazenamento"
    fora = marcador.with_suffix(".fora")
    marcador.rename(fora)
    try:
        with httpx.Client(base_url=f"http://127.0.0.1:{PORTA}") as cliente:
            for _ in range(600):
                cliente.get("/api/v1/health/ready")
    finally:
        fora.rename(marcador)
    tamanho = len(amb.compose("logs", "--no-log-prefix", "backend").stdout.encode())
    opcoes = amb.inspecionar("{{json .HostConfig.LogConfig}}")
    registrar("rotação limita os logs do serviço", 0 < tamanho <= 2 * 20 * 1024 * 1.2,
              f"{tamanho} bytes retidos após 600 avisos; {opcoes}")
    logs = amb.compose("logs", "backend").stdout
    registrar("logs sem PIN nem token", amb.pin not in logs and "Bearer" not in logs)


def teste_disco_cheio(amb):
    porta = 18003
    nome = "e5-infra-disco"
    env = ["-e", f"SST_PORT={porta}", "-e", "SST_DATABASE_PATH=/dados/controle.db",
           "-e", "SST_REQUIRE_EXISTING_DATABASE=1", "-e", f"PIN_TESTE={amb.pin}"]
    codigo = ("import os;from app.backend.config import Settings;"
              "from app.backend.user_service import create_first_account;"
              f"create_first_account(Settings.from_env(),'Conta Ficticia','{LOGIN}',"
              "os.environ['PIN_TESTE'])")
    rodar("docker", "run", "-d", "--name", nome, "--network", "host",
          "--tmpfs", "/dados:size=300m,mode=1777", *env, "--entrypoint", "sh", IMAGEM, "-c",
          "python -m app.backend.cli provisionar && python -c \"$0\" && "
          "exec python -m app.backend.server", codigo, check=True)
    try:
        esperar(lambda: amb.pronto(porta))
        base = f"http://127.0.0.1:{porta}"
        if True:
            cliente = entrar(base, amb.pin)
            criar_unidade(cliente, "Antes Do Disco Cheio")
            rodar("docker", "exec", nome, "sh", "-c", "dd if=/dev/zero of=/dados/lastro bs=1M count=100")
            r = httpx.get(base + "/api/v1/health/ready")
            registrar("pouco espaço: prontidão indica indisponível", r.status_code == 503, r.text)
            rodar("docker", "exec", nome, "sh", "-c", "dd if=/dev/zero of=/dados/resto bs=4k")
            r = criar_unidade(cliente, "Com Disco Cheio")
            vivo = httpx.get(base + "/api/v1/health").status_code == 200
            registrar("disco cheio: gravação falha sem derrubar nem vazar detalhe",
                      r.status_code >= 500 and vivo and "sqlite" not in r.text.lower(),
                      f"{r.status_code} {r.text[:100]}")
            rodar("docker", "exec", nome, "rm", "/dados/lastro", "/dados/resto")
            depois = criar_unidade(cliente, "Depois Do Disco Cheio")
            texto = nomes_de_unidades(cliente).upper()
            integro = rodar("docker", "exec", nome, "python", "-c",
                            "import sqlite3;print(sqlite3.connect('/dados/controle.db')"
                            ".execute('PRAGMA integrity_check').fetchone()[0])").stdout.strip()
            registrar("espaço liberado: serviço retoma e banco íntegro",
                      depois.status_code == 201 and "ANTES DO DISCO" in texto
                      and "COM DISCO CHEIO" not in texto and integro == "ok", integro)
    finally:
        rodar("docker", "rm", "-f", nome)


def teste_caddy(amb):
    nome = "e5-infra-caddy"
    pasta = amb.trabalho / "caddy"
    for sub in ("data", "config"):
        (pasta / sub).mkdir(parents=True, exist_ok=True)
    bloco = (DEPLOY / "Caddyfile.trecho").read_text()
    bloco = bloco.replace("10.1.10.6:8445", "127.0.0.2:18445").replace("bind 10.1.10.6", "bind 127.0.0.2")
    bloco = bloco.replace("127.0.0.1:8002", f"127.0.0.1:{PORTA}")
    # Opções globais só deste Caddy descartável (não fazem parte do trecho).
    globais = "{\n\tadmin off\n\tauto_https disable_redirects\n\tskip_install_trust\n}\n"
    (pasta / "Caddyfile").write_text(globais + bloco)
    montagens = ["--user", f"{os.getuid()}:{os.getgid()}", "--network", "host",
                 "-v", f"{pasta / 'Caddyfile'}:/etc/caddy/Caddyfile:ro",
                 "-v", f"{pasta / 'data'}:/data", "-v", f"{pasta / 'config'}:/config"]
    def subir(rede):
        rodar("docker", "rm", "-f", nome)
        variavel = ["-e", f"SST_REDE_INTERNA={rede}"] if rede else []
        rodar("docker", "run", "-d", "--name", nome, *variavel, *montagens,
              "caddy:2-alpine", check=True)

    base = "https://127.0.0.2:18445"
    raiz = pasta / "data" / "caddy" / "pki" / "authorities" / "local" / "root.crt"
    try:
        amb.compose("up", "-d", "--no-build", "--force-recreate", "backend")
        esperar(amb.pronto)
        subir("127.0.0.0/8")
        contexto = esperar(lambda: raiz.is_file() and __import__("ssl").create_default_context(cafile=str(raiz)))
        ok = esperar(lambda: httpx.get(base + "/api/v1/health", verify=contexto, trust_env=False).status_code == 200,
                     limite=40)
        registrar("HTTPS pelo Caddy validado com a CA (acesso por IP)", ok,
                  "" if ok else rodar("docker", "logs", "--tail", "5", nome).stderr[-300:])
        for rotulo, kw, url in (("sem a CA", {}, base),
                                ("com nome que não está no certificado", {"verify": contexto},
                                 "https://localhost.localdomain:18445")):
            try:
                if "nome" in rotulo:
                    import socket, ssl
                    with socket.create_connection(("127.0.0.2", 18445), 5) as s:
                        contexto.wrap_socket(s, server_hostname="outro.invalid")
                else:
                    httpx.get(url + "/api/v1/health", trust_env=False, **kw)
                registrar(f"TLS recusado {rotulo}", False, "conexão aceita")
            except Exception as exc:
                registrar(f"TLS recusado {rotulo}", True, type(exc).__name__)
        if True:
            cliente = entrar(base, amb.pin, verify=contexto)
            pedido = cliente.post("/backups", headers={"Idempotency-Key": secrets.token_hex(16)})
            operacao = pedido.json().get("operacao")
            status = esperar(lambda: (s := cliente.get(f"/backups/{operacao}").json())["estado"] == "gerado" and s)
            conteudo = cliente.get(f"/backups/{operacao}/conteudo")
            registrar("backup completo gerado e baixado através do Caddy",
                      bool(status) and hashlib.sha256(conteudo.content).hexdigest() == status["sha256"],
                      f"{len(conteudo.content)} bytes")
            grande = cliente.post("/atestados/1/anexos", content=b"x" * (12 * 1024 * 1024))
            registrar("corpo acima do limite recusado", grande.status_code == 413,
                      str(grande.status_code))
        with httpx.Client(base_url=base + "/api/v1", verify=contexto, trust_env=False) as cliente:
            codigos = [cliente.post("/auth/login", json={"username": "conta.inexistente", "pin": "000000"},
                                    headers={"X-Forwarded-For": f"203.0.113.{n}"}).status_code
                       for n in range(8)]
        registrar("endereço forjado pelo cliente não escapa do bloqueio", 429 in codigos, str(codigos))
        subir(None)
        codigo = esperar(lambda: httpx.get(base + "/api/v1/health", verify=contexto, trust_env=False).status_code,
                         limite=40)
        registrar("sem a rede interna definida, toda origem é recusada", codigo == 403, str(codigo))
        subir("192.0.2.0/24")
        codigo = esperar(lambda: httpx.get(base + "/api/v1/health", verify=contexto, trust_env=False).status_code,
                         limite=40)
        registrar("origem fora da rede recebe 403", codigo == 403, str(codigo))
        subir("127.0.0.0/8")
        amb.compose("stop", "backend")
        codigo = esperar(lambda: httpx.get(base + "/api/v1/health", verify=contexto, trust_env=False).status_code,
                         limite=40)
        registrar("backend indisponível: Caddy responde 502", codigo == 502, str(codigo))
    finally:
        rodar("docker", "rm", "-f", nome)


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    parser.add_argument("--trabalho", required=True, help="Pasta vazia e descartável em /tmp.")
    parser.add_argument("--resultado", help="Arquivo JSON com os resultados.")
    args = parser.parse_args()
    trabalho = Path(args.trabalho).resolve()
    if not str(trabalho).startswith("/tmp/") or (trabalho.exists() and any(trabalho.iterdir())):
        parser.error("use uma pasta vazia dentro de /tmp")
    trabalho.mkdir(parents=True, exist_ok=True, mode=0o700)
    amb = Ambiente(trabalho)
    # Uma execução interrompida pode deixar a unidade temporária reiniciando o serviço.
    encerrar = (("systemctl", "--user", "stop", UNIDADE), ("systemctl", "--user", "reset-failed", UNIDADE))
    for comando in encerrar:
        rodar(*comando)
    try:
        for teste in (teste_imagem, teste_montagem_ausente, teste_sem_banco, teste_provisionamento,
                      teste_ciclo, teste_parada_limpa, teste_recuperacao, teste_supervisor,
                      teste_systemd, teste_permissao, teste_logs, teste_disco_cheio, teste_caddy):
            try:
                teste(amb)
            except Exception as exc:
                registrar(teste.__name__, False, f"{type(exc).__name__}: {exc}"[:200])
            if teste is teste_provisionamento and not all(ok for _, ok, _ in RESULTADOS[-3:]):
                registrar("sequência interrompida", False, "sem provisionamento não há o que testar")
                break
    finally:
        for comando in encerrar:
            rodar(*comando)
        amb.compose("down", "--timeout", "10")
    falhas = sum(1 for _, ok, _ in RESULTADOS if not ok)
    print(f"\n{len(RESULTADOS)} verificações, {falhas} falha(s)")
    if args.resultado:
        Path(args.resultado).write_text(json.dumps(RESULTADOS, ensure_ascii=False, indent=1))
    return 1 if falhas else 0


if __name__ == "__main__":
    raise SystemExit(main())
