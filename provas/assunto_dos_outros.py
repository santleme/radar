"""O assunto que foi bem com outros criadores vai bem com este? Semelhança ao quadrado, para pesar os mais parecidos."""
import math, re, unicodedata
from collections import Counter


def palavras(titulo):
    t = "".join(c for c in unicodedata.normalize("NFD", (titulo or "").lower()) if not unicodedata.combining(c))
    return set(re.findall(r"[a-z0-9]{4,}", t))


def prever(treino, alvos):
    antes = [(l, palavras(l["titulo"])) for l in treino]
    conta = Counter(p for _, ps in antes for p in ps)
    peso = lambda ps: sum(math.log(1 + len(antes) / (1 + conta[p])) ** 2 for p in ps)
    notas = []
    for a in alvos:
        meu, soma, total = palavras(a["titulo"]), 0, 0.3
        for l, ps in antes:
            if l["canal"] != a["canal"] and meu & ps:
                s = peso(meu & ps) / math.sqrt(peso(meu) * peso(ps))
                soma, total = soma + s ** 2 * l["alvo"], total + s ** 2
        notas.append(soma / total)
    return notas
