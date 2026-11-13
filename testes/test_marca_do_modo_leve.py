import importlib.util
from pathlib import Path

_spec = importlib.util.spec_from_file_location("marca_do_modo_leve", Path(__file__).parent.parent / "marca_do_modo_leve.py")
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


def test_peca_em_copia_reduzida_religa_so_os_efeitos_que_o_modo_leve_desligou() -> None:
    antes = marca.Marca("override", desligados=("Desfazer", "Esticar"))
    aplicada = marca.Agora(False, "BOUNDS", False, {"Desfazer": False, "Esticar": False, "Pintar": False})
    assert marca.parece_aplicada(antes, aplicada)
    assert marca.o_que_devolver(antes, aplicada) == marca.Devolucao(modificador=True, display="TEXTURED",
                                                                    religar=("Desfazer", "Esticar"))
    # O artista religou o Esticar à mão: a peça não parece mais aplicada, e ele não volta pela marca.
    mexida = marca.Agora(False, "BOUNDS", False, {"Desfazer": False, "Esticar": True})
    assert not marca.parece_aplicada(antes, mexida)
    assert marca.o_que_devolver(antes, mexida).religar == ("Desfazer",)


def test_marca_de_antes_da_copia_reduzida_le_sem_desligados() -> None:
    antiga = '{"capela": {"modo": "override", "modificador": true, "display": "TEXTURED", "oculto": false}}'
    assert marca.ler(antiga) == {"capela": marca.Marca("override")}
    nova = {"hangar": marca.Marca("override", desligados=("Desfazer",))}
    assert marca.ler(marca.escrever(nova)) == nova


def test_peca_nativa_sem_pontos_da_nuvem_conta_so_a_caixa_e_os_efeitos() -> None:
    nativa = marca.Marca("override", modificador=None, display="TEXTURED", desligados=("Desfazer",))
    aplicada = marca.Agora(None, "BOUNDS", False, {"Desfazer": False})
    assert marca.parece_aplicada(nativa, aplicada)
    assert marca.o_que_devolver(nativa, aplicada) == marca.Devolucao(display="TEXTURED", religar=("Desfazer",))
    assert marca.ler(marca.escrever({"capela": nativa})) == {"capela": nativa}
