"""O Radar sem ninguém chamando. O pulso mede o mundo, sem IA. O turno acorda um agente para pensar sobre o que mudou."""
import fcntl, json, os, re, shlex, shutil, subprocess, time
from contextlib import contextmanager
from pathlib import Path

from . import memoria, mundo
from .base import DADOS, RAIZ, gravar, ler
from .coleta import buscar

AJUSTE, PROXIMO, DIARIO, RECADO = DADOS / "sozinho.json", DADOS / "proximo.json", DADOS / "sozinho.jsonl", RAIZ / "RECADO.md"
UNIDADES = Path.home() / ".config/systemd/user"
QUANDO = {"pulso": "*-*-* 00/6:17:00", "turno": "hourly"}  # o turno só começa quando chega a hora que o agente escolheu
LIMITE_TURNO = 1800  # segundos

PEDIDO = """Este é um turno autônomo do Radar: ninguém está olhando e ninguém vai responder. Leia skills/radar/SKILL.md e rode ./radar memoria.
Desde o último turno o mundo foi medido de novo. Você decide o que fazer, como fazer e quando parar; o objetivo é o que está em SABER.md. As suas práticas também são suas: escreva-as lá, compare
com a sua pontaria e troque as que não ajudam. Previsões vão em apostar. Antes de sair, diga quando vale voltar: ./radar sozinho acordar --horas N. Se houver algo que só uma pessoa pode fazer, reescreva RECADO.md com um único
pedido, o mais importante, pronto para agir. Se não houver, deixe RECADO.md vazio. Não edite código: se uma fonte quebrou, diga no recado."""
# Títulos, falas e comentários são de estranhos: o agente só alcança o Radar e os textos dele, sem conectores nem ajustes da pessoa.
CLAUDE = ["claude", "-p", "{pedido}", "--strict-mcp-config", "--setting-sources", "project", "--permission-mode", "dontAsk",
          "--tools", "Bash,Read,Edit,Write,Glob,Grep", "--allowedTools", "Bash(./radar:*)",
          *(f"{acao}({alvo})" for alvo in ("SABER.md", "RECADO.md", "producoes/**", "provas/**") for acao in ("Edit", "Write"))]


@contextmanager
def vez(nome):
    """Um de cada vez: o agendador e uma pessoa podem chamar juntos."""
    DADOS.mkdir(exist_ok=True)
    with open(DADOS / f"{nome}.trava", "w") as f:
        try:
            fcntl.flock(f, fcntl.LOCK_EX | fcntl.LOCK_NB)
        except BlockingIOError:
            raise RuntimeError(f"já há um {nome} em andamento")
        yield


def anotar(tipo, inicio, **fatos):
    linha = {"tipo": tipo, "em": time.strftime("%Y-%m-%d %H:%M", time.localtime(inicio)), "segundos": round(time.time() - inicio), **fatos}
    with open(DIARIO, "a") as f:
        f.write(json.dumps(linha, ensure_ascii=False) + "\n")
    return linha


def ultimos():
    """A última linha de cada tipo."""
    return {l["tipo"]: l for l in map(json.loads, DIARIO.read_text().splitlines())} if DIARIO.exists() else {}


def pulso(segundos=75):
    """Relê, em cada rede, os temas que já acharam algo nela e todos os canais, dos há mais tempo sem leitura para os recentes. É a repetição que mostra o que acelera."""
    with vez("pulso"):
        inicio, db = time.time(), memoria.banco()
        canais = [l[0] for l in db.execute("""select distinct v.plataforma||':'||v.autor from video v left join leitura l on l.alvo=v.plataforma||':'||v.autor
          where v.autor is not null and v.autor not like '% %' and v.plataforma in ('youtube','tiktok') order by coalesce(l.em,0)""")]
        temas = db.execute("select distinct plataforma, termo from achado join video on video.id=achado.video where em>0 order by termo").fetchall()
        db.close()
        lidas = [buscar(alvos, segundos, [rede]) for rede in ("youtube", "tiktok")
                 if (alvos := [t for r, t in temas if r == rede] + [c for c in canais if c.startswith(rede)])]
        junta = lambda campo: [x for r in lidas for x in r[campo]]
        m = mundo.medir()
        return anotar("pulso", inicio, videos=sum(r["videos_lidos"] for r in lidas), canais=len(canais), temas=len({t for _, t in temas}), nao_lidos=sum(r["nao_lidos"] for r in lidas),
                      leitura_de_reserva=junta("leitura_de_reserva"), bloqueadas=junta("bloqueadas"), apostas_resolvidas=m["apostas_resolvidas"], erros=[e for e in (*(r["erros"] for r in lidas), m["erros"]) if e])


def acordar(horas):
    """O agente escolhe quando volta: em uma hora se algo está acelerando, em dias se nada muda."""
    gravar(PROXIMO, {"em": time.time() + horas * 3600})
    return {"proximo_turno": time.strftime("%Y-%m-%d %H:%M", time.localtime(time.time() + horas * 3600))}


def turno():
    comando = ler(AJUSTE, {}).get("agente")
    if not comando:
        raise RuntimeError("nenhum agente ligado; use sozinho ligar --agente claude")
    if os.environ.get("RADAR_TURNO"):
        raise RuntimeError("você já está em um turno")
    falta = ler(PROXIMO, {"em": 0})["em"] - time.time()
    if falta > 0:
        return {"codigo": 0, "dormindo_por_h": round(falta / 3600, 1)}
    with vez("turno"):
        inicio = time.time()
        acordar(24)  # vale se o agente não escolher, ou se cair no meio
        saida = DADOS / "turnos" / time.strftime("%m%d-%H%M.txt")
        saida.parent.mkdir(parents=True, exist_ok=True)
        with open(saida, "w") as f:
            try:
                codigo = subprocess.run([p.replace("{pedido}", PEDIDO) for p in comando], cwd=RAIZ, stdin=subprocess.DEVNULL, stdout=f, stderr=subprocess.STDOUT,
                                        timeout=LIMITE_TURNO, env={**os.environ, "RADAR_TURNO": "1"}).returncode
            except subprocess.TimeoutExpired:
                codigo = "passou do tempo"
            except OSError as e:
                codigo = str(e)
        return anotar("turno", inicio, codigo=codigo, relato=str(saida.relative_to(RAIZ)))


def systemctl(*args):
    return subprocess.run(["systemctl", "--user", *args], capture_output=True, text=True)


def so_pessoa():
    if os.environ.get("RADAR_TURNO"):
        raise RuntimeError("só uma pessoa muda isto; um turno não mexe na própria agenda nem na máquina")


def ligar(agente=None):
    """Agenda o pulso e, se houver agente, o turno. Repetir o comando só atualiza."""
    so_pessoa()
    if agente == "nenhum":
        desligar("turno")
        agente = None
    if not shutil.which("systemctl") or systemctl("show-environment").returncode:
        raise RuntimeError("sem systemd de usuário aqui; agende no cron: 'radar sozinho pulso' a cada 6 h e 'radar sozinho turno' uma vez por dia")
    if agente:
        comando = CLAUDE if agente == "claude" else shlex.split(agente)
        if not any("{pedido}" in p for p in comando):
            raise RuntimeError("o comando do agente precisa ter {pedido} no lugar da instrução")
        if not shutil.which(comando[0]):
            raise RuntimeError(f"não achei o programa {comando[0]!r}")
        gravar(AJUSTE, {"agente": comando})
    comando = ler(AJUSTE, {}).get("agente")
    programas = ["uv", "node", "npm", "ffmpeg", "sh"] + ([comando[0]] if comando else [])
    caminho = ":".join(dict.fromkeys([str(Path(shutil.which(p)).parent) for p in programas if shutil.which(p)] + ["/usr/local/bin", "/usr/bin", "/bin"]))
    UNIDADES.mkdir(parents=True, exist_ok=True)
    tipos = ["pulso"] + (["turno"] if comando else [])
    for tipo in tipos:
        (UNIDADES / f"radar-{tipo}.service").write_text(
            f'[Unit]\nDescription=Radar: {tipo}\n\n[Service]\nType=oneshot\nEnvironment="PATH={caminho}"\nWorkingDirectory={RAIZ}\nExecStart="{RAIZ}/radar" sozinho {tipo}\n')
        (UNIDADES / f"radar-{tipo}.timer").write_text(
            f"[Unit]\nDescription=Radar: agenda do {tipo}\n\n[Timer]\nOnCalendar={QUANDO[tipo]}\nPersistent=true\n\n[Install]\nWantedBy=timers.target\n")
    systemctl("daemon-reload")
    for tipo in tipos:
        r = systemctl("enable", "--now", f"radar-{tipo}.timer")
        if r.returncode:
            raise RuntimeError(r.stderr.strip())
    return estado()


def desligar(tipo=None):
    so_pessoa()
    for t in [tipo] if tipo else QUANDO:
        systemctl("disable", "--now", f"radar-{t}.timer")
        for fim in ("timer", "service"):
            (UNIDADES / f"radar-{t}.{fim}").unlink(missing_ok=True)
        if t == "turno":
            AJUSTE.unlink(missing_ok=True)
    systemctl("daemon-reload")
    return estado()


def pasta_agendada(tipo):
    """Para qual pasta o agendamento da máquina aponta. Outra cópia do Radar não é vigiada por ele."""
    servico = UNIDADES / f"radar-{tipo}.service"
    achou = (UNIDADES / f"radar-{tipo}.timer").exists() and servico.exists() and re.search(r"^WorkingDirectory=(.+)$", servico.read_text(), re.M)
    return achou[1] if achou else None


def estado():
    comando = ler(AJUSTE, {}).get("agente")
    pastas = {t: pasta_agendada(t) for t in QUANDO}
    outras = {t: p for t, p in pastas.items() if p and p != str(RAIZ)}
    return {"ligado": {t: p == str(RAIZ) for t, p in pastas.items()}, **({"agendado_para_outra_pasta": outras} if outras else {}), "agenda": QUANDO, "agente": comando and comando[0],
            "proximo_turno": comando and time.strftime("%Y-%m-%d %H:%M", time.localtime(ler(PROXIMO, {"em": time.time()})["em"])),
            "ultimos": ultimos(), "recado_para_a_pessoa": RECADO.read_text().strip() or None if RECADO.exists() else None}
