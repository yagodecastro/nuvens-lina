import importlib.util
from pathlib import Path

import numpy as np

_spec = importlib.util.spec_from_file_location("campo_de_visao", Path(__file__).parent / "complemento" / "campo_de_visao.py")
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


def test_soma_dos_pontos_respeita_o_teto_e_toda_peca_com_pontos_aparece() -> None:
    quantos = campo.quantos_desenhar([1_000_000, 3_000_000, 10], [1.0, 1.0, 1.0], 2_000_000)
    assert sum(quantos) <= 2_000_000 + len(quantos)
    assert all(q >= 1 for q in quantos)
    assert campo.quantos_desenhar([100, 100], [0.5, 1.0], 1_000_000) == [50, 100]


def test_sorteio_e_estavel_e_compactar_guarda_a_caixa() -> None:
    ordem = campo.sorteio(1000, 300, 5)
    assert len(ordem) == 300 and len(set(ordem.tolist())) == 300
    assert (ordem == campo.sorteio(1000, 300, 5)).all()
    pontos = np.random.default_rng(1).random((500, 3)).astype(np.float32) * 10 - 5
    minimo, maximo = pontos.min(0), pontos.max(0)
    unidade = campo.compactar(pontos, minimo, maximo)
    assert unidade.shape == (500, 4) and (unidade[:, 3] == 0).all()
    volta = minimo + unidade[:, :3] / 65535 * (maximo - minimo)
    assert np.abs(volta - pontos).max() < (maximo - minimo).max() / 65535
