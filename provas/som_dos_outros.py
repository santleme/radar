"""O som que foi bem com outros criadores vai bem com este?"""
from collections import defaultdict


def prever(treino, alvos):
    por_som = defaultdict(list)
    for l in treino:
        if l["som"]:
            por_som[l["som"]].append((l["canal"], l["alvo"]))
    notas = []
    for a in alvos:
        outros = [v for c, v in por_som.get(a["som"], ()) if c != a["canal"]]
        notas.append(sum(outros) / (len(outros) + 1))
    return notas
