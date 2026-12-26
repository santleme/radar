"""O placar que ninguém infla: posts nossos e previsões de agentes, conferidos no mundo depois do prazo."""
import time
from collections import defaultdict
from datetime import date

from . import memoria
from .base import APOSTAS, POSTS, PRODUCOES, batizar, gravar, ler
from .coleta import buscar, entender


def registrar(alvo, url, numeros=None):
    producao, _, versao = alvo.partition("/")
    roteiro = ler(PRODUCOES / producao / "roteiro.json", None)
    if not roteiro or versao not in roteiro["versoes"]:
        raise RuntimeError(f"não achei a versão {alvo!r} em producoes/")
    posts = ler(POSTS, {})
    posts[url] = {"postado": date.today().isoformat(), "registrado": time.time(), **posts.get(url, {}), "producao": producao, "versao": versao, "hook": roteiro.get("hook")}
    if numeros:
        posts[url].setdefault("painel", []).append({"em": time.time(), **numeros})
    gravar(POSTS, posts)
    return posts[url]


def verdade(sql):
    """True, False ou None quando ainda não há dado para julgar."""
    linhas = memoria.consultar(sql)
    if len(linhas) > 1 or linhas and len(linhas[0]) != 1:
        raise RuntimeError("a consulta da aposta precisa devolver uma linha e uma coluna: verdadeiro ou falso")
    valor = next(iter(linhas[0].values())) if linhas else None
    return None if valor is None else bool(valor)


def versoes():
    return {f"{f.parent.name}/{v}" for f in PRODUCOES.glob("*/roteiro.json") for v in ler(f, {})["versoes"]}


def apostar(afirma, sql, chance, horas, reler, modelo=None):
    """Qualquer previsão que uma consulta saiba conferir. Depois de feita, não muda.

    Sobre um post que ainda vai sair, o prazo só começa quando ele é registrado com postei."""
    if not 0 <= chance <= 1:
        raise RuntimeError("chance vai de 0 a 1")
    db = memoria.banco()
    for alvo in reler:
        if alvo not in versoes() and entender(db, alvo)[0] == "termo":
            raise RuntimeError(f"não sei reler {alvo!r}; use id ou link de vídeo, rede:canal, ou producao/versao de um post que ainda vai sair")
    if verdade(sql):
        raise RuntimeError("isso já é verdade agora, então não é previsão")
    nome = batizar(APOSTAS, afirma)
    aposta = {"afirma": afirma, "sql": sql, "chance": chance, "feita": time.time(), "horas": horas,
              "vence": None if set(reler) & versoes() else time.time() + horas * 3600, "reler": reler, "modelo": modelo}
    gravar(APOSTAS / f"{nome}.json", aposta)
    avisos = []
    if any("instagram" in (alvo if alvo.startswith(("http", "instagram:")) else "") for alvo in reler):
        avisos.append("o Instagram não mostra views sem login e o medir não fecha aposta que precise reler de lá: ela fica aberta para sempre, sem ser anulada")
    elif set(reler) & versoes():
        avisos.append("vale para post no TikTok ou no YouTube; se for no Instagram, o medir não consegue reler e a aposta fica aberta para sempre, sem ser anulada")
    return {**({"atencao": avisos} if avisos else {}), "aposta": nome, "vence": time.strftime("%Y-%m-%d %H:%M", time.localtime(aposta["vence"])) if aposta["vence"] else f"{horas:g} h depois do postei"}


def medir():
    """Relê no mundo os nossos posts e o que cada aposta vencida pediu, e só então dá o resultado."""
    posts, inicio = ler(POSTS, {}), time.time()
    urls = {f"{p['producao']}/{p['versao']}": u for u, p in posts.items()}
    abertas = {n: a for n, a in memoria.apostas().items() if not a.keys() & {"aconteceu", "anulada"}}
    for a in abertas.values():
        saidas = [posts[urls[alvo]]["registrado"] if alvo in urls else None for alvo in a["reler"] if alvo in versoes()]
        if a["vence"] is None and all(saidas):
            a["vence"] = max(saidas) + a["horas"] * 3600
    vencidas = {n: a for n, a in abertas.items() if a["vence"] and a["vence"] <= inicio}
    pedidos = {n: {urls.get(alvo, alvo) for alvo in a["reler"]} for n, a in vencidas.items()}
    alvos = set(posts).union(*pedidos.values())
    r = buscar(sorted(alvos), 150) if alvos else {"lidos": {}, "erros": {}}
    for url in posts:
        posts[url]["video"] = r["lidos"].get(url) or posts[url].get("video")
    if posts:
        gravar(POSTS, posts)
    resolvidas = []
    for nome, a in vencidas.items():
        if pedidos[nome] <= set(r["lidos"]):  # sem medida nova não há resultado; fica para a próxima
            certo = verdade(a["sql"])
            a.update({"anulada": True} if certo is None else {"aconteceu": certo}, atraso_h=round((time.time() - a["vence"]) / 3600, 1))
            gravar(APOSTAS / f"{nome}.json", a)
            resolvidas.append({"aposta": nome, **{c: a.get(c) for c in ("afirma", "chance", "aconteceu", "anulada", "atraso_h", "modelo")}})
    return {"apostas_resolvidas": resolvidas, "sem_medida_nova": sorted(set(vencidas) - {r["aposta"] for r in resolvidas}),
            "posts": memoria.consultar(memoria.SQL_POSTS), "erros": r["erros"]}


def modelos():
    """Quanto cada modelo acerta. É isto que deve subir quando o modelo melhora."""
    soma = defaultdict(lambda: {"folhas": 0, "acertos": 0, "de": 0, "acaso": 0, "apostas": 0, "aconteceram": 0, "erro_quadratico": 0, "chance_media": 0})
    for f in memoria.folhas().values():
        if f.get("pontaria"):  # ver a capa e ver o vídeo inteiro são provas diferentes
            m = soma[(f.get("modelo") or "sem nome") + (" vendo o vídeo inteiro" if f.get("inteiro") else "")]
            m["folhas"] += 1
            for c in ("acertos", "de", "acaso"):
                m[c] = round(m[c] + f["pontaria"][c], 1)
    for a in memoria.apostas().values():
        if "aconteceu" in a:
            m = soma[a.get("modelo") or "sem nome"]
            m["apostas"] += 1
            m["aconteceram"] += a["aconteceu"]
            m["erro_quadratico"] += (a["chance"] - a["aconteceu"]) ** 2
            m["chance_media"] += a["chance"]
    for m in soma.values():
        for c in ("erro_quadratico", "chance_media"):
            m[c] = round(m[c] / m["apostas"], 3) if m["apostas"] else None
    return soma
