"""Os pontos de uma peça, nas formas que o Modo leve aceita: a antiga, malha só de vértices com o modificador "Pontos da
nuvem"; a nativa, objeto Point Cloud (`tipo_da_peca_nativa` no dados.json), com o atributo da cor (`atributo_da_cor`) ou, sem
ele, com a cor do material (`cor_pelo_material`); e o objeto do artista que gera pontos (`gera_pontos`): malha só de vértices
ou nuvem de pontos com um Geometry Nodes que põe pontos ou instâncias nos pontos dela, como uma esfera em cada vértice. Ler um
atributo de ponto (posição, cor, raio e os outros) passa só por `ler`, para a placa (`desenho_na_placa`) e a redução
(`reducao`) tratarem as formas igual; contar os pontos que os modificadores entregam passa por `pontos_avaliados`."""
import bpy
import numpy as np

from . import dados, placa_dados, teto

PLACA = placa_dados.placa()
PLACA_REDUCAO = dados.modo_leve().reducao.propriedade_do_grupo   # a marca do grupo da redução (reducao.py)
Dados = bpy.types.Mesh | bpy.types.PointCloud

# Tipo de atributo: (campo do foreach, números por ponto, tipo no numpy). A cor em byte vai por `color_srgb`, que lê o byte
# como está.
TIPOS: dict[str, tuple[str, int, type]] = {
    "FLOAT": ("value", 1, np.float32), "INT": ("value", 1, np.int32), "INT8": ("value", 1, np.int32),
    "BOOLEAN": ("value", 1, np.bool_), "FLOAT_VECTOR": ("vector", 3, np.float32), "FLOAT2": ("vector", 2, np.float32),
    "FLOAT_COLOR": ("color", 4, np.float32), "BYTE_COLOR": ("color_srgb", 4, np.float32),
    "INT32_2D": ("value", 2, np.int32), "QUATERNION": ("value", 4, np.float32)}


def e_nativa(objeto: bpy.types.Object) -> bool:
    """Nuvem de pontos nativa, com ou sem o atributo da cor."""
    return objeto.type == PLACA.tipo_da_peca_nativa


def modificador_dos_pontos(objeto: bpy.types.Object) -> bpy.types.NodesModifier | None:
    """O "Pontos da nuvem" da peça antiga; None na nativa e em qualquer objeto que não seja malha."""
    if objeto.type != "MESH":
        return None
    for modificador in objeto.modifiers:
        if modificador.type == "NODES" and modificador.node_group is not None \
                and modificador.node_group.name.startswith(PLACA.nome_do_grupo):
            return modificador
    return None


_nos_dos_grupos: dict[str, tuple[int, frozenset[str]]] = {}   # grupo de nós -> (quantos nós tinha, os tipos de nó dele e dos de dentro)


def _nos(grupo: bpy.types.NodeTree, vistos: set[str]) -> frozenset[str]:
    """Os tipos de nó (bl_idname) do grupo e dos grupos dentro dele, guardados enquanto o grupo tiver os mesmos nós."""
    guardado = _nos_dos_grupos.get(grupo.name_full)
    if guardado is not None and guardado[0] == len(grupo.nodes):
        return guardado[1]
    vistos.add(grupo.name_full)
    tipos: set[str] = set()
    for no in grupo.nodes:
        tipos.add(no.bl_idname)
        if no.bl_idname == "GeometryNodeGroup" and no.node_tree is not None and no.node_tree.name_full not in vistos:
            tipos |= _nos(no.node_tree, vistos)
    _nos_dos_grupos[grupo.name_full] = (len(grupo.nodes), frozenset(tipos))
    return _nos_dos_grupos[grupo.name_full][1]


def esquecer_os_grupos() -> None:
    """Esquece os tipos de nó guardados (ao ligar o Modo leve, depois de desfazer e ao abrir um arquivo)."""
    _nos_dos_grupos.clear()


def gera_pontos(objeto: bpy.types.Object, sem: bpy.types.Modifier | None = None) -> bool:
    """Se o objeto gera pontos ou instâncias a partir dos próprios pontos (`teto.gera_pontos`), olhando os Geometry Nodes ligados
    na janela, menos o modificador `sem` (o "Pontos da nuvem" da peça antiga, que só leva a malha aos pontos) e a redução."""
    if objeto.type not in PLACA.geradores.tipos_de_objeto:
        return False
    nos: set[str] = set()
    for modificador in objeto.modifiers:
        if modificador.type != "NODES" or not modificador.show_viewport or modificador.node_group is None or modificador == sem:
            continue
        if modificador.node_group.get(PLACA_REDUCAO) is not None:
            continue
        nos |= _nos(modificador.node_group, set())
    if not nos:
        return False
    malha = objeto.data if objeto.type == "MESH" else None
    return teto.gera_pontos(objeto.type, 0 if malha is None else len(malha.edges), 0 if malha is None else len(malha.polygons),
                            nos, PLACA.geradores)


def primeiro_gerador(objeto: bpy.types.Object) -> int | None:
    """A posição, na pilha sem a redução, do primeiro Geometry Nodes ligado na janela que gera pontos (fora o "Pontos da nuvem");
    None se nenhum gera."""
    sem = modificador_dos_pontos(objeto)
    pilha = [m for m in objeto.modifiers if not (m.type == "NODES" and m.node_group is not None and m.node_group.get(PLACA_REDUCAO) is not None)]
    for posicao, modificador in enumerate(pilha):
        if modificador.type != "NODES" or not modificador.show_viewport or modificador.node_group is None or modificador == sem:
            continue
        if any(no in PLACA.geradores.nos_que_geram_pontos for no in _nos(modificador.node_group, set())):
            return posicao
    return None


def e_peca(objeto: bpy.types.Object) -> bool:
    """Se o objeto é uma peça: malha antiga com o modificador, nuvem nativa ou objeto do artista que gera pontos."""
    return modificador_dos_pontos(objeto) is not None or e_nativa(objeto) or gera_pontos(objeto)


def quantos(dados: Dados) -> int:
    """Os pontos da peça: os vértices da malha ou os pontos da nuvem."""
    return len(dados.points) if isinstance(dados, bpy.types.PointCloud) else len(dados.vertices)


def chave(objeto: bpy.types.Object) -> tuple[str, int]:
    """Os dados da peça (name_full) e quantos pontos eles têm: outra chave quer dizer outra nuvem."""
    return objeto.data.name_full, quantos(objeto.data)


def atributos(dados: Dados) -> list[tuple[str, str]]:
    """(nome, tipo) dos atributos de ponto da peça, sem os internos do Blender (começados por ponto)."""
    return [(a.name, a.data_type) for a in dados.attributes if a.domain == "POINT" and not a.name.startswith(".")]


def ler(dados: Dados, nome: str, escolhidos: np.ndarray | None = None, cor_em_srgb: bool = False) -> np.ndarray:
    """Um atributo de ponto, (pontos, números por ponto), só dos `escolhidos` se vierem. `cor_em_srgb` lê qualquer cor em sRGB."""
    atributo = dados.attributes.get(nome)
    if atributo is None:
        raise ValueError(f"{dados.name}: a peça não tem o atributo de ponto {nome!r}")
    if atributo.data_type not in TIPOS:
        raise ValueError(f"{dados.name}: o atributo {nome!r} é do tipo {atributo.data_type}, que o complemento não sabe ler")
    campo, por_ponto, numpy = TIPOS[atributo.data_type]
    if cor_em_srgb and campo in ("color", "color_srgb"):
        campo = "color_srgb"
    tudo = np.empty(quantos(dados) * por_ponto, numpy)
    atributo.data.foreach_get(campo, tudo)
    tudo = tudo.reshape(-1, por_ponto)
    return tudo if escolhidos is None else tudo[escolhidos]


def posicoes(dados: Dados, escolhidos: np.ndarray | None = None) -> np.ndarray:
    """As posições dos pontos (n, 3)."""
    return ler(dados, "position", escolhidos=escolhidos)


def cores(dados: Dados, escolhidos: np.ndarray | None = None, cor_em_srgb: bool = True) -> np.ndarray:
    """A cor de cada ponto (n, 4). Com `cor_em_srgb=True`, lê a cor em sRGB."""
    return ler(dados, PLACA.atributo_da_cor, escolhidos=escolhidos, cor_em_srgb=cor_em_srgb)


def tem_cor(dados: Dados) -> bool:
    return PLACA.atributo_da_cor in dados.attributes


def cor_pelo_material(objeto: bpy.types.Object) -> np.ndarray:
    """A cor de uma peça sem o atributo da cor, (4,) em sRGB: a do primeiro material do objeto, pela fonte do dados.json
    (`cor_pelo_material.fonte`), ou a cor sem material."""
    material = objeto.material_slots[0].material if objeto.material_slots else None
    if material is None:
        return teto.cor_do_material(PLACA.cor_pelo_material.fonte, None, None, PLACA.cor_pelo_material.cor_sem_material)
    return teto.cor_do_material(PLACA.cor_pelo_material.fonte, tuple(material.diffuse_color), _cor_base(material),
                                PLACA.cor_pelo_material.cor_sem_material)


def _cor_base(material: bpy.types.Material) -> tuple[float, ...] | None:
    """A Base Color do primeiro Principled BSDF do material, se ela é um valor (sem nó ligado); senão None."""
    if material.node_tree is None:
        return None
    principled = next((n for n in material.node_tree.nodes if n.bl_idname == "ShaderNodeBsdfPrincipled"), None)
    if principled is None or principled.inputs["Base Color"].is_linked:
        return None
    return tuple(principled.inputs["Base Color"].default_value)


def raios(dados: Dados, escolhidos: np.ndarray | None = None) -> np.ndarray | None:
    """O atributo de raio de cada ponto (n,), se existir (na nativa); None na antiga."""
    if isinstance(dados, bpy.types.PointCloud) or PLACA.atributo_do_raio in dados.attributes:
        return ler(dados, PLACA.atributo_do_raio, escolhidos=escolhidos).ravel()
    return None



def pontos_avaliados(geometria: bpy.types.GeometrySet, grafo: bpy.types.Depsgraph) -> int:
    """Os pontos que os modificadores entregam: os da nuvem de pontos e os vértices da malha do resultado, mais, em cada
    instância, os pontos do que ela instancia (outra geometria, um objeto ou uma coleção), contados uma vez por referência."""
    total = 0
    if geometria.pointcloud is not None:
        total += len(geometria.pointcloud.points)
    if geometria.mesh is not None:
        total += len(geometria.mesh.vertices)
    instancias = geometria.instances_pointcloud()
    if instancias is None or not len(instancias.points):
        return total
    referencias = geometria.instance_references()
    indice = np.empty(len(instancias.points), np.int32)
    instancias.attributes[".reference_index"].data.foreach_get("value", indice)
    uso = np.bincount(indice, minlength=len(referencias))
    for k, referencia in enumerate(referencias):
        if not uso[k] or referencia is None:
            continue
        if isinstance(referencia, bpy.types.GeometrySet):
            total += int(uso[k]) * pontos_avaliados(referencia, grafo)
        elif isinstance(referencia, bpy.types.Object):
            total += int(uso[k]) * pontos_avaliados(referencia.evaluated_get(grafo).evaluated_geometry(), grafo)
        elif isinstance(referencia, bpy.types.Collection):
            total += int(uso[k]) * sum(pontos_avaliados(o.evaluated_get(grafo).evaluated_geometry(), grafo)
                                       for o in referencia.all_objects)
        else:
            raise TypeError(f"instância de um {type(referencia).__name__}, que o complemento não sabe contar")
    return total


def so_nuvem(geometria: bpy.types.GeometrySet) -> bool:
    """O resultado dos modificadores é uma nuvem de pontos só, sem malha nem instâncias: é o que a placa sabe ler."""
    instancias = geometria.instances_pointcloud()
    return geometria.pointcloud is not None and geometria.mesh is None and (instancias is None or not len(instancias.points))


def gravar(dados: Dados, nome: str, valores: np.ndarray) -> None:
    """Grava num atributo de ponto que já existe os valores lidos por `ler` (sem `cor_em_srgb`)."""
    atributo = dados.attributes[nome]
    if atributo.data_type not in TIPOS:
        raise ValueError(f"{dados.name}: o atributo {nome!r} é do tipo {atributo.data_type}, que o complemento não sabe gravar")
    atributo.data.foreach_set(TIPOS[atributo.data_type][0], np.ascontiguousarray(valores).ravel())
