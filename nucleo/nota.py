"""Quanto cada vídeo passou do normal do próprio canal, e o que os que passaram têm em comum."""
import re, statistics
from math import comb

from .base import DIA, MADURO


def carregar(db, nicho=None):
    sql = """select v.*, m.views, m.likes, m.comentarios, m.shares, m.saves, m.em,
      (select group_concat(nicho) from nicho_video where video=v.id) nichos
      from video v join metrica m on m.video=v.id and m.em=(select max(em) from metrica where video=v.id)
      where m.views is not null and v.publicado is not null"""
    cur = db.execute(sql)
    nomes = [c[0] for c in cur.description]
    todos = [dict(zip(nomes, l)) for l in cur]
    antes = {}
    for video, em, views in db.execute("select video, em, views from metrica order by em"):
        antes.setdefault(video, []).append((em, views))
    por_autor = {}
    for v in todos:
        v["idade"] = max((v["em"] - v["publicado"]) / DIA, 0.01)
        v["ritmo"] = ritmo(antes[v["id"]], v)
        por_autor.setdefault((v["plataforma"], v["autor"]), []).append(v)
    for v in todos:
        pontuar(v, por_autor[(v["plataforma"], v["autor"])] if v["autor"] else [])
    return [v for v in todos if nicho is None or nicho in v["nichos"].split(",")]


def ritmo(medicoes, v):
    """Views por dia desde a medição anterior ÷ média da vida toda. Acima de 1, está acelerando."""
    velhas = [(em, views) for em, views in medicoes if v["em"] - em >= DIA / 8 and views is not None]
    if not velhas:
        return None
    em, views = velhas[-1]
    return round((v["views"] - views) / ((v["em"] - em) / DIA) / max(v["views"] / v["idade"], 1), 2)


def pontuar(v, do_autor):
    """lift = views ÷ mediana dos OUTROS vídeos do autor, de idade parecida quando há amostra."""
    outros = [o for o in do_autor if o["id"] != v["id"]]
    mesma = [o["views"] for o in outros if v["idade"] / 2 <= o["idade"] <= v["idade"] * 2]
    maduros = [o["views"] for o in outros if o["idade"] >= MADURO]
    base, metodo = (mesma, "mesma idade") if len(mesma) >= 5 else (maduros, "vídeos maduros")
    mediana = statistics.median(base) if base else 0
    v["lift"] = round(v["views"] / mediana, 1) if len(base) >= 3 and mediana else None
    v["base"], v["amostra"] = metodo, len(base)
    v["confianca"] = "alta" if len(base) >= 10 else "media" if len(base) >= 5 else "baixa"
    v["views_por_seguidor"] = round(v["views"] / v["seguidores"], 2) if v["seguidores"] else None
    v["shares_por_mil"] = round(1000 * v["shares"] / v["views"], 1) if v["shares"] is not None and v["views"] else None
    v["saves_por_mil"] = round(1000 * v["saves"] / v["views"], 1) if v["saves"] is not None and v["views"] else None


# ---------- o que os vídeos acima do normal têm em comum ----------
def _sem_tags(v):
    return re.sub(r"[#@]\S+", "", v["titulo"]).strip()


def _maiusculas(t):
    letras = [c for c in t if c.isalpha()]
    return len(letras) >= 10 and sum(c.isupper() for c in letras) / len(letras) > 0.7


# Uma linha por hipótese. Para testar outra, acrescente aqui.
PADROES = {
    "título com POV": lambda v: re.search(r"\bpov\b", _sem_tags(v), re.I),
    "título com pergunta": lambda v: "?" in _sem_tags(v),
    "título com superlativo": lambda v: re.search(r"\b(maior|melhor|pior|mais|best|worst|most)\b", _sem_tags(v), re.I),
    "título com número": lambda v: re.search(r"\d", _sem_tags(v)),
    "título com 'quando'": lambda v: re.search(r"\b(quando|when)\b", _sem_tags(v), re.I),
    "título em maiúsculas": lambda v: _maiusculas(_sem_tags(v)),
    "título com riso (😂🤣kkk)": lambda v: re.search(r"[😂🤣]|kkk", v["titulo"], re.I),
    "título com fala entre aspas": lambda v: re.search(r"[\"“”]", _sem_tags(v)),
    "título com até 40 letras": lambda v: len(_sem_tags(v)) <= 40,
    "até 20 s": lambda v: v["duracao"] and v["duracao"] <= 20,
    "de 20 a 45 s": lambda v: v["duracao"] and 20 < v["duracao"] <= 45,
    "mais de 45 s": lambda v: v["duracao"] and v["duracao"] > 45,
}


def padroes(videos):
    """Compara com e sem o traço DENTRO de cada canal, e conta em quantos criadores o traço vence.

    Contar criadores, e não vídeos, impede que um só decida; a mesma pessoa em duas redes vale um voto. 'forte' já desconta
    o fato de várias hipóteses serem testadas de uma vez.
    """
    por_autor = {}
    for v in videos:
        if v["autor"] and v["lift"] and v["idade"] >= MADURO:
            por_autor.setdefault((v["plataforma"], v["autor"]), []).append(v)
    saida = []
    for nome, tem in PADROES.items():
        por_criador, n = {}, 0
        for (_, autor), vs in por_autor.items():
            com = [v["lift"] for v in vs if tem(v)]
            sem = [v["lift"] for v in vs if not tem(v)]
            if len(com) >= 2 and len(sem) >= 2 and statistics.median(sem):
                por_criador.setdefault(autor.lower(), []).append(statistics.median(com) / statistics.median(sem))
                n += len(com)
        razoes = [statistics.median(r) for r in por_criador.values()]
        if len(razoes) < 3:
            continue
        k, total = sum(r > 1 for r in razoes), len(razoes)
        acaso = sum(comb(total, i) for i in range(k, total + 1)) / 2 ** total
        saida.append({"padrao": nome, "efeito": round(statistics.median(razoes), 2), "criadores_a_favor": f"{k}/{total}",
                      "videos": n, "chance_de_ser_acaso": round(acaso, 3), "sinal": "forte" if acaso <= 0.05 / len(PADROES) else "promissor" if acaso <= 0.05 else "fraco"})
    return sorted(saida, key=lambda p: (p["chance_de_ser_acaso"], -p["efeito"]))


def sons(videos):
    """Sons com nome usados por canais diferentes: candidatos para o app na hora de postar."""
    por_som = {}
    for v in videos:
        if v["som"]:
            por_som.setdefault(v["som"], []).append(v)
    saida = [{"som": s, "canais": len({v["autor"] for v in vs}), "videos": len(vs),
              "melhor_lift": max((v["lift"] or 0 for v in vs)), "exemplo": max(vs, key=lambda v: v["views"])["url"]}
             for s, vs in por_som.items()]
    return sorted(saida, key=lambda s: (-s["canais"], -s["melhor_lift"]))
