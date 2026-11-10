"""Complemento do Blender do Filme da Nuvem. Cada parte é um módulo com register e unregister:

- ao_soltar: a coleção marcada (a Sala) chega liberada com Library Override quando é solta do Asset Browser.
- visor: o visor da sala, com as cinco telas lado a lado, como a projeção recebe.
- ao_vivo: as cinco telas do visor desenhadas como a 3D View, no Viewport Shading do artista.
- marcas: as arestas da sala, a letra de cada parede e o teto, desenhados por cima da vista do olho do visor.
- leve: os Pontos na janela, que desenham só uma parte dos pontos das nuvens na janela 3D, sem mudar o render.

Uma parte nova (por exemplo a trava das tomadas no Gitea) entra como outro módulo nesta lista.
"""
from . import ao_soltar, ao_vivo, leve, marcas, visor

PARTES = (ao_soltar, visor, ao_vivo, marcas, leve)


def register() -> None:
    for parte in PARTES:
        parte.register()


def unregister() -> None:
    for parte in reversed(PARTES):
        parte.unregister()
