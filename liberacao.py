"""A liberação (Library Override) dos objetos só vinculados que geram pontos, para receberem a redução do Modo leve.

O objeto só vinculado não aceita modificador, e o que gera pontos (uma esfera em cada vértice, `pontos_da_peca.gera_pontos`)
ficaria inteiro na janela. O Modo leve o libera como o artista faria à mão (*Library Override > Make > Selected*): cria o
Library Override da coleção vinculada mais alta que o contém na cena (os outros objetos dela ficam como overrides do sistema,
que o Modo leve trata como vinculados) e torna editável só o objeto que gera pontos. A coleção vinculada sai da cena e o
override entra no lugar dela. A liberação fica no arquivo: é o fluxo normal do artista.
"""
import bpy


def _locais(cena: bpy.types.Scene) -> list[bpy.types.Collection]:
    """As coleções locais da cena (nem vinculadas nem overrides), com a coleção da cena."""
    return [c for c in (cena.collection, *cena.collection.children_recursive) if c.library is None and c.override_library is None]


def _raizes(cena: bpy.types.Scene) -> dict[str, bpy.types.ID]:
    """Para cada objeto vinculado que chega à cena, o que liberar: a coleção vinculada posta numa coleção local que o contém, ou
    o próprio objeto, se ele está direto numa coleção local. A primeira encontrada vale."""
    raizes: dict[str, bpy.types.ID] = {}
    for colecao in _locais(cena):
        for objeto in colecao.objects:
            if objeto.library is not None:
                raizes.setdefault(objeto.name_full, objeto)
        for filha in colecao.children:
            if filha.library is None:
                continue
            for objeto in filha.all_objects:
                raizes.setdefault(objeto.name_full, filha)
    return raizes


def _trocar_na_cena(raiz: bpy.types.ID, novo: bpy.types.ID, cena: bpy.types.Scene) -> None:
    """Põe o override nas coleções locais em que a raiz vinculada estava e tira a raiz delas."""
    for pai in _locais(cena):
        filhos = pai.children if isinstance(raiz, bpy.types.Collection) else pai.objects
        if not any(f == raiz for f in filhos):
            continue
        if not any(f == novo for f in filhos):
            filhos.link(novo)
        filhos.unlink(raiz)


def _liberar_uma(raiz: bpy.types.ID, alvos: list[bpy.types.Object], cena: bpy.types.Scene,
                 camada: bpy.types.ViewLayer) -> tuple[list[bpy.types.Object], list[tuple[str, str]]]:
    novo = raiz.override_hierarchy_create(cena, camada, do_fully_editable=False)
    if novo is None:
        return [], [(a.name_full, "o Blender não criou o Library Override") for a in alvos]
    _trocar_na_cena(raiz, novo, cena)
    objetos = [novo] if isinstance(novo, bpy.types.Object) else list(novo.all_objects)
    pela_referencia = {o.override_library.reference.name_full: o for o in objetos
                       if o.override_library is not None and o.override_library.reference is not None}
    liberados: list[bpy.types.Object] = []
    falhas: list[tuple[str, str]] = []
    for alvo in alvos:
        objeto = pela_referencia.get(alvo.name_full)
        if objeto is None:
            falhas.append((alvo.name_full, "sem Library Override depois da liberação"))
            continue
        objeto.override_library.is_system_override = False
        liberados.append(objeto)
    return liberados, falhas


def liberar(objetos: list[bpy.types.Object], cena: bpy.types.Scene, camada: bpy.types.ViewLayer,
            sem_raiz: str) -> tuple[list[bpy.types.Object], list[tuple[str, str]]]:
    """Libera os objetos: o override do sistema só passa a editável; o só vinculado ganha o Library Override da raiz dele na
    cena. Devolve os objetos liberados (os overrides, que tomam o lugar dos vinculados na cena) e as falhas, com o nome e o
    motivo; `sem_raiz` é o motivo do objeto que não chega à cena por uma coleção local (numa instância de coleção, por exemplo)."""
    liberados: list[bpy.types.Object] = []
    falhas: list[tuple[str, str]] = []
    raizes = _raizes(cena)
    por_raiz: dict[str, tuple[bpy.types.ID, list[bpy.types.Object]]] = {}
    for objeto in objetos:
        if objeto.override_library is not None:   # override do sistema: já liberado pela coleção, só não editável
            objeto.override_library.is_system_override = False
            liberados.append(objeto)
            continue
        raiz = raizes.get(objeto.name_full)
        if raiz is None:
            falhas.append((objeto.name_full, sem_raiz))
            continue
        por_raiz.setdefault(raiz.name_full, (raiz, []))[1].append(objeto)
    for raiz, alvos in por_raiz.values():
        try:
            feitos, falhou = _liberar_uma(raiz, alvos, cena, camada)
        except (RuntimeError, ReferenceError, TypeError) as erro:
            feitos, falhou = [], [(a.name_full, f"{type(erro).__name__}: {erro}") for a in alvos]
        liberados += feitos
        falhas += falhou
    return liberados, falhas
