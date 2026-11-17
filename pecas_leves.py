"""As peças leves. Ao lado de cada peça `<peça>.blend` da biblioteca, `<peça><sufixo>.blend` (`versao_leve.py` do nuvens-blender)
tem uma parte dos pontos e os mesmos nomes por dentro. Com o Modo leve ligado, a cena vincula as leves; desligado, as completas.
O Blender carrega os vínculos ao abrir o arquivo, antes de qualquer complemento agir: por isso o arquivo é sempre salvo apontando
para as leves, e abre leve em qualquer máquina. A troca é o Relocate do Outliner (modo Blender File, botão direito na biblioteca):
o caminho muda e a biblioteca é recarregada; as liberações (Library Override) seguem, porque os nomes são os mesmos. Biblioteca
sem a versão ao lado fica como está. O render das paradas (`render.py` do nuvens-blender) chama `para_as_completas`."""
import os

import bpy

from . import dados

VERSAO_LEVE = dados.versao_leve()


def leve_de(caminho: str, sufixo: str = VERSAO_LEVE.sufixo) -> str | None:
    """O caminho da versão leve de uma peça, ou None se `caminho` já é a leve ou não é um .blend."""
    raiz, extensao = os.path.splitext(caminho)
    if extensao != ".blend" or raiz.endswith(sufixo):
        return None
    return raiz + sufixo + extensao


def completa_de(caminho: str, sufixo: str = VERSAO_LEVE.sufixo) -> str | None:
    """O caminho da peça completa de uma versão leve, ou None se `caminho` não é uma versão leve."""
    raiz, extensao = os.path.splitext(caminho)
    if extensao != ".blend" or not raiz.endswith(sufixo):
        return None
    return raiz[:-len(sufixo)] + extensao


def _trocas(para_leves: bool) -> list[tuple[bpy.types.Library, str]]:
    """As bibliotecas vinculadas direto pela cena que têm a outra versão no disco, com o caminho dela."""
    trocas = []
    for biblioteca in bpy.data.libraries:
        if biblioteca.parent is not None:
            continue
        novo = leve_de(biblioteca.filepath) if para_leves else completa_de(biblioteca.filepath)
        if novo is not None and os.path.isfile(bpy.path.abspath(novo)):
            trocas.append((biblioteca, novo))
    return trocas


def _trocar(para_leves: bool) -> int:
    trocas = _trocas(para_leves)
    for biblioteca, novo in trocas:
        biblioteca.filepath = novo
        biblioteca.reload()
    return len(trocas)


def para_as_leves() -> int:
    """Passa as peças da cena às versões leves; devolve quantas bibliotecas trocou."""
    return _trocar(True)


def para_as_completas() -> int:
    """Volta as peças da cena às completas; devolve quantas bibliotecas trocou."""
    return _trocar(False)


_caminhos_da_sessao: dict[str, str] = {}


@bpy.app.handlers.persistent
def _antes_de_salvar(_arquivo: str, _grafo: object = None) -> None:
    """O arquivo leva o caminho das leves; a sessão segue com o que tem na memória, sem recarregar."""
    _caminhos_da_sessao.clear()
    for biblioteca, novo in _trocas(True):
        _caminhos_da_sessao[biblioteca.name] = biblioteca.filepath
        biblioteca.filepath = novo


@bpy.app.handlers.persistent
def _depois_de_salvar(_arquivo: str, _grafo: object = None) -> None:
    for nome, caminho in _caminhos_da_sessao.items():
        bpy.data.libraries[nome].filepath = caminho
    _caminhos_da_sessao.clear()


HANDLERS = ((bpy.app.handlers.save_pre, _antes_de_salvar), (bpy.app.handlers.save_post, _depois_de_salvar),
            (bpy.app.handlers.save_post_fail, _depois_de_salvar))


def register() -> None:
    for lista, funcao in HANDLERS:
        lista.append(funcao)


def unregister() -> None:
    for lista, funcao in HANDLERS:
        if funcao in lista:
            lista.remove(funcao)
