"""Caminhos e utilidades comuns."""
import fcntl, json, os, re, subprocess, sys, time
from contextlib import contextmanager
from pathlib import Path

RAIZ = Path(__file__).resolve().parent.parent
DADOS, REFS, PRODUCOES = RAIZ / "dados", RAIZ / "referencias", RAIZ / "producoes"
EXPERIMENTOS, APOSTAS, POSTS, SABER = RAIZ / "experimentos", RAIZ / "apostas", RAIZ / "posts.json", RAIZ / "SABER.md"
PROVAS = RAIZ / "provas"
DIA = 86400
MAX_CURTO = 180  # segundos
# O que pode dar errado com um item (rede, arquivo, programa de fora, dado estranho) sem ser motivo para perder os outros.
FALHAS = (RuntimeError, OSError, LookupError, ValueError, subprocess.SubprocessError)


def gravar(caminho, dado):
    gravar_bytes(caminho, (json.dumps(dado, ensure_ascii=False, indent=2) + "\n").encode())


def gravar_bytes(caminho, dados):
    """Grava em arquivo temporário e renomeia, para nunca deixar um arquivo pela metade."""
    caminho.parent.mkdir(parents=True, exist_ok=True)
    tmp = caminho.with_suffix(caminho.suffix + ".tmp")
    tmp.write_bytes(dados)
    os.replace(tmp, caminho)


def batizar(pasta, texto):
    """Nome com hora e assunto que ainda não existe na pasta: duas chamadas no mesmo segundo não se apagam."""
    nome = base = time.strftime("%m%d-%H%M%S-") + re.sub(r"\W+", "-", texto.lower())[:50].strip("-")
    n = 1
    while (pasta / f"{nome}.json").exists():
        n += 1
        nome = f"{base}-{n}"
    return nome


def ler(caminho, padrao):
    return json.loads(caminho.read_text()) if caminho.exists() else padrao


@contextmanager
def travado(nome):
    """Quem chegar depois espera: vários vídeos ao mesmo tempo instalam uma vez só."""
    DADOS.mkdir(parents=True, exist_ok=True)
    with open(DADOS / f"{nome}.trava", "w") as f:
        fcntl.flock(f, fcntl.LOCK_EX)
        yield


def instalar_hypit():
    """Só os comandos de vídeo precisam dele. A marca só existe se os dois passos terminaram; atualizar o package-lock refaz."""
    pronto = RAIZ / "node_modules/.radar-pronto"
    atual = lambda: pronto.exists() and pronto.stat().st_mtime >= (RAIZ / "package-lock.json").stat().st_mtime
    if atual():
        return
    with travado("hypit"):
        if atual():
            return
        print("instalando o hypit, só na primeira vez", file=sys.stderr, flush=True)
        for passo in (["npm", "ci", "--no-audit", "--no-fund", "--loglevel=error"],
                      ["node_modules/.bin/hypit", "programs", "prepare", "--runtime", "./hypit.runtime.json", "--endpoint", "html.local"]):
            r = subprocess.run(passo, cwd=RAIZ, capture_output=True, text=True, timeout=900)
            if r.returncode:
                raise RuntimeError(f"instalação do hypit: {(r.stderr or r.stdout).strip()[-500:]}")
        pronto.touch()


def fim_dos_quadros(duracao):
    """Até onde pedir quadros ao hypit: o último começa antes do fim do arquivo, e pedir além dele falha."""
    return round(max(0, duracao - 0.1), 3)


def hypit(*args, timeout=300):
    instalar_hypit()
    exe = RAIZ / "node_modules/.bin/hypit"
    r = subprocess.run([str(exe), *map(str, args)], cwd=RAIZ, capture_output=True, text=True, timeout=timeout)
    if r.returncode:
        raise RuntimeError(f"hypit {' '.join(map(str, args[:2]))}: {(r.stderr or r.stdout).strip()[-500:]}")
    return r.stdout
