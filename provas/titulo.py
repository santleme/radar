"""Vetor de sentido do título, com a mesma regressão da capa."""
import json, os
from collections import defaultdict
import numpy as np


def modelo():
    from fastembed import TextEmbedding
    return TextEmbedding("sentence-transformers/paraphrase-multilingual-MiniLM-L12-v2", cache_dir=os.environ["CACHE"])


def preparar():
    modelo()


def prever(treino, alvos):
    from sklearn.linear_model import LogisticRegression
    os.environ["HF_HUB_OFFLINE"] = "1"
    arq, todos = os.environ["CACHE"] + "/vetores.json", treino + alvos
    tem = json.load(open(arq)) if os.path.exists(arq) else {}
    faltam = [l for l in todos if l["id"] not in tem]
    if faltam:
        for l, e in zip(faltam, modelo().embed([l["titulo"] or "" for l in faltam], batch_size=128)):
            tem[l["id"]] = [round(float(x), 5) for x in e / np.linalg.norm(e)]
        json.dump(tem, open(arq, "w"))
    E = np.array([tem[l["id"]] for l in todos])
    X, Z, canais, difs, peso = E[:len(treino)], E[len(treino):], defaultdict(list), [], []
    for i, l in enumerate(treino):
        canais[l["canal"]].append(i)
    for c in canais.values():
        pares = [(i, j) for i in c for j in c if treino[i]["alvo"] > treino[j]["alvo"]]
        difs += [X[i] - X[j] for i, j in pares]
        peso += [1 / max(len(pares), 1)] * len(pares)
    difs = np.array(difs)
    m = LogisticRegression(fit_intercept=False, max_iter=2000).fit(np.r_[difs, -difs], np.r_[np.ones(len(difs)), np.zeros(len(difs))], np.r_[peso, peso])
    return Z @ m.coef_[0]
