"""Legenda, duração e hora de um vídeo de receita dizem se ele vai melhor que os vizinhos do canal? Palavras + regressão, em canais fora do treino."""


def prever(treino, alvos):
    import numpy as np
    from scipy.sparse import csr_matrix, hstack
    from sklearn.feature_extraction.text import TfidfVectorizer
    from sklearn.linear_model import Ridge
    v = TfidfVectorizer(strip_accents="unicode", min_df=4, sublinear_tf=True)

    def extra(ls):
        return csr_matrix([[(l["duracao"] or 45) >= 60, (l["duracao"] or 45) < 25, len(l["titulo"] or "") / 500,
                            np.sin(int(l["hora"] or 0) / 3.82), np.cos(int(l["hora"] or 0) / 3.82)] for l in ls], dtype=float)
    X = hstack([v.fit_transform([l["titulo"] or "" for l in treino]), extra(treino)])
    y = np.clip([l["alvo"] for l in treino], -3, 3)
    return Ridge(alpha=5).fit(X, y).predict(hstack([v.transform([l["titulo"] or "" for l in alvos]), extra(alvos)]))
