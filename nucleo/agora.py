"""O que está em alta agora, em qualquer tema, sem cadastro e sem chave.

YouTube: uma busca traz ~40 Shorts com views e idade, e uma página de canal traz ~48 com views.
TikTok: a página de incorporação de uma hashtag traz os maiores vídeos dela, e a de um perfil traz os
últimos ~13. Cada página é uma requisição, por isso responde em segundos.
Se um site mudar, a reserva refaz a pesquisa pelo yt-dlp, e a saída traz o aviso "consertar".
"""
import re, statistics, subprocess, time, unicodedata, urllib.error, urllib.parse
import xml.etree.ElementTree as ET
from collections import defaultdict
from concurrent.futures import ThreadPoolExecutor
from itertools import count
from threading import Lock

from . import coleta, leitores
from .base import DADOS, DIA, gravar, ler

MEMORIA = Lock()  # as duas redes gravam criadores.json ao mesmo tempo
SO_SHORTS = ("EgIQCQ==", "CAISAhAJ")  # filtro de Shorts: por relevância e por data
VARIACOES = ("", " hoje", " viral", " humor")
CRIADORES = DADOS / "criadores.json"  # quem já apareceu em cada tema; a reserva parte daqui


def lembrar(rede, por_tema):
    gravados = ler(CRIADORES, {})
    for tema, canais in por_tema.items():
        chave = f"{rede}:{tema}"
        gravados[chave] = list(dict.fromkeys([*canais, *gravados.get(chave, [])]))[:30]
    gravar(CRIADORES, gravados)


def notar(video, do_canal, pular=3):
    """Nota contra os outros vídeos do canal, sem os mais novos, que ainda estão juntando views."""
    base = [c["views"] for c in do_canal[pular:] if c["id"] != video["id"]]
    mediana = statistics.median(base) if len(base) >= 5 else 0
    return {"lift": round(video["views"] / mediana, 1) if mediana else None, "amostra": len(base),
            "confianca": "alta" if len(base) >= 10 else "media" if len(base) >= 5 else "baixa"}


def tags(recentes):
    """Hashtags repetidas entre os vídeos recentes: pistas para a próxima busca."""
    por_tag = defaultdict(list)
    for v in recentes:
        for t in set(re.findall(r"#(\w{3,})", v["titulo"].lower())) - {"shorts", "short", "viral", "fyp", "shortsvideo", "youtubeshorts"}:
            por_tag[t].append(v["views_por_dia"])
    linhas = [{"tag": t, "videos": len(x), "mediana_views_por_dia": int(statistics.median(x))} for t, x in por_tag.items() if len(x) >= 2]
    return sorted(linhas, key=lambda l: -l["videos"] * l["mediana_views_por_dia"])[:10]


def por_dia(v):
    return int(v["views"] / max(v["idade_dias"], 0.25))


# ---------- YouTube Shorts ----------
def explorar_youtube(termos, dias, n, min_views, pais, tentar):
    def buscar(par):
        return tentar(lambda: leitores.busca_youtube(*par, pais)) or []

    with ThreadPoolExecutor(6) as ex:
        vistos = {v["id"]: v for lote in ex.map(buscar, [(t + v, sp) for t in termos for v in VARIACOES for sp in SO_SHORTS]) for v in lote}
        recentes = [{**v, "views_por_dia": por_dia(v)} for v in vistos.values() if v["idade_dias"] is not None and v["idade_dias"] <= dias]
        fortes = sorted((v for v in recentes if v["views"] >= min_views), key=lambda v: -v["views_por_dia"])[:n * 3]
        donos = list(ex.map(lambda v: tentar(leitores.dono_youtube, v["id"]), fortes))
        canais = sorted({d[0] for d in donos if d})
        paginas = dict(zip(canais, ex.map(lambda c: tentar(leitores.canal_youtube, c, pais) or [], canais)))
    notados = [{**v, "rede": "youtube", "titulo": d[1], "url": f"https://www.youtube.com/shorts/{v['id']}",
                "canal": urllib.parse.unquote(d[0]), **notar(v, paginas[d[0]])} for v, d in zip(fortes, donos) if d]
    if notados:
        with MEMORIA:
            lembrar("youtube", {t: [v["canal"].rpartition("@")[2] for v in notados if "@" in v["canal"]] for t in termos})
    return {"lidos": len(vistos), "recentes": recentes, "notados": notados, "classicos": []}


# ---------- TikTok ----------
def hashtags(termo):
    """'ano novo' vira anonovo e anonovo2026; as com ano puxam o que é desta temporada."""
    junto = re.sub(r"\W", "", termo.lower())
    sem_acento = "".join(c for c in unicodedata.normalize("NFD", junto) if not unicodedata.combining(c))
    ano = time.localtime().tm_year
    return list(dict.fromkeys([junto, sem_acento, f"{sem_acento}{ano}", f"{sem_acento}{ano + 1}"]))


def explorar_tiktok(termos, dias, n, min_views, pais, tentar):
    def embed(alvo):
        return tentar(leitores.pagina_tiktok, alvo) or ([], 0)

    with ThreadPoolExecutor(6) as ex:
        nomes = list(dict.fromkeys(h for t in termos for h in hashtags(t)))
        paginas = dict(zip(nomes, ex.map(lambda h: embed(f"tag/{h}"), nomes)))
        das_tags = {v["id"]: v for videos, _ in paginas.values() for v in videos}
        criadores = sorted({v["canal"] for v in das_tags.values()})
        perfis = dict(zip(criadores, ex.map(lambda c: embed(f"@{c}")[0], criadores)))
    vistos = {**das_tags, **{v["id"]: v for vs in perfis.values() for v in vs}}
    recentes, notados = [], []
    for v in vistos.values():
        if v["idade_dias"] > dias:
            continue
        v = {**v, "views_por_dia": por_dia(v)}
        recentes.append(v)
        if v["views"] >= min_views:
            # Fixados antigos inflariam a régua: compara só com posts de até 90 dias e já maduros.
            regua = [o for o in perfis[v["canal"]] if 2 <= o["idade_dias"] <= 90]
            notados.append({**v, **notar(v, regua, pular=0)})
    if criadores:
        with MEMORIA:
            lembrar("tiktok", {h: [v["canal"] for v in vs] for h, (vs, _) in paginas.items() if vs})
    antigos = sorted((v for v in das_tags.values() if v["idade_dias"] > dias), key=lambda v: -v["views"])
    return {"lidos": len(vistos), "recentes": recentes, "notados": notados, "classicos": antigos,
            "hashtags": {h: total for h, (_, total) in paginas.items() if total}}


REDES = {"youtube": explorar_youtube, "tiktok": explorar_tiktok}


# ---------- reserva: mais lenta e com menos vídeos, mas mantida por outra equipe ----------
def _do_coletor(v):
    rede, _, id = v["id"].partition(":")
    v = {"id": id, "rede": rede, "titulo": v["titulo"], "views": v["views"], "canal": v["autor"], "url": v["url"],
         "idade_dias": max((time.time() - v["publicado"]) / DIA, 0.01)}
    return {**v, "views_por_dia": por_dia(v)}


def reservar(rede, termos, dias, min_views, tentar):
    """Refaz a pesquisa pelo yt-dlp. No TikTok ele não busca por tema, então depende dos criadores já vistos nele."""
    def medir(fn, *args):
        return [_do_coletor(v) for v in tentar(fn, *args) or [] if v["views"] and v["publicado"] and v["autor"]]

    vistos = ler(CRIADORES, {})
    with ThreadPoolExecutor(6) as ex:
        if rede == "youtube":
            soltos = [v for vs in ex.map(lambda t: medir(coleta.recentes_youtube, t), termos[:2]) for v in vs]
            bons = sorted((v for v in soltos if v["idade_dias"] <= dias), key=lambda v: -v["views_por_dia"])
            conhecidos = [c for t in termos for c in vistos.get(f"youtube:{t}", [])[:2]]
            canais = list(dict.fromkeys([v["canal"] for v in bons][:4] + conhecidos))[:6]
        else:
            soltos = []
            canais = list(dict.fromkeys(c for t in termos for h in hashtags(t) for c in vistos.get(f"tiktok:{h}", [])))[:12]
        dos_canais = dict(zip(canais, ex.map(lambda c: medir(coleta.perfil, f"{rede}:{c}", 13), canais)))
    todos = {v["id"]: v for v in [*soltos, *(v for vs in dos_canais.values() for v in vs)]}
    recentes = [v for v in todos.values() if v["idade_dias"] <= dias]
    notados = [{**v, **notar(v, [o for o in dos_canais.get(v["canal"], []) if 2 <= o["idade_dias"] <= 90], pular=0)}
               for v in recentes if v["views"] >= min_views]
    return {"lidos": len(todos), "recentes": recentes, "notados": notados, "classicos": []}


def quebrou(rede, achado):
    """Tema vazio não é quebra: só acusa se um tema enorme também vier vazio, ou se nenhum vídeo forte ganhou nota."""
    if achado["lidos"]:
        return len(achado["notados"]) >= 5 and all(v["lift"] is None for v in achado["notados"])
    try:
        return not (leitores.busca_youtube("futebol", SO_SHORTS[0]) if rede == "youtube" else leitores.pagina_tiktok("tag/futebol")[0])
    except (RuntimeError, OSError, ValueError):
        return True


def melhores(notados, n, ordem="estouro"):
    """No máximo 2 por canal. Estouro é o maior lift, com amostra pequena sempre no fim; views é o mais visto."""
    chave = (lambda v: -v["views"]) if ordem == "views" else (lambda v: (v["confianca"] == "baixa", -(v["lift"] or 0)))
    por_canal, saida = defaultdict(int), []
    for v in sorted(notados, key=chave):
        por_canal[v["canal"]] += 1
        if por_canal[v["canal"]] <= 2 and len(saida) < n:
            saida.append(v)
    return saida


def explorar(termos, dias=7, n=12, min_views=10000, pais="BR", redes=tuple(REDES), ordem="estouro"):
    erros = []

    def tentar(fn, *args):
        try:
            return fn(*args)
        except urllib.error.HTTPError as e:
            if e.code not in (400, 404):  # hashtag ou canal que não existe não é falha
                erros.append(f"HTTP {e.code}: {e.url}"[:250])
        except (RuntimeError, OSError, KeyError, ValueError, subprocess.TimeoutExpired) as e:
            erros.append(f"{type(e).__name__}: {e}"[:250])

    with ThreadPoolExecutor(len(redes)) as ex:
        achados = dict(zip(redes, ex.map(lambda r: REDES[r](termos, dias, n, min_views, pais, tentar), redes)))
        quebradas = [r for r in redes if quebrou(r, achados[r])]
        for r, reserva in zip(quebradas, ex.map(lambda r: reservar(r, termos, dias, min_views, tentar), quebradas)):
            achados[r] = reserva if reserva["lidos"] else achados[r]
    numero = count(1)

    def limpar(vs):
        return [{"n": next(numero), **{c: v[c] for c in ("url", "canal", "titulo", "views", "lift", "confianca", "amostra", "views_por_dia") if c in v},
                 "titulo": v["titulo"][:140], "idade_dias": round(v["idade_dias"], 1)} for v in vs]

    # Cada rede tem a sua lista: views de TikTok e de Shorts não se comparam.
    alerta = {"consertar": f"a leitura rápida de {' e '.join(quebradas)} quebrou; estes dados vieram da reserva. "
                           "Rode ./radar saude e siga Conserto na skill"} if quebradas else {}
    return {"termos": termos, **alerta, **{r: {"lidos": a["lidos"], "recentes": len(a["recentes"]), "videos": limpar(melhores(a["notados"], n, ordem))}
                                 for r, a in achados.items()},
            "hashtags_tiktok_views": achados.get("tiktok", {}).get("hashtags", {}),
            "classicos_tiktok": limpar(achados.get("tiktok", {}).get("classicos", [])[:n // 2]),
            "tags": tags([v for a in achados.values() for v in a["recentes"]]), "erros": sorted(set(erros))}


def momento(pais="BR"):
    """Buscas em alta no Google agora, com as manchetes que explicam cada uma."""
    ns = {"ht": "https://trends.google.com/trending/rss"}
    raiz = ET.fromstring(leitores.abrir(f"https://trends.google.com/trending/rss?geo={pais}"))
    itens = [{"assunto": i.findtext("title"), "buscas": i.findtext("ht:approx_traffic", namespaces=ns), "desde": i.findtext("pubDate"),
              "manchetes": [x.text for x in i.findall("ht:news_item/ht:news_item_title", ns)][:2]} for i in raiz.iter("item")]
    return sorted(itens, key=lambda i: -int(re.sub(r"\D", "", i["buscas"] or "") or 0))
