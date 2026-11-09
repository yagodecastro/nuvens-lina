"""Pontos na janela: a janela 3D desenha só uma parte dos pontos das nuvens, para tocar a animação mais rápido; o render sai
com todos.

Um controle só, de `modo_leve.pontos_minimo_pct` a 100% (dados.json), no cabeçalho da 3D View e na aba Sala. Abaixo de 100%,
grava em cada cena aberta a propriedade `modo_leve.propriedade_da_cena` com a fração; em 100%, apaga a propriedade, e a
janela mostra a nuvem inteira. Quem lê é o grupo "Pontos da nuvem" de cada peça (pontos.reduzir_na_janela, no
nuvens-blender), por um driver que só pesa na janela: no render, o nó Is Viewport deixa passar todos os pontos. Assim o
complemento não mexe na peça, que chega vinculada da biblioteca e não se edita da cena, nem na tomada do artista.

Nada disso vai para o arquivo: o controle fica no Window Manager, que o Blender não grava, e a propriedade sai das cenas
antes de salvar e volta logo depois. Ao abrir outro arquivo, o valor continua o mesmo e vale para ele. Peça montada antes
disso não tem o driver e continua inteira na janela; o painel avisa quando nenhuma peça o tem.
"""
import bpy

from . import dados

LEVE = dados.modo_leve()


def _redesenhar() -> None:
    for janela in bpy.context.window_manager.windows:
        for area in janela.screen.areas:
            if area.type == "VIEW_3D":
                area.tag_redraw()


def grupos_com_modo_leve() -> list[bpy.types.NodeTree]:
    """Os grupos de pontos carregados (das peças vinculadas ou locais) que obedecem aos Pontos na janela."""
    return [g for g in bpy.data.node_groups if g.bl_idname == "GeometryNodeTree" and LEVE.nome_do_no in g.nodes]


def gravar_nas_cenas(fracao: float | None) -> None:
    """Grava a fração em cada cena, ou apaga a propriedade com None, e avisa o Blender para refazer as peças na janela."""
    for cena in bpy.data.scenes:
        if cena.library is not None:
            continue
        if fracao is not None:
            cena[LEVE.propriedade_da_cena] = fracao
        elif LEVE.propriedade_da_cena in cena:
            del cena[LEVE.propriedade_da_cena]
        cena.update_tag()
    # Propriedade gravada pelo Python não avisa o Blender sozinha. Medido sem janela em 09/11/2026: só com a cena e os grupos
    # das peças marcados o driver relê a fração a cada mudança; marcar só um dos dois não basta.
    for grupo in grupos_com_modo_leve():
        grupo.update_tag()


def aplicar() -> None:
    pontos = bpy.context.window_manager.pontos_na_janela
    gravar_nas_cenas(None if pontos >= 100 else pontos / 100)
    _redesenhar()


# O Window Manager volta ao padrão quando outro arquivo é aberto; a sessão guarda o valor para devolvê-lo.
_na_sessao: dict[str, int] = {}


def _ao_mudar(gerenciador: bpy.types.WindowManager, _contexto: bpy.types.Context) -> None:
    _na_sessao["pontos"] = gerenciador.pontos_na_janela
    aplicar()


@bpy.app.handlers.persistent
def _antes_de_salvar(_arquivo: str, _grafo: object = None) -> None:
    gravar_nas_cenas(None)


@bpy.app.handlers.persistent
def _depois_de_salvar(_arquivo: str, _grafo: object = None) -> None:
    aplicar()


@bpy.app.handlers.persistent
def _ao_abrir(_arquivo: str, _grafo: object = None) -> None:
    """O arquivo aberto segue o valor de antes de abri-lo."""
    gerenciador = bpy.context.window_manager
    if "pontos" in _na_sessao and gerenciador.pontos_na_janela != _na_sessao["pontos"]:
        gerenciador.pontos_na_janela = _na_sessao["pontos"]   # o update grava nas cenas
        return
    aplicar()


def _no_cabecalho(menu: bpy.types.Header, contexto: bpy.types.Context) -> None:
    linha = menu.layout.row(align=True)
    linha.ui_units_x = LEVE.largura_no_cabecalho
    linha.prop(contexto.window_manager, "pontos_na_janela", slider=True)


class SALA_PT_pontos_na_janela(bpy.types.Panel):
    bl_label = "Pontos na janela"
    bl_space_type = "VIEW_3D"
    bl_region_type = "UI"
    bl_category = "Sala"

    def draw(self, contexto: bpy.types.Context) -> None:
        self.layout.prop(contexto.window_manager, "pontos_na_janela", slider=True)
        if not grupos_com_modo_leve():
            self.layout.label(text="As peças desta cena são de antes deste controle", icon="INFO")


HANDLERS = ((bpy.app.handlers.save_pre, _antes_de_salvar), (bpy.app.handlers.save_post, _depois_de_salvar),
            (bpy.app.handlers.load_post, _ao_abrir))


def register() -> None:
    bpy.utils.register_class(SALA_PT_pontos_na_janela)
    bpy.types.WindowManager.pontos_na_janela = bpy.props.IntProperty(
        name="Pontos na janela", subtype="PERCENTAGE", default=LEVE.pontos_de_partida_pct, min=LEVE.pontos_minimo_pct,
        max=100, step=LEVE.passo_pct, update=_ao_mudar,
        description="A parte dos pontos de cada nuvem que a janela 3D desenha; 100% desenha todos. Menos pontos, a animação "
                    "toca mais rápido. O render (F12 e o visor da sala) sai sempre com todos, e o valor não é gravado no arquivo")
    bpy.types.VIEW3D_HT_header.append(_no_cabecalho)
    for lista, funcao in HANDLERS:
        lista.append(funcao)


def unregister() -> None:
    for lista, funcao in HANDLERS:
        lista.remove(funcao)
    gravar_nas_cenas(None)
    bpy.types.VIEW3D_HT_header.remove(_no_cabecalho)
    del bpy.types.WindowManager.pontos_na_janela
    bpy.utils.unregister_class(SALA_PT_pontos_na_janela)
