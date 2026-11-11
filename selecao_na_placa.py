"""Seleção por clique nas peças desenhadas pela placa no Modo leve.

No clique, desenha numa textura fora da tela, do tamanho da região, `desenho_na_placa.desenhar_para_selecao` e lê os
pixels num quadrado de lado 2 × `raio_da_selecao_px` + 1 (`modo_leve` no `dados.json`) em volta do mouse: fica o número
diferente de 0 mais perto do centro (um clique pode cair num vão entre pontos; risco 6). O número (RGBA de 8 bits, byte
menos significativo no vermelho) menos 1 é a posição da peça em `desenho_na_placa.pecas_na_placa()`; sem nenhum número, é
clique fora das peças, que segue para a seleção normal do Blender.

Contrato entre as frentes do Modo leve: a assinatura abaixo é fixa; o corpo é da frente da seleção.
"""
import bpy


def peca_sob_o_mouse(contexto: bpy.types.Context, x_px: int, y_px: int) -> str | None:
    """O nome completo da peça desenhada pela placa sob o ponto (x, y) da região, ou None."""
    raise NotImplementedError
