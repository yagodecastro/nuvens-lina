"""Quando o resultado dos efeitos de uma peça pode ir para a placa, e quando a leitura que foi para lá ficou velha. Sem bpy,
para testar sem o Blender.

A peça com efeito é lida (`desenho_na_placa.preparar`, com o grafo) do resultado dos modificadores, não da malha crua. Essa
leitura só vale enquanto o Blender não refizer a geometria da peça: o `modo_leve` conta cada vez que ele a refaz (`refeita`),
e a leitura guarda a contagem em que foi feita (`marcar_lida`). A peça só é lida de novo depois de `repouso_s` segundos sem
ser refeita (`parada`): enquanto o artista arrasta um valor ou a animação toca, a geometria muda a cada quadro e ler a cada
quadro custaria mais do que o Geometry Nodes."""
from dataclasses import dataclass

SEM_LEITURA = -1


@dataclass
class Leitura:
    versao: int = 0                     # quantas vezes o Blender refez a geometria da peça
    lida: int = SEM_LEITURA             # a `versao` em que a placa recebeu o resultado; SEM_LEITURA se nunca
    mudou_em: float = float("-inf")     # quando a geometria foi refeita pela última vez (relógio monotônico, em segundos)

    def refeita(self, agora: float) -> None:
        self.versao += 1
        self.mudou_em = agora

    def em_dia(self) -> bool:
        """A placa tem o resultado dos efeitos como a peça está agora."""
        return self.lida == self.versao

    def marcar_lida(self) -> None:
        self.lida = self.versao

    def esquecer(self) -> None:
        self.lida = SEM_LEITURA

    def parada(self, agora: float, repouso_s: float) -> bool:
        """A geometria não é refeita há pelo menos `repouso_s` segundos."""
        return agora - self.mudou_em >= repouso_s
