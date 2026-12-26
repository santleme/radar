"""A legenda abre com "E se": vale mais que o resto do canal? Nicho de futebol."""


def prever(treino, alvos):
    return [l["titulo"].lower().startswith("e se ") for l in alvos]
