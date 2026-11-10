"""Visor ao vivo: as cinco superfícies da sala desenhadas como a 3D View se desenha, e não renderizadas.

Cada superfície é desenhada pela câmera dela numa textura fora da tela (`GPUOffScreen.draw_view3d`), no shading escolhido
para o visor (no cabeçalho da fita, na janela do visor, ou no painel) e com os Pontos na janela. Os outros ajustes do
shading (cor, luz) vêm da 3D View do artista, a maior fora das janelas do visor. A fita (Image Editor) e a sala simulada
(marcas.py) mostram essas texturas. Mexer na cena, mudar o quadro ou o shading refaz as texturas depois de `atraso_s`
parado; durante a reprodução, só quando ela para.

O desenho usa a própria sala simulada, que fica sem as sobreposições (grade, câmeras, luzes) e no shading do visor. A cena
só aparece nela no quadro em que as texturas são desenhadas, e as superfícies desenhadas por cima a cobrem toda, porque o
olho está dentro da sala; no resto do tempo ela fica escondida, e girar o olho não desenha a cena. O Rendered só aparece entre os shadings do visor quando o motor da
cena desenha fora da tela (Eevee, Workbench); com o Cycles, sairia preto. Para ver a fita com o render da cena, o painel
tem Renderizar a fita (renderizar.py).

No Material Preview e no Rendered do Eevee, o visor desenha com `passadas_do_visor` passadas, e não com as da cena: fora da
tela, o Eevee faz todas de uma vez para cada superfície (com 16, segundos por parede), enquanto a janela faz uma por quadro.
As da cena voltam logo depois do desenho.

O desenho fora da tela é copiado para uma textura simples e liberado em seguida. Guardado até o Blender fechar, ele seria
liberado pelo Python depois de o Blender já ter liberado o arquivo, e o Blender caía ao sair.
"""
import bpy
import gpu
from gpu_extras.batch import batch_for_shader
from mathutils import Matrix

from . import visor
from .visor import SALA, VISOR

# Motores que desenham em Rendered fora da tela; com os outros, o visor não oferece o Rendered.
MOTORES_DA_VISTA = {"BLENDER_EEVEE", "BLENDER_EEVEE_NEXT", "BLENDER_WORKBENCH"}
# Motor que não tem o Material Preview, como na 3D View.
MOTOR_SEM_MATERIAL = "BLENDER_WORKBENCH"
# Shadings que o Eevee desenha. Fora da tela, ele faz todas as passadas de uma vez, e não uma por quadro como na janela.
SHADINGS_DO_EEVEE = {"MATERIAL", "RENDERED"}

_texturas: dict[str, gpu.types.GPUTexture] = {}
_estado: dict = {"sujo": False, "assinatura": None, "desenhando": False, "passadas_da_cena": None, "ignorar_a_troca": False}
_desenhos: list[tuple[type, object]] = []


def _na_janela_do_visor(janela: bpy.types.Window) -> bool:
    return bool(janela.screen.get(VISOR.marca_da_janela))


def vista_do_artista() -> bpy.types.SpaceView3D | None:
    """A 3D View cujo shading o visor segue: a maior fora das janelas do visor."""
    areas = [area for janela in bpy.context.window_manager.windows if not _na_janela_do_visor(janela)
             for area in janela.screen.areas if area.type == "VIEW_3D"]
    if not areas:
        return None
    return max(areas, key=lambda a: a.width * a.height).spaces.active


def vistas() -> list[bpy.types.Area]:
    """As sala simuladas abertas (a 3D View de cada janela do visor)."""
    return [area for area, _regiao in visor.vistas_do_olho()]


def desenhando_fora_da_tela() -> bool:
    """Enquanto as texturas são desenhadas: os desenhos da sala simulada (marcas.py) ficam de fora delas."""
    return _estado["desenhando"]


def _no_cabecalho_da_fita(menu: bpy.types.Header, contexto: bpy.types.Context) -> None:
    """Na janela do visor, o shading do visor fica no cabeçalho da fita, com os ícones do Blender."""
    if contexto.screen is None or not contexto.screen.get(VISOR.marca_da_janela):
        return
    menu.layout.prop(contexto.scene.visor_da_sala, "shading", expand=True, icon_only=True)


def mostrar_a_cena(area: bpy.types.Area, mostrar: bool) -> None:
    espaco = area.spaces.active
    for propriedade in espaco.bl_rna.properties:
        if propriedade.identifier.startswith("show_object_viewport_") and getattr(espaco, propriedade.identifier) != mostrar:
            setattr(espaco, propriedade.identifier, mostrar)


def _trocar_as_passadas(cena: bpy.types.Scene, passadas: int) -> None:
    """A troca refaz o grafo da cena inteira; a atualização que ela produz não pede outro desenho."""
    if cena.eevee.taa_samples == passadas:
        return
    cena.eevee.taa_samples = passadas
    _estado["ignorar_a_troca"] = True


def _baixar_as_passadas(cena: bpy.types.Scene) -> None:
    if shading_do_visor(cena) not in SHADINGS_DO_EEVEE:
        return
    if _estado["passadas_da_cena"] is None:
        _estado["passadas_da_cena"] = cena.eevee.taa_samples
    _trocar_as_passadas(cena, VISOR.passadas_do_visor)


def _devolver_as_passadas(cena: bpy.types.Scene) -> None:
    if _estado["passadas_da_cena"] is None:
        return
    _trocar_as_passadas(cena, _estado["passadas_da_cena"])
    _estado["passadas_da_cena"] = None


def _esconder_a_cena() -> None:
    for area in vistas():
        mostrar_a_cena(area, False)
    if bpy.context.window_manager.windows:
        _devolver_as_passadas(bpy.context.window_manager.windows[0].scene)
    return None


def preparar_a_vista(area: bpy.types.Area) -> None:
    """A sala simulada sem sobreposições, sem gizmos e sem cabeçalho: os botões de shading do cabeçalho dela ficariam fora
    do shading do visor, que mora no cabeçalho da fita."""
    espaco = area.spaces.active
    espaco.overlay.show_overlays = False
    espaco.show_gizmo = False
    espaco.show_region_header = False


# O Blender só guarda a lista de um EnumProperty dinâmico enquanto o Python a referencia.
_shadings_para_escolher: list[tuple[str, str, str, str, int]] = []


def shadings(_grupo: object, contexto: bpy.types.Context | None) -> list[tuple[str, str, str, str, int]]:
    """Os shadings da 3D View, com os nomes e ícones do Blender, sem o Rendered quando o motor da cena não desenha fora da
    tela e sem o Material Preview no Workbench."""
    motor = contexto.scene.render.engine if contexto is not None and contexto.scene is not None else ""
    _shadings_para_escolher[:] = _shadings_do_motor(motor)
    return _shadings_para_escolher


def _shadings_do_motor(motor: str) -> list[tuple[str, str, str, str, int]]:
    return [(i.identifier, i.name, i.description, i.icon, i.value)
            for i in bpy.types.View3DShading.bl_rna.properties["type"].enum_items
            if (i.identifier != "RENDERED" or motor in MOTORES_DA_VISTA)
            and (i.identifier != "MATERIAL" or motor != MOTOR_SEM_MATERIAL)]


def shading_do_visor(cena: bpy.types.Scene) -> str:
    """O shading escolhido para o visor, ou o `shading_de_partida` quando a escolha deixou de valer com o motor da cena
    (Rendered e o motor virou o Cycles, Material Preview e o motor virou o Workbench). Lê o número guardado, porque ler a
    propriedade com a escolha fora da lista enche o console de avisos."""
    padrao = bpy.types.View3DShading.bl_rna.properties["type"].enum_items[VISOR.shading_de_partida].value
    valor = cena.visor_da_sala.get("shading", padrao)
    return next((item[0] for item in _shadings_do_motor(cena.render.engine) if item[4] == valor), VISOR.shading_de_partida)


def _propriedades_do_shading(shading: bpy.types.View3DShading) -> list[str]:
    return [p.identifier for p in shading.bl_rna.properties
            if not p.is_readonly and p.type not in {"POINTER", "COLLECTION"} and p.identifier != "rna_type"]


def _assinatura(origem: bpy.types.SpaceView3D, tipo: str) -> tuple:
    valores = [getattr(origem.shading, nome) for nome in _propriedades_do_shading(origem.shading)]
    return (tipo, *(tuple(v) if hasattr(v, "__len__") and not isinstance(v, str) else v for v in valores))


def _copiar_shading(origem: bpy.types.SpaceView3D, destino: bpy.types.SpaceView3D, tipo: str) -> None:
    """O tipo é o do visor; o resto vem da vista do artista. A luz de estúdio só vem quando os dois tipos são iguais: a
    lista delas muda com o tipo (as do Solid não existem no Material Preview)."""
    destino.shading.type = tipo
    destino.shading.light = origem.shading.light
    for nome in _propriedades_do_shading(origem.shading):
        if nome in {"type", "light"} or (nome == "studio_light" and origem.shading.type != tipo):
            continue
        setattr(destino.shading, nome, getattr(origem.shading, nome))


def tela_da_fita(cena: bpy.types.Scene) -> bpy.types.Image:
    """A imagem preta do tamanho da fita, sobre a qual o Image Editor desenha as texturas (a fita ao vivo)."""
    largura, altura = (max(1, round(t * cena.visor_da_sala.escala)) for t in visor.tamanho_da_fita())
    imagem = bpy.data.images.get(VISOR.nome_da_imagem)
    if imagem is None:
        imagem = bpy.data.images.new(VISOR.nome_da_imagem, largura, altura, alpha=False)
    elif tuple(imagem.size) != (largura, altura):
        imagem.scale(largura, altura)
    else:
        return imagem
    imagem.pixels.foreach_set([0.0, 0.0, 0.0, 1.0] * (largura * altura))
    imagem.update()
    return imagem


def _redesenhar(tipos: set[str]) -> None:
    for janela in bpy.context.window_manager.windows:
        for area in janela.screen.areas:
            if area.type in tipos:
                area.tag_redraw()


def _refazer() -> None:
    """Põe a sala simulada no shading do visor, com a cor e a luz da vista do artista, e pede a ela as texturas."""
    origem = vista_do_artista()
    cena = bpy.context.window_manager.windows[0].scene if bpy.context.window_manager.windows else None
    if origem is None or cena is None or not vistas():
        return None
    for area in vistas():
        preparar_a_vista(area)
        mostrar_a_cena(area, True)
        _copiar_shading(origem, area.spaces.active, shading_do_visor(cena))
    _estado["assinatura"] = _assinatura(origem, shading_do_visor(cena))
    _baixar_as_passadas(cena)
    tela_da_fita(cena)
    _estado["sujo"] = True
    for area in vistas():
        area.tag_redraw()
    return None


def pedir() -> None:
    """Refaz as texturas depois de `atraso_s` sem novo pedido."""
    if bpy.app.background:
        return
    if bpy.app.timers.is_registered(_refazer):
        bpy.app.timers.unregister(_refazer)
    bpy.app.timers.register(_refazer, first_interval=VISOR.atraso_s)


def _seguir_o_shading() -> float | None:
    """Pede um desenho novo quando o shading da vista do artista muda. Para sozinho sem janela do visor."""
    if not vistas():
        return None
    origem = vista_do_artista()
    cena = bpy.context.window_manager.windows[0].scene
    if origem is not None and _assinatura(origem, shading_do_visor(cena)) != _estado["assinatura"]:
        pedir()
    return VISOR.intervalo_da_janela_s


def seguir() -> None:
    if not bpy.app.timers.is_registered(_seguir_o_shading):
        bpy.app.timers.register(_seguir_o_shading, first_interval=0.0)
    pedir()


def textura(superficie: str) -> gpu.types.GPUTexture | None:
    return _texturas.get(superficie)


def _copiar(origem: gpu.types.GPUTexture, destino: gpu.types.GPUTexture) -> None:
    """Desenha `origem` cobrindo `destino` inteiro, sem mistura."""
    sombreador = gpu.shader.from_builtin("IMAGE")
    lote = batch_for_shader(sombreador, "TRI_FAN", {"pos": [(-1.0, -1.0, 0.0), (1.0, -1.0, 0.0), (1.0, 1.0, 0.0), (-1.0, 1.0, 0.0)],
                                                    "texCoord": [(0.0, 0.0), (1.0, 0.0), (1.0, 1.0), (0.0, 1.0)]})
    quadro = gpu.types.GPUFrameBuffer(color_slots=destino)
    with quadro.bind():
        quadro.viewport_set(0, 0, destino.width, destino.height)
        gpu.state.blend_set("NONE")
        with gpu.matrix.push_pop(), gpu.matrix.push_pop_projection():
            gpu.matrix.load_identity()
            gpu.matrix.load_projection_matrix(Matrix.Identity(4))
            sombreador.uniform_sampler("image", origem)
            lote.draw(sombreador)


def _desenhar_as_superficies() -> None:
    """Na sala simulada, quando há pedido: cada superfície pela câmera dela, no tamanho dela na fita."""
    contexto = bpy.context
    if not _estado["sujo"] or contexto.area is None or contexto.area.as_pointer() not in {a.as_pointer() for a in vistas()}:
        return
    _estado["sujo"] = False
    cena = contexto.scene
    try:
        cameras = visor.cameras_da_sala(visor.sala_do_visor(cena))
    except RuntimeError as erro:
        print(f"Visor da sala: {erro}")
        return
    grafo = contexto.evaluated_depsgraph_get()
    escala = cena.visor_da_sala.escala
    for camera in cameras:
        nome = camera[VISOR.propriedade_da_superficie]
        superficie = SALA.superficie(nome)
        largura = max(1, round(superficie.largura_m * SALA.pixels_por_metro * escala))
        altura = max(1, round(superficie.altura_m * SALA.pixels_por_metro * escala))
        guardada = _texturas.get(nome)
        if guardada is None or (guardada.width, guardada.height) != (largura, altura):
            guardada = _texturas[nome] = gpu.types.GPUTexture((largura, altura), format="RGBA8")
        fora = gpu.types.GPUOffScreen(largura, altura)
        _estado["desenhando"] = True
        try:
            fora.draw_view3d(cena, contexto.view_layer, contexto.space_data, contexto.region, camera.matrix_world.inverted(),
                             camera.calc_matrix_camera(grafo, x=largura, y=altura), do_color_management=True)
            _copiar(fora.texture_color, guardada)
        finally:
            _estado["desenhando"] = False
            fora.free()
    if not bpy.app.timers.is_registered(_esconder_a_cena):
        bpy.app.timers.register(_esconder_a_cena, first_interval=0.0)
    _redesenhar({"VIEW_3D", "IMAGE_EDITOR"})


def _desenhar_na_fita() -> None:
    """No Image Editor com a fita ao vivo, cada textura no retângulo da superfície, espelhada como na fita renderizada."""
    contexto = bpy.context
    espaco = contexto.space_data
    if espaco is None or espaco.image is None or espaco.image.name != VISOR.nome_da_imagem:
        return
    try:
        sala = visor.sala_do_visor(contexto.scene)
        cameras = {c[VISOR.propriedade_da_superficie]: c for c in visor.cameras_da_sala(sala)}
        lugares = visor.lugares_na_fita(contexto.scene.visor_da_sala.primeira_da_fita)
    except RuntimeError:
        return
    largura_da_fita, altura_da_fita = visor.tamanho_da_fita()
    no_ecra = contexto.region.view2d.view_to_region
    sombreador = gpu.shader.from_builtin("IMAGE")
    for nome, (x, y, w, h) in lugares.items():
        textura_ = textura(nome)
        if textura_ is None:
            continue
        x0, y0 = no_ecra(x / largura_da_fita, y / altura_da_fita, clip=False)
        x1, y1 = no_ecra(min(1.0, (x + w) / largura_da_fita), (y + h) / altura_da_fita, clip=False)
        u0, u1 = (1.0, 0.0) if cameras[nome]["espelhar_no_visor"] else (0.0, 1.0)
        lote = batch_for_shader(sombreador, "TRI_FAN", {"pos": [(x0, y0, 0.0), (x1, y0, 0.0), (x1, y1, 0.0), (x0, y1, 0.0)],
                                                        "texCoord": [(u0, 0.0), (u1, 0.0), (u1, 1.0), (u0, 1.0)]})
        sombreador.uniform_sampler("image", textura_)
        lote.draw(sombreador)


def _muda_as_superficies(grafo: bpy.types.Depsgraph) -> bool:
    """Se a atualização mexe no que as câmeras da sala veem. Fica de fora a cena sem nada marcado, que é o que mostrar e
    esconder a cena na sala simulada produz."""
    for atualizacao in grafo.updates:
        marcada = atualizacao.is_updated_geometry or atualizacao.is_updated_transform or atualizacao.is_updated_shading
        if isinstance(atualizacao.id, bpy.types.Scene) and not marcada:
            continue
        return True
    return False


@bpy.app.handlers.persistent
def _ao_mudar(_cena: bpy.types.Scene, grafo: bpy.types.Depsgraph | None = None) -> None:
    if _estado["ignorar_a_troca"]:
        _estado["ignorar_a_troca"] = False
        return
    if not vistas() or (grafo is not None and not _muda_as_superficies(grafo)):
        return
    tela = bpy.context.screen
    if tela is not None and tela.is_animation_playing:
        return
    pedir()


@bpy.app.handlers.persistent
def _ao_mudar_o_quadro(_cena: bpy.types.Scene, _grafo: object = None) -> None:
    """Ao mudar o quadro, fora da reprodução, e ao parar a reprodução."""
    tela = bpy.context.screen
    if vistas() and not (tela is not None and tela.is_animation_playing):
        pedir()


@bpy.app.handlers.persistent
def _ao_abrir(_arquivo: str, _grafo: object = None) -> None:
    """Num arquivo salvo com a janela do visor, as texturas recomeçam do zero."""
    _texturas.clear()
    _estado["assinatura"] = None
    if vistas():
        seguir()


HANDLERS = ((bpy.app.handlers.depsgraph_update_post, _ao_mudar), (bpy.app.handlers.frame_change_post, _ao_mudar_o_quadro),
            (bpy.app.handlers.animation_playback_post, _ao_mudar_o_quadro), (bpy.app.handlers.load_post, _ao_abrir))


def register() -> None:
    _desenhos.append((bpy.types.SpaceView3D,
                      bpy.types.SpaceView3D.draw_handler_add(_desenhar_as_superficies, (), "WINDOW", "POST_PIXEL")))
    _desenhos.append((bpy.types.SpaceImageEditor,
                      bpy.types.SpaceImageEditor.draw_handler_add(_desenhar_na_fita, (), "WINDOW", "POST_PIXEL")))
    for lista, funcao in HANDLERS:
        lista.append(funcao)
    bpy.types.IMAGE_HT_header.append(_no_cabecalho_da_fita)


def unregister() -> None:
    for funcao in (_refazer, _seguir_o_shading, _esconder_a_cena):
        if bpy.app.timers.is_registered(funcao):
            bpy.app.timers.unregister(funcao)
    bpy.types.IMAGE_HT_header.remove(_no_cabecalho_da_fita)
    for lista, funcao in HANDLERS:
        lista.remove(funcao)
    for espaco, desenho in _desenhos:
        espaco.draw_handler_remove(desenho, "WINDOW")
    _desenhos.clear()
    _texturas.clear()
