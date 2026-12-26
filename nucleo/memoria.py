"""Memória única: tudo que foi visto, medido e anotado. O agente pergunta em SQL; aqui não há opinião."""
import json, re, sqlite3, statistics, time
from bisect import bisect_left
from collections import defaultdict

from .base import APOSTAS, DADOS, DIA, EXPERIMENTOS, POSTS, PRODUCOES, RAIZ, REFS, SABER, ler

BANCO = DADOS / "radar.db"


def banco():
    DADOS.mkdir(parents=True, exist_ok=True)
    db = sqlite3.connect(BANCO, timeout=30)
    db.executescript("""
    create table if not exists video(id text primary key, plataforma text, autor text, url text, titulo text,
      publicado real, duracao real, seguidores integer, som text, capa text,
      data_exata integer, ordem integer);
    create table if not exists metrica(video text, em real, views integer, likes integer, comentarios integer,
      shares integer, saves integer, primary key(video, em));
    create table if not exists achado(termo text, video text, em real, primary key(termo, video));
    create table if not exists leitura(alvo text primary key, em real);
    create table if not exists comentario(video text, texto text, likes integer);
    create table if not exists replay(video text, segundo real, intensidade real);
    create table if not exists mostrado(video text primary key, em real);
    """)
    return db


def salvar(db, videos, termo=None):
    agora = time.time()
    for v in videos:
        db.execute("""insert into video(id,plataforma,autor,url,titulo,publicado,duracao,seguidores,som,capa,data_exata,ordem)
          values(:id,:plataforma,:autor,:url,:titulo,:publicado,:duracao,:seguidores,:som,:capa,:data_exata,:ordem)
          on conflict(id) do update set titulo=coalesce(excluded.titulo,titulo), autor=coalesce(excluded.autor,autor),
          publicado=case when excluded.data_exata then excluded.publicado else coalesce(publicado,excluded.publicado) end,
          data_exata=max(coalesce(data_exata,0),coalesce(excluded.data_exata,0)), ordem=coalesce(excluded.ordem,ordem), duracao=coalesce(excluded.duracao,duracao), url=coalesce(excluded.url,url),
          seguidores=coalesce(excluded.seguidores,seguidores), som=coalesce(excluded.som,som), capa=coalesce(excluded.capa,capa)""", v)
        if v["views"] is not None:
            numeros = (v["views"], v["likes"], v["comentarios"], v["shares"], v["saves"])
            antes = db.execute("select em, views, likes, comentarios, shares, saves from metrica where video=? order by em desc limit 2", (v["id"],)).fetchall()
            if len(antes) == 2 and antes[0][1:] == antes[1][1:] == numeros:  # parado: basta saber desde quando e até quando
                db.execute("update metrica set em=? where video=? and em=?", (agora, v["id"], antes[0][0]))
            else:
                db.execute("insert or replace into metrica values(?,?,?,?,?,?,?)", (v["id"], agora, *numeros))
        for tabela in ("comentario", "replay"):
            if v.get(tabela):
                db.execute(f"delete from {tabela} where video=?", (v["id"],))
                db.executemany(f"insert into {tabela} values(?,?,?)", [(v["id"], *x) for x in v[tabela]])
        if termo:
            db.execute("insert or ignore into achado values(?,?,?)", (termo, v["id"], agora))
    db.commit()


ESQUEMA = {
    "videos": "id, rede, canal, url, titulo, publicado (data; nula se a rede não mostrou), data_exata (0: estimada de 'há 2 semanas'), "
              "idade_dias (na última medição), ordem (lugar no canal, 0 é o mais novo; só YouTube, serve quando falta a data), "
              "views, likes, comentarios, shares, saves, duracao, seguidores, som, medido_ha_h, medidas, "
              "ganho_dia (views por dia desde a leitura de pelo menos 1 h antes da última), ganho_em_h (tamanho dessa janela; curta e com views arredondadas engana), canal_n (outros vídeos conhecidos do canal), "
              "canal_mediana (views medianas desses outros), vezes (views / canal_mediana), posicao (0 a 1 dentro do canal)",
    "medicoes": "video, em (unix), views, likes, comentarios, shares, saves; quando nada muda, ficam só a primeira e a última leitura daquele valor",
    "achados": "termo, video, em: que busca trouxe cada vídeo",
    "tags": "video, tag",
    "notas": "video, folha, grupo, campo, valor: o que agentes viram em cada vídeo, com os campos que inventaram",
    "falas": "video, segundo, fala: dos vídeos que já passaram por dissect",
    "comentarios": "video, texto, likes: os mais votados, dos vídeos lidos um a um (buscar <id> ou dissect); só YouTube",
    "replay": "video, segundo, intensidade: quanto cada trecho foi revisto, sendo 1 o mais revisto do próprio vídeo; não é retenção; só YouTube com muitas views",
    "apostas": "aposta, afirma, chance, feita, vence, modelo, aconteceu (nulo enquanto aberta), anulada (venceu sem dado para julgar)",
    "posts": "video, url, producao, versao, hook, postado: os nossos",
    "painel": "url, em (unix), campo, valor: o que só o dono da conta vê (retenção, tempo assistido, views do Instagram), com os nomes que o agente deu",
}


SQL_POSTS = """select p.producao, p.versao, p.hook, p.url, p.postado, coalesce(v.views, (select valor from painel where url=p.url and campo='views' order by em desc limit 1)) views, v.idade_dias, v.vezes, v.posicao,
  v.canal_n, v.canal_mediana from posts p left join videos v on v.id=p.video"""


def tabela_videos(db):
    nomes = ["id", "rede", "canal", "url", "titulo", "publicado", "duracao", "seguidores", "som", "data_exata", "ordem"]
    medicoes = defaultdict(list)
    for linha in db.execute("select video, em, views, likes, comentarios, shares, saves from metrica order by em"):
        medicoes[linha[0]].append(linha[1:])
    videos, canais, agora = [], defaultdict(list), time.time()
    for l in db.execute("select id, plataforma, autor, url, titulo, publicado, duracao, seguidores, som, data_exata, ordem from video"):
        v, ms = dict(zip(nomes, l)), medicoes.get(l[0])
        if not ms:
            continue
        em, v["views"], v["likes"], v["comentarios"], v["shares"], v["saves"] = ms[-1]
        v.update(medidas=len(ms), medido_ha_h=round((agora - em) / 3600, 1), ganho_dia=None, ganho_em_h=None,
                 idade_dias=round((em - v["publicado"]) / DIA, 2) if v["publicado"] else None,
                 data_exata=int(v["rede"] == "tiktok" or bool(v["data_exata"])) if v["publicado"] else None)
        v["publicado"] = time.strftime("%Y-%m-%d %H:%M" if v["data_exata"] else "%Y-%m-%d", time.localtime(v["publicado"])) if v["publicado"] else None
        # Leituras quase juntas só mostram arredondamento: a página diz "104 mil", o yt-dlp diz 104.312.
        antes = next((m for m in reversed(ms) if em - m[0] >= 3600), None)
        if antes:
            v.update(ganho_dia=round((v["views"] - antes[1]) / ((em - antes[0]) / DIA)), ganho_em_h=round((em - antes[0]) / 3600, 1))
        videos.append(v)
        canais[(v["rede"], v["canal"])].append(v["views"])
    for vs in canais.values():
        vs.sort()
    for v in videos:
        outros = list(canais[(v["rede"], v["canal"])]) if v["canal"] else [v["views"]]
        outros.remove(v["views"])
        mediana = statistics.median(outros) if outros else None
        v.update(canal_n=len(outros), canal_mediana=mediana, vezes=round(v["views"] / mediana, 2) if mediana else None,
                 posicao=round(bisect_left(outros, v["views"]) / len(outros), 3) if outros else None)
    return videos


def folhas():
    return {f.stem: json.loads(f.read_text()) for f in sorted(EXPERIMENTOS.glob("*.json"))}


def apostas():
    return {f.stem: json.loads(f.read_text()) for f in sorted(APOSTAS.glob("*.json"))}


def aberta():
    """Cópia em memória, só para leitura: uma consulta errada não estraga nada."""
    db, mem = banco(), sqlite3.connect(":memory:")

    def criar(nome, colunas, linhas):
        mem.execute(f"create table {nome}({', '.join(colunas)})")
        mem.executemany(f"insert into {nome} values({','.join('?' * len(colunas))})", linhas)

    colunas = re.findall(r"(\w+)(?: \([^)]*\))?(?:,|$)", ESQUEMA["videos"])
    videos = tabela_videos(db)
    criar("videos", colunas, ([v[c] for c in colunas] for v in videos))
    criar("medicoes", ["video", "em", "views", "likes", "comentarios", "shares", "saves"], db.execute("select * from metrica"))
    criar("achados", ["termo", "video", "em"], db.execute("select * from achado"))
    criar("tags", ["video", "tag"], {(v["id"], t) for v in videos for t in re.findall(r"#(\w+)", (v["titulo"] or "").lower())})
    criar("notas", ["video", "folha", "grupo", "campo", "valor"],
          ((v["id"], nome, v.get("grupo"), c, x if isinstance(x, (int, float, str)) else json.dumps(x, ensure_ascii=False))
           for nome, f in folhas().items() for v in f["videos"] for c, x in v.get("notas", {}).items()))
    criar("posts", ["video", "url", "producao", "versao", "hook", "postado"],
          ((p.get("video"), u, p["producao"], p["versao"], p.get("hook"), p["postado"]) for u, p in ler(POSTS, {}).items()))
    criar("painel", ["url", "em", "campo", "valor"], ((u, n["em"], c, x) for u, p in ler(POSTS, {}).items() for n in p.get("painel", []) for c, x in n.items() if c != "em"))
    criar("apostas", ["aposta", "afirma", "chance", "feita", "vence", "modelo", "aconteceu", "anulada"],
          ((n, a["afirma"], a["chance"], a["feita"], a["vence"], a.get("modelo"), a.get("aconteceu"), a.get("anulada", False)) for n, a in apostas().items()))
    fichas = {f.parent.name.replace("_", ":", 1): json.loads(f.read_text()) for f in REFS.glob("*/ficha.json")}
    criar("falas", ["video", "segundo", "fala"], ((i, *p) for i, f in fichas.items() for p in f["falas"]))
    criar("comentarios", ["video", "texto", "likes"], db.execute("select * from comentario"))
    criar("replay", ["video", "segundo", "intensidade"], db.execute("select * from replay"))
    db.close()
    mem.commit()
    mem.execute("pragma query_only=on")
    mem.set_authorizer(lambda acao, *_: sqlite3.SQLITE_DENY if acao in (sqlite3.SQLITE_ATTACH, sqlite3.SQLITE_PRAGMA) else sqlite3.SQLITE_OK)
    return mem


def marcar_vistos(ids):
    """O agente acabou de ver os números destes vídeos, então um palpite sobre eles não seria às cegas."""
    db = banco()
    db.executemany("insert or replace into mostrado values(?,?)", [(i, time.time()) for i in ids])
    db.commit()


def consultar(sql, mem=None):
    cur = (mem or aberta()).execute(sql)
    nomes = [c[0] for c in cur.description or []]
    return [dict(zip(nomes, l)) for l in cur]


def indice(texto):
    """Títulos, parágrafos e itens do SABER.md. De um item que abre em negrito fica só o negrito; o resto se lê no arquivo."""
    itens = []
    for linha in texto.splitlines():
        if itens and linha.startswith("  "):
            itens[-1] += " " + linha.strip()
        elif linha.strip():
            itens.append(linha)
    return [re.sub(r"^- \*\*(.+?)\*\*.*", r"- \1", i) for i in itens]


EXEMPLOS = {
    "o que está crescendo agora, em relação ao tamanho do canal":
        "select id, canal, titulo, views, ganho_dia, ganho_em_h, round(1.0*ganho_dia/canal_mediana,1) canais_por_dia, vezes, idade_dias from videos where ganho_dia>0 and canal_n>8 and canal_mediana>500 order by canais_por_dia desc limit 20",
    "recentes de um tema, com o lugar de cada um no próprio canal":
        "select id, v.canal, titulo, views, vezes, canal_n, idade_dias from achados join videos v on id=video where termo='academia' and idade_dias<15 order by vezes desc limit 20",
    "com que frequência um vídeo passa de 1, 2 e 5 vezes o normal do canal, fora os mais novos (o TikTok não tem ordem, então vai pela idade)":
        "select rede, count(*) n, avg(vezes>1) acima, avg(vezes>2) dobro, avg(vezes>5) estouro from videos where canal_n>12 and (ordem between 3 and 40 or rede='tiktok' and idade_dias>3) group by rede",
    "para apostar em um post que ainda vai sair, com --reler producao/versao":
        "select v.vezes>1 from posts p join videos v on v.id=p.video where p.producao='nome' and p.versao='a'",
    "o que passou do normal do canal nesta semana":
        "select id, canal, titulo, views, vezes, canal_n, canal_mediana, idade_dias from videos where idade_dias<7 and canal_n>8 order by vezes desc limit 20",
    "assuntos que aparecem em canais diferentes":
        "select tag, count(distinct canal) canais, count(*) videos, max(vezes) from tags join videos on id=video where idade_dias<7 group by tag having canais>2 order by canais desc limit 30",
    "o mesmo vídeo nas duas redes (antes: buscar youtube:nome tiktok:nome)":
        "with v as (select id, rede, lower(canal) c, substr(lower(titulo),1,24) k, vezes, count(*) n from videos where length(titulo)>=24 group by 2,3,4 having n=1) "
        "select t.id no_tiktok, y.id no_youtube, t.vezes vezes_tiktok, y.vezes vezes_youtube from v t join v y using(c,k) where t.rede='tiktok' and y.rede='youtube' order by t.vezes desc limit 20",
    "folha às cegas: um estouro por canal e o vídeo comum mais próximo dele na ordem do canal, para comparar a mesma época":
        "with e as (select * from (select *, row_number() over(partition by rede, canal order by vezes desc) r from videos where canal_n>12 and canal_mediana>1000 and ordem is not null) where r=1 and vezes>5 order by random() limit 9) "
        "select id, 'estouro' grupo from e union all select id, 'comum' from (select v.id, row_number() over(partition by v.rede, v.canal order by abs(v.ordem-e.ordem)) r from videos v join e on e.canal=v.canal and e.rede=v.rede and e.id<>v.id where v.vezes between 0.5 and 2) where r=1",
}


def resumo():
    """O ponto de partida do agente: o que já se sabe, de quando é, e como perguntar."""
    mem = aberta()

    def linhas(sql):
        return consultar(sql, mem)

    return {
        "raiz": str(RAIZ),
        "saber (só as afirmações; números e ressalvas em SABER.md)": indice(SABER.read_text()) if SABER.exists() else None,
        "apostas_abertas": linhas("select aposta, afirma, chance, modelo, coalesce(datetime(vence,'unixepoch','localtime'),'conta a partir do post') vence, vence<strftime('%s','now')+0 ja_da_para_medir from apostas where aconteceu is null and not anulada order by vence"),
        "producoes": [{"producao": f.parent.name, "hook": (r := json.loads(f.read_text())).get("hook"), "versoes": list(r["versoes"]), "prontas": sorted(m.stem for m in f.parent.glob("*.mp4"))}
                      for f in sorted(PRODUCOES.glob("*/roteiro.json"))],
        "nossos_clipes": sorted(str(f.relative_to(RAIZ)) for f in (RAIZ / "meus-videos").rglob("*.*") if f.name != ".gitkeep"),
        "redes": linhas("select rede, count(*) videos, count(distinct canal) canais, round(min(medido_ha_h),1) ultima_medicao_ha_h, sum(medidas>1) medidos_mais_de_uma_vez from videos group by rede"),
        "buscas_feitas [termo, videos, ha_h]": [list(l.values()) for l in linhas("select termo, count(*), round((strftime('%s','now')-max(em))/3600.0,1) from achados where em>0 group by termo order by max(em) desc limit 40")],
        "folhas": [{"folha": n, "pergunta": f["pergunta"], "videos": len(f["videos"]), "pontaria": f.get("pontaria")} for n, f in folhas().items()],
        "campos_ja_anotados": linhas("select campo, count(distinct valor) valores, count(distinct video) videos from notas group by campo order by videos desc"),
        "posts_nossos": linhas(SQL_POSTS),
        "tabelas": ESQUEMA, "exemplos_de_sql": list(EXEMPLOS),
    }
