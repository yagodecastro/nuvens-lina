"""Roda dentro do Blender, sem janela (`test_no_blender.py`): uma peça vinculada de uma biblioteca e, ao lado dela, a malha do
projeto. `sincronizar` põe um vazio que instancia a coleção da malha ligada do disco; `tirar_todas` tira o vazio, o vínculo e a
coleção do complemento; um arquivo salvo com a malha e reaberto perde os restos em `apagar_restos`. Termina com 0 quando confere."""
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
from nuvens_lina import malhas_leves

MALHAS = malhas_leves.MALHAS
chave, peca = next((c, n) for n, c in MALHAS.pecas.items() if not n.endswith("-mobilia"))
arquivo = MALHAS.arquivos[chave]
biblioteca = pasta / "biblioteca" / "lugar"
biblioteca.mkdir(parents=True)
(pasta / "malha-ita-ce").mkdir()


def gravar(caminho: Path, colecao: str, objeto: str) -> None:
    bpy.ops.wm.read_factory_settings(use_empty=True)
    c = bpy.data.collections.new(colecao)
    c.objects.link(bpy.data.objects.new(objeto, bpy.data.meshes.new(objeto)))
    bpy.context.scene.collection.children.link(c)
    bpy.ops.wm.save_as_mainfile(filepath=str(caminho))


gravar(pasta / "malha-ita-ce" / arquivo.arquivo, arquivo.colecao, "parede")
gravar(biblioteca / f"{peca}.blend", peca, peca)

bpy.ops.wm.read_factory_settings(use_empty=True)
with bpy.data.libraries.load(str(biblioteca / f"{peca}.blend"), link=True) as (de, para):
    para.collections = [peca]
bpy.context.scene.collection.children.link(bpy.data.collections[peca])
objeto = bpy.data.objects[peca]
assert malhas_leves.existe(objeto) == chave, "a peça vinculada acha a malha ao lado da biblioteca"

cena = bpy.context.scene
desejadas = {chave: str(biblioteca)}
assert malhas_leves.a_sincronizar(desejadas)
malhas_leves.sincronizar(cena, desejadas)
assert not malhas_leves.a_sincronizar(desejadas)
vazios = [o for o in bpy.data.objects if MALHAS.propriedade_do_objeto in o]
assert len(vazios) == 1 and vazios[0].instance_type == "COLLECTION" and vazios[0].hide_render
assert vazios[0].instance_collection.library is not None and len(vazios[0].instance_collection.objects) == 1
assert MALHAS.colecao_do_complemento in cena.collection.children

malhas_leves.sincronizar(cena, desejadas)   # de novo: nada a fazer, sem duplicar
assert len([o for o in bpy.data.objects if MALHAS.propriedade_do_objeto in o]) == 1

salvo = pasta / "com-malha.blend"
bpy.ops.wm.save_as_mainfile(filepath=str(salvo))
bpy.ops.wm.open_mainfile(filepath=str(salvo))
assert any(MALHAS.propriedade_do_objeto in o for o in bpy.data.objects), "o salvamento sem o Modo leve levou a malha"
malhas_leves.apagar_restos()
assert not any(MALHAS.propriedade_do_objeto in o for o in bpy.data.objects)
assert MALHAS.colecao_do_complemento not in bpy.data.collections
assert not [b for b in bpy.data.libraries if "malha-ita-ce" in b.filepath], "o vínculo da malha ficou"

desejadas = {chave: str(biblioteca)}
malhas_leves.sincronizar(bpy.context.scene, desejadas)
malhas_leves.tirar_todas()
assert not any(MALHAS.propriedade_do_objeto in o for o in bpy.data.objects)
assert MALHAS.colecao_do_complemento not in bpy.data.collections
assert not [b for b in bpy.data.libraries if "malha-ita-ce" in b.filepath]
assert malhas_leves.a_sincronizar(desejadas)
print("MALHAS_NO_LUGAR: tudo confere")
