"""The empty versions of the pieces (`modo_leve.versao_vazia` in dados.json; written by gerar_vazia.py): `<piece><suffix>.blend`
next to the full piece, with the same objects and no point. With the Modo leve and the meshes on, every library whose point
clouds all have a mesh on disk goes to its empty version (modo_leve decides which, through `sincronizar`), and the file is saved
that way: Blender reads the libraries of a file before any add-on runs, so only a file saved pointing at the empty versions
opens without reading the points. The swap is the Outliner's Relocate: the path changes and the library reloads; the overrides
and the objects stay, because the names are the same.

Turning the meshes or the Modo leve off brings the full pieces back (`para_as_completas`). A render that runs in this window's
thread (Renderizar a fita, a script) gets the full pieces for its length and the empty ones back after (`_antes_do_render`);
the F12 renders in another thread, where reloading a library is not safe, so it renders without these points and warns. The VM
render opens the file without the add-on and swaps every library by its suffix, as it does with the light versions."""
import os
import threading
from collections.abc import Callable

import bpy

from . import dados, pecas_leves

VERSAO_VAZIA = dados.versao_vazia()

ao_trocar: Callable[[], None] | None = None   # modo_leve: the objects of the swapped libraries are fetched again


def e_vazia(biblioteca: bpy.types.Library) -> bool:
    return VERSAO_VAZIA.completa_de(biblioteca.filepath) is not None


def vazia_ao_lado(biblioteca: bpy.types.Library) -> str | None:
    """The path of the empty version next to a library on its full piece, if the file exists."""
    vazia = VERSAO_VAZIA.vazia_de(biblioteca.filepath)
    return vazia if vazia is not None and os.path.isfile(bpy.path.abspath(vazia)) else None


def vazias() -> list[bpy.types.Library]:
    """The libraries linked straight by the file that are on their empty version."""
    return [b for b in bpy.data.libraries if b.parent is None and e_vazia(b)]


def com_vazia_ao_lado() -> list[bpy.types.Library]:
    """The libraries linked straight by the file that are on the full piece and have the empty version next to it."""
    return [b for b in bpy.data.libraries if b.parent is None and not e_vazia(b) and vazia_ao_lado(b) is not None]


def nuvens_por_biblioteca() -> dict[str, list[bpy.types.Object]]:
    """The point cloud objects of the file by the name of the library they come from: the overridden and the merely linked ones.
    The linked object that only serves as reference of an override is left out: the override stands for it in the scene."""
    referencias = {o.override_library.reference for o in bpy.data.objects if o.override_library is not None}
    nuvens: dict[str, list[bpy.types.Object]] = {}
    for objeto in bpy.data.objects:
        if objeto.type != "POINTCLOUD" or objeto in referencias:
            continue
        biblioteca = pecas_leves.biblioteca_de(objeto)
        if biblioteca is not None:
            nuvens.setdefault(biblioteca.name, []).append(objeto)
    return nuvens


def _trocar(biblioteca: bpy.types.Library, caminho: str) -> None:
    biblioteca.filepath = caminho
    biblioteca.reload()


def para_a_vazia(biblioteca: bpy.types.Library) -> bool:
    vazia = vazia_ao_lado(biblioteca)
    if vazia is None:
        return False
    _trocar(biblioteca, vazia)
    return True


def para_a_completa(biblioteca: bpy.types.Library) -> bool:
    """Back to the full piece. A full piece missing from disk is an error: the file would stay without these points."""
    completa = VERSAO_VAZIA.completa_de(biblioteca.filepath)
    if completa is None:
        return False
    if not os.path.isfile(bpy.path.abspath(completa)):
        raise FileNotFoundError(f"{biblioteca.name}: a peça completa {completa} não está no disco")
    _trocar(biblioteca, completa)
    return True


def para_as_completas() -> int:
    """Every library on its empty version goes back to the full piece; returns how many."""
    trocadas = sum(para_a_completa(b) for b in vazias())
    if trocadas and ao_trocar is not None:
        ao_trocar()
    return trocadas


def sincronizar(tem_malha: Callable[[bpy.types.Object], bool]) -> tuple[list[bpy.types.Library], list[bpy.types.Library]]:
    """The libraries that should go to their empty version (every point cloud of the file that comes from it has a mesh that
    does not need the points) and the empty ones that should go back to the full piece (a mesh went missing). Does not swap:
    modo_leve takes the pieces out of the GPU first."""
    nuvens = nuvens_por_biblioteca()

    def pode(biblioteca: bpy.types.Library) -> bool:
        dela = nuvens.get(biblioteca.name, [])
        return bool(dela) and all(tem_malha(o) for o in dela)

    return [b for b in com_vazia_ao_lado() if pode(b)], [b for b in vazias() if not pode(b)]


# ---- the render in this window ----

_no_render: list[str] = []   # the libraries put back on the full piece for a render, by name


def _no_fio_principal() -> bool:
    return threading.current_thread() is threading.main_thread()


@bpy.app.handlers.persistent
def _antes_do_render(_cena: bpy.types.Scene, _grafo: object = None) -> None:
    """A render on this thread (Renderizar a fita, a script) gets the full pieces; in the F12 thread, a warning after it."""
    if not vazias():
        return
    if not _no_fio_principal():
        quantas = len(vazias())
        bpy.app.timers.register(lambda: _avisar(VERSAO_VAZIA.aviso_no_render.format(quantas=quantas)), first_interval=0.0)
        return
    for biblioteca in vazias():
        _no_render.append(biblioteca.name)
        para_a_completa(biblioteca)


@bpy.app.handlers.persistent
def _depois_do_render(_cena: bpy.types.Scene, _grafo: object = None) -> None:
    if not _no_render or not _no_fio_principal():
        return
    nomes = list(_no_render)
    _no_render.clear()
    for nome in nomes:
        biblioteca = bpy.data.libraries.get(nome)
        if biblioteca is not None:
            para_a_vazia(biblioteca)
    if ao_trocar is not None:
        ao_trocar()


def _avisar(texto: str) -> None:
    print(f"Nuvens do LInA: {texto}")
    gerenciador = bpy.context.window_manager
    if gerenciador is not None and gerenciador.windows:
        gerenciador.popup_menu(lambda menu, _contexto: menu.layout.label(text=texto), title="Nuvens do LInA", icon="ERROR")


HANDLERS = ((bpy.app.handlers.render_init, _antes_do_render), (bpy.app.handlers.render_complete, _depois_do_render),
            (bpy.app.handlers.render_cancel, _depois_do_render))


def register() -> None:
    for lista, funcao in HANDLERS:
        lista.append(funcao)


def unregister() -> None:
    for lista, funcao in HANDLERS:
        if funcao in lista:
            lista.remove(funcao)
    _no_render.clear()
