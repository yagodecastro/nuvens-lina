"""As malhas do projeto no lugar das nuvens, no Modo leve (`modo_leve.malhas` do dados.json).

Com a escolha ligada, a peça que tem malha (o objeto de peça, pelo nome) sai do desenho da janela e a malha entra no lugar: um
objeto vazio que instancia a coleção do `.blend` da malha, ligada do disco, ao lado da biblioteca da peça (`pasta`). O vazio fica numa
coleção do complemento, escondido no render, e sai antes de o arquivo ser salvo: o arquivo nunca leva a malha nem o vínculo dela.
Só a janela muda; o render não vê nada disto. A conta de qual malha é de qual peça e onde ela está é daqui; quem decide que a peça
vai para a malha, e a tira do desenho, é o `modo_leve`.
"""
import os

import bpy
from mathutils import Matrix

from . import dados

MALHAS = dados.malhas()
_ligadas: dict[str, bpy.types.Library] = {}   # chave da malha -> a biblioteca que o complemento ligou para ela
_postas: dict[str, tuple[float, ...]] = {}    # as malhas que a última sincronização deixou na cena -> onde


def pasta_da_biblioteca(objeto: bpy.types.Object) -> str | None:
    """A pasta do `.blend` de onde vem a peça (liberada ou só vinculada), ou None se o objeto é local."""
    from . import (
        pecas_leves,  # importa o Blender inteiro: só aqui, para o resto deste módulo ficar testável
    )
    biblioteca = pecas_leves.biblioteca_de(objeto)
    return None if biblioteca is None else os.path.dirname(bpy.path.abspath(biblioteca.filepath))


def existe(objeto: bpy.types.Object) -> str | None:
    """A chave da malha do objeto se o `.blend` dela está no disco; senão None."""
    chave = MALHAS.chave_da_peca(objeto.name)
    pasta = pasta_da_biblioteca(objeto) if chave is not None else None
    if chave is None or pasta is None or not os.path.isfile(MALHAS.caminho(pasta, chave)):
        return None
    return chave


def _colecao_do_complemento(cena: bpy.types.Scene) -> bpy.types.Collection:
    colecao = bpy.data.collections.get(MALHAS.colecao_do_complemento)
    if colecao is None:
        colecao = bpy.data.collections.new(MALHAS.colecao_do_complemento)
    if colecao.name not in cena.collection.children:
        cena.collection.children.link(colecao)
    colecao.hide_render = True
    return colecao


def _vazios() -> dict[str, bpy.types.Object]:
    return {o[MALHAS.propriedade_do_objeto]: o for o in bpy.data.objects if MALHAS.propriedade_do_objeto in o}


def _ligar(chave: str, pasta: str) -> bpy.types.Collection:
    arquivo = MALHAS.arquivos[chave]
    caminho = MALHAS.caminho(pasta, chave)
    with bpy.data.libraries.load(caminho, link=True, relative=False) as (de, para):
        if arquivo.colecao not in de.collections:
            raise ValueError(f"{caminho}: não tem a coleção {arquivo.colecao}")
        para.collections = [arquivo.colecao]
    colecao = para.collections[0]
    _ligadas[chave] = colecao.library
    return colecao


def deslocamento(objeto: bpy.types.Object) -> Matrix:
    """Onde a malha da peça vai: a peça na cena sobre a peça no arquivo dela (a malha tem as coordenadas da nuvem lá)."""
    no_arquivo = objeto.override_library.reference if objeto.override_library else objeto
    return objeto.matrix_world @ _no_arquivo(no_arquivo).inverted()


def _no_arquivo(objeto: bpy.types.Object) -> Matrix:
    """Onde o objeto fica no arquivo dele, pelos pais: o vinculado que não está em cena não tem o `matrix_world` calculado."""
    if objeto.parent is None:
        return objeto.matrix_basis.copy()
    return _no_arquivo(objeto.parent) @ objeto.matrix_parent_inverse @ objeto.matrix_basis


def _chave_de(matriz: Matrix) -> tuple[float, ...]:
    return tuple(round(x, 4) for linha in matriz for x in linha)


def a_sincronizar(desejadas: dict[str, tuple[str, Matrix]]) -> bool:
    """Se as malhas da cena, ou o lugar delas, são outros que os de `desejadas`."""
    return {c: _chave_de(m) for c, (_, m) in desejadas.items()} != _postas


def esquecer() -> None:
    """Depois de um desfazer: os vazios podem ter sumido ou voltado, e a próxima sincronização confere de novo."""
    _postas.clear()


def sincronizar(cena: bpy.types.Scene, desejadas: dict[str, tuple[str, Matrix]]) -> None:
    """Deixa na cena só as malhas de `desejadas` (chave -> pasta da biblioteca de uma peça dela e onde a malha vai): põe as que
    faltam, tira as outras e leva cada uma para onde a peça está."""
    vazios = _vazios()
    for chave in [c for c in vazios if c not in desejadas]:
        _tirar(chave)
    colecao_do_complemento = _colecao_do_complemento(cena) if desejadas else None
    for chave, (pasta, matriz) in desejadas.items():
        if chave in vazios and vazios[chave].instance_collection is not None:
            vazios[chave].matrix_world = matriz
            continue
        colecao = _ligar(chave, pasta)
        vazio = bpy.data.objects.new(MALHAS.nome_do_objeto.format(chave=chave), None)
        vazio.instance_type = "COLLECTION"
        vazio.instance_collection = colecao
        vazio.hide_render = True
        vazio[MALHAS.propriedade_do_objeto] = chave
        vazio.matrix_world = matriz
        assert colecao_do_complemento is not None
        colecao_do_complemento.objects.link(vazio)
    _postas.clear()
    _postas.update({c: _chave_de(m) for c, (_, m) in desejadas.items()})


def _tirar(chave: str) -> None:
    vazio = _vazios().get(chave)
    if vazio is not None:
        bpy.data.objects.remove(vazio)
    biblioteca = _ligadas.pop(chave, None)
    if biblioteca is None:
        return
    for filha in [b for b in bpy.data.libraries if b.parent == biblioteca]:   # o interior que a casca liga
        bpy.data.libraries.remove(filha)
    bpy.data.libraries.remove(biblioteca)


def tirar_todas() -> None:
    """Tira as malhas, os vínculos e a coleção do complemento: antes de salvar, ao desligar e ao abrir outro arquivo."""
    for chave in list(_vazios()):
        _tirar(chave)
    _postas.clear()
    colecao = bpy.data.collections.get(MALHAS.colecao_do_complemento)
    if colecao is not None and not colecao.objects:
        bpy.data.collections.remove(colecao)


def apagar_restos() -> None:
    """Ao abrir um arquivo: o que um salvamento automático levou das malhas (os vazios, a coleção e os vínculos) sai, que o
    Modo leve as põe de novo se a escolha estiver ligada. Esquece também as bibliotecas do arquivo anterior."""
    _ligadas.clear()
    _postas.clear()
    for vazio in list(_vazios().values()):
        colecao = vazio.instance_collection
        bpy.data.objects.remove(vazio)
        if colecao is not None and colecao.library is not None:
            for biblioteca in [b for b in bpy.data.libraries if b.parent == colecao.library]:
                bpy.data.libraries.remove(biblioteca)
            bpy.data.libraries.remove(colecao.library)
    colecao = bpy.data.collections.get(MALHAS.colecao_do_complemento)
    if colecao is not None and not colecao.objects:
        bpy.data.collections.remove(colecao)
