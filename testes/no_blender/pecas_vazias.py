"""Runs inside Blender, windowless (`test_no_blender.py`): two pieces linked from two libraries, each with its empty version
next to it (gerar_vazia.gravar); one has a mesh on disk, the other not. Only the one with a mesh goes to the empty version, keeps
its object and place, and the file saved that way opens without reading the full piece. A render on this thread gets the full
points and the empty version back after; `para_as_completas` brings the points back. Ends with 0 when it all checks."""
import shutil
import sys
import tempfile
from pathlib import Path

import bpy

RAIZ = Path(sys.argv[sys.argv.index("--") + 1])
pasta = Path(tempfile.mkdtemp())
shutil.copytree(RAIZ, pasta / "nuvens_lina", ignore=shutil.ignore_patterns(".git", ".venv", "__pycache__", "testes", "*.egg-info"))
sys.path.insert(0, str(pasta))

import nuvens_lina  # noqa: F401
from nuvens_lina import gerar_vazia, malhas_leves, pecas_vazias

MALHAS = malhas_leves.MALHAS
VAZIA = pecas_vazias.VERSAO_VAZIA
PONTOS = 1000
lugar = "sao-jose"
com_malha = next(n for n, c in MALHAS.pecas.items() if "/" not in n and MALHAS.arquivos[c].arquivo.startswith(lugar + "/"))
sem_malha = "peca-sem-malha"
assert sem_malha not in MALHAS.pecas
biblioteca = pasta / "biblioteca" / lugar
biblioteca.mkdir(parents=True)


def gravar_peca(nome: str) -> Path:
    bpy.ops.wm.read_factory_settings(use_empty=True)
    nuvem = bpy.data.pointclouds.new(nome)
    nuvem.resize(PONTOS)
    objeto = bpy.data.objects.new(nome, nuvem)
    objeto.location = (5.0, 0.0, 0.0)
    colecao = bpy.data.collections.new(nome)
    colecao.objects.link(objeto)
    bpy.context.scene.collection.children.link(colecao)
    caminho = biblioteca / f"{nome}.blend"
    bpy.ops.wm.save_as_mainfile(filepath=str(caminho))
    return caminho


malha = Path(MALHAS.caminho(str(biblioteca), MALHAS.pecas[com_malha]))
malha.parent.mkdir(parents=True)
bpy.ops.wm.read_factory_settings(use_empty=True)
bpy.ops.wm.save_as_mainfile(filepath=str(malha))
arvore, arvore_solta = "arvore", "arvore-solta"   # instanced by collection, as the trees of comum/
completas = {nome: gravar_peca(nome) for nome in (com_malha, sem_malha, arvore, arvore_solta)}
for nome, completa in completas.items():
    assert gerar_vazia.gravar(completa, Path(VAZIA.vazia_de(str(completa))), VAZIA) == 1

bpy.ops.wm.read_factory_settings(use_empty=True)
cena = bpy.context.scene
cena.render.engine = "CYCLES"
cena.cycles.samples = 1
cena.render.resolution_x = cena.render.resolution_y = 8
camera = bpy.data.objects.new("camera", bpy.data.cameras.new("camera"))
cena.collection.objects.link(camera)
cena.camera = camera
for nome, completa in completas.items():
    with bpy.data.libraries.load(str(completa), link=True, relative=True) as (_de, para):
        para.collections = [nome]
    if nome in (com_malha, sem_malha):
        cena.collection.children.link(bpy.data.collections[nome])
vegetacao = bpy.data.collections.new("Vegetação")
cena.collection.children.link(vegetacao)
for nome in (arvore, arvore_solta):
    instancia = bpy.data.objects.new(f"instância {nome}", None)
    instancia.instance_type, instancia.instance_collection = "COLLECTION", bpy.data.collections[nome]
    vegetacao.objects.link(instancia)
solta = bpy.data.objects.new("instância solta", None)
solta.instance_type, solta.instance_collection = "COLLECTION", bpy.data.collections[arvore_solta]
cena.collection.objects.link(solta)   # also shown outside the swapped collection: keeps its points


def pontos(nome: str) -> int:
    return len(bpy.data.objects[nome].data.points)


cobertura = malhas_leves.Cobertura({"Vegetação": "malha"})
para_vazias, para_completas = pecas_vazias.sincronizar(lambda o: malhas_leves.sem_os_pontos(o, cobertura))
assert sorted(b.name for b in para_vazias) == sorted([f"{com_malha}.blend", f"{arvore}.blend"]), \
    f"vão para a vazia a peça com malha no disco e a árvore só dentro da coleção trocada: {[b.name for b in para_vazias]}"
assert not para_completas
for b in para_vazias:
    assert pecas_vazias.para_a_vazia(b)
assert pontos(arvore) == 0 and pontos(arvore_solta) == PONTOS
assert pontos(com_malha) == 0 and pontos(sem_malha) == PONTOS
assert bpy.data.objects[com_malha].data[VAZIA.propriedade_dos_pontos] == PONTOS
assert tuple(bpy.data.objects[com_malha].location) == (5.0, 0.0, 0.0), "o objeto fica onde estava"

salvo = pasta / "cena.blend"
bpy.ops.wm.save_as_mainfile(filepath=str(salvo))
escondida = completas[com_malha].with_suffix(".fora")
completas[com_malha].rename(escondida)   # if the file still read the full piece, it would be missing on opening
bpy.ops.wm.open_mainfile(filepath=str(salvo))
assert not [b.filepath for b in bpy.data.libraries if b.is_missing], "o arquivo salvo leu a completa"
assert sorted(b.name for b in pecas_vazias.vazias()) == sorted([f"{com_malha}.blend", f"{arvore}.blend"])
assert pontos(com_malha) == 0
escondida.rename(completas[com_malha])

pecas_vazias.register()
durante: list[int] = []
bpy.app.handlers.render_pre.append(lambda _cena, _grafo=None: durante.append(pontos(com_malha)))
bpy.ops.render.render()
assert durante == [PONTOS], f"o render nesta janela desenha com os pontos: {durante}"
assert pontos(com_malha) == 0 and pecas_vazias.vazias(), "depois do render, a vazia volta"
pecas_vazias.unregister()

assert pecas_vazias.para_as_completas() == 2
assert pontos(com_malha) == PONTOS and not pecas_vazias.vazias()
print("PECAS_VAZIAS: tudo confere")
