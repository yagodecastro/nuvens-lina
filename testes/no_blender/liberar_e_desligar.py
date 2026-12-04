"""Roda dentro do Blender, sem janela (`test_no_blender.py`): uma biblioteca com um objeto que gera pontos e um objeto comum,
numa coleção vinculada à cena. Ligar o Modo leve libera só o que gera pontos (Library Override editável), põe a redução antes do
Geometry Nodes que gera e avisa com o nome dele; o comum fica vinculado. Desligar pelo operador da confirmação, chamado direto
(`EXEC_DEFAULT`), desliga sem janela; e a propriedade do botão desliga como sempre. Termina com código 0 quando tudo confere."""
import sys
import tempfile
from pathlib import Path

import bpy

RAIZ = Path(sys.argv[sys.argv.index("--") + 1])
pasta = Path(tempfile.mkdtemp())
(pasta / "nuvens_lina").symlink_to(RAIZ)
sys.path.insert(0, str(pasta))

import nuvens_lina
from nuvens_lina import leves_locais, modo_leve, pontos_da_peca, reducao

# Fora de uma extensão instalada, a pasta das leves geradas na máquina não existe: vai para a pasta do teste.
(pasta / "leves").mkdir()
leves_locais.pasta = lambda: pasta / "leves"

POR_VERTICE = 7

# A biblioteca: gravada à parte e apagada daqui, para a cena só a vincular.
colecao = bpy.data.collections.new("Pecas do artista")
malha = bpy.data.meshes.new("esferas")
malha.vertices.add(1000)
gerador = bpy.data.objects.new("gerador", malha)
colecao.objects.link(gerador)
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
gerador.modifiers.new("esferas", "NODES").node_group = grupo
colecao.objects.link(bpy.data.objects.new("comum", bpy.data.meshes.new("comum")))
biblioteca = str(pasta / "biblioteca.blend")
bpy.data.libraries.write(biblioteca, {colecao}, fake_user=True)
for objeto in list(colecao.objects):
    bpy.data.objects.remove(objeto)
bpy.data.collections.remove(colecao)
bpy.data.node_groups.remove(grupo)

cena = bpy.context.scene
with bpy.data.libraries.load(biblioteca, link=True) as (_origem, destino):
    destino.collections = ["Pecas do artista"]
cena.collection.children.link(destino.collections[0])
camada = bpy.context.view_layer
camada.update()
assert {o.name for o in camada.objects if o.library is not None} == {"gerador", "comum"}

nuvens_lina.register()
gerenciador = bpy.context.window_manager
setattr(gerenciador, modo_leve.PROPRIEDADE_DO_BOTAO, True)   # liga sem confirmação
assert modo_leve._M.ligado

liberado = next(o for o in camada.objects if o.name == "gerador")
assert liberado.library is None and liberado.override_library is not None, liberado.name_full
assert not liberado.override_library.is_system_override   # editável, como Make > Selected
assert reducao.e_da_reducao(liberado.modifiers[0]), [m.name for m in liberado.modifiers]   # antes do que gera
assert not liberado.modifiers[0].show_render
comum = next(o for o in camada.objects if o.name == "comum")
assert comum.override_library is None or comum.override_library.is_system_override   # não liberado
assert not any(c.library is not None for c in cena.collection.children)   # a coleção vinculada saiu da cena
assert len(modo_leve._M.avisos) == 1 and "gerador" in modo_leve._M.avisos[0] and "1" in modo_leve._M.avisos[0], modo_leve._M.avisos
grafo = bpy.context.evaluated_depsgraph_get()
saida = pontos_da_peca.pontos_avaliados(liberado.evaluated_get(grafo).evaluated_geometry(), grafo)
assert saida == POR_VERTICE, saida   # no menor degrau: 1 de 1000 vértices, com as 7 instâncias dele

# Ligar de novo não libera nem avisa outra vez.
modo_leve._liberar_as_vinculadas(camada)
assert len(modo_leve._M.avisos) == 1

linhas = modo_leve.linhas_ao_desligar()
assert linhas[0] == modo_leve.PLACA.ao_desligar.explicacao, linhas

# Desligar pelo operador, sem a janela de confirmação.
assert bpy.ops.nuvens.desligar_modo_leve("EXEC_DEFAULT") == {"FINISHED"}
assert not getattr(gerenciador, modo_leve.PROPRIEDADE_DO_BOTAO)
assert modo_leve._M.desligando or not modo_leve._M.ligado
modo_leve._parar()   # o fim do desligar aos poucos, que o timer faria
assert not reducao.tem(liberado)
assert liberado.override_library is not None   # a liberação fica

# A propriedade do botão liga e desliga sem perguntar, como os scripts fazem.
setattr(gerenciador, modo_leve.PROPRIEDADE_DO_BOTAO, True)
assert modo_leve._M.ligado and reducao.tem(liberado)
setattr(gerenciador, modo_leve.PROPRIEDADE_DO_BOTAO, False)
modo_leve._parar()
assert not modo_leve._M.ligado
nuvens_lina.unregister()
print("LIBERAR_E_DESLIGAR: tudo confere", flush=True)
