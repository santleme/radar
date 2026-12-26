"""A legenda abre ou contém "POV": vale mais que o resto do canal? Nicho de futebol."""


def prever(treino, alvos):
    return ["pov" in l["titulo"].lower() for l in alvos]
