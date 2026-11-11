"""Seleção por clique nas peças desenhadas pela placa no Modo leve.

No clique, desenha numa textura fora da tela, do tamanho da região, `desenho_na_placa.desenhar_para_selecao` e lê o pixel
sob o mouse: o número dele (RGBA de 8 bits, byte menos significativo no vermelho) menos 1 é a posição da peça em
`desenho_na_placa.pecas_na_placa()`; 0 é clique fora das peças, que segue para a seleção normal do Blender.

Contrato entre as frentes do Modo leve: a assinatura abaixo é fixa; o corpo é da frente da seleção.
"""
import bpy


def peca_sob_o_mouse(contexto: bpy.types.Context, x_px: int, y_px: int) -> str | None:
    """O nome completo da peça desenhada pela placa sob o ponto (x, y) da região, ou None."""
    raise NotImplementedError
