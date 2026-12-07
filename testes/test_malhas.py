import importlib.util
import os
from pathlib import Path

_spec = importlib.util.spec_from_file_location("dados", Path(__file__).parent.parent / "dados.py")
assert _spec is not None and _spec.loader is not None
dados = importlib.util.module_from_spec(_spec)
_spec.loader.exec_module(dados)

MALHAS = dados.malhas()


def test_toda_peca_com_malha_aponta_para_um_arquivo() -> None:
    assert MALHAS.pecas
    assert set(MALHAS.pecas.values()) <= set(MALHAS.arquivos)


def test_a_chave_vem_do_nome_do_objeto_com_ou_sem_a_biblioteca() -> None:
    nome = next(iter(MALHAS.pecas))
    assert MALHAS.chave_da_peca(nome) == MALHAS.pecas[nome]
    assert MALHAS.chave_da_peca(f"{nome} [{nome}.blend]") == MALHAS.pecas[nome]
    assert MALHAS.chave_da_peca("nao-e-uma-peca-com-malha") is None


def test_o_arquivo_da_malha_fica_ao_lado_da_biblioteca_pela_pasta_do_json() -> None:
    chave = next(iter(MALHAS.arquivos))
    caminho = MALHAS.caminho("/drive/BLENDER/biblioteca/base-aerea", chave)
    esperado = os.path.normpath(os.path.join("/drive/BLENDER/biblioteca/base-aerea", MALHAS.pasta, MALHAS.arquivos[chave].arquivo))
    assert caminho == esperado
