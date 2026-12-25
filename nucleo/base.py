"""Caminhos e utilidades comuns."""
import json, os, re, subprocess, time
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


def hypit(*args, timeout=300):
    exe = RAIZ / "node_modules/.bin/hypit"
    if not exe.exists():
        raise RuntimeError("hypit não instalado; rode npm install na pasta radar")
    r = subprocess.run([str(exe), *map(str, args)], cwd=RAIZ, capture_output=True, text=True, timeout=timeout)
    if r.returncode:
        raise RuntimeError(f"hypit {' '.join(map(str, args[:2]))}: {(r.stderr or r.stdout).strip()[-500:]}")
    return r.stdout
