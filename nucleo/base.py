"""Caminhos e utilidades comuns."""
import json, os
from pathlib import Path

RAIZ = Path(__file__).resolve().parent.parent
DADOS, REFS, PRODUCOES = RAIZ / "dados", RAIZ / "referencias", RAIZ / "producoes"
EXPERIMENTOS, APOSTAS, POSTS, SABER = RAIZ / "experimentos", RAIZ / "apostas", RAIZ / "posts.json", RAIZ / "SABER.md"
DIA = 86400
MAX_CURTO = 180  # segundos


def gravar(caminho, dado):
    """Grava em arquivo temporário e renomeia, para nunca deixar JSON pela metade."""
    caminho.parent.mkdir(parents=True, exist_ok=True)
    tmp = caminho.with_suffix(caminho.suffix + ".tmp")
    tmp.write_text(json.dumps(dado, ensure_ascii=False, indent=2) + "\n")
    os.replace(tmp, caminho)


def ler(caminho, padrao):
    return json.loads(caminho.read_text()) if caminho.exists() else padrao


def hypit(*args, timeout=300):
    import subprocess
    exe = RAIZ / "node_modules/.bin/hypit"
    if not exe.exists():
        raise RuntimeError("hypit não instalado; rode npm install na pasta radar")
    r = subprocess.run([str(exe), *map(str, args)], cwd=RAIZ, capture_output=True, text=True, timeout=timeout)
    if r.returncode:
        raise RuntimeError(f"hypit {' '.join(map(str, args[:2]))}: {(r.stderr or r.stdout).strip()[-500:]}")
    return r.stdout
