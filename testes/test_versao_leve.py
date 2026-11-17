import importlib.util
from pathlib import Path

_spec = importlib.util.spec_from_file_location("dados", Path(__file__).parent.parent / "dados.py")
assert _spec is not None and _spec.loader is not None
dados = importlib.util.module_from_spec(_spec)
_spec.loader.exec_module(dados)

LEVE = dados.VersaoLeve(sufixo="-leve", fracao_dos_pontos=0.1, semente=0, titulo_da_lista="", ver_completa="", ver_leve="",
                         sem_pecas="")


def test_leve_e_completa_vao_e_voltam_pelo_caminho_relativo_da_cena() -> None:
    completa = "//../biblioteca/sao-jose/laboratorio-de-estruturas.blend"
    leve = LEVE.leve_de(completa)
    assert leve == "//../biblioteca/sao-jose/laboratorio-de-estruturas-leve.blend"
    assert LEVE.completa_de(leve) == completa


def test_leve_nao_ganha_outro_sufixo_e_completa_nao_perde_o_nome() -> None:
    assert LEVE.leve_de("//../biblioteca/sao-jose/chao-leve.blend") is None
    assert LEVE.completa_de("//../biblioteca/sao-jose/chao.blend") is None
    assert LEVE.leve_de("//../biblioteca/comum/pontos.png") is None
