"""A legenda é uma pergunta: vale mais que o resto do canal? Nicho de futebol."""


def prever(treino, alvos):
    return ["?" in l["titulo"] for l in alvos]
