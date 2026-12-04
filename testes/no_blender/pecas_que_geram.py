"""Roda dentro do Blender, sem janela (`test_no_blender.py`): monta objetos de teste e confere a classificação dos que geram
pontos, a redução de uma malha que põe uma nuvem pequena em cada vértice, a contagem do resultado e a cor pelo material da
nuvem nativa sem o atributo da cor. Termina com código 0 quando tudo confere; um assert que falha sai com o erro."""
import sys
import tempfile
from pathlib import Path

import bpy
import numpy as np

RAIZ = Path(sys.argv[sys.argv.index("--") + 1])
pasta = Path(tempfile.mkdtemp())
(pasta / "nuvens_lina").symlink_to(RAIZ)
sys.path.insert(0, str(pasta))

from nuvens_lina import pontos_da_peca, reducao, teto

POR_VERTICE = 7   # pontos da nuvem pequena que vai em cada vértice
VERTICES = 10_000


def grupo_que_instancia() -> bpy.types.GeometryNodeTree:
    """Vértices -> Instance on Points de uma nuvem de POR_VERTICE pontos, como as esferas do Sertão."""
    grupo = bpy.data.node_groups.new("gera", "GeometryNodeTree")
    grupo.interface.new_socket("Geometry", in_out="INPUT", socket_type="NodeSocketGeometry")
    grupo.interface.new_socket("Geometry", in_out="OUTPUT", socket_type="NodeSocketGeometry")
    entrada, saida = grupo.nodes.new("NodeGroupInput"), grupo.nodes.new("NodeGroupOutput")
    pontos = grupo.nodes.new("GeometryNodePoints")
    pontos.inputs["Count"].default_value = POR_VERTICE
    instancia = grupo.nodes.new("GeometryNodeInstanceOnPoints")
    grupo.links.new(entrada.outputs[0], instancia.inputs["Points"])
    grupo.links.new(pontos.outputs[0], instancia.inputs["Instance"])
    grupo.links.new(instancia.outputs[0], saida.inputs[0])
    return grupo


def malha(nome: str, com_faces: bool) -> bpy.types.Object:
    dados = bpy.data.meshes.new(nome)
    if com_faces:
        dados.from_pydata([(0, 0, 0), (1, 0, 0), (1, 1, 0)], [], [(0, 1, 2)])
    else:
        dados.vertices.add(VERTICES)
        dados.vertices.foreach_set("co", np.random.default_rng(0).random(VERTICES * 3).astype(np.float32))
        cor = dados.attributes.new("pigmento", "FLOAT_COLOR", "POINT")
        cor.data.foreach_set("color", np.ones(VERTICES * 4, np.float32))
    objeto = bpy.data.objects.new(nome, dados)
    bpy.context.scene.collection.objects.link(objeto)
    return objeto


def contar(objeto: bpy.types.Object) -> int:
    grafo = bpy.context.evaluated_depsgraph_get()
    return pontos_da_peca.pontos_avaliados(objeto.evaluated_get(grafo).evaluated_geometry(), grafo)


grupo = grupo_que_instancia()
gerador = malha("gerador", com_faces=False)
gerador.modifiers.new("esferas", "NODES").node_group = grupo
com_faces = malha("com faces", com_faces=True)
com_faces.modifiers.new("esferas", "NODES").node_group = grupo
sem_gerar = malha("sem gerar", com_faces=False)

assert pontos_da_peca.gera_pontos(gerador) and pontos_da_peca.e_peca(gerador)
assert not pontos_da_peca.gera_pontos(com_faces) and not pontos_da_peca.e_peca(com_faces)
assert not pontos_da_peca.e_peca(sem_gerar)
gerador.modifiers["esferas"].show_viewport = False
assert not pontos_da_peca.e_peca(gerador)   # o artista desligou o que gera: deixa de ser peça
gerador.modifiers["esferas"].show_viewport = True

assert contar(gerador) == VERTICES * POR_VERTICE
for parte in (0.1, 0.005):
    reducao.por(gerador, parte)
    assert reducao.parte(gerador) == np.float32(parte)
    ficaram = teto.pontos_que_ficam(VERTICES, parte)
    assert contar(gerador) == ficaram * POR_VERTICE, (parte, contar(gerador))
    assert teto.multiplicador(contar(gerador), VERTICES, reducao.parte(gerador)) == POR_VERTICE
    assert not gerador.modifiers[0].show_render   # o render não vê a redução
assert reducao.e_da_reducao(gerador.modifiers[0])   # no topo da pilha, antes do que gera
reducao.tirar(gerador)
assert reducao.parte(gerador) is None and contar(gerador) == VERTICES * POR_VERTICE

nuvem = bpy.data.pointclouds.new("sem cor")
nativa = bpy.data.objects.new("sem cor", nuvem)
bpy.context.scene.collection.objects.link(nativa)
assert pontos_da_peca.e_peca(nativa) and not pontos_da_peca.tem_cor(nuvem)
material = bpy.data.materials.new("azul")
material.diffuse_color = (0.214, 0.5, 1.0, 1.0)
nativa.data.materials.append(material)
assert np.allclose(pontos_da_peca.cor_pelo_material(nativa), (0.5, 0.7354, 1.0, 1.0), atol=1e-3)
print("PECAS_QUE_GERAM: tudo confere", flush=True)
