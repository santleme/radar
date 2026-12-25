"""Mede os NOSSOS posts e diz quais hooks funcionaram para nós. placar.json vai para o Git."""
import statistics, subprocess, time
from datetime import date

from .base import PRODUCOES, RAIZ, aviso, gravar, ler
from .coleta import banco, de_ytdlp, perfil, salvar, ytdlp
from .nota import carregar

ARQ, NOSSO = RAIZ / "placar.json", "nosso"
MIN_POSTS = 3  # antes disso um hook não tem veredito


def registrar(alvo, url, views=None):
    """alvo = producao/versao. Repetir o mesmo link atualiza o registro."""
    producao, _, versao = alvo.partition("/")
    roteiro = ler(PRODUCOES / producao / "roteiro.json", None)
    if not roteiro or versao not in roteiro["versoes"]:
        raise RuntimeError(f"não achei a versão {alvo!r} em producoes/")
    posts = ler(ARQ, {})
    posts[url] = {**posts.get(url, {"postado": date.today().isoformat()}),
                  "producao": producao, "versao": versao, "hook": roteiro["hook"]}
    if views is not None:
        posts[url].update(views=views, medido=date.today().isoformat(), manual=True)
    gravar(ARQ, posts)
    return posts[url]


def resumir(posts):
    """Junta os posts por hook. Compara só com o normal da nossa própria conta."""
    por_hook = {}
    for url, p in posts.items():
        por_hook.setdefault(p["hook"], []).append({"url": url, **p})
    saida = []
    for hook, ps in por_hook.items():
        lifts = [p["lift"] for p in ps if p.get("lift")]
        mediana = round(statistics.median(lifts), 2) if lifts else None
        veredito = "poucos posts" if len(lifts) < MIN_POSTS else "repetir" if mediana >= 1.5 else "largar" if mediana < 0.8 else "neutro"
        saida.append({"hook": hook, "posts": len(ps), "com_nota": len(lifts), "lift_mediano": mediana, "veredito": veredito,
                      "videos": sorted(ps, key=lambda p: -(p.get("lift") or 0))})
    return sorted(saida, key=lambda h: -(h["lift_mediano"] or 0))


def medir():
    posts, db, erros, contas, ids = ler(ARQ, {}), banco(), [], set(), {}
    for url, p in posts.items():
        if p.get("manual"):
            continue
        try:
            v = de_ytdlp(ytdlp("--no-playlist", "--skip-download", "-j", url)[0])
            if v["views"] is None:
                raise RuntimeError("a rede não mostrou as views; use postei com --views")
            salvar(db, NOSSO, [v])
            ids[url] = v["id"]
            contas.add(f"{v['plataforma']}:{v['autor']}")
        except (RuntimeError, IndexError, subprocess.TimeoutExpired) as e:
            erros.append(f"{url}: {e}")
    for conta in contas:  # o resto da conta é a régua
        try:
            salvar(db, NOSSO, [v for v in perfil(conta, 30) if v["views"] is not None])
        except (RuntimeError, subprocess.TimeoutExpired) as e:
            erros.append(f"{conta}: {e}")
    notas = {v["id"]: v for v in carregar(db, NOSSO)}
    for url, id in ids.items():
        if id in notas:
            v = notas[id]
            posts[url].update(views=v["views"], lift=v["lift"], confianca=v["confianca"], idade_dias=round(v["idade"], 1),
                              medido=time.strftime("%Y-%m-%d"))
    if posts:
        gravar(ARQ, posts)
    for e in erros:
        aviso(f"  erro: {e}")
    return {"hooks": resumir(posts), "erros": erros}
