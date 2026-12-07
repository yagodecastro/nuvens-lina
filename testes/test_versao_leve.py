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


VAZIA = dados.VersaoVazia(sufixo="-vazia", propriedade_dos_pontos="", contagem="", aviso_no_render="")


def test_vazia_e_completa_vao_e_voltam_e_nao_confundem_com_a_leve() -> None:
    completa = "//biblioteca\\sao-jose\\capela-realista.blend"
    vazia = VAZIA.vazia_de(completa)
    assert vazia == "//biblioteca\\sao-jose\\capela-realista-vazia.blend"
    assert VAZIA.completa_de(vazia) == completa
    assert VAZIA.vazia_de(vazia) is None
    assert VAZIA.completa_de("//../biblioteca/sao-jose/capela-leve.blend") is None
    assert LEVE.completa_de(vazia) is None


def test_sufixo_da_vazia_e_lido_do_dados_e_difere_do_da_leve() -> None:
    assert dados.versao_vazia().sufixo != dados.versao_leve().sufixo
