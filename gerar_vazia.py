"""Writes the empty version of pieces: the same objects, collections, materials and names as the full piece, with every point
cloud of the file holding no point (`modo_leve.versao_vazia` in dados.json). The scene can then relocate the library to it, as
with the light version, and keep the objects of the pieces (and where they are) without the points in memory. Each empty point
cloud keeps the materials and custom properties of the full one, except the level table (niveis.py), and stores how many points
the full one has (`propriedade_dos_pontos`). The collections stop being assets, or the piece would show twice in the Asset
Browser.

Opens each piece as the main file, so it only runs in a windowless Blender, as a script:

    blender --background --factory-startup --python gerar_vazia.py -- <source folder> <destination folder> <relative paths...>

Each relative path is a full piece under <source folder>; its empty version goes to the same relative path under <destination
folder>, with the suffix. A destination folder equal to the source writes it next to the full piece. An empty version newer than
its full piece is kept. A piece without point clouds gets no empty version. Each result is one line starting with VAZIA."""
import importlib
import os
import sys
import types
from pathlib import Path

import bpy

if __package__:
    from . import dados, niveis
else:
    _PACOTE = "nuvens_lina_gerar_vazia"
    _modulo = types.ModuleType(_PACOTE)
    _modulo.__path__ = [str(Path(__file__).resolve().parent)]
    sys.modules[_PACOTE] = _modulo
    dados = importlib.import_module(f"{_PACOTE}.dados")
    niveis = importlib.import_module(f"{_PACOTE}.niveis")


def esvaziar(nuvem: bpy.types.PointCloud, vazia: "dados.VersaoVazia") -> bpy.types.PointCloud:
    """A point cloud with no point in place of `nuvem`: same name, materials and properties, the same users."""
    nova = bpy.data.pointclouds.new(nuvem.name + ".vazia")
    nova.resize(0)
    for material in nuvem.materials:
        nova.materials.append(material)
    for chave in nuvem.keys():   # noqa: SIM118 (a Blender ID is not iterable without keys)
        if chave != niveis.PROPRIEDADE:
            nova[chave] = nuvem[chave]
    nova[vazia.propriedade_dos_pontos] = len(nuvem.points)
    nome = nuvem.name
    nuvem.user_remap(nova)
    bpy.data.pointclouds.remove(nuvem)
    nova.name = nome
    return nova


def gravar(completa: Path, destino: Path, vazia: "dados.VersaoVazia") -> int:
    """Writes the empty version of `completa` at `destino`; returns how many point clouds it emptied (0: nothing written)."""
    bpy.ops.wm.open_mainfile(filepath=str(completa), load_ui=False)
    nuvens = [n for n in bpy.data.pointclouds if n.library is None]
    if not nuvens:
        return 0
    for nuvem in nuvens:
        esvaziar(nuvem, vazia)
    for colecao in bpy.data.collections:
        if colecao.library is None and colecao.asset_data is not None:
            colecao.asset_clear()
    destino.parent.mkdir(parents=True, exist_ok=True)
    parcial = destino.with_name(destino.stem + ".gravando" + destino.suffix)
    # the relative paths stay as in the full piece: the empty version is meant to sit next to it, wherever it is staged first
    bpy.ops.wm.save_as_mainfile(filepath=str(parcial), compress=True, relative_remap=False)
    os.replace(parcial, destino)
    return len(nuvens)


def _principal() -> None:
    argumentos = sys.argv[sys.argv.index("--") + 1:] if "--" in sys.argv else []
    if len(argumentos) < 3:
        raise SystemExit("uso: blender --background --factory-startup --python gerar_vazia.py -- <origem> <destino> <relativos...>")
    origem, destino_raiz, relativos = Path(argumentos[0]), Path(argumentos[1]), argumentos[2:]
    vazia = dados.versao_vazia()
    for relativo in relativos:
        completa = origem / relativo
        nome = vazia.vazia_de(relativo)
        if nome is None:
            raise SystemExit(f"{relativo}: não é a peça completa de um .blend")
        destino = destino_raiz / nome
        if destino.is_file() and destino.stat().st_mtime > completa.stat().st_mtime:
            print(f"VAZIA ja {relativo}", flush=True)
            continue
        nuvens = gravar(completa, destino, vazia)
        if nuvens == 0:
            print(f"VAZIA sem_nuvem {relativo}", flush=True)
            continue
        print(f"VAZIA ok {relativo} {nuvens} nuvem(ns) {destino.stat().st_size // 1024} kB", flush=True)
    print("VAZIA fim", flush=True)


if __name__ == "__main__":
    _principal()
