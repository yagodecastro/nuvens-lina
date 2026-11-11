"""Desenho das peças pela placa no Modo leve: o que a 3D View, o visor ao vivo e a seleção por clique chamam.

Contrato entre as frentes do Modo leve: as assinaturas abaixo são fixas; o corpo é da frente do desenho. Quem desenha numa
textura fora da tela (o visor, `ao_vivo.py`, e a seleção, `selecao_na_placa.py`) liga a textura e chama estas funções com
as matrizes da câmera dela; nenhuma delas liga ou desliga textura por conta própria.
"""
from dataclasses import dataclass

from mathutils import Matrix


@dataclass(frozen=True)
class Vista:
    """De onde se desenha: a 3D View, uma superfície do visor ou a textura da seleção."""
    matriz_da_vista: Matrix         # mundo para câmera
    matriz_de_projecao: Matrix      # câmera para recorte
    largura_px: int
    altura_px: int
    planos_de_recorte: tuple[tuple[float, float, float, float], ...]   # os do Alt+B, no mundo; vazio sem recorte


def pecas_na_placa() -> list[str]:
    """Os nomes completos (`name_full`) das peças que o Modo leve desenha agora, na ordem em que `desenhar_para_selecao`
    as numera."""
    raise NotImplementedError


def desenhar(vista: Vista) -> None:
    """Desenha as peças na placa, com cor, luz e profundidade, no que estiver ligado."""
    raise NotImplementedError


def desenhar_para_selecao(vista: Vista) -> None:
    """Desenha cada peça com a cor do número dela, sem luz: a peça i de `pecas_na_placa()` sai com o número i + 1 em
    RGBA de 8 bits (byte menos significativo no vermelho); o fundo fica 0. Escreve a profundidade, como `desenhar`."""
    raise NotImplementedError
