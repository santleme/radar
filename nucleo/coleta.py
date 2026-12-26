"""Olha as redes e guarda tudo na memória. Quem escolhe o que procurar é o agente; o limite é o tempo que ele der."""
import json, re, subprocess, sys, threading, time, urllib.error, urllib.parse, unicodedata
import xml.etree.ElementTree as ET
from concurrent.futures import ThreadPoolExecutor
from datetime import datetime
from email.utils import parsedate_to_datetime

from . import leitores
from .base import DIA, FALHAS, MAX_CURTO
from .memoria import banco, salvar

YTDLP = [sys.executable, "-m", "yt_dlp", "--ignore-config", "--js-runtimes", "node",
         "--quiet", "--no-warnings", "--extractor-args", "youtube:lang=pt",  # sem isso os títulos vêm traduzidos
         "--socket-timeout", "15", "--retries", "2"]
VAGAS = threading.Semaphore(8)  # processos yt-dlp ao mesmo tempo, somando todas as fontes
SO_SHORTS = ("EgIQCQ==", "CAISAhAJ")  # filtro de Shorts: por relevância e por data


# ---------- formato único ----------
def video(plataforma, id, autor, url, titulo, publicado, **m):
    if isinstance(publicado, str):
        publicado = datetime.fromisoformat(publicado.replace("Z", "+00:00")).timestamp()
    base = dict.fromkeys(("views", "likes", "comentarios", "shares", "saves", "duracao", "seguidores", "som", "capa", "data_exata", "ordem"))
    return {**base, **m, "id": f"{plataforma}:{id}", "plataforma": plataforma, "autor": (autor or "").lstrip("@") or None,
            "url": url, "titulo": (titulo or "").replace("\n", " ")[:300], "publicado": publicado}


def de_ytdlp(d):
    p = next((r for r in ("tiktok", "instagram") if r in (d.get("extractor") or d.get("ie_key") or "").lower()), "youtube")
    autor = d.get("uploader") if p == "tiktok" else d.get("uploader_id") or d.get("channel") or d.get("channel_id")
    url = {"tiktok": f"https://www.tiktok.com/@{autor}/video/{d['id']}", "youtube": f"https://www.youtube.com/shorts/{d['id']}",
           "instagram": f"https://www.instagram.com/reel/{d['id']}/"}[p]
    titulo = d.get("title") if p == "youtube" else d.get("description") or d.get("title")  # nas outras o título vem cortado
    som = " · ".join(filter(None, (d.get("track"), d.get("artist")))) or None
    return video(p, d["id"], autor, url, titulo, d.get("timestamp"),
                 views=d.get("view_count"), likes=d.get("like_count"), comentarios=d.get("comment_count"),
                 shares=d.get("repost_count"), saves=d.get("save_count"), duracao=d.get("duration"),
                 seguidores=d.get("channel_follower_count"), som=som, capa=d.get("thumbnail") or next((t["url"] for t in d.get("thumbnails") or []), None),
                 data_exata=int(d.get("timestamp") is not None))


def de_pagina(v, rede, canal):
    quando = time.time() - v["idade_dias"] * DIA if v["idade_dias"] is not None else None
    url = v.get("url") or f"https://www.youtube.com/shorts/{v['id']}"
    return video(rede, v["id"], canal, url, v["titulo"], quando, views=v["views"], capa=v.get("capa"),
                 data_exata=int(rede == "tiktok"), ordem=v.get("ordem"))


# ---------- leitura rápida, com yt-dlp de reserva ----------
def ytdlp(*args, timeout=90):
    with VAGAS:
        r = subprocess.run([*YTDLP, *args], capture_output=True, text=True, timeout=timeout)
    linhas = [json.loads(l) for l in r.stdout.splitlines() if l.startswith("{")]
    if not linhas and r.returncode:
        raise RuntimeError((r.stderr.strip().splitlines() or ["yt-dlp falhou"])[-1][:250])
    return linhas


def detalhe(url, publico=True):
    """A ficha completa de um vídeo. Com publico, traz também os comentários mais votados e a curva de replay."""
    extra = ["--write-comments", "--extractor-args", "youtube:lang=pt;max_comments=30,30,0,0;comment_sort=top"] if publico else []
    d = ytdlp("--no-playlist", "--skip-download", *extra, "-j", url)[0]
    return {**de_ytdlp(d), "comentario": [[c["text"][:300], c.get("like_count") or 0] for c in d.get("comments") or [] if c["text"].strip()],
            "replay": [[round(p["start_time"], 1), round(p["value"], 2)] for p in d.get("heatmap") or []]}


def detalhar(ids):
    def um(id):
        try:
            return [detalhe(f"https://www.youtube.com/shorts/{id}", publico=False)]
        except FALHAS as e:
            if leitores.bloqueio(e):
                raise
            return []

    with ThreadPoolExecutor(8) as ex:
        return [v for lote in ex.map(um, ids) for v in lote]


def canal_tiktok(nome):
    """O yt-dlp traz 30 vídeos com curtidas, envios e salvamentos. A página pública, de reserva, traz uns 10 só com views."""
    try:
        return [{**de_ytdlp(d), "autor": nome} for d in ytdlp("--flat-playlist", "--playlist-end", "30", "-j", f"https://www.tiktok.com/@{nome}")]
    except RuntimeError as e:
        if leitores.bloqueio(e):
            raise
        vs = [de_pagina(v, "tiktok", nome) for v in leitores.pagina_tiktok(f"@{nome}")[0]]
        if not vs:
            raise
        return vs


def canal_reserva(nome):
    return detalhar([d["id"] for d in ytdlp("--flat-playlist", "--playlist-end", "15", "-j", f"https://www.youtube.com/@{nome}/shorts")])


def termo_reserva(termo):
    semana = "https://www.youtube.com/results?" + urllib.parse.urlencode({"search_query": f"{termo} shorts", "sp": "EgQIAxAB"})
    tag = f"https://www.youtube.com/hashtag/{urllib.parse.quote(hashtags(termo)[0])}/shorts"
    ids = []
    for url in (semana, tag):
        try:
            ids += [d["id"] for d in ytdlp("--flat-playlist", "--playlist-end", "50", "-j", url) if (d.get("duration") or 0) <= MAX_CURTO][:15]
        except RuntimeError as e:
            if leitores.bloqueio(e):
                raise
    return detalhar(list(dict.fromkeys(ids)))


def hashtags(termo):
    junto = re.sub(r"\W", "", termo.lower())
    sem_acento = "".join(c for c in unicodedata.normalize("NFD", junto) if not unicodedata.combining(c))
    return list(dict.fromkeys([junto, sem_acento]))


def endereco(alvo):
    """'tiktok:nome' e links de perfil viram (rede, nome). Qualquer outra coisa é termo e devolve None."""
    m = (re.search(r"(tiktok)\.com/@([\w.\-]+)", alvo) or re.search(r"(youtube)\.com/@([^/?\s]+)", alvo)
         or re.fullmatch(r"(tiktok|youtube):@?([^\s/]+)", alvo))
    return (m[1], urllib.parse.unquote(m[2])) if m else None


def entender(db, alvo):
    """O que o agente escreveu é um vídeo, um canal ou um termo?"""
    conhecido = db.execute("select url from video where id=?", (alvo,)).fetchone()
    if conhecido:
        return "video", conhecido[0]
    if re.match(r"https?://", alvo) and re.search(r"/video/\d|/shorts/|watch\?v=|youtu\.be/|/reels?/|/p/|vm\.tiktok|tiktok\.com/t/", alvo):
        return "video", alvo
    canal = endereco(alvo)
    if not canal and alvo.startswith("http"):
        raise RuntimeError(f"não entendi o link {alvo!r}; aceito vídeo ou perfil do TikTok, YouTube e Instagram")
    return ("canal", canal) if canal else ("termo", alvo)


def respira(rede):
    """Um tema enorme voltou vazio? Então o site mudou, e não é o tema que não existe."""
    try:
        return bool(leitores.busca_youtube("futebol", SO_SHORTS[0]) if rede == "youtube" else leitores.pagina_tiktok("tag/futebol")[0])
    except FALHAS:
        return False


def consulta_dos_temas(termos):
    """A consulta pronta, com os 20 mais novos de cada rede, em vez dos vídeos: listá-los aqui os tiraria do teste cego."""
    lista = ", ".join("'" + t.replace("'", "''") + "'" for t in termos)
    colunas = "id, rede, canal, titulo, views, vezes, canal_n, idade_dias"
    return (f"select {colunas} from (select {colunas}, row_number() over(partition by rede order by idade_dias is null, idade_dias) r "
            f"from (select distinct v.* from achados join videos v on v.id=video where termo in ({lista}))) where r<=20 order by rede, r")


def buscar(alvos, segundos=45, redes=("youtube", "tiktok"), pais="BR"):
    """Lê termos, canais e vídeos até o tempo acabar. Todo canal que aparece é lido inteiro, porque é ele que dá a régua.

    O que foi pedido pelo nome é sempre relido; canal só descoberto no caminho espera 3 h. Rede que bloqueia não é mais lida nesta chamada."""
    fim, db, erros, trava = time.time() + segundos, banco(), {}, threading.Lock()
    lidos_ha_pouco = {a for a, em in db.execute("select alvo, em from leitura") if time.time() - em < 3 * 3600}
    donos = dict(db.execute("select id, autor from video where plataforma='youtube' and autor is not null"))
    vistos, sobra, reserva, tamanhos, bloqueadas, achou = set(), [], set(), {}, set(), {}

    def falhou(tipo, motivo):
        with trava:
            erros[tipo] = {"vezes": erros.get(tipo, {"vezes": 0})["vezes"] + 1, "ultimo": motivo}

    def tentar(rede, fn, *args):
        try:
            return fn(*args)
        except urllib.error.HTTPError as e:
            if leitores.bloqueio(e):
                bloqueadas.add(rede)
            if e.code not in (400, 401, 404):  # não existe, ou o dono não deixa incorporar
                falhou(f"HTTP {e.code}", e.url)
        except FALHAS as e:
            if leitores.bloqueio(e):
                bloqueadas.add(rede)
            falhou(type(e).__name__, str(e)[:200])

    def guardar(videos, termo=None):
        with trava:
            salvar(db, videos, termo)
            vistos.update(v["id"] for v in videos)
            if termo:
                achou.setdefault(termo, set()).update(v["id"] for v in videos)

    def em_paralelo(rede_de, fn, itens, rotulo):
        def um(item):
            rede = rede_de(item)
            if time.time() > fim or rede in bloqueadas:
                return item, None, True
            return item, tentar(rede, fn, item), False
        feitos = []
        for item, r, tarde in ex.map(um, itens):
            sobra.extend([rotulo(item)] if tarde else [])
            feitos += [(item, r)] if r else []
        return feitos

    do_youtube = lambda _: "youtube"
    pedidos = [(a, *entender(db, a)) for a in alvos]
    termos = [a for a, tipo, _ in pedidos if tipo == "termo"]
    canais = dict.fromkeys(e for _, tipo, e in pedidos if tipo == "canal")
    nomeados, lidos = {":".join(c) for c in canais}, {}
    with ThreadPoolExecutor(8) as ex:
        for (a, _), v in em_paralelo(lambda p: next((r for r in ("tiktok", "instagram") if r in p[1]), "youtube"), lambda p: detalhe(p[1]), [(a, e) for a, tipo, e in pedidos if tipo == "video"], lambda p: p[0]):
            guardar([v])
            if v["views"] is not None:
                lidos[a] = v["id"]
            if v["autor"] and v["plataforma"] != "instagram":
                canais.setdefault((v["plataforma"], v["autor"]))
        if "youtube" in redes and termos:
            por_termo = em_paralelo(do_youtube, lambda p: leitores.busca_youtube(*p, pais), [(t, f) for t in termos for f in SO_SHORTS], lambda p: f"youtube {p[0]}")
            if not por_termo and "youtube" not in bloqueadas and not respira("youtube"):
                reserva.add("youtube")
                for t, vs in em_paralelo(do_youtube, termo_reserva, termos, str):
                    guardar(vs, t)
                    canais.update(dict.fromkeys(("youtube", v["autor"]) for v in vs if v["autor"]))
            origem = {}
            for (t, _), vs in por_termo:
                for v in vs:
                    origem.setdefault(v["id"], (t, v))
            novos_primeiro = sorted(origem, key=lambda i: origem[i][1]["idade_dias"] or 9999)
            for i, (canal, titulo) in em_paralelo(do_youtube, lambda i: (donos[f"youtube:{i}"], None) if f"youtube:{i}" in donos else leitores.dono_youtube(i), novos_primeiro, lambda i: f"youtube:{i}"):
                nome = urllib.parse.unquote(canal.rpartition("@")[2])
                t, v = origem[i]
                guardar([de_pagina({**v, "titulo": titulo or v["titulo"]}, "youtube", nome)], t)
                canais.setdefault(("youtube", nome))
        if "tiktok" in redes and termos:
            pares = [(t, h) for t in termos for h in hashtags(t)]
            por_tag = em_paralelo(lambda _: "tiktok", lambda p: leitores.pagina_tiktok(f"tag/{p[1]}"), pares, lambda p: f"tiktok #{p[1]}")
            if not any(vs for _, (vs, _) in por_tag) and "tiktok" not in bloqueadas and not respira("tiktok"):
                reserva.add("tiktok")  # sem busca por tema: parte de quem já apareceu nele
                marcas = ",".join("?" * len(termos))
                canais.update(dict.fromkeys(db.execute(f"select distinct 'tiktok', autor from video join achado on video.id=achado.video where plataforma='tiktok' and termo in ({marcas})", termos)))
            for (t, h), (vs, total) in por_tag:
                tamanhos[h] = total
                guardar([de_pagina(v, "tiktok", v["canal"]) for v in vs], t)
                canais.update(dict.fromkeys(("tiktok", v["canal"]) for v in vs))

        def ler_canal(c):
            rede, nome = c
            if rede == "tiktok":
                return canal_tiktok(nome)
            if rede in reserva:
                return canal_reserva(nome)
            vs = [de_pagina({**v, "ordem": i}, rede, nome) for i, v in enumerate(leitores.canal_youtube(f"https://www.youtube.com/@{urllib.parse.quote(nome)}", pais))]
            return vs or canal_reserva(nome)

        for (rede, nome), vs in em_paralelo(lambda c: c[0], ler_canal, [c for c in canais if ":".join(c) in nomeados or ":".join(c) not in lidos_ha_pouco], ":".join):
            with trava:  # quem saiu da página não tem mais lugar conhecido
                db.execute("update video set ordem=null where plataforma=? and autor=?", (rede, nome))
            guardar(vs)
            with trava:
                db.execute("insert or replace into leitura values(?,?)", (f"{rede}:{nome}", time.time()))
                db.commit()
            lidos.update({a: f"{rede}:{nome}" for a, tipo, e in pedidos if tipo == "canal" and e == (rede, nome)})
    db.close()
    return {**({"achou_por_tema": {t: len(ids) for t, ids in achou.items()}, "ver_com_sql": consulta_dos_temas(achou)} if achou else {}), "videos_lidos": len(vistos), "canais": len(canais), "nao_lidos": len(sobra), "exemplos_do_que_faltou": sobra[:5],
            "hashtags_tiktok_views": tamanhos, "leitura_de_reserva": sorted(reserva), "bloqueadas": sorted(bloqueadas), "lidos": lidos, "erros": erros}


def momento(pais="BR"):
    """Buscas em alta no Google agora, com as manchetes que explicam cada uma."""
    ns = {"ht": "https://trends.google.com/trending/rss"}
    raiz = ET.fromstring(leitores.abrir(f"https://trends.google.com/trending/rss?geo={pais}"))
    return [{"assunto": i.findtext("title"), "buscas": i.findtext("ht:approx_traffic", namespaces=ns), "desde": parsedate_to_datetime(i.findtext("pubDate")).astimezone().strftime("%Y-%m-%d %H:%M"),
             "manchetes": [x.text for x in i.findall("ht:news_item/ht:news_item_title", ns)]} for i in raiz.iter("item")]
