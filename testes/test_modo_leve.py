import importlib.util
from itertools import pairwise
from pathlib import Path

import numpy as np

_spec = importlib.util.spec_from_file_location("campo_de_visao", Path(__file__).parent.parent / "campo_de_visao.py")
assert _spec is not None and _spec.loader is not None
campo = importlib.util.module_from_spec(_spec)
_spec.loader.exec_module(campo)


def projecao_e_vista() -> np.ndarray:
    """Uma câmera na origem olhando para -Z, campo de 90 graus, no formato do OpenGL."""
    perto, longe = 0.1, 100.0
    return np.array([[1, 0, 0, 0], [0, 1, 0, 0], [0, 0, (longe + perto) / (perto - longe), 2 * longe * perto / (perto - longe)],
                     [0, 0, -1, 0]], np.float64)


def caixa_em(centro: tuple[float, float, float], lado: float = 1.0) -> np.ndarray:
    c = np.array(centro, np.float64)
    return campo.cantos_da_caixa(c - lado / 2, c + lado / 2, np.eye(4))


def test_caixa_atras_ou_ao_lado_da_camera_fica_fora_e_a_da_frente_dentro() -> None:
    planos = campo.planos_do_campo(projecao_e_vista())
    assert not campo.caixa_fora(planos, caixa_em((0, 0, -10)))
    assert campo.caixa_fora(planos, caixa_em((0, 0, 10)))
    assert campo.caixa_fora(planos, caixa_em((50, 0, -10)))
    assert not campo.caixa_fora(planos, caixa_em((10.2, 0, -10)))   # a quina de dentro ainda aparece


def test_recorte_do_alt_b_tira_a_caixa_do_lado_de_fora_do_plano() -> None:
    planos = np.vstack([campo.planos_do_campo(projecao_e_vista()), [[1.0, 0.0, 0.0, 0.0]]])   # só x >= 0
    assert campo.caixa_fora(planos, caixa_em((-3, 0, -10)))
    assert not campo.caixa_fora(planos, caixa_em((3, 0, -10)))


def test_pontos_de_longe_sao_parte_dos_de_perto_e_a_parte_cai_sem_salto() -> None:
    sorte = campo.sorte_de_cada_ponto(200_000, 7)
    assert (sorte == campo.sorte_de_cada_ponto(200_000, 7)).all()
    longe, perto = sorte < 0.05 * 65536, sorte < 0.4 * 65536
    assert (perto[longe]).all()
    assert abs(longe.mean() - 0.05) < 0.005
    partes = [campo.parte_pela_distancia(d, 15.0, 0.05) for d in np.linspace(0, 200, 2001)]
    assert partes[0] == 1.0 and partes[-1] == 0.05
    assert all(a >= b for a, b in pairwise(partes))
    assert max(abs(a - b) for a, b in pairwise(partes)) < 0.02
    com_perto = [campo.parte_pela_distancia(d, 15.0, 0.05, 0.5) for d in np.linspace(0, 200, 2001)]
    assert com_perto[0] == 0.5 and com_perto[-1] == 0.05 and all(a >= b for a, b in pairwise(com_perto))
    assert campo.parte_pela_distancia(500.0, 15.0, 0.5, 0.2) == 0.2   # a de longe não passa da de perto
    acumulado = campo.acumulado_da_sorte(sorte)
    assert campo.pontos_ate(acumulado, 1.0) == 200_000
    assert campo.pontos_ate(acumulado, 0.05) == int(longe.sum())


def test_compactar_guarda_a_caixa() -> None:
    pontos = np.random.default_rng(1).random((500, 3)).astype(np.float32) * 10 - 5
    minimo, maximo = pontos.min(0), pontos.max(0)
    unidade = campo.compactar(pontos, minimo, maximo)
    assert unidade.shape == (500, 4) and (unidade[:, 3] == 0).all()
    volta = minimo + unidade[:, :3] / 65535 * (maximo - minimo)
    assert np.abs(volta - pontos).max() < (maximo - minimo).max() / 65535
