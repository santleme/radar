"""Vetor CLIP da capa e uma regressão sobre diferenças entre vídeos do mesmo canal."""
import json, os
from collections import defaultdict
import numpy as np


def modelo():
    from fastembed import ImageEmbedding
    return ImageEmbedding("Qdrant/clip-ViT-B-32-vision", cache_dir=os.environ["CACHE"])


def preparar():
    modelo()


def vetores(linhas):
    arq = os.environ["CACHE"] + "/vetores.json"
    tem = json.load(open(arq)) if os.path.exists(arq) else {}
    faltam = [l for l in linhas if l["id"] not in tem]
    if faltam:
        os.environ["HF_HUB_OFFLINE"] = "1"
        for l, e in zip(faltam, modelo().embed([l["capa"] for l in faltam], batch_size=64)):
            tem[l["id"]] = [round(float(x), 5) for x in e / np.linalg.norm(e)]
        json.dump(tem, open(arq, "w"))
    return np.array([tem[l["id"]] for l in linhas])


def prever(treino, alvos):
    from sklearn.linear_model import LogisticRegression
    todos = vetores(treino + alvos)
    X, Z, canais = todos[:len(treino)], todos[len(treino):], defaultdict(list)
    for i, l in enumerate(treino):
        canais[l["canal"]].append(i)
    difs, peso = [], []
    for c in canais.values():
        pares = [(i, j) for i in c for j in c if treino[i]["alvo"] > treino[j]["alvo"]][:200]
        difs += [X[i] - X[j] for i, j in pares]
        peso += [1 / max(len(pares), 1)] * len(pares)
    difs = np.array(difs)
    m = LogisticRegression(fit_intercept=False, max_iter=2000).fit(np.r_[difs, -difs], np.r_[np.ones(len(difs)), np.zeros(len(difs))], np.r_[peso, peso])
    return Z @ m.coef_[0]
