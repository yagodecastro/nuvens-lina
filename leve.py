"""Modo leve: a janela 3D desenha só uma fração dos pontos das nuvens, para tocar a animação mais rápido; o render sai com todos.

Ligado, grava em cada cena aberta a propriedade `modo_leve.propriedade_da_cena` de dados.json com a fração do painel;
desligado, apaga a propriedade. Quem lê é o grupo "Pontos da nuvem" de cada peça (pontos.reduzir_na_janela, no
nuvens-blender), por um driver que só pesa na janela: no render, o nó Is Viewport deixa passar todos os pontos. Assim o
complemento não mexe na peça, que chega vinculada da biblioteca e não se edita da cena, nem na tomada do artista.

Nada disso vai para o arquivo: o botão e a fração ficam no Window Manager, que o Blender não grava, e a propriedade sai das
cenas antes de salvar e volta logo depois. Ao abrir outro arquivo, o Modo leve continua como estava e vale para ele.
Peça montada antes do Modo leve não tem o driver e continua inteira na janela; o painel avisa quando nenhuma peça o tem.
"""
import bpy

from . import dados

LEVE = dados.modo_leve()


def _redesenhar() -> None:
    for janela in bpy.context.window_manager.windows:
        for area in janela.screen.areas:
            if area.type == "VIEW_3D":
                area.tag_redraw()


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
    estado = bpy.context.window_manager.modo_leve
    gravar_nas_cenas(estado.fracao if estado.ligado else None)
    _redesenhar()


# O Window Manager volta ao padrão quando outro arquivo é aberto; a sessão guarda o botão e a fração para devolvê-los.
_na_sessao: dict[str, object] = {}


def _ao_mudar(grupo: "ModoLeve", _contexto: bpy.types.Context) -> None:
    _na_sessao.update(ligado=grupo.ligado, fracao=grupo.fracao)
    aplicar()


@bpy.app.handlers.persistent
def _antes_de_salvar(_arquivo: str, _grafo: object = None) -> None:
    gravar_nas_cenas(None)


@bpy.app.handlers.persistent
def _depois_de_salvar(_arquivo: str, _grafo: object = None) -> None:
    aplicar()


@bpy.app.handlers.persistent
def _ao_abrir(_arquivo: str, _grafo: object = None) -> None:
    """O arquivo aberto segue o botão como estava antes de abri-lo."""
    estado = bpy.context.window_manager.modo_leve
    if _na_sessao and (estado.ligado, estado.fracao) != (_na_sessao["ligado"], _na_sessao["fracao"]):
        ligado, fracao = _na_sessao["ligado"], _na_sessao["fracao"]   # cada update abaixo regrava _na_sessao
        estado.fracao = fracao
        estado.ligado = ligado
        aplicar()
        return
    aplicar()


def grupos_com_modo_leve() -> list[bpy.types.NodeTree]:
    """Os grupos de pontos carregados (das peças vinculadas ou locais) que sabem obedecer ao Modo leve."""
    return [g for g in bpy.data.node_groups if g.bl_idname == "GeometryNodeTree" and LEVE.nome_do_no in g.nodes]


class ModoLeve(bpy.types.PropertyGroup):
    ligado: bpy.props.BoolProperty(
        name="Modo leve", update=_ao_mudar,
        description="Na janela 3D, desenha só uma parte dos pontos das nuvens, para a animação tocar mais rápido. "
                    "O render (F12 e o visor da sala) sai sempre com todos os pontos, e nada disso é gravado no arquivo")
    fracao: bpy.props.FloatProperty(
        name="Pontos na janela", subtype="FACTOR", default=LEVE.fracao, min=LEVE.fracao_minima, max=1.0, update=_ao_mudar,
        description="A parte dos pontos de cada nuvem que a janela desenha com o Modo leve ligado; 1 desenha todos")


def _botao_no_cabecalho(menu: bpy.types.Header, contexto: bpy.types.Context) -> None:
    menu.layout.prop(contexto.window_manager.modo_leve, "ligado", text="Modo leve", icon="MOD_DECIM", toggle=True)


class SALA_PT_modo_leve(bpy.types.Panel):
    bl_label = "Modo leve"
    bl_space_type = "VIEW_3D"
    bl_region_type = "UI"
    bl_category = "Sala"

    def draw_header(self, contexto: bpy.types.Context) -> None:
        self.layout.prop(contexto.window_manager.modo_leve, "ligado", text="")

    def draw(self, contexto: bpy.types.Context) -> None:
        estado = contexto.window_manager.modo_leve
        coluna = self.layout.column()
        coluna.active = estado.ligado
        coluna.prop(estado, "fracao", slider=True)
        if not grupos_com_modo_leve():
            self.layout.label(text="As peças desta cena são de antes do Modo leve", icon="INFO")


CLASSES = (ModoLeve, SALA_PT_modo_leve)
HANDLERS = ((bpy.app.handlers.save_pre, _antes_de_salvar), (bpy.app.handlers.save_post, _depois_de_salvar),
            (bpy.app.handlers.load_post, _ao_abrir))


def register() -> None:
    for classe in CLASSES:
        bpy.utils.register_class(classe)
    bpy.types.WindowManager.modo_leve = bpy.props.PointerProperty(type=ModoLeve)
    bpy.types.VIEW3D_HT_header.append(_botao_no_cabecalho)
    for lista, funcao in HANDLERS:
        lista.append(funcao)


def unregister() -> None:
    for lista, funcao in HANDLERS:
        lista.remove(funcao)
    gravar_nas_cenas(None)
    bpy.types.VIEW3D_HT_header.remove(_botao_no_cabecalho)
    del bpy.types.WindowManager.modo_leve
    for classe in reversed(CLASSES):
        bpy.utils.unregister_class(classe)
