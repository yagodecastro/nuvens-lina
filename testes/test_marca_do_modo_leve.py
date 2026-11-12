import importlib.util
from pathlib import Path

_spec = importlib.util.spec_from_file_location("marca_do_modo_leve", Path(__file__).parent / "complemento" / "marca_do_modo_leve.py")
assert _spec is not None and _spec.loader is not None
marca = importlib.util.module_from_spec(_spec)
_spec.loader.exec_module(marca)


def test_devolve_so_o_campo_que_ainda_esta_como_o_modo_leve_deixou() -> None:
    antes = marca.Marca("override", modificador=True, display="WIRE")
    # O artista mudou o Display As depois de aplicada: o modificador ainda está desligado pelo Modo leve e volta.
    assert marca.o_que_devolver(antes, marca.Agora(False, "TEXTURED", False)) == marca.Devolucao(modificador=True)
    assert marca.o_que_devolver(antes, marca.Agora(False, "BOUNDS", False)) == marca.Devolucao(modificador=True, display="WIRE")
    assert marca.o_que_devolver(antes, marca.Agora(True, "TEXTURED", False)) == marca.Devolucao()
    vinculada = marca.Marca("vinculada")
    assert marca.o_que_devolver(vinculada, marca.Agora(True, "TEXTURED", True)) == marca.Devolucao(oculto=False)
    assert marca.o_que_devolver(vinculada, marca.Agora(True, "TEXTURED", False)) == marca.Devolucao()


def test_marca_gravada_no_arquivo_volta_igual_ao_ler() -> None:
    marcas = {"capela": marca.Marca("override", modificador=True, display="TEXTURED"),
              "chao [sao-jose/chao.blend]": marca.Marca("vinculada", oculto=False)}
    assert marca.ler(marca.escrever(marcas)) == marcas
    assert marca.ler(None) == {}
