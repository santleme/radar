"""O assunto que já foi bem com este mesmo criador vai bem de novo? Palavra que ele usa sempre não conta como assunto."""
import math, re, unicodedata
from collections import Counter, defaultdict


def palavras(titulo):
    t = "".join(c for c in unicodedata.normalize("NFD", (titulo or "").lower()) if not unicodedata.combining(c))
    return set(re.findall(r"[a-z0-9]{4,}", t))


def prever(treino, alvos):
    antes = defaultdict(list)
    for l in treino:
        antes[l["canal"]].append((palavras(l["titulo"]), l["alvo"]))
    notas = []
    for a in alvos:
        meu, dele = palavras(a["titulo"]), antes[a["canal"]]
        conta = Counter(p for ps, _ in dele for p in ps) + Counter(meu)
        peso = lambda ps: sum(math.log((len(dele) + 1) / min(len(dele) + 1, conta[p])) ** 2 for p in ps)
        soma, total = 0, 0.3
        for ps, foi in dele:
            if (junto := peso(meu & ps)):
                s = junto / math.sqrt(peso(meu) * peso(ps))
                soma, total = soma + s * foi, total + s
        notas.append(soma / total)
    return notas
