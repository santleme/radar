"""O mesmo vídeo, do mesmo criador, na outra rede: quem foi melhor lá é apontado como melhor aqui. Não aprende nada."""


def prever(treino, alvos):
    return [l["vezes_tiktok"] for l in alvos]
