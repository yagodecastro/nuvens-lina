import importlib.util
from pathlib import Path

import numpy as np

_spec = importlib.util.spec_from_file_location("niveis", Path(__file__).parent / "complemento" / "niveis.py")
assert _spec is not None and _spec.loader is not None
niveis = importlib.util.module_from_spec(_spec)
_spec.loader.exec_module(niveis)

REGRAS = niveis.RegrasDosNiveis(pontos_por_no=50, nivel_maximo=6, semente=3)


def nuvem(quantos: int) -> np.ndarray:
    """Pontos mais densos num canto, para a árvore descer mais de um lado que do outro."""
    rng = np.random.default_rng(7)
    return (rng.random((quantos, 3)) ** 3 * np.array([40.0, 25.0, 8.0]) - 5.0).astype(np.float32)


def test_hierarquia_guarda_todos_os_pontos_e_cada_no_cabe_no_pai() -> None:
    pontos = nuvem(20_000)
    resultado = niveis.montar(pontos, REGRAS)
    tabela = resultado.tabela

    assert np.array_equal(np.sort(resultado.ordem), np.arange(len(pontos)))
    assert np.array_equal(tabela.inicio, np.concatenate([[0], np.cumsum(tabela.contagem)[:-1]]))
    assert int(tabela.contagem.sum()) == len(pontos)
    assert tabela.pai[0] == -1 and np.all(np.diff(tabela.nivel) >= 0)
    filhos = np.arange(1, len(tabela.pai))
    assert np.all(tabela.pai[filhos] < filhos)
    assert np.all(tabela.nivel[filhos] == tabela.nivel[tabela.pai[filhos]] + 1)
    assert np.all(tabela.minimo[filhos] >= tabela.minimo[tabela.pai[filhos]])
    assert np.all(tabela.maximo[filhos] <= tabela.maximo[tabela.pai[filhos]])
    reordenados = pontos[resultado.ordem]
    for i in range(len(tabela.inicio)):
        dele = reordenados[tabela.inicio[i]:tabela.inicio[i] + tabela.contagem[i]]
        assert np.all(dele >= tabela.minimo[i]) and np.all(dele <= tabela.maximo[i])
    assert tabela.nivel.max() > 1


def test_mesma_semente_da_mesma_ordem() -> None:
    pontos = nuvem(5_000)
    assert np.array_equal(niveis.montar(pontos, REGRAS).ordem, niveis.montar(pontos, REGRAS).ordem)


def test_tabela_volta_igual_da_propriedade() -> None:
    tabela = niveis.montar(nuvem(5_000), REGRAS).tabela
    volta = niveis.Tabela.de_propriedade(tabela.para_propriedade())
    for chave in niveis.CHAVES[1:]:
        assert np.array_equal(getattr(volta, chave), getattr(tabela, chave)), chave
        assert getattr(volta, chave).dtype == getattr(tabela, chave).dtype, chave


def test_compactar_erra_menos_de_um_passo_de_16_bits() -> None:
    pontos = nuvem(10_000)
    minimo, maximo = pontos.min(0), pontos.max(0)
    volta = niveis.descompactar(niveis.compactar(pontos, minimo, maximo), minimo, maximo)
    passo = (maximo.astype(np.float64) - minimo) / 65535
    assert np.all(np.abs(volta.astype(np.float64) - pontos) < passo)
