"""O exame de um previsor escrito pelo agente. O método é todo dele; a separação dos canais, o sigilo das respostas e a conta são daqui.

O arquivo provas/<nome>.py define prever(treino, alvos) -> uma nota por alvo, maior para quem deve ir melhor. Se a consulta traz a coluna quando,
treino é só o que veio antes de todos os alvos; se não traz, treino não tem nenhum vídeo dos canais de alvos. preparar(), se existir, roda antes com internet e sem nenhum dado, para baixar o que precisar em $CACHE."""
import hashlib, json, os, random, shutil, subprocess, tempfile, time
from collections import defaultdict
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path

from . import memoria
from .base import DADOS, PROVAS, gravar, ler
from .folha import CAPAS, baixar_capa

PARTES = 5
CORRE = """import importlib.util, json, sys
s = importlib.util.spec_from_file_location("previsor", "/caixa/previsor.py"); m = importlib.util.module_from_spec(s); s.loader.exec_module(m)
if sys.argv[1] == "preparar":
    getattr(m, "preparar", lambda: None)()
else:
    d = json.load(open("/caixa/dados.json")); json.dump([float(x) for x in m.prever(d["treino"], d["alvos"])], open("/caixa/saida/notas.json", "w"))
"""


def ambiente(pacotes):
    """Um Python separado por conjunto de pacotes. Só pacotes prontos: instalar não pode executar código."""
    pasta = DADOS / "provas" / ("py-" + hashlib.sha1(" ".join(sorted(pacotes)).encode()).hexdigest()[:8])
    python = pasta / "bin/python"
    if not (pasta / "pronto").exists():
        for passo in (["uv", "venv", "-q", "--clear", "--python", "3.12", str(pasta)],
                      ["uv", "pip", "install", "-q", "--only-binary", ":all:", "--python", str(python), *pacotes] if pacotes else None):
            if passo and (r := subprocess.run(passo, capture_output=True, text=True, timeout=600)).returncode:
                raise RuntimeError(r.stderr.strip()[-400:])
        (pasta / "pronto").touch()
    return pasta


def na_caixa(py, caixa, cache, acao, segundos):
    """Sem os arquivos da pessoa. Com dados, também sem internet."""
    if not shutil.which("bwrap"):
        raise RuntimeError("falta o bubblewrap, que isola o código do previsor (Debian e Ubuntu: apt install bubblewrap)")
    interprete = py / "bin/python"
    pythons = {str(Path(p).parent.parent) for p in (os.path.realpath(interprete), os.path.join(interprete.parent, os.readlink(interprete)) if interprete.is_symlink() else interprete)} - {"/", "/usr"}
    monta = [x for p in ("/usr", "/lib", "/lib64", "/bin", "/etc/ssl", "/etc/nsswitch.conf", "/etc/hosts") if os.path.exists(p) for x in ("--ro-bind", p, p)]
    monta += [x for p in sorted(pythons | {str(py)}) for x in ("--ro-bind", p, p)]
    if acao == "preparar":
        monta += ["--share-net", "--ro-bind", os.path.realpath("/etc/resolv.conf"), "/etc/resolv.conf"]
    else:
        CAPAS.mkdir(parents=True, exist_ok=True)
        monta += ["--ro-bind", str(CAPAS), "/capas", "--ro-bind", str(caixa / "dados.json"), "/caixa/dados.json"]
    r = subprocess.run(["bwrap", "--unshare-all", "--die-with-parent", "--new-session", "--clearenv", "--proc", "/proc", "--dev", "/dev", "--tmpfs", "/tmp", *monta,
                        "--ro-bind", str(caixa / "previsor.py"), "/caixa/previsor.py",
                        "--ro-bind", str(caixa / "corre.py"), "/caixa/corre.py", "--bind", str(caixa / "saida"), "/caixa/saida", "--bind", str(cache), "/cache",
                        "--setenv", "HOME", "/cache", "--setenv", "CACHE", "/cache", "--setenv", "PATH", "/usr/bin:/bin", "--chdir", "/cache",
                        str(py / "bin/python"), "/caixa/corre.py", acao], capture_output=True, text=True, timeout=segundos)
    if r.returncode:
        raise RuntimeError(f"o previsor falhou em {acao}: {r.stderr.strip()[-900:]}")


def partes(linhas):
    """Pares (treino, alvos), em índices. Com quando, blocos seguidos no tempo, e o primeiro só treina. Sem quando, por canal."""
    if "quando" in linhas[0]:
        ordem = sorted((i for i, l in enumerate(linhas) if l["quando"] is not None), key=lambda i: linhas[i]["quando"])
        cortes = [len(ordem) * p // (PARTES + 1) for p in range(1, PARTES + 2)]
        for a, b in zip(cortes, cortes[1:]):
            if a < b:
                yield [i for i in ordem[:a] if linhas[i]["quando"] < linhas[ordem[a]]["quando"]], ordem[a:b]
        return
    parte = [int(hashlib.sha1(l["canal"].encode()).hexdigest(), 16) % PARTES for l in linhas]
    for p in range(PARTES):
        if p in parte:
            yield [i for i, x in enumerate(parte) if x != p], [i for i, x in enumerate(parte) if x == p]


def acerto(linhas, notas):
    """De cada dois vídeos do mesmo canal com alvos diferentes, em quantos a nota maior foi para o certo. Cada canal pesa igual."""
    canais, porcanal, pares = defaultdict(list), [], 0
    for l, n in zip(linhas, notas):
        canais[l["canal"]].append((l["alvo"], n))
    for v in canais.values():
        certos = [1.0 if (a > b) == (m > n) and m != n else 0.5 if m == n else 0.0 for i, (a, m) in enumerate(v) for b, n in v[:i] if a != b]
        if certos:
            porcanal.append(sum(certos) / len(certos))
            pares += len(certos)
    if not porcanal:
        raise RuntimeError("nenhum canal tem dois vídeos com alvos diferentes; reveja a consulta")
    sorteio = random.Random(0)
    medias = sorted(sum(sorteio.choices(porcanal, k=len(porcanal))) / len(porcanal) for _ in range(2000))
    return {"acerto": round(sum(porcanal) / len(porcanal), 3), "acaso": 0.5, "faixa_95": [round(medias[49], 3), round(medias[1949], 3)], "canais": len(porcanal), "pares": pares}


def provar(nome, sql=None, pacotes=(), capas=False, segundos=300):
    arquivo, registro = PROVAS / f"{nome}.py", PROVAS / f"{nome}.json"
    if not arquivo.is_file() or arquivo.parent != PROVAS:
        raise RuntimeError(f"escreva antes provas/{nome}.py com a função prever(treino, alvos)")
    antes = ler(registro, {"tentativas": []})
    sql = sql or antes.get("sql")
    if not sql:
        raise RuntimeError("falta --consulta: SQL com id, alvo e as colunas que o previsor pode ver")
    pacotes, capas = list(pacotes) or antes.get("pacotes", []), capas or antes.get("capas", False)
    mem = memoria.aberta()
    cur = mem.execute(sql)
    linhas = [dict(zip([c[0] for c in cur.description], l)) for l in cur]
    if not linhas or not {"id", "alvo"} <= linhas[0].keys():
        raise RuntimeError("a consulta precisa devolver linhas com id e alvo")
    fatos = {l[0]: l[1:] for l in mem.execute("select id, rede||':'||canal, url from videos")}
    linhas = [{**l, "canal": fatos[l["id"]][0]} for l in linhas if l["alvo"] is not None and l["id"] in fatos]
    if capas:
        guardadas = dict(memoria.banco().execute("select id, capa from video"))
        with ThreadPoolExecutor(12) as ex:
            achadas = list(ex.map(lambda l: baixar_capa(l["id"], guardadas.get(l["id"]), fatos[l["id"]][1]), linhas))
        linhas = [{**l, "capa": f"/capas/{c.name}"} for l, c in zip(linhas, achadas) if c]
    py, cache, inicio, notas = ambiente(pacotes), DADOS / "provas" / f"cache-{nome}", time.time(), {}
    cache.mkdir(parents=True, exist_ok=True)
    with tempfile.TemporaryDirectory() as t:
        caixa = Path(t)
        (caixa / "saida").mkdir()
        shutil.copy(arquivo, caixa / "previsor.py")
        (caixa / "corre.py").write_text(CORRE)
        na_caixa(py, caixa, cache, "preparar", segundos)
        for treino, alvos in partes(linhas):
            (caixa / "dados.json").write_text(json.dumps({"treino": [linhas[i] for i in treino],
                                                         "alvos": [{c: v for c, v in linhas[i].items() if c != "alvo"} for i in alvos]}))
            (caixa / "saida/notas.json").unlink(missing_ok=True)
            na_caixa(py, caixa, cache, "prever", segundos)
            dadas = json.loads((caixa / "saida/notas.json").read_text())
            if len(dadas) != len(alvos):
                raise RuntimeError(f"prever devolveu {len(dadas)} notas para {len(alvos)} alvos")
            notas.update(zip(alvos, dadas))
    r = {"em": time.strftime("%Y-%m-%d %H:%M"), **acerto([linhas[i] for i in notas], notas.values()), "videos": len(notas),
         "codigo": hashlib.sha1(arquivo.read_bytes()).hexdigest()[:8], "segundos": round(time.time() - inicio)}
    gravar(registro, {"sql": sql, "pacotes": pacotes, "capas": capas, "tentativas": antes["tentativas"] + [r]})
    return {**r, "tentativa": len(antes["tentativas"]) + 1}


def provas():
    return [{"prova": f.stem, "tentativas": len(d["tentativas"]), **{c: d["tentativas"][-1][c] for c in ("acerto", "faixa_95", "canais")}} for f in sorted(PROVAS.glob("*.json")) if (d := ler(f, {})).get("tentativas")]
