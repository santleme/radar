"""Banco de métricas e fontes: yt-dlp de graça, ScrapeCreators se houver chave."""
import json, os, re, sqlite3, subprocess, sys, threading, time
import urllib.error, urllib.parse, urllib.request
from concurrent.futures import ThreadPoolExecutor
from datetime import datetime

from .base import DADOS, DIA, MAX_CURTO, aviso, config

YTDLP = [sys.executable, "-m", "yt_dlp", "--ignore-config", "--js-runtimes", "node",
         "--quiet", "--no-warnings", "--extractor-args", "youtube:lang=pt",  # sem isso os títulos vêm traduzidos
         "--socket-timeout", "15", "--retries", "2"]
VAGAS = threading.Semaphore(8)  # processos yt-dlp ao mesmo tempo, somando todas as fontes


# ---------- banco ----------
def banco():
    DADOS.mkdir(exist_ok=True)
    db = sqlite3.connect(DADOS / "radar.db")
    db.executescript("""
    create table if not exists video(id text primary key, plataforma text, autor text, url text, titulo text,
      publicado real, duracao real, seguidores integer);
    create table if not exists metrica(video text, em real, views integer, likes integer, comentarios integer,
      shares integer, saves integer, primary key(video, em));
    create table if not exists nicho_video(nicho text, video text, primary key(nicho, video));
    """)
    if "som" not in [c[1] for c in db.execute("pragma table_info(video)")]:
        db.execute("alter table video add column som text")
    return db


def salvar(db, nicho, videos):
    agora = time.time()
    for v in videos:
        db.execute("""insert into video(id,plataforma,autor,url,titulo,publicado,duracao,seguidores,som)
          values(:id,:plataforma,:autor,:url,:titulo,:publicado,:duracao,:seguidores,:som)
          on conflict(id) do update set titulo=coalesce(excluded.titulo,titulo), autor=coalesce(excluded.autor,autor),
          publicado=coalesce(excluded.publicado,publicado), duracao=coalesce(excluded.duracao,duracao),
          seguidores=coalesce(excluded.seguidores,seguidores), som=coalesce(excluded.som,som)""", v)
        if not v.get("reaproveitado"):
            db.execute("insert or replace into metrica values(?,?,?,?,?,?,?)",
                       (v["id"], agora, v["views"], v["likes"], v["comentarios"], v["shares"], v["saves"]))
        db.execute("insert or ignore into nicho_video values(?,?)", (nicho, v["id"]))
    db.commit()


# ---------- formatos ----------
def video(plataforma, id, autor, url, titulo, publicado, **m):
    if isinstance(publicado, str):
        publicado = datetime.fromisoformat(publicado.replace("Z", "+00:00")).timestamp()
    base = dict.fromkeys(("views", "likes", "comentarios", "shares", "saves", "duracao", "seguidores", "som"))
    return {**base, **m, "id": f"{plataforma}:{id}", "plataforma": plataforma, "autor": (autor or "").lstrip("@") or None,
            "url": url, "titulo": (titulo or "").replace("\n", " ")[:200], "publicado": publicado}


def som(faixa, artista):
    """Só músicas e sons com nome: "som original" é a voz do próprio autor."""
    if not faixa or re.match(r"(som original|original sound|sonido original)", faixa, re.I):
        return None
    return f"{faixa} · {artista}" if artista else faixa


def de_ytdlp(d):
    p = "tiktok" if "tiktok" in (d.get("extractor") or d.get("ie_key") or "").lower() else "youtube"
    autor = d.get("uploader") if p == "tiktok" else d.get("uploader_id") or d.get("channel_id")
    url = (f"https://www.tiktok.com/@{autor}/video/{d['id']}" if p == "tiktok"
           else f"https://www.youtube.com/shorts/{d['id']}")
    return video(p, d["id"], autor, url, d.get("title") or d.get("description"), d.get("timestamp"),
                 views=d.get("view_count"), likes=d.get("like_count"), comentarios=d.get("comment_count"),
                 shares=d.get("repost_count"), saves=d.get("save_count"), duracao=d.get("duration"),
                 seguidores=d.get("channel_follower_count"), som=som(d.get("track"), d.get("artist")))


def de_tiktok_api(i):
    i = i.get("aweme_info", i)
    s, a = i.get("statistics", {}), i.get("author", {})
    ms = i.get("video", {}).get("duration")
    return video("tiktok", i["aweme_id"], a.get("unique_id"),
                 f"https://www.tiktok.com/@{a.get('unique_id')}/video/{i['aweme_id']}", i.get("desc"), i.get("create_time"),
                 views=s.get("play_count"), likes=s.get("digg_count"), comentarios=s.get("comment_count"),
                 shares=s.get("share_count"), saves=s.get("collect_count"), duracao=ms / 1000 if ms else None,
                 seguidores=a.get("follower_count"),
                 som=som(i.get("music", {}).get("title"), i.get("music", {}).get("author")))


def de_instagram_api(i):
    dono, codigo, cap = i.get("owner") or i.get("user") or {}, i.get("shortcode") or i["code"], i.get("caption")
    return video("instagram", codigo, dono.get("username"), f"https://www.instagram.com/reel/{codigo}/",
                 cap.get("text") if isinstance(cap, dict) else cap, i.get("taken_at"),
                 views=i.get("play_count") or i.get("video_play_count") or i.get("video_view_count"),
                 likes=i.get("like_count"), comentarios=i.get("comment_count"), duracao=i.get("video_duration"),
                 seguidores=dono.get("follower_count"))


# ---------- fontes ----------
def ytdlp(*args, timeout=90):
    with VAGAS:
        r = subprocess.run([*YTDLP, *args], capture_output=True, text=True, timeout=timeout)
    linhas = [json.loads(l) for l in r.stdout.splitlines() if l.startswith("{")]
    if not linhas and r.returncode:
        raise RuntimeError((r.stderr.strip().splitlines() or ["yt-dlp falhou"])[-1][:250])
    return linhas


def detalhes(id):
    try:
        return [de_ytdlp(d) for d in ytdlp("--no-playlist", "--skip-download", "-j", f"https://www.youtube.com/shorts/{id}")]
    except (RuntimeError, subprocess.TimeoutExpired) as e:
        aviso(f"  aviso: youtube {id}: {e}")
        return []


def guardados(ids):
    """Vídeos cuja medição ainda vale: 6 h para os recentes, 7 dias para os com mais de 30 dias."""
    db, agora = banco(), time.time()
    marcas = ",".join("?" * len(ids))
    cur = db.execute(f"""select v.*, m.views, m.likes, m.comentarios, m.shares, m.saves, m.em from video v
      join metrica m on m.video=v.id and m.em=(select max(em) from metrica where video=v.id)
      where v.id in ({marcas})""", [f"youtube:{i}" for i in ids])
    nomes = [c[0] for c in cur.description]
    achados = [dict(zip(nomes, l), reaproveitado=True) for l in cur]
    db.close()
    return {v["id"].partition(":")[2]: v for v in achados if v["publicado"]
            and agora - v["em"] < (7 * DIA if agora - v["publicado"] > 30 * DIA else DIA / 4)}


def detalhar(ids):
    # A lista de Shorts não traz views nem data, então cada vídeo novo é consultado.
    prontos = guardados(ids)
    with ThreadPoolExecutor(8) as ex:
        novos = [v for lote in ex.map(detalhes, [i for i in ids if i not in prontos]) for v in lote]
    return list(prontos.values()) + novos


def tem_chave():
    return bool(os.environ.get("SCRAPECREATORS_API_KEY"))


def api(caminho, **params):
    url = f"https://api.scrapecreators.com{caminho}?{urllib.parse.urlencode(params)}"
    req = urllib.request.Request(url, headers={"x-api-key": os.environ["SCRAPECREATORS_API_KEY"], "User-Agent": "radar/0.1"})
    try:
        with urllib.request.urlopen(req, timeout=60) as r:
            d = json.load(r)
    except urllib.error.HTTPError as e:
        raise RuntimeError(f"ScrapeCreators {caminho}: HTTP {e.code} {e.read()[:200].decode(errors='replace')}")
    aviso(f"  ScrapeCreators {caminho}: restam {d.get('credits_remaining')} créditos")
    return d


def perfil(alvo, limite):
    plataforma, _, nome = alvo.partition(":")
    nome = nome.lstrip("@")
    if plataforma == "youtube":
        base = f"https://www.youtube.com/channel/{nome}" if re.fullmatch(r"UC[\w-]{22}", nome) else f"https://www.youtube.com/@{nome}"
        return detalhar([d["id"] for d in ytdlp("--flat-playlist", "--playlist-end", str(limite), "-j", base + "/shorts")])
    if plataforma == "tiktok":
        if tem_chave():
            return [de_tiktok_api(i) for i in api("/v3/tiktok/profile/videos", handle=nome).get("aweme_list", [])][:limite]
        vs = [de_ytdlp(d) for d in ytdlp("--flat-playlist", "--playlist-end", str(limite), "-j", f"https://www.tiktok.com/@{nome}")]
        for v in vs:
            v["autor"] = nome
        return vs
    if plataforma == "instagram":
        if not tem_chave():
            raise RuntimeError("perfil do Instagram exige SCRAPECREATORS_API_KEY")
        vs = [de_instagram_api(i.get("media", i)) for i in api("/v1/instagram/user/reels", handle=nome).get("items", [])][:limite]
        for v in vs:
            v["autor"] = nome
        return vs
    raise RuntimeError(f"plataforma desconhecida em {alvo!r}; use tiktok:, youtube: ou instagram:")


def busca_youtube(termo, limite):
    achados = ytdlp("--flat-playlist", "-j", f"ytsearch{limite * 3}:{termo} shorts")
    return detalhar([d["id"] for d in achados if (d.get("duration") or 9999) <= MAX_CURTO][:limite])


def recentes_youtube(termo, limite=15):
    """Shorts da semana pelo yt-dlp: busca com filtro de data mais a página da hashtag."""
    semana = "https://www.youtube.com/results?" + urllib.parse.urlencode({"search_query": f"{termo} shorts", "sp": "EgQIAxAB"})
    tag = f"https://www.youtube.com/hashtag/{urllib.parse.quote(re.sub(r'\W', '', termo.lower()))}/shorts"
    ids = []
    for url in (semana, tag):
        try:
            achados = ytdlp("--flat-playlist", "--playlist-end", "50", "-j", url)
            ids += [d["id"] for d in achados if (d.get("duration") or 0) <= MAX_CURTO][:limite]
        except RuntimeError as e:
            aviso(f"  aviso: {url}: {e}")
    return detalhar(list(dict.fromkeys(ids)))


def busca_tiktok(termo, limite):
    d = api("/v1/tiktok/search/keyword", query=termo, date_posted="this-month", sort_by="most-liked", region="BR")
    return [de_tiktok_api(i) for i in d.get("search_item_list", [])][:limite]


def busca_instagram(termo, limite):
    d = api("/v2/instagram/reels/search", query=termo, date_posted="last-month", language="pt", region="BR")
    return [de_instagram_api(i) for i in d.get("reels", [])][:limite]


# ---------- comandos ----------
def endereco(alvo):
    """Aceita 'tiktok:nome', '@nome' com rede ou qualquer link de perfil ou vídeo."""
    m = re.search(r"tiktok\.com/@([\w.\-]+)", alvo)
    if m:
        return f"tiktok:{m[1]}"
    m = re.search(r"youtube\.com/(?:@([\w.\-]+)|channel/(UC[\w-]{22}))", alvo)
    if m:
        return f"youtube:{m[1] or m[2]}"
    m = re.search(r"(?:youtube\.com/(?:shorts/|watch\?v=)|youtu\.be/)([\w-]{11})", alvo)
    if m:
        achado = detalhes(m[1])
        if achado:
            return f"youtube:{achado[0]['autor']}"
    if re.fullmatch(r"(tiktok|youtube|instagram):@?[\w.\-]+", alvo):
        return alvo.replace("@", "")
    raise RuntimeError(f"não entendi {alvo!r}; use um link ou tiktok:nome")


def coletar(nicho=None, limite=20, canais=3):
    cfg, db, erros, resumo = config(), banco(), [], {}
    if not tem_chave():
        aviso("sem SCRAPECREATORS_API_KEY: busca só no YouTube; TikTok por perfil; Instagram fora")

    def uma(tarefa):
        rotulo, fn, *args = tarefa
        try:
            return rotulo, [v for v in fn(*args) if (v["duracao"] or 0) <= MAX_CURTO], None
        except (RuntimeError, subprocess.TimeoutExpired, urllib.error.URLError, KeyError) as e:
            return rotulo, [], f"{rotulo}: {type(e).__name__} {e}"

    def rodada(n, tarefas):
        achados = []
        with ThreadPoolExecutor(4) as ex:  # a rede é paralela; só esta thread escreve no banco
            for rotulo, vs, erro in ex.map(uma, tarefas):
                com_views = [v for v in vs if v["views"] is not None]
                salvar(db, n, com_views)
                resumo[n] = resumo.get(n, 0) + len(com_views)
                aviso(f"  {rotulo}: {erro or f'{len(com_views)} vídeos'}")
                erros.extend([erro] if erro else [])
                achados += vs  # a busca do Instagram vem sem views, mas ainda revela canais
        return achados

    for n, c in cfg.items():
        if nicho not in (None, n):
            continue
        aviso(n)
        buscas = [("youtube", busca_youtube)] + ([("tiktok", busca_tiktok), ("instagram", busca_instagram)] if tem_chave() else [])
        achados = rodada(n, [(f"busca {nome} {t!r}", fn, t, limite) for t in c.get("buscas", []) for nome, fn in buscas])
        perfis = c.get("perfis", [])
        # Um achado de busca só vira "fora da curva" comparado ao próprio canal.
        vistos, novos = {p.lower() for p in perfis}, []
        recentes = [v for v in achados if v["autor"] and v["publicado"] and time.time() - v["publicado"] < 90 * DIA]
        for v in sorted(recentes, key=lambda v: -(v["views"] or v["likes"] or 0)):
            alvo = f"{v['plataforma']}:{v['autor']}"
            if alvo.lower() not in vistos and sum(p.startswith(v["plataforma"] + ":") for p in novos) < canais:
                vistos.add(alvo.lower())
                novos.append(alvo)
        rodada(n, [(p, perfil, p, limite) for p in [*perfis, *novos]])
    return {"videos_por_nicho": resumo, "erros": erros}
