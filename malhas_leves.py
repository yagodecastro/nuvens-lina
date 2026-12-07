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
_cena_das_malhas: tuple[str, str] | None = None   # a cena e a camada em que as malhas estão
_colecoes_postas: dict[str, bpy.types.Library] = {}   # coleção da cena trocada -> a biblioteca da malha dela
_postas: dict[str, tuple[float, ...]] = {}    # as malhas que a última sincronização deixou na cena -> onde


def pasta_da_biblioteca(objeto: bpy.types.Object) -> str | None:
    """A pasta do `.blend` de onde vem a peça (liberada ou só vinculada), ou None se o objeto é local."""
    from . import (
        leves_locais,
        pecas_leves,  # importa o Blender inteiro: só aqui, para o resto deste módulo ficar testável
    )
    biblioteca = pecas_leves.biblioteca_de(objeto)
    if biblioteca is None:
        return None
    caminho = leves_locais.completa_de(biblioteca) or bpy.path.abspath(biblioteca.filepath)   # a leve feita no Mac: a completa
    return os.path.dirname(bpy.path.abspath(caminho))


GERADA = "gerada:"
DA_COLECAO = "colecao:"   # prefixo da chave da peça que está numa coleção trocada inteira pela malha   # prefixo da chave da malha que o complemento gera dos pontos, quando a peça não tem malha no disco


def _colecoes_acima(objeto: bpy.types.Object) -> list[str]:
    """As coleções do objeto e todas as que as contêm, da mais perto à mais longe: a peça de várias nuvens em subcoleções."""
    pais: dict[str, list[bpy.types.Collection]] = {}
    for c in bpy.data.collections:
        for filha in c.children:
            pais.setdefault(filha.name_full, []).append(c)
    nomes: list[str] = []
    fila = list(objeto.users_collection)
    while fila:
        c = fila.pop(0)
        if c.name in nomes:
            continue
        nomes.append(c.name)
        fila.extend(pais.get(c.name_full, []))
    return nomes


def _do_disco(objeto: bpy.types.Object, nomes: list[str]) -> str | None:
    """The key of the object's mesh on disk (by the name of the object or of a collection of it, with or without the place
    in front), or None."""
    pasta = pasta_da_biblioteca(objeto)
    if pasta is None:
        return None
    lugar = os.path.basename(pasta)
    for nome in nomes:
        base = nome.split(" [")[0]
        chave = MALHAS.pecas.get(f"{lugar}/{base}") or MALHAS.pecas.get(base)
        if chave is not None and os.path.isfile(MALHAS.caminho(pasta, chave)):
            return chave
    return None


class Cobertura:
    """Which collections are only shown inside a collection swapped whole by a mesh (`colecoes`, from `colecoes_desejadas`), in
    every scene: every parent and every object that instances it (the trees and the street furniture come as collection
    instances) has to be covered too. A collection straight in a scene is not covered; one that nothing shows (the reference
    of an override) is. Built once for a decision over the whole file."""

    def __init__(self, colecoes: dict[str, str]) -> None:
        self.colecoes = colecoes
        self.pais: dict[str, list[bpy.types.Collection]] = {}
        self.instancias: dict[str, list[bpy.types.Object]] = {}
        self.nas_cenas = {c.name_full for cena in bpy.data.scenes for c in cena.collection.children}
        self.objetos_nas_cenas = {o.name_full for cena in bpy.data.scenes for o in cena.collection.objects}
        for c in bpy.data.collections:
            for filha in c.children:
                self.pais.setdefault(filha.name_full, []).append(c)
        for o in bpy.data.objects:
            if o.instance_type == "COLLECTION" and o.instance_collection is not None:
                self.instancias.setdefault(o.instance_collection.name_full, []).append(o)
        self._feitas: dict[str, bool] = {}

    def colecao(self, c: bpy.types.Collection) -> bool:
        chave = c.name_full
        if chave not in self._feitas:
            self._feitas[chave] = False   # a cycle does not cover
            self._feitas[chave] = c.name in self.colecoes or (
                chave not in self.nas_cenas
                and all(self.colecao(pai) for pai in self.pais.get(chave, []))
                and all(self.objeto(o) for o in self.instancias.get(chave, [])))
        return self._feitas[chave]

    def objeto(self, o: bpy.types.Object) -> bool:
        return o.name_full not in self.objetos_nas_cenas and all(self.colecao(c) for c in o.users_collection)


def sem_os_pontos(objeto: bpy.types.Object, cobertura: Cobertura) -> bool:
    """Whether the piece is shown by a mesh that does not need its points, in any scene: a mesh on disk, or only inside
    collections swapped whole. A generated mesh needs the points, so it does not count."""
    nomes = [objeto.name] + _colecoes_acima(objeto)
    return _do_disco(objeto, nomes) is not None or cobertura.objeto(objeto)


def existe(objeto: bpy.types.Object) -> str | None:
    """A chave da malha do objeto: a do disco (pelo nome do objeto ou de uma coleção dele, com ou sem o lugar na frente) ou,
    sem ela, a gerada dos pontos."""
    nomes = [objeto.name] + _colecoes_acima(objeto)
    chave = _do_disco(objeto, nomes)
    if chave is not None:
        return chave
    trocada = next((n for n in nomes[1:] if n in _colecoes_postas), None)
    if trocada is not None:
        return DA_COLECAO + trocada   # a coleção inteira já está em malha: a peça só sai da janela
    from . import pecas_leves, pecas_vazias
    biblioteca = pecas_leves.biblioteca_de(objeto)
    if biblioteca is not None and pecas_vazias.e_vazia(biblioteca):
        return None   # no points to make a mesh from: modo_leve brings the full piece back
    return GERADA + objeto.name_full


def _grupo_da_gerada() -> bpy.types.NodeTree:
    """Object Info da peça (no lugar dela) -> a malha que ela tiver + os pontos em volume e de volta em malha, com a cor média."""
    nome = MALHAS.gerada.grupo
    g = bpy.data.node_groups.get(nome)
    if g is not None:
        return g
    g = bpy.data.node_groups.new(nome, "GeometryNodeTree")
    g.interface.new_socket("Geometry", in_out="INPUT", socket_type="NodeSocketGeometry")
    g.interface.new_socket("Geometry", in_out="OUTPUT", socket_type="NodeSocketGeometry")
    n = g.nodes
    sai = n.new("NodeGroupOutput")
    info = n.new("GeometryNodeObjectInfo")
    info.name = "Peça"
    info.transform_space = "ORIGINAL"
    partes = n.new("GeometryNodeSeparateComponents")
    volume = n.new("GeometryNodePointsToVolume")
    volume.name = "Volume"
    volume.inputs["Resolution Mode"].default_value = "Size"
    malha = n.new("GeometryNodeVolumeToMesh")
    juntar = n.new("GeometryNodeJoinGeometry")
    material = n.new("GeometryNodeSetMaterial")
    material.name = "Material"
    g.links.new(info.outputs["Geometry"], partes.inputs[0])
    g.links.new(partes.outputs["Point Cloud"], volume.inputs["Points"])
    g.links.new(volume.outputs[0], malha.inputs[0])
    g.links.new(malha.outputs[0], juntar.inputs[0])
    g.links.new(partes.outputs["Mesh"], juntar.inputs[0])
    g.links.new(juntar.outputs[0], material.inputs["Geometry"])
    g.links.new(material.outputs[0], sai.inputs[0])
    return g


def _cor_media(objeto: bpy.types.Object) -> tuple[float, float, float, float]:
    dados_da_peca = objeto.data
    cor = getattr(dados_da_peca, "attributes", {}).get("Col") if objeto.type == "POINTCLOUD" else None
    if cor is None or not len(cor.data):
        return tuple(MALHAS.gerada.cor_sem_cor)  # type: ignore[return-value]
    passo = max(1, len(cor.data) // MALHAS.gerada.amostra)
    soma = [0.0, 0.0, 0.0]
    usados = range(0, len(cor.data), passo)
    for i in usados:
        c = cor.data[i].color
        soma[0] += c[0]; soma[1] += c[1]; soma[2] += c[2]
    n = len(usados)
    return (soma[0] / n, soma[1] / n, soma[2] / n, 1.0)


def geradas_a_sincronizar(desejadas: dict[str, bpy.types.Object]) -> bool:
    return set(desejadas) != {o[PROPRIEDADE_DA_GERADA] for o in bpy.data.objects if PROPRIEDADE_DA_GERADA in o}


def _arquivo_da_gerada(peca: bpy.types.Object) -> str:
    """Onde fica a malha gerada da peça: na pasta de usuário do complemento, com um nome tirado da origem dos pontos (a
    biblioteca e a data dela, ou o arquivo aberto) e da quantidade deles. Pontos mudados dão outro nome, e a malha sai de novo."""
    import hashlib

    from . import pecas_leves
    biblioteca = pecas_leves.biblioteca_de(peca)
    origem = bpy.path.abspath(biblioteca.filepath) if biblioteca is not None else bpy.data.filepath
    data = os.path.getmtime(origem) if os.path.isfile(origem) else 0.0
    pontos = len(peca.data.points) if peca.type == "POINTCLOUD" else len(getattr(peca.data, "vertices", ()))
    nome = hashlib.sha1(f"{origem}|{data}|{peca.data.name}|{pontos}".encode()).hexdigest()[:16]
    pasta = bpy.utils.extension_path_user(__package__, path=MALHAS.gerada.pasta, create=True)
    return os.path.join(pasta, nome + ".blend")


def _gerar(peca: bpy.types.Object, modelo: bpy.types.NodeTree, arquivo: str) -> None:
    """Faz a malha dos pontos, no espaço da peça, e a grava em `arquivo`."""
    grupo = modelo.copy()
    grupo.nodes["Peça"].inputs["Object"].default_value = peca
    diagonal = peca.dimensions.length
    voxel = min(MALHAS.gerada.voxel_max_m, max(MALHAS.gerada.voxel_min_m, diagonal / MALHAS.gerada.divisoes))
    grupo.nodes["Volume"].inputs["Voxel Size"].default_value = voxel
    grupo.nodes["Volume"].inputs["Radius"].default_value = voxel * MALHAS.gerada.raio_por_voxel
    cor = bpy.data.materials.new(peca.name)
    cor.diffuse_color = _cor_media(peca)
    grupo.nodes["Material"].inputs["Material"].default_value = cor
    temporario = bpy.data.objects.new(peca.name, bpy.data.meshes.new(peca.name))
    temporario.modifiers.new(MALHAS.gerada.grupo, "NODES").node_group = grupo
    bpy.context.scene.collection.objects.link(temporario)
    malha = bpy.data.meshes.new_from_object(temporario.evaluated_get(bpy.context.evaluated_depsgraph_get()))
    malha.name = MALHAS.gerada.malha
    vazia = temporario.data
    bpy.data.objects.remove(temporario)
    bpy.data.meshes.remove(vazia)
    bpy.data.node_groups.remove(grupo)
    bpy.data.libraries.write(arquivo, {malha}, compress=True)
    bpy.data.meshes.remove(malha)
    bpy.data.materials.remove(cor)


def sincronizar_geradas(cena: bpy.types.Scene, desejadas: dict[str, bpy.types.Object]) -> None:
    """Uma malha leve para cada peça sem malha no disco, feita dos pontos uma vez só e guardada na pasta de usuário do
    complemento; das outras vezes, só lida de lá. Fica no lugar da peça, só na janela, e sai com as outras malhas."""
    postas = {o[PROPRIEDADE_DA_GERADA]: o for o in bpy.data.objects if PROPRIEDADE_DA_GERADA in o}
    for chave in [c for c in postas if c not in desejadas]:
        _tirar_gerada(postas[chave])
    modelo: bpy.types.NodeTree | None = None
    for chave, peca in desejadas.items():
        if chave in postas:
            continue
        arquivo = _arquivo_da_gerada(peca)
        if not os.path.isfile(arquivo):
            modelo = modelo or _grupo_da_gerada()
            _gerar(peca, modelo, arquivo)
        with bpy.data.libraries.load(arquivo, link=False) as (_de, para):
            para.meshes = [MALHAS.gerada.malha]
        malha = para.meshes[0]
        malha.name = peca.name
        objeto = bpy.data.objects.new(MALHAS.nome_do_objeto.format(chave=peca.name), malha)
        objeto.matrix_world = peca.matrix_world
        objeto.hide_render = True
        objeto.hide_select = True
        objeto[PROPRIEDADE_DA_GERADA] = chave
        _colecao_do_complemento(cena).objects.link(objeto)
    if modelo is not None:
        bpy.data.node_groups.remove(modelo)


def _tirar_gerada(objeto: bpy.types.Object) -> None:
    malha = objeto.data
    materiais = [m for m in malha.materials if m is not None]
    bpy.data.objects.remove(objeto)
    bpy.data.meshes.remove(malha)
    for m in materiais:
        if m.users == 0:
            bpy.data.materials.remove(m)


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


PROPRIEDADE_DA_COLECAO = "modo_leve_malha_da_colecao"
PROPRIEDADE_DA_GERADA = "modo_leve_malha_gerada"


def colecoes_desejadas() -> dict[str, str]:
    """As coleções da cena que têm malha (`colecoes` do dados.json) -> o `.blend` dela, só nas cenas com peça do lugar da malha."""
    pastas: dict[str, str] = {}
    for biblioteca in bpy.data.libraries:
        pasta = os.path.dirname(os.path.normpath(bpy.path.abspath(biblioteca.filepath)))
        while os.path.basename(os.path.dirname(pasta)) and os.path.basename(os.path.dirname(pasta)) != "biblioteca":
            pasta = os.path.dirname(pasta)
        if os.path.basename(os.path.dirname(pasta)) == "biblioteca":
            pastas.setdefault(os.path.basename(pasta), pasta)
    desejadas: dict[str, str] = {}
    for nome, malha in MALHAS.colecoes.items():
        if malha.lugar not in pastas or nome not in bpy.data.collections:
            continue
        caminho = os.path.normpath(os.path.join(pastas[malha.lugar], MALHAS.pasta, malha.arquivo))
        if os.path.isfile(caminho):
            desejadas[nome] = caminho
    return desejadas


def _camada_da_colecao(raiz: bpy.types.LayerCollection, nome: str) -> bpy.types.LayerCollection | None:
    if raiz.collection.name == nome:
        return raiz
    for filha in raiz.children:
        achada = _camada_da_colecao(filha, nome)
        if achada is not None:
            return achada
    return None


def colecoes_a_sincronizar(desejadas: dict[str, str]) -> bool:
    return set(desejadas) != set(_colecoes_postas)


def sincronizar_colecoes(cena: bpy.types.Scene, camada: bpy.types.ViewLayer, desejadas: dict[str, str]) -> None:
    """Esconde na janela cada coleção de `desejadas` e põe no lugar dela a coleção da malha, ligada do disco; desfaz as outras."""
    for nome in [n for n in _colecoes_postas if n not in desejadas]:
        _tirar_colecao(nome)
    for nome, caminho in desejadas.items():
        if nome in _colecoes_postas:
            continue
        malha = MALHAS.colecoes[nome]
        with bpy.data.libraries.load(caminho, link=True, relative=False) as (de, para):
            if malha.colecao not in de.collections:
                raise ValueError(f"{caminho}: não tem a coleção {malha.colecao}")
            para.collections = [malha.colecao]
        colecao = para.collections[0]
        vazio = bpy.data.objects.new(MALHAS.nome_do_objeto.format(chave=nome), None)
        vazio.instance_type = "COLLECTION"
        vazio.instance_collection = colecao
        vazio.hide_render = True
        vazio[PROPRIEDADE_DA_COLECAO] = nome
        _colecao_do_complemento(cena).objects.link(vazio)
        da_cena = _camada_da_colecao(camada.layer_collection, nome)
        if da_cena is not None:
            da_cena.hide_viewport = True
        _colecoes_postas[nome] = colecao.library


def _tirar_colecao(nome: str) -> None:
    for vazio in [o for o in bpy.data.objects if o.get(PROPRIEDADE_DA_COLECAO) == nome]:
        bpy.data.objects.remove(vazio)
    for cena in bpy.data.scenes:
        for camada in cena.view_layers:
            da_cena = _camada_da_colecao(camada.layer_collection, nome)
            if da_cena is not None:
                da_cena.hide_viewport = False
    biblioteca = _colecoes_postas.pop(nome, None)
    if biblioteca is not None and biblioteca not in _colecoes_postas.values():
        bpy.data.libraries.remove(biblioteca)


def acompanhar_a_cena(cena: bpy.types.Scene, camada: bpy.types.ViewLayer) -> None:
    """As malhas vão com a cena aberta: a coleção do complemento fica só nela, e as coleções trocadas ficam escondidas só na
    camada aberta (nas outras cenas, que não têm as malhas, voltam a aparecer)."""
    global _cena_das_malhas
    chave = (cena.name_full, camada.name)
    if chave == _cena_das_malhas:
        return
    _cena_das_malhas = chave
    colecao = bpy.data.collections.get(MALHAS.colecao_do_complemento)
    if colecao is not None:
        for outra in bpy.data.scenes:
            if outra != cena and colecao.name in outra.collection.children:
                outra.collection.children.unlink(colecao)
        if colecao.name not in cena.collection.children:
            cena.collection.children.link(colecao)
    for outra in bpy.data.scenes:
        for vista in outra.view_layers:
            for nome in _colecoes_postas:
                da_cena = _camada_da_colecao(vista.layer_collection, nome)
                if da_cena is not None:
                    da_cena.hide_viewport = vista == camada and outra == cena


def tirar_todas() -> None:
    global _cena_das_malhas
    _cena_das_malhas = None
    """Tira as malhas, os vínculos e a coleção do complemento: antes de salvar, ao desligar e ao abrir outro arquivo."""
    for chave in list(_vazios()):
        _tirar(chave)
    _postas.clear()
    for nome in list(_colecoes_postas):
        _tirar_colecao(nome)
    for objeto in [o for o in bpy.data.objects if PROPRIEDADE_DA_GERADA in o]:
        _tirar_gerada(objeto)
    colecao = bpy.data.collections.get(MALHAS.colecao_do_complemento)
    if colecao is not None and not colecao.objects:
        bpy.data.collections.remove(colecao)


def apagar_restos() -> None:
    """Ao abrir um arquivo: o que um salvamento automático levou das malhas (os vazios, a coleção e os vínculos) sai, que o
    Modo leve as põe de novo se a escolha estiver ligada. Esquece também as bibliotecas do arquivo anterior."""
    global _cena_das_malhas
    _cena_das_malhas = None
    _ligadas.clear()
    _postas.clear()
    _colecoes_postas.clear()
    for objeto in [o for o in bpy.data.objects if PROPRIEDADE_DA_GERADA in o]:
        _tirar_gerada(objeto)
    for vazio in [o for o in bpy.data.objects if PROPRIEDADE_DA_COLECAO in o]:
        nome = vazio[PROPRIEDADE_DA_COLECAO]
        colecao = vazio.instance_collection
        bpy.data.objects.remove(vazio)
        _tirar_colecao(nome)
        if colecao is not None and colecao.library is not None and colecao.library.name in bpy.data.libraries:
            bpy.data.libraries.remove(colecao.library)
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
