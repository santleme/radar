"""Controle: só a idade do vídeo no canal. Se um previsor não passa disto, ele não aprendeu nada sobre o conteúdo."""


def prever(treino, alvos):
    return [l["idade"] for l in alvos]
