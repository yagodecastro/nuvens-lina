import importlib.util
from pathlib import Path

import numpy as np

_spec = importlib.util.spec_from_file_location("vizinhanca", Path(__file__).parent / "complemento" / "vizinhanca.py")
assert _spec is not None and _spec.loader is not None
vizinhanca = importlib.util.module_from_spec(_spec)
_spec.loader.exec_module(vizinhanca)


def bloco_com(pontos: dict[tuple[int, int], int], lado: int = 9) -> np.ndarray:
    numeros = np.zeros((lado, lado), np.uint32)
    for (x, y), numero in pontos.items():
        numeros[y, x] = numero
    return numeros.view(np.uint8).reshape(lado, lado, 4)


def test_o_numero_com_quatro_bytes_volta_inteiro() -> None:
    assert vizinhanca.numero_mais_perto(bloco_com({(4, 4): 0x01020304}), 4, 4) == 0x01020304


def test_fica_o_numero_mais_perto_do_centro_e_vazio_da_zero() -> None:
    assert vizinhanca.numero_mais_perto(bloco_com({(0, 0): 7, (5, 4): 9}), 4, 4) == 9
    assert vizinhanca.numero_mais_perto(bloco_com({}), 4, 4) == 0


def test_a_janela_de_leitura_e_cortada_pela_regiao() -> None:
    assert vizinhanca.janela_de_leitura(1, 1, 4, 100, 50) == (0, 0, 6, 6)
    assert vizinhanca.janela_de_leitura(99, 49, 4, 100, 50) == (95, 45, 5, 5)
    assert vizinhanca.janela_de_leitura(100, 10, 4, 100, 50) is None
