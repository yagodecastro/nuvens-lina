import importlib.util
from pathlib import Path

import numpy as np
import pytest

RAIZ = Path(__file__).parent.parent


def _modulo(nome: str):
    spec = importlib.util.spec_from_file_location(nome, RAIZ / f"{nome}.py")
    assert spec is not None and spec.loader is not None
    modulo = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(modulo)
    return modulo


teto = _modulo("teto")
campo = _modulo("campo_de_visao")

DEGRAUS = (0.001, 0.002, 0.005, 0.01, 0.02, 0.05, 0.1, 0.2, 0.35, 0.5, 0.75, 1.0)
GERADORES = teto.Geradores(("MESH", "POINTCLOUD"), ("GeometryNodeInstanceOnPoints", "GeometryNodeMeshToPoints"))


def test_objeto_que_gera_pontos_e_malha_so_de_vertices_ou_nuvem_com_no_que_gera() -> None:
    esferas = {"NodeGroupInput", "GeometryNodeInstanceOnPoints", "GeometryNodeMeshIcoSphere"}
    assert teto.gera_pontos("MESH", 0, 0, esferas, GERADORES)
    assert teto.gera_pontos("POINTCLOUD", 0, 0, {"GeometryNodeMeshToPoints"}, GERADORES)
    # A malha com faces perderia as faces na redução, que a troca pelos vértices que ficam.
    assert not teto.gera_pontos("MESH", 12, 6, esferas, GERADORES)
    assert not teto.gera_pontos("MESH", 0, 0, {"GeometryNodeSetPosition"}, GERADORES)
    assert not teto.gera_pontos("CURVES", 0, 0, esferas, GERADORES)


def test_teto_divide_o_que_sobra_depois_das_pecas_fixas() -> None:
    assert teto.fator([teto.Pedido(5e6, False), teto.Pedido(4e6, True)], 20e6) == 1.0
    assert teto.fator([teto.Pedido(30e6, False), teto.Pedido(5e6, True)], 20e6) == pytest.approx(0.5)
    assert teto.fator([teto.Pedido(30e6, False), teto.Pedido(25e6, True)], 20e6) == 0.0
    assert teto.fator([teto.Pedido(25e6, True)], 20e6) == 1.0   # nada a reduzir
    assert teto.fator([], 20e6) == 1.0


def test_com_o_teto_apertando_a_reducao_desce_ao_degrau_e_a_soma_nao_passa_dele() -> None:
    assert campo.parte_da_reducao(0.3, 1.0, DEGRAUS) == 0.35   # sem o teto, como antes: o degrau acima
    assert campo.parte_da_reducao(1.0, 0.0175, DEGRAUS) == 0.01
    assert campo.parte_da_reducao(1.0, 0.0, DEGRAUS) == 0.001   # nunca abaixo do primeiro degrau
    # O Sertão do Leo de 04/12/2026: 6,76 bilhões de pontos no render; teto de 20 milhões.
    pedidos = [6.76e9]
    fator = teto.fator([teto.Pedido(p, False) for p in pedidos], 20e6)
    parte = campo.parte_da_reducao(1.0, fator, DEGRAUS)
    assert sum(p * parte for p in pedidos) <= 20e6


def test_multiplicador_conta_os_pontos_que_a_reducao_deixou() -> None:
    assert teto.pontos_que_ficam(1000, 0.001) == 1
    assert teto.pontos_que_ficam(0, 0.5) == 1
    assert teto.multiplicador(saida=61 * 480, entrada=480_000, parte=0.001) == 61.0
    assert teto.multiplicador(saida=5_359_718, entrada=5_359_718, parte=None) == 1.0
    with pytest.raises(ValueError):
        teto.multiplicador(saida=10, entrada=0, parte=None)


def test_distancia_ate_as_caixas_no_mundo_pelo_olho_mais_perto() -> None:
    minimos, maximos = np.array([[0.0, 0, 0], [0, 0, 0]]), np.array([[1.0, 1, 1], [1, 1, 1]])
    modelos = np.array([np.eye(4), np.eye(4)])
    modelos[1, :3, 3] = (10, 0, 0)
    modelos[1, :3, :3] *= 2
    lo, hi = campo.caixas_no_mundo(minimos, maximos, modelos)
    assert np.allclose(lo[1], (10, 0, 0)) and np.allclose(hi[1], (12, 2, 2))
    distancias = campo.distancias_ate_as_caixas(np.array([[-3.0, 0.5, 0.5], [15.0, 1.0, 1.0]]), lo, hi)
    assert np.allclose(distancias, (3.0, 3.0))


def test_peca_sem_cor_recebe_a_cor_do_material_em_srgb() -> None:
    cinza = (0.8, 0.8, 0.8)
    vista = teto.cor_do_material("viewport_display", (0.214, 0.5, 1.0, 1.0), None, cinza)
    assert np.allclose(vista, (0.5, 0.7354, 1.0, 1.0), atol=1e-3)
    base = teto.cor_do_material("cor_base", (1.0, 1.0, 1.0, 1.0), (0.0, 0.0, 0.0, 1.0), cinza)
    assert np.allclose(base, (0.0, 0.0, 0.0, 1.0))
    assert np.allclose(teto.cor_do_material("cor_base", None, None, cinza)[:3], teto.linear_para_srgb(np.array(cinza)))
    with pytest.raises(ValueError):
        teto.cor_do_material("cor_base", (1.0, 1.0, 1.0, 1.0), None, cinza)   # Base Color ligada a um nó
    with pytest.raises(ValueError):
        teto.cor_do_material("outra", (1.0, 1.0, 1.0, 1.0), None, cinza)


LIBERACAO = teto.Liberacao("{quantos} liberados: {nomes}", "{quantos} sem liberar: {nomes}", "sem coleção", 2, "e mais {resto}", "Modo leve", 90)
AO_DESLIGAR = teto.AoDesligar("Desligar?", "Desligar", "desliga", "Tudo volta inteiro.", "Cerca de {pontos} mi.",
                              "Pelo menos {pontos} mi.", "Passa do teto ({teto} mi).", 400)


def test_aviso_da_liberacao_diz_quantos_e_quais() -> None:
    assert teto.aviso_da_liberacao(["Vila · 5"], LIBERACAO) == "1 liberados: Vila · 5"
    assert teto.aviso_da_liberacao(["a", "b", "c", "d"], LIBERACAO) == "4 liberados: a, b, e mais 2"
    assert teto.aviso_de_falha([("a", "sem coleção")], LIBERACAO) == "1 sem liberar: a (sem coleção)"


def test_confirmacao_ao_desligar_diz_os_pontos_e_avisa_da_memoria_acima_do_teto() -> None:
    assert teto.linhas_ao_desligar(None, False, 20e6, AO_DESLIGAR) == ["Tudo volta inteiro."]
    assert teto.linhas_ao_desligar(5e6, False, 20e6, AO_DESLIGAR) == ["Tudo volta inteiro.", "Cerca de 5.0 mi."]
    linhas = teto.linhas_ao_desligar(6.76e9, True, 20e6, AO_DESLIGAR)
    assert linhas == ["Tudo volta inteiro.", "Pelo menos 6 760.0 mi.", "Passa do teto (20 mi)."]
