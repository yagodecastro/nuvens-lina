"""Modo leve: as nuvens desenhadas direto pela placa de vídeo, só na janela.

O botão *Modo leve* (cabeçalho da 3D View e aba Nuvens, desligado ao começar) troca o jeito de desenhar: as peças sem efeito
vão pela placa (`desenho_na_placa.py`), e as com efeito ganham um modificador de redução (`reducao.py`), com a parte dos
pontos que a mesma *Densidade* pede para ela. Desligado, a janela mostra tudo como no render. O botão e os controles ficam no Window Manager, e a escolha
do artista vai também para o `.blend` (`opcoes.py`): ao abrir o arquivo, o Modo leve religa se estava ligado. O que o
complemento muda nas peças não vai: é devolvido antes de salvar. O render (F12, `render.py`, Renderizar a fita) nunca muda:
lá só vale o Geometry Nodes, com todos os efeitos.

Uma peça é uma malha com o modificador "Pontos da nuvem" (a antiga) ou uma nuvem de pontos nativa com o atributo da cor
(`pontos_da_peca.py`, desde a 1.18.0), e é classificada:
- sem efeito (só o "Pontos da nuvem" ligado na janela, ou a nativa sem modificador ligado): vai para a placa, depois de
  enviada;
- com efeito (outro modificador ligado na janela além da redução; na nativa, qualquer um): liberada ou local, ganha no topo
  da pilha o modificador de redução, só na janela (`reducao.py`), e os efeitos seguem ligados. A parte dos pontos é a que a
  *Densidade* pede para a distância do olho mais perto à caixa da peça, como na placa, subida ao degrau seguinte de
  `degraus_da_reducao` (a entrada da redução só muda quando o degrau muda). Selecionada, só vinculada ou no último degrau
  (perto, com *Pontos de perto* em 100%), fica inteira, sem a redução. Quando os efeitos da biblioteca chegarem à placa (`efeitos_na_placa.efeitos_da_peca`), é aqui, em
  `_efeitos_ligados`, que a peça com só esses efeitos passa a ir;
- em modo de edição, escondida pelo artista ou mexida à mão: fica no Geometry Nodes.

Tirar a peça do desenho do Blender depende de ela ser editável. Liberada (Library Override) ou local: `show_viewport` do
"Pontos da nuvem" desligado (a nativa não o tem) e `display_type = 'BOUNDS'`; ela continua selecionável e se move como sempre. Só vinculada: o
Blender não deixa mexer no modificador, então o olho dela fecha (`hide_set`). O complemento guarda só o que mudou. Se o
artista mexer à mão no olho, no modificador ou no jeito de mostrar a peça, ela sai do cuidado do Modo leve até o botão ser
desligado e ligado de novo.

A peça só vinculada selecionada por clique (`selecao_na_placa`) volta ao Geometry Nodes enquanto estiver selecionada: a seleção
abre o olho dela e a declara em `devolvidas_ao_geometry_nodes()`; aqui ela deixa de ser "mexida à mão" e de ir à placa (motivo
`selecionada`), e ao perder a seleção volta à placa e o olho fecha de novo. Só este módulo fecha o olho. Enquanto o Geometry
Nodes a desenha, ela segue numerada na textura da seleção (`Entrada.so_na_selecao`), para o clique achá-la e não a peça atrás.

O que muda nas peças é devolvido antes de salvar (`save_pre`) e refeito depois (`save_post`), ao desligar e ao descarregar o
complemento; o modificador de redução sai junto e volta depois. Devolver é campo por campo (`marca_do_modo_leve`): só volta o campo que ainda está como o Modo leve o deixou, e
o que o artista mudou depois fica. A peça que deixa de parecer aplicada (o artista mudou o *Display As*, um desfazer) tem
devolvido na hora o que ainda é do Modo leve, antes de sair do cuidado dele. O salvamento automático não chama `save_pre` e
grava as peças aplicadas: por isso cada peça aplicada tem uma marca na camada de vista, que vai junto para o arquivo, e ao
abrir um arquivo (`load_post`), nesta sessão ou numa nova, as peças marcadas voltam ao que eram. Depois de desfazer ou
refazer (`undo_post`, `redo_post`) as referências aos objetos morrem: os objetos são buscados de novo, e o que o desfazer
voltou é aplicado outra vez, senão a peça sairia duas vezes; a redução que o desfazer trouxe ou levou é acertada pela
classificação (`reducao.por` deixa um modificador por peça, `reducao.tirar` tira o da peça que não deve tê-lo).

Um erro na classificação ou na carga (`reclassificar` e o timer `_carregar_uma`) vai ao console e ao painel e não para o
timer: se é de uma peça, ela fica no Geometry Nodes com o erro como motivo até o Modo leve ser religado; senão, o painel o
mostra numa linha própria.
"""
import math
import textwrap
import time
import traceback
from collections.abc import Callable
from dataclasses import dataclass, field

import blf
import bpy
import gpu
import numpy as np
from gpu_extras.batch import batch_for_shader
from mathutils import Matrix

from . import (
    campo_de_visao,
    desenho_na_placa,
    leve,
    leves_locais,
    liberacao,
    malhas_leves,
    marca_do_modo_leve,
    no_visor,
    opcoes,
    pecas_leves,
    pecas_vazias,
    pontos_da_peca,
    reducao,
    selecao_na_placa,
    teto,
)
from .desenho_na_placa import Entrada
from .leitura_do_efeito import Leitura
from .marca_do_modo_leve import Agora, Devolucao, Marca
from .opcoes import Propriedade

PLACA = desenho_na_placa.PLACA
PROPRIEDADE_DO_BOTAO = desenho_na_placa.PROPRIEDADE_DO_BOTAO
PROPRIEDADE_DAS_MALHAS = "modo_leve_com_malhas"
_malhas_geradas: dict[str, bpy.types.Object] = {}   # chave da malha gerada -> a peça de que ela sai
_malhas_desejadas: dict[str, tuple[str, Matrix]] = {}   # chave da malha -> pasta da biblioteca de uma peça dela e onde a malha vai
CONTROLES = (PROPRIEDADE_DAS_MALHAS, desenho_na_placa.PROPRIEDADE_DA_ESCALA, desenho_na_placa.PROPRIEDADE_DA_LUZ, desenho_na_placa.PROPRIEDADE_DA_CHEIA,
             desenho_na_placa.PROPRIEDADE_DA_PARTE_MINIMA, desenho_na_placa.PROPRIEDADE_DA_PARTE_PERTO,
             desenho_na_placa.PROPRIEDADE_DO_TETO)
DEGRAUS = PLACA.pela_distancia.degraus_da_reducao
RAIO_EM_M_POR_CM_DE_DIAMETRO = 1 / 200   # o Tamanho do ponto (cm) da peça antiga é o diâmetro


@dataclass
class Peca:
    """O que o Modo leve sabe de uma peça."""
    nome: str                       # name_full do objeto
    objeto: bpy.types.Object
    modo: str                       # "override" (editável: local ou liberada) ou "vinculada"
    aplicado: bool = False          # o complemento tirou a peça do desenho do Blender
    do_artista: bool = False        # o artista mexeu à mão depois: fora do cuidado até religar
    marca: Marca | None = None      # os valores de antes de aplicar
    destino: str = "gn"             # "placa" ou "gn"
    motivo: str = "carregando"      # chave de PLACA.motivos
    detalhe: str = ""               # o modificador do efeito ou o erro
    visivel: bool = True
    raio_m: float = 0.0             # o raio do ponto, nas coordenadas da peça
    fracao: float = 1.0             # o Pontos no render (%) da peça antiga; 1 na nativa
    parte_da_reducao: float = 1.0   # o degrau da redução que a peça com efeito pediu por último
    leitura: Leitura = field(default_factory=Leitura)   # o resultado dos efeitos que foi à placa (`leitura_do_efeito.py`)
    avaliacao: tuple[float, ...] = ()   # o tempo de cada modificador do Geometry Nodes na última avaliação (`_avaliacao_da_peca`)
    entrada: int = 0                # os pontos da peça antes dos modificadores (vértices ou pontos)
    multiplicador: float | None = 1.0   # pontos que saem dos modificadores por ponto de entrada; None até a primeira medida
    so_nuvem: bool | None = None    # o resultado dos modificadores é uma nuvem de pontos só (o que a placa sabe ler); None sem medida
    medida_em: int = -1             # a `leitura.versao` da última medida (`_medir_as_pecas`)
    parte_alvo: float = 1.0         # a parte que a Densidade pede para o olho mais perto, antes do teto (`_atualizar_o_teto`)


@dataclass
class _Estado:
    ligado: bool = False
    pecas: dict[str, Peca] = None   # type: ignore[assignment]
    ocupado: bool = False
    salvando: bool = False          # entre o save_pre e o save_post: a classificação não aplica nada (ver `_antes_de_salvar`)
    miniatura: str | None = None    # o File Preview Type do artista, guardado durante o salvamento com peças reduzidas
    com_handlers: bool = False
    desligando: bool = False        # o botão foi desligado e as peças voltam ao Geometry Nodes uma por vez
    progresso: float = 1.0          # a parte dos pontos que a vista pede e já está na placa (ver `_medir_o_progresso`)
    feitas: int = 0                 # ao desligar: as peças já devolvidas e o total
    total: int = 0
    em_curso: str | None = None     # a peça que a classificação ou a carga está tratando, para o erro ir a ela
    erros: dict[str, str] = None    # type: ignore[assignment]  # peça -> erro da classificação ou da carga
    erro_geral: str = ""            # o último erro que não é de uma peça
    refazer: bool = False           # um erro, uma medida ou um controle mudou algo: a próxima volta do timer refaz o teto e classifica
    fator: float = 1.0              # a parte que o teto de pontos deixa a cada peça redutível (`teto.fator`)
    pedidos: float = 0.0            # a soma dos pontos que as peças pedem, antes do teto
    olhos_do_teto: tuple[tuple[float, ...], ...] = ()   # os olhos da última conta do teto
    sem_liberacao: set[str] = None  # type: ignore[assignment]   # os objetos que não deu para liberar: não se tenta de novo até religar
    avisos: list[str] = None  # type: ignore[assignment]         # os avisos desta vez ligado (liberações e falhas), que o painel mostra
    vazias_conferidas: tuple[int, int] | None = None   # objects and libraries when the empty versions were last decided


_M = _Estado(pecas={}, erros={}, sem_liberacao=set(), avisos=[])
# Os motivos de uma peça com efeito que pode ter o modificador de redução: reduzida no Geometry Nodes, ou na placa (onde a redução
# fica como estava, para a geometria dela não ser refeita; ver `_decidir_com_efeito`).
COM_REDUCAO = ("reduzida", "efeito_na_placa", "medindo", "selecionada_no_teto")
# Os motivos da peça que fica no Geometry Nodes inteira e que o Modo leve não reduz: conta inteira e fixa no teto.
FIXOS = ("efeito_vinculada", "editando", "mexida", "erro", "modificador_desligado", "sem_tamanho", "sem_espaco", "selecionada")
# Os motivos da peça cujo resultado dos modificadores é medido (`_medir_as_pecas`): as que o Geometry Nodes desenha com efeito.
MEDIDAS = ("medindo", "reduzida", "efeito", "efeito_selecionada", "selecionada_no_teto", "efeito_vinculada")
# Os motivos da peça com efeito cujo degrau de redução segue a Densidade e o teto (`_degrau_mudou`).
COM_DEGRAU = ("reduzida", "efeito", "efeito_selecionada", "selecionada_no_teto")
# O "Outline Selected" de cada 3D View, como o artista o deixou, enquanto o complemento o desliga (ver `_contorno_do_blender`).
_contorno_guardado: dict[int, bool] = {}
_identificadores: dict[str, dict[str, str]] = {}   # grupo de nós -> nome da entrada -> identificador no modificador
_desenhos: list[tuple[type, object]] = []


# ---- o que é uma peça ----

def _entrada(modificador: bpy.types.NodesModifier, nome: str) -> float | None:
    """O valor de uma entrada do modificador pelo nome que o artista vê; None se o grupo não tem a entrada (peça de antes)."""
    grupo = modificador.node_group
    tabela = _identificadores.get(grupo.name_full)
    if tabela is None:
        tabela = _identificadores[grupo.name_full] = {
            i.name: i.identifier for i in grupo.interface.items_tree if i.item_type == "SOCKET" and i.in_out == "INPUT"}
    identificador = tabela.get(nome)
    if identificador is None:
        return None
    entrada = getattr(modificador.properties.inputs, identificador, None)
    return None if entrada is None else float(entrada.value)


def _efeitos_ligados(objeto: bpy.types.Object, dos_pontos: bpy.types.Modifier | None) -> tuple[str, ...]:
    """Os nomes dos modificadores, além do "Pontos da nuvem" e da redução (na nativa, todos menos a redução), ligados na
    janela; vazio se a peça não tem efeito. Os efeitos
    da biblioteca ainda não vão pela placa: quando forem, `efeitos_na_placa.efeitos_da_peca(objeto)` (hoje levanta
    NotImplementedError) decide aqui quais a placa faz, e só os outros contam."""
    return tuple(m.name for m in objeto.modifiers if m != dos_pontos and m.show_viewport and not reducao.e_da_reducao(m))


def _colecoes_escondidas(camada: bpy.types.ViewLayer) -> set[str]:
    """Os nomes das coleções que o olho ou a tela da coleção escondem na janela, herdado pelas filhas."""
    escondidas: set[str] = set()

    def descer(no: bpy.types.LayerCollection, pai_escondido: bool) -> None:
        escondida = pai_escondido or no.hide_viewport or no.collection.hide_viewport
        if escondida:
            escondidas.add(no.collection.name_full)
        for filho in no.children:
            descer(filho, escondida)

    descer(camada.layer_collection, False)
    return escondidas


def _aparece(objeto: bpy.types.Object, peca: Peca | None, escondidas: set[str]) -> bool:
    """Se o artista veria a peça na janela. A peça vinculada que o complemento escondeu não pode perguntar ao Blender."""
    if peca is not None and peca.aplicado and peca.modo == "vinculada":
        return not objeto.hide_viewport and any(c.name_full not in escondidas for c in objeto.users_collection)
    return objeto.visible_get()


# ---- tirar e devolver a peça ----

def _agora(objeto: bpy.types.Object, camada: bpy.types.ViewLayer | None = None) -> Agora:
    """Os campos que o Modo leve muda, como a peça está; o olho, na `camada` (sem ela, na camada de vista aberta)."""
    modificador = pontos_da_peca.modificador_dos_pontos(objeto)
    return Agora(None if modificador is None else modificador.show_viewport, objeto.display_type, objeto.hide_get(view_layer=camada),
                 {m.name: m.show_viewport for m in objeto.modifiers if m != modificador and not reducao.e_da_reducao(m)})


def _por(objeto: bpy.types.Object, devolucao: Devolucao, camada: bpy.types.ViewLayer | None = None) -> None:
    if devolucao.oculto is not None:
        objeto.hide_set(devolucao.oculto, view_layer=camada)
    modificador = pontos_da_peca.modificador_dos_pontos(objeto)
    if devolucao.modificador is not None and modificador is not None:
        modificador.show_viewport = devolucao.modificador
    if devolucao.display is not None:
        objeto.display_type = devolucao.display
    for nome in devolucao.religar:
        objeto.modifiers[nome].show_viewport = True


def _parece_aplicado(peca: Peca) -> bool:
    return marca_do_modo_leve.parece_aplicada(_marca_de(peca), _agora(peca.objeto))


def _marca_de(peca: Peca) -> Marca:
    """A peça aplicada sem marca na memória (o Modo leve foi religado e um desfazer voltou a peça aplicada, sem marca na
    camada) volta aos valores de partida da Marca, como antes da 1.11.3."""
    return peca.marca if peca.marca is not None else Marca(peca.modo)


# ---- as marcas na camada de vista, que vão para o arquivo ----

def _camadas_do_arquivo() -> list[bpy.types.ViewLayer]:
    return [camada for cena in bpy.data.scenes if cena.library is None for camada in cena.view_layers]


def _marcas(camada: bpy.types.ViewLayer) -> dict[str, Marca]:
    return marca_do_modo_leve.ler(camada.get(marca_do_modo_leve.PROPRIEDADE))


def _gravar_as_marcas(camada: bpy.types.ViewLayer, marcas: dict[str, Marca]) -> None:
    if marcas:
        camada[marca_do_modo_leve.PROPRIEDADE] = marca_do_modo_leve.escrever(marcas)
    elif camada.get(marca_do_modo_leve.PROPRIEDADE) is not None:
        del camada[marca_do_modo_leve.PROPRIEDADE]


def _marcar(nome: str, marca: Marca) -> None:
    camada = bpy.context.view_layer
    marcas = _marcas(camada)
    marcas[nome] = marca
    _gravar_as_marcas(camada, marcas)


def _desmarcar(nome: str) -> None:
    for camada in _camadas_do_arquivo():
        marcas = _marcas(camada)
        if marcas.pop(nome, None) is not None:
            _gravar_as_marcas(camada, marcas)


def _devolver_pelas_marcas() -> None:
    """Devolve, campo por campo, as peças marcadas em cada camada de vista do arquivo e apaga as marcas. É o que faz voltar
    as peças de um arquivo gravado com elas aplicadas (salvamento automático), mesmo numa sessão nova, e o que sobra de
    marca de peça que o Modo leve não acompanha mais (apagada ou renomeada: a marca é pelo nome e fica sem objeto)."""
    objetos = _objetos_pelo_nome()
    for camada in _camadas_do_arquivo():
        for nome, marca in _marcas(camada).items():
            objeto = objetos.get(nome)
            if objeto is not None:
                _por(objeto, marca_do_modo_leve.o_que_devolver(marca, _agora(objeto, camada)), camada)
        _gravar_as_marcas(camada, {})


# ---- tirar e devolver a peça ----

def _aplicar(peca: Peca, modificador: bpy.types.Modifier | None) -> None:
    """Tira a peça do desenho do Blender, para a placa desenhá-la: o "Pontos da nuvem" desligado na janela e a caixa (a nativa
    não o tem: só a caixa a tira); a só vinculada, pelo olho."""
    if peca.aplicado:
        return
    objeto = peca.objeto
    if peca.modo == "override":
        peca.marca = Marca("override", modificador=None if modificador is None else modificador.show_viewport,
                           display=objeto.display_type)
        if modificador is not None:
            modificador.show_viewport = False
        objeto.display_type = marca_do_modo_leve.CAIXA
    else:
        peca.marca = Marca("vinculada", oculto=objeto.hide_get())
        objeto.hide_set(True)
    _marcar(peca.nome, peca.marca)
    peca.aplicado = True


def _devolver(peca: Peca) -> None:
    """Volta ao valor de antes cada campo que ainda está como o Modo leve o deixou; o que o artista mudou depois fica."""
    if not peca.aplicado:
        return
    peca.aplicado = False
    _desmarcar(peca.nome)
    try:
        objeto = peca.objeto
        _por(objeto, marca_do_modo_leve.o_que_devolver(_marca_de(peca), _agora(objeto)))
    except ReferenceError:
        return   # o objeto foi apagado: não há o que devolver


def _devolver_tudo() -> None:
    for peca in _M.pecas.values():
        _devolver(peca)
    reducao.tirar_de_todas()
    _devolver_pelas_marcas()
    _contorno_do_blender(False)
    _malhas_desejadas.clear()
    malhas_leves.tirar_todas()


def _contorno_do_blender(desligar: bool) -> None:
    """Enquanto o Geometry Nodes desenha uma peça selecionada, o contorno de seleção do Blender (*Overlay > Outline Selected*)
    contorna cada ponto dela e a pinta toda de laranja, escondendo a nuvem; o contorno do Modo leve (`desenho_na_placa`) o
    substitui. Desligado, cada 3D View volta ao valor que o artista tinha."""
    for janela in bpy.context.window_manager.windows:
        for area in janela.screen.areas:
            if area.type != "VIEW_3D":
                continue
            overlay = area.spaces.active.overlay
            chave = area.spaces.active.as_pointer()
            if desligar and chave not in _contorno_guardado:
                _contorno_guardado[chave] = overlay.show_outline_selected
                overlay.show_outline_selected = False
            elif not desligar and chave in _contorno_guardado:
                overlay.show_outline_selected = _contorno_guardado.pop(chave)
    if not desligar:
        _contorno_guardado.clear()


# ---- a classificação ----

def _modo_de_edicao(objeto: bpy.types.Object) -> str:
    if objeto.library is not None and (objeto.override_library is None or objeto.override_library.is_system_override):
        return "vinculada"
    return "override"


def _decidir(peca: Peca, modificador: bpy.types.Modifier | None, escondidas: set[str]) -> None:
    objeto = peca.objeto

    def fica_no_gn(motivo: str, detalhe: str = "") -> None:
        _devolver(peca)
        peca.destino, peca.motivo, peca.detalhe = "gn", motivo, detalhe

    erro = _M.erros.get(peca.nome)
    if erro is not None:
        fica_no_gn("erro", erro)
        return

    if peca.nome in selecao_na_placa.devolvidas_ao_geometry_nodes():
        # O olho foi aberto pela seleção, não pelo artista: o Geometry Nodes desenha a peça até ela perder a seleção.
        peca.aplicado, peca.do_artista = False, False
        peca.destino, peca.motivo, peca.detalhe, peca.visivel = "gn", "selecionada", "", True
        return
    if peca.do_artista:
        peca.destino, peca.motivo, peca.visivel = "gn", "mexida", False
        return
    if peca.aplicado and not _parece_aplicado(peca):
        _devolver(peca)   # o campo que o artista não mudou ainda é do Modo leve: volta antes de a peça sair do cuidado dele
        peca.do_artista = True
        peca.destino, peca.motivo, peca.visivel = "gn", "mexida", False
        return
    peca.visivel = _aparece(objeto, peca, escondidas)
    if not peca.visivel:
        if not peca.aplicado:
            peca.destino, peca.motivo = "gn", "oculta"
        return
    if objeto.mode == "EDIT":
        desenho_na_placa.liberar(peca.nome)
        peca.detalhe = ""
        fica_no_gn("editando")
        return
    efeitos = _efeitos_ligados(objeto, modificador)
    if peca.aplicado and efeitos and peca.motivo != "efeito_na_placa":
        _devolver(peca)   # um efeito foi ligado com a peça na placa: ela volta e é decidida de novo
    if efeitos:
        _decidir_com_efeito(peca, modificador, efeitos)
        return
    chave = malhas_leves.existe(objeto) if getattr(bpy.context.window_manager, PROPRIEDADE_DAS_MALHAS) else None
    if chave is not None:
        # A malha do projeto no lugar da nuvem: a peça sai do desenho da janela, como na placa, e a placa não a carrega.
        desenho_na_placa.liberar(peca.nome)
        _aplicar(peca, modificador)
        peca.destino, peca.motivo, peca.detalhe = "malha", "malha", chave
        return
    if peca.motivo == "malha":
        _devolver(peca)   # a escolha foi desligada, ou a malha sumiu do disco: a peça volta e é decidida como as outras
    if modificador is None:
        raio = desenho_na_placa.raio_da_peca(peca.nome)   # a nativa: conhecido depois de preparada
        peca.raio_m, peca.fracao = (0.0 if raio is None else raio), 1.0
    else:
        if not modificador.show_viewport and not peca.aplicado:
            fica_no_gn("modificador_desligado")
            return
        tamanho = _entrada(modificador, PLACA.entrada_do_tamanho)
        if tamanho is None:
            fica_no_gn("sem_tamanho")
            return
        peca.raio_m = tamanho * RAIO_EM_M_POR_CM_DE_DIAMETRO
        fracao = _entrada(modificador, PLACA.entrada_dos_pontos)
        peca.fracao = 1.0 if fracao is None else max(0.0, min(fracao, 100.0)) / 100
    if peca.motivo in ("erro", "sem_espaco") and not desenho_na_placa.carregada(peca.nome, objeto):
        fica_no_gn(peca.motivo, peca.detalhe)
        return
    if desenho_na_placa.carregada(peca.nome, objeto):
        _aplicar(peca, modificador)
        peca.destino, peca.motivo, peca.detalhe = "placa", "placa", ""
        return
    fica_no_gn("carregando")


def _parte_da_reducao(peca: Peca) -> float:
    """O degrau da redução da peça com efeito: a parte que a Densidade pede para o olho mais perto (`parte_alvo`; a peça
    selecionada pede todos os pontos), com o fator do teto de pontos (`campo_de_visao.parte_da_reducao`)."""
    alvo = 1.0 if peca.objeto.select_get() else peca.parte_alvo
    return campo_de_visao.parte_da_reducao(alvo, _M.fator, DEGRAUS)


# ---- o teto de pontos na janela ----

def _vai_pela_placa(peca: Peca) -> bool:
    return peca.destino == "placa" or peca.motivo == "carregando"


def _e_fixa(peca: Peca) -> bool:
    return peca.motivo in FIXOS or peca.nome in _M.erros


def _pedido(peca: Peca) -> teto.Pedido | None:
    """Os pontos que a peça pede ao teto (`teto.Pedido`); None enquanto o multiplicador dela não foi medido."""
    if peca.multiplicador is None:
        return None
    if _e_fixa(peca):
        return teto.Pedido(peca.entrada * peca.multiplicador, fixo=True)
    if _vai_pela_placa(peca):
        total = desenho_na_placa.total_da_peca(peca.nome)
        return teto.Pedido(peca.parte_alvo * peca.fracao * (peca.entrada if total is None else total), fixo=False)
    alvo = 1.0 if peca.objeto.select_get() else peca.parte_alvo
    return teto.Pedido(alvo * peca.entrada * peca.multiplicador, fixo=False)


def _caixa_da_peca(peca: Peca) -> tuple[np.ndarray, np.ndarray]:
    """A caixa dos pontos da peça, nas coordenadas dela: a da peça preparada para a placa ou, sem ela, a dos pontos de entrada."""
    carregada = desenho_na_placa.caixa_carregada(peca.nome)
    return carregada if carregada is not None else reducao.caixa(peca.nome, peca.objeto)


def _atualizar_o_teto(olhos: list[np.ndarray]) -> None:
    """Refaz a parte que a Densidade pede para cada peça visível (a do olho mais perto da caixa dela, adiantada como em
    `_pontos_pedidos`) e o fator do teto de pontos (`teto.fator`), que vai também ao desenho pela placa. A peça fixa não
    precisa da distância."""
    pd = PLACA.pela_distancia
    cheia, minima, perto = desenho_na_placa.pela_distancia()
    pecas = [p for p in _M.pecas.values() if p.visivel]
    com_distancia = [p for p in pecas if not _e_fixa(p)]
    distancias = np.zeros(len(com_distancia))
    if olhos and com_distancia:
        minimos, maximos = [], []
        for peca in com_distancia:
            _M.em_curso = peca.nome
            minimo, maximo = _caixa_da_peca(peca)
            minimos.append(minimo)
            maximos.append(maximo)
        _M.em_curso = None
        modelos = np.array([np.asarray(p.objeto.matrix_world, np.float64) for p in com_distancia])
        lo, hi = campo_de_visao.caixas_no_mundo(np.array(minimos), np.array(maximos), modelos)
        distancias = campo_de_visao.distancias_ate_as_caixas(np.array(olhos), lo, hi) * pd.antecipacao
    for peca, distancia in zip(com_distancia, distancias, strict=True):
        peca.parte_alvo = campo_de_visao.parte_pela_distancia(float(distancia), cheia, minima, perto)
    pedidos = [p for p in (_pedido(peca) for peca in pecas) if p is not None]
    _M.pedidos = sum(p.pontos for p in pedidos)
    _M.fator = teto.fator(pedidos, desenho_na_placa.teto_em_pontos())
    _M.olhos_do_teto = tuple(tuple(float(x) for x in o) for o in olhos)
    desenho_na_placa.definir_o_fator(_M.fator)


def _olhos_mudaram(olhos: list[np.ndarray]) -> bool:
    return tuple(tuple(float(x) for x in o) for o in olhos) != _M.olhos_do_teto


def _medir_as_pecas() -> bool:
    """Conta os pontos que os modificadores entregam em cada peça com efeito que o Blender refez desde a última medida
    (`pontos_da_peca.pontos_avaliados`) e tira o multiplicador dela, com a parte que a redução entregava. Diz se algum
    multiplicador mudou, para o teto ser refeito. Lê a avaliação que a janela já fez; o que ainda não foi avaliado é avaliado
    aqui, com a redução no lugar."""
    if not any(p.visivel and p.motivo in MEDIDAS and p.medida_em != p.leitura.versao for p in _M.pecas.values()):
        return False
    mudou = False
    _M.ocupado = True
    try:
        grafo = bpy.context.evaluated_depsgraph_get()   # os avisos de geometria refeita entram na contagem antes da medida
        for peca in [p for p in _M.pecas.values() if p.visivel and p.motivo in MEDIDAS and p.medida_em != p.leitura.versao]:
            _M.em_curso = peca.nome
            geometria = peca.objeto.evaluated_get(grafo).evaluated_geometry()
            saida = pontos_da_peca.pontos_avaliados(geometria, grafo)
            multiplicador = teto.multiplicador(saida, peca.entrada, reducao.parte(peca.objeto))
            if peca.multiplicador is None or not math.isclose(multiplicador, peca.multiplicador):
                mudou = True
            peca.multiplicador = multiplicador
            peca.so_nuvem = pontos_da_peca.so_nuvem(geometria)
            peca.medida_em = peca.leitura.versao
    finally:
        _M.ocupado = False
        _M.em_curso = None
    return mudou


def _avaliacao_da_peca(objeto: bpy.types.Object) -> tuple[float, ...]:
    """O tempo que cada modificador do Geometry Nodes da peça gastou na última avaliação, lido na peça avaliada. Muda quando o
    Blender a refaz, seja um valor arrastado, uma animação ou outro modificador: o aviso do depsgraph não vem quando é a
    animação que muda o valor, e a leitura que a placa tem ficaria velha sem ninguém saber."""
    grafo = bpy.context.view_layer.depsgraph
    if grafo is None:   # ao abrir o arquivo, antes da primeira avaliação: a peça ainda não tem tempos
        return ()
    avaliado = objeto.evaluated_get(grafo)
    return tuple(m.execution_time for m in avaliado.modifiers if m.type == "NODES")


def _pode_ir_pela_placa(peca: Peca) -> bool:
    """A peça com efeito cujo resultado pode ir à placa: nativa, liberada ou local, e não selecionada (a selecionada fica no
    Geometry Nodes inteiro, para o artista ver o efeito), com o resultado medido como uma nuvem de pontos só e cabendo inteiro
    no teto de pontos (a leitura avalia a peça inteira, sem a redução)."""
    objeto = peca.objeto
    return (peca.modo == "override" and pontos_da_peca.e_nativa(objeto) and not objeto.select_get() and peca.so_nuvem is True
            and peca.multiplicador is not None and peca.entrada * peca.multiplicador <= desenho_na_placa.teto_em_pontos())


def _precisa_ler_o_efeito(peca: Peca) -> bool:
    """Se é hora de ler o resultado dos efeitos da peça: ela está no Geometry Nodes com efeito, a placa não tem (nem está
    preparando) a leitura de como a peça está agora, e o Blender não refaz a geometria dela há `repouso_s`."""
    if peca.motivo not in ("reduzida", "efeito") or not peca.visivel or not _pode_ir_pela_placa(peca):
        return False
    com_a_placa = peca.leitura.em_dia() and (desenho_na_placa.preparada(peca.nome, peca.objeto)
                                             or desenho_na_placa.em_preparo(peca.nome))
    return not com_a_placa and peca.leitura.parada(time.monotonic(), PLACA.efeito_avaliado.repouso_s)


def _ler_o_efeito(peca: Peca) -> None:
    """Lê o resultado inteiro dos efeitos da peça e o entrega ao preparo da placa. A redução, se a peça a tem, sai só para a
    leitura e volta em seguida, no mesmo passo e antes de o Blender desenhar: o Geometry Nodes segue desenhando a peça reduzida
    até a placa ter pontos dela. Os avisos de geometria refeita que essas trocas provocam entram na contagem da peça antes de a
    leitura ser marcada, e a classificação não roda no meio delas."""
    objeto = peca.objeto
    reduzida = reducao.tem(objeto)
    _M.ocupado = True
    try:
        if reduzida:
            reducao.tirar(objeto)
        try:
            desenho_na_placa.preparar(peca.nome, objeto, bpy.context.evaluated_depsgraph_get())
        finally:
            if reduzida:
                reducao.por(objeto, peca.parte_da_reducao)
        bpy.context.evaluated_depsgraph_get()   # a redução que voltou já avaliada: a contagem de agora é a da leitura
        peca.avaliacao = _avaliacao_da_peca(objeto)
        peca.leitura.marcar_lida()
    finally:
        _M.ocupado = False


def _decidir_com_efeito(peca: Peca, modificador: bpy.types.Modifier | None, efeitos: tuple[str, ...]) -> None:
    """A peça com efeito: reduzida, se ela é editável e o degrau dela tira algum ponto; senão, inteira. O objeto que gera
    pontos e ainda não foi medido fica no menor degrau até a primeira medida, porque inteiro ele pode não caber na memória. A
    selecionada pede todos os pontos e fica inteira se o teto deixar. A redução sai depois da classificação (`_passo`), de
    toda peça que não ficou com um motivo de `COM_REDUCAO`."""
    objeto = peca.objeto

    def fica_no_gn(motivo: str, detalhe: str = efeitos[0]) -> None:
        _devolver(peca)
        peca.destino, peca.motivo, peca.detalhe = "gn", motivo, detalhe

    if peca.modo == "vinculada":
        fica_no_gn("efeito_vinculada")
        return
    if _pode_ir_pela_placa(peca):
        if peca.leitura.em_dia():
            if desenho_na_placa.carregada(peca.nome, objeto):
                _aplicar(peca, modificador)
                raio = desenho_na_placa.raio_da_peca(peca.nome)
                peca.raio_m, peca.fracao = (0.0 if raio is None else raio), 1.0
                peca.destino, peca.motivo, peca.detalhe = "placa", "efeito_na_placa", efeitos[0]
                return
        else:
            # O efeito mudou depois da leitura (ou ela nunca foi feita): o Geometry Nodes desenha até o efeito parar.
            _devolver(peca)
            desenho_na_placa.liberar(peca.nome)
    if peca.multiplicador is None:
        peca.parte_da_reducao = DEGRAUS[0]
        _devolver(peca)
        reducao.por(objeto, DEGRAUS[0])
        peca.destino, peca.motivo, peca.detalhe = "gn", "medindo", efeitos[0]
        return
    selecionada = objeto.select_get()
    fracao = peca.parte_da_reducao = _parte_da_reducao(peca)
    if fracao >= 1:
        fica_no_gn("efeito_selecionada" if selecionada else "efeito")
        return
    _devolver(peca)
    reducao.por(objeto, fracao)
    peca.destino, peca.motivo, peca.detalhe = "gn", "selecionada_no_teto" if selecionada else "reduzida", efeitos[0]


def _passo() -> None:
    camada = bpy.context.view_layer
    selecao_na_placa.conferir_devolvidas()
    escondidas = _colecoes_escondidas(camada)
    olhos = _olhos()
    vistos: dict[str, bpy.types.Modifier | None] = {}
    guardadas = _marcas(camada)
    luzes: list[bpy.types.Object] = []
    presentes: set[str] = set()
    for objeto in camada.objects:
        if objeto.type == "LIGHT":
            if objeto.visible_get():
                luzes.append(objeto)
            continue
        presentes.add(objeto.name_full)
        if not pontos_da_peca.e_peca(objeto):
            continue
        modificador = pontos_da_peca.modificador_dos_pontos(objeto)
        nome = objeto.name_full
        vistos[nome] = modificador
        peca = _M.pecas.get(nome)
        if peca is None:
            peca = _M.pecas[nome] = Peca(nome, objeto, _modo_de_edicao(objeto))
            # A peça que um desfazer trouxe de volta aplicada (a liberação desfeita devolve a vinculada com o olho fechado)
            # tem a marca na camada: o Modo leve a retoma, senão ela ficaria oculta.
            peca.marca = guardadas.get(nome)
            peca.aplicado = peca.marca is not None and _parece_aplicado(peca)
            # O objeto que gera pontos multiplica os de entrada por um número que só a avaliação diz.
            peca.multiplicador = None if pontos_da_peca.gera_pontos(objeto, sem=modificador) else 1.0
        peca.objeto = objeto
        peca.entrada = pontos_da_peca.quantos(objeto.data)
    _atualizar_o_teto(olhos)
    for nome, modificador in vistos.items():
        peca = _M.pecas[nome]
        objeto = peca.objeto
        _M.em_curso = nome
        avaliacao = _avaliacao_da_peca(objeto)
        if avaliacao != peca.avaliacao:
            peca.avaliacao = avaliacao
            peca.leitura.refeita(time.monotonic())
        visivel = peca.visivel
        _decidir(peca, modificador, escondidas)
        if peca.visivel != visivel:
            _M.refazer = True   # o teto muda com o que aparece
        if peca.motivo not in COM_REDUCAO and peca.modo == "override":
            reducao.tirar(objeto)
    _M.em_curso = None
    _contorno_do_blender(any(p.motivo == "selecionada" for p in _M.pecas.values()))
    for nome in [n for n in _M.pecas if n not in vistos]:
        peca = _M.pecas[nome]
        try:
            em_cena = bool(peca.objeto.users_scene)
        except ReferenceError:
            desenho_na_placa.liberar(nome)
            del _M.pecas[nome]
            continue
        if nome in presentes:
            # Ainda na camada, mas deixou de ser peça (o artista desligou o Geometry Nodes que gera os pontos): sai do cuidado
            # do Modo leve, com a redução.
            _largar(peca)
            del _M.pecas[nome]
            _M.refazer = True
            continue
        if not em_cena:
            # Saiu de todas as cenas: a vinculada que o artista liberou (Library Override), trocada pela liberada. Deixa a
            # placa e o painel; o olho fechado foi junto com a base dela.
            _devolver(peca)
            desenho_na_placa.liberar(nome)
            del _M.pecas[nome]
            continue
        peca.visivel = False   # fora da camada de vista: o que foi aplicado fica como está
    entradas = [Entrada(p.nome, p.objeto, p.raio_m, p.fracao, p.visivel) for p in _M.pecas.values()
                if p.destino == "placa" and p.aplicado]
    entradas += [Entrada(p.nome, p.objeto, p.raio_m, p.fracao, True, so_na_selecao=True) for p in _M.pecas.values()
                 if p.motivo == "selecionada" and desenho_na_placa.carregada(p.nome, p.objeto)]
    desenho_na_placa.definir_a_cena(entradas, luzes, desenho_na_placa.ambiente_da_cena(bpy.context.scene))
    _malhas_desejadas.clear()
    _malhas_geradas.clear()
    for p in _M.pecas.values():
        if p.detalhe.startswith(malhas_leves.DA_COLECAO):
            continue
        if p.destino == "malha" and p.visivel and p.detalhe.startswith(malhas_leves.GERADA):
            _malhas_geradas[p.detalhe] = p.objeto
            continue
        pasta = malhas_leves.pasta_da_biblioteca(p.objeto) if p.destino == "malha" and p.visivel else None
        if pasta is not None:
            _malhas_desejadas.setdefault(p.detalhe, (pasta, malhas_leves.deslocamento(p.objeto)))


def _sincronizar_as_malhas() -> None:
    """Põe e tira as malhas na cena. Só no timer: criar objeto e ligar biblioteca não cabe no handler do depsgraph, de onde a
    classificação também roda."""
    colecoes = malhas_leves.colecoes_desejadas() if getattr(bpy.context.window_manager, PROPRIEDADE_DAS_MALHAS) else {}
    malhas_leves.acompanhar_a_cena(bpy.context.scene, bpy.context.view_layer)
    if malhas_leves.colecoes_a_sincronizar(colecoes):
        malhas_leves.sincronizar_colecoes(bpy.context.scene, bpy.context.view_layer, colecoes)
        _M.refazer = True
        _redesenhar()
        return   # as peças das coleções trocadas são decididas de novo antes de se gerar malha para alguma
    if malhas_leves.geradas_a_sincronizar(_malhas_geradas):
        malhas_leves.sincronizar_geradas(bpy.context.scene, _malhas_geradas)
        _redesenhar()
    if not malhas_leves.a_sincronizar(_malhas_desejadas):
        return
    malhas_leves.sincronizar(bpy.context.scene, _malhas_desejadas)
    _redesenhar()


def _com_malhas() -> bool:
    return bool(getattr(bpy.context.window_manager, PROPRIEDADE_DAS_MALHAS))


def _sem_os_pontos() -> Callable[[bpy.types.Object], bool]:
    cobertura = malhas_leves.Cobertura(malhas_leves.colecoes_desejadas())
    return lambda objeto: malhas_leves.sem_os_pontos(objeto, cobertura)


def _sincronizar_as_vazias() -> None:
    """With the meshes on, every library whose point clouds all have a mesh that needs no points goes to its empty version
    (pecas_vazias.py), and an empty one whose mesh went missing comes back; with the meshes off, all come back. Decided again
    only when the file gains or loses objects or libraries, after an undo or a control change, or on opening."""
    if not _com_malhas():
        if pecas_vazias.vazias():
            _trocar_bibliotecas(pecas_vazias.vazias(), pecas_vazias.para_a_completa)
        _M.vazias_conferidas = None
        return
    agora = (len(bpy.data.objects), len(bpy.data.libraries))
    if _M.vazias_conferidas == agora:
        return
    para_vazias, para_completas = pecas_vazias.sincronizar(_sem_os_pontos())
    if para_completas:
        _trocar_bibliotecas(para_completas, pecas_vazias.para_a_completa)
    if para_vazias:
        _trocar_bibliotecas(para_vazias, pecas_vazias.para_a_vazia)
    _M.vazias_conferidas = (len(bpy.data.objects), len(bpy.data.libraries))


def _liberar_as_vinculadas(camada: bpy.types.ViewLayer) -> None:
    """Libera (Library Override) os objetos só vinculados que geram pontos, que ficariam inteiros, para receberem a redução
    (`liberacao.py`), e avisa o artista. Roda ao ligar, ao abrir o arquivo e no timer, nunca durante a avaliação do Blender.
    O que não deu para liberar fica inteiro, com o aviso da falha, e não é tentado de novo até o Modo leve ser religado."""
    alvos = [o for o in camada.objects if o.type in PLACA.geradores.tipos_de_objeto and _modo_de_edicao(o) == "vinculada"
             and o.name_full not in _M.sem_liberacao and pontos_da_peca.gera_pontos(o, sem=pontos_da_peca.modificador_dos_pontos(o))]
    if not alvos:
        return
    liberados, falhas = liberacao.liberar(alvos, bpy.context.scene, camada, PLACA.liberacao.sem_raiz)
    _M.sem_liberacao |= {nome for nome, _ in falhas}
    if liberados:
        _avisar("WARNING", teto.aviso_da_liberacao([o.name_full for o in liberados], PLACA.liberacao))
    if falhas:
        _avisar("ERROR", teto.aviso_de_falha(falhas, PLACA.liberacao))


def _avisar(nivel: str, texto: str) -> None:
    """Um aviso ao artista: no console, no painel, no relatório do Blender (editor Info), pelo operador
    `NUVENS_OT_aviso_do_modo_leve`, e numa janela sobre a 3D View. O relatório de um operador chamado por script não aparece na
    barra de status (Blender 5.2.3, visto em 04/12/2026), por isso a janela; ela abre no timer seguinte, porque ao abrir o
    arquivo (`load_post`) a tela ainda não está pronta."""
    print(texto, flush=True)
    _M.avisos.append(texto)
    janela = next(iter(bpy.context.window_manager.windows), None)
    if janela is None:   # sem janela (Blender sem interface): só o relatório, que vai ao console
        bpy.ops.nuvens.aviso_do_modo_leve(nivel=nivel, texto=texto)
        return
    with bpy.context.temp_override(window=janela, screen=janela.screen):
        bpy.ops.nuvens.aviso_do_modo_leve(nivel=nivel, texto=texto)
    bpy.app.timers.register(lambda: _janela_do_aviso(nivel, texto), first_interval=0.0)


def _janela_do_aviso(nivel: str, texto: str) -> None:
    gerenciador = bpy.context.window_manager
    janela = next(iter(gerenciador.windows), None)
    if janela is None:
        return

    def desenhar(menu: bpy.types.UIPopupMenu, _contexto: bpy.types.Context) -> None:
        for linha in textwrap.wrap(texto, PLACA.liberacao.largura_do_aviso):
            menu.layout.label(text=linha)

    with bpy.context.temp_override(window=janela, screen=janela.screen):
        gerenciador.popup_menu(desenhar, title=PLACA.liberacao.titulo, icon="ERROR" if nivel == "ERROR" else "INFO")


def _largar(peca: Peca) -> None:
    """Devolve a peça, tira a redução dela e a solta da placa."""
    _devolver(peca)
    if peca.modo == "override":
        reducao.tirar(peca.objeto)
    desenho_na_placa.liberar(peca.nome)


def reclassificar() -> None:
    """Classifica de novo as peças e entrega ao desenho as que vão pela placa. Sem efeito com o Modo leve desligado. Um erro
    vai ao console e ao painel (`_registrar_o_erro`)."""
    if not _M.ligado or _M.ocupado or _M.desligando or _M.salvando:
        return
    _M.ocupado = True
    try:
        _passo()
    except Exception as erro:   # noqa: BLE001  (vai ao console e ao painel; o handler e o timer seguem vivos)
        _registrar_o_erro(erro)
    finally:
        _M.ocupado = False
        _M.em_curso = None


def _registrar_o_erro(erro: Exception) -> None:
    """Imprime o erro no console e o põe no painel: na peça que estava sendo tratada, que fica no Geometry Nodes com ele até o
    Modo leve ser religado (a próxima volta do timer a classifica de novo), ou numa linha própria, se não é de uma peça."""
    traceback.print_exception(erro)
    texto = f"{type(erro).__name__}: {erro}"
    nome = _M.em_curso
    if nome is not None and nome in _M.pecas:
        _M.erros[nome] = texto
        peca = _M.pecas[nome]
        peca.destino, peca.motivo, peca.detalhe = "gn", "erro", texto
        _M.refazer = True
    else:
        _M.erro_geral = texto
    _redesenhar()


def estado_das_pecas() -> list[tuple[str, str]]:
    """(nome, estado em palavras) de cada peça, em ordem de nome."""
    resultado = []
    for nome in sorted(_M.pecas):
        peca = _M.pecas[nome]
        texto = PLACA.motivos[peca.motivo]
        resultado.append((nome, texto.format(modificador=peca.detalhe, erro=peca.detalhe)))
    return resultado


# ---- carregar as peças na placa, uma por vez ----

def _olhos() -> list[np.ndarray]:
    """De onde se olha: o olho de cada 3D View aberta e a câmera da cena (o visor desenha de perto dela)."""
    olhos: list[np.ndarray] = []
    for janela in bpy.context.window_manager.windows:
        for area in janela.screen.areas:
            if area.type != "VIEW_3D":
                continue
            espaco = area.spaces.active
            for regiao in (espaco.region_3d, *espaco.region_quadviews):
                olhos.append(np.asarray(regiao.view_matrix.inverted().translation, np.float64))
    camera = bpy.context.scene.camera
    if camera is not None:
        olhos.append(np.asarray(camera.matrix_world.translation, np.float64))
    return olhos


def _pontos_pedidos(peca: Peca, olhos: list[np.ndarray]) -> int:
    """Quantos pontos a peça precisa na placa para o olho mais perto dela, adiantados: a parte que a distância até a caixa
    dela pediria a `antecipacao` vezes essa distância, com o fator do teto de pontos."""
    pd = PLACA.pela_distancia
    caixa = desenho_na_placa.caixa_carregada(peca.nome)
    if caixa is None or not olhos:
        return 0
    cantos = campo_de_visao.cantos_da_caixa(caixa[0], caixa[1], np.asarray(peca.objeto.matrix_world, np.float64))
    perto = min(campo_de_visao.distancia_ate_a_caixa(o, cantos) for o in olhos) * pd.antecipacao
    parte = campo_de_visao.parte_pela_distancia(perto, *desenho_na_placa.pela_distancia()) * peca.fracao * _M.fator
    return max(desenho_na_placa.pontos_pedidos(peca.nome, parte), 1)


def _carregar_uma() -> float | None:
    """Um passo do envio à placa, a cada `intervalo_da_carga_s`, e a medida do progresso, que o selo e o painel mostram. O
    erro vai ao console e ao painel e não derruba o timer (o Blender tira o timer que levanta exceção)."""
    if not _M.ligado or _M.desligando:
        return None
    try:
        _uma_volta_da_carga()
    except Exception as erro:   # noqa: BLE001  (vai ao console e ao painel; o timer segue)
        _registrar_o_erro(erro)
    finally:
        _M.em_curso = None
    return PLACA.intervalo_da_carga_s


def _uma_volta_da_carga() -> None:
    _liberar_as_vinculadas(bpy.context.view_layer)   # o que o artista vinculou com o Modo leve ligado, ou um desfazer trouxe de volta
    olhos = _olhos()
    if _medir_as_pecas():
        _M.refazer = True
    olhos_mudaram = _olhos_mudaram(olhos)
    if _M.refazer or olhos_mudaram:
        _atualizar_o_teto(olhos)
    if _M.refazer or (olhos_mudaram and _degrau_mudou()):
        _M.refazer = False
        reclassificar()
    _sincronizar_as_malhas()
    _sincronizar_as_vazias()
    mudou = _passo_da_carga()
    progresso = _medir_o_progresso(olhos)
    if mudou or progresso != _M.progresso:
        _M.progresso = progresso
        _redesenhar()


def _degrau_mudou() -> bool:
    """Se alguma peça com efeito pede outro degrau da redução, com a Densidade e o teto de agora. Mexer a vista não avisa o
    Blender, então o timer confere quando o olho anda."""
    return any(p.visivel and p.motivo in COM_DEGRAU and p.multiplicador is not None
               and _parte_da_reducao(p) != p.parte_da_reducao for p in _M.pecas.values())


def _medir_o_progresso(olhos: list[np.ndarray]) -> float:
    """A parte dos pontos que a vista pede e já está na placa, na média das peças que vão a ela; a peça ainda em preparo conta
    zero. Volta a cair quando a vista se aproxima e pede mais pontos."""
    partes: list[float] = []
    for peca in _M.pecas.values():
        if not peca.visivel or (peca.destino != "placa" and peca.motivo != "carregando"):
            continue
        if not desenho_na_placa.preparada(peca.nome, peca.objeto):
            partes.append(0.0)
            continue
        partes.append(min(1.0, desenho_na_placa.pontos_enviados(peca.nome) / _pontos_pedidos(peca, olhos)))
    return sum(partes) / len(partes) if partes else 1.0


def _passo_da_carga() -> bool:
    """Recolhe as peças preparadas em segundo plano, começa o preparo de uma peça nova (ler a malha é o único passo pesado na
    linha principal, uma vez por peça) ou manda um pedaço da peça que mais precisa de pontos. Diz se algo mudou na placa."""
    mudou = False
    desenho_na_placa.dar_vez_ao_preparo()
    for nome, erro in desenho_na_placa.recolher():
        peca = _M.pecas.get(nome)
        if peca is not None and erro is not None:
            print("".join(traceback.format_exception(erro)))
            peca.motivo, peca.detalhe = "erro", f"{type(erro).__name__}: {erro}"
            _M.erros[nome] = peca.detalhe   # a classificação não a põe na placa de novo até o Modo leve ser religado
            mudou = True
        if peca is not None:
            mudou = True
    leitura = next((p for p in _M.pecas.values() if _precisa_ler_o_efeito(p)), None)
    if leitura is not None:
        _M.em_curso = leitura.nome
        _ler_o_efeito(leitura)
        _M.em_curso = None
        reclassificar()
        return True
    alvo = next((p for p in _M.pecas.values() if p.motivo == "carregando" and p.destino == "gn" and p.visivel
                 and not desenho_na_placa.em_preparo(p.nome) and not desenho_na_placa.preparada(p.nome, p.objeto)), None)
    if alvo is not None:
        _M.em_curso = alvo.nome
        desenho_na_placa.preparar(alvo.nome, alvo.objeto)
        _M.em_curso = None
        reclassificar()
        return True
    olhos = _olhos()
    pedidos: dict[str, int] = {}
    faltas: list[tuple[float, Peca]] = []
    for peca in _M.pecas.values():
        if not peca.visivel or not desenho_na_placa.preparada(peca.nome, peca.objeto):
            continue
        if peca.destino != "placa" and peca.motivo != "carregando" and not (peca.leitura.em_dia() and _pode_ir_pela_placa(peca)):
            continue
        pedido = pedidos[peca.nome] = _pontos_pedidos(peca, olhos)
        enviados = desenho_na_placa.pontos_enviados(peca.nome)
        if enviados < pedido:
            faltas.append(((pedido - enviados) / max(enviados, 1), peca))   # a que ainda não tem nada vem primeiro
    if faltas:
        _, peca = max(faltas, key=lambda t: t[0])
        _M.em_curso = peca.nome
        primeira = desenho_na_placa.pontos_enviados(peca.nome) == 0
        try:
            desenho_na_placa.enviar_um_pedaco(peca.nome, pedidos[peca.nome], pedidos)
            mudou = True
        except desenho_na_placa.SemEspaco:
            if primeira:
                peca.motivo, peca.detalhe = "sem_espaco", ""
        if primeira:
            reclassificar()
    return mudou


def _redesenhar() -> None:
    leve.redesenhar()
    no_visor.pedir()


# ---- handlers ----

def _anotar_as_atualizacoes(grafo: bpy.types.Depsgraph) -> None:
    """Conta, em cada peça, as vezes em que o Blender refez a geometria dela: um efeito mudou, um modificador ligou, desligou
    ou entrou. É o que diz se a leitura que a placa tem (`leitura_do_efeito.py`) ainda vale."""
    agora = time.monotonic()
    for atualizacao in grafo.updates:
        if not atualizacao.is_updated_geometry or not isinstance(atualizacao.id, bpy.types.Object):
            continue
        peca = _M.pecas.get(atualizacao.id.name_full)
        if peca is not None:
            peca.leitura.refeita(agora)


@bpy.app.handlers.persistent
def _ao_mudar(_cena: bpy.types.Scene, grafo: bpy.types.Depsgraph | None = None) -> None:
    if grafo is not None:
        _anotar_as_atualizacoes(grafo)
    reclassificar()


@bpy.app.handlers.persistent
def _ao_mudar_o_quadro(_cena: bpy.types.Scene, _grafo: object = None) -> None:
    reclassificar()


def _objetos_pelo_nome() -> dict[str, bpy.types.Object]:
    return {o.name_full: o for o in bpy.data.objects}


@bpy.app.handlers.persistent
def _depois_de_desfazer(_cena: bpy.types.Scene, _grafo: object = None) -> None:
    """As referências Python aos objetos morrem no desfazer e no refazer. Busca os objetos de novo e vê o que o desfazer
    deixou: a peça que voltou ao Geometry Nodes é aplicada de novo pela classificação. A que voltou com só parte do que o
    Modo leve muda (o artista mudou o resto antes do desfazer) tem devolvida essa parte e fica com o artista."""
    if not _M.ligado:
        return
    _identificadores.clear()
    _M.vazias_conferidas = None
    malhas_leves.esquecer()
    pontos_da_peca.esquecer_os_grupos()
    objetos = _objetos_pelo_nome()
    guardadas = _marcas(bpy.context.view_layer)
    for nome in list(_M.pecas):
        peca = _M.pecas[nome]
        objeto = objetos.get(nome)
        if objeto is None:
            desenho_na_placa.liberar(nome)
            del _M.pecas[nome]
            continue
        peca.objeto = objeto
        if not pontos_da_peca.e_peca(objeto):
            _largar(peca)   # o desfazer pode ter deixado nela a redução
            del _M.pecas[nome]
            continue
        peca.objeto = objeto
        if _parece_aplicado(peca):
            peca.do_artista = False
            peca.aplicado = True
            peca.marca = guardadas.get(nome, _marca_de(peca))
            if nome not in guardadas:
                _marcar(nome, peca.marca)
            continue
        if peca.aplicado:
            if marca_do_modo_leve.o_que_devolver(_marca_de(peca), _agora(objeto)) != Devolucao():
                peca.do_artista = True
            _devolver(peca)
    reclassificar()


@bpy.app.handlers.persistent
def _antes_de_salvar(_arquivo: str, _grafo: object = None) -> None:
    """Devolve as peças e tira a redução antes de gravar. Entre o save_pre e a gravação o Blender ainda avalia a cena (para a
    miniatura do arquivo), e o depsgraph_update_post aplicaria tudo de novo: até o save_post, a classificação fica parada.
    Com alguma peça reduzida, a miniatura pela câmera avaliaria a cena sem a redução, o que pode não caber na memória: até o
    save_post, o File Preview Type das preferências fica no de `miniatura_ao_salvar`."""
    if _M.ligado:
        _M.salvando = True
        if any(p.motivo in COM_REDUCAO for p in _M.pecas.values()):
            caminhos = bpy.context.preferences.filepaths
            _M.miniatura = caminhos.file_preview_type
            caminhos.file_preview_type = PLACA.miniatura_ao_salvar
        _devolver_tudo()   # com as marcas: o arquivo salvo não as leva


@bpy.app.handlers.persistent
def _depois_de_salvar(_arquivo: str, _grafo: object = None) -> None:
    _M.salvando = False
    if _M.miniatura is not None:
        bpy.context.preferences.filepaths.file_preview_type = _M.miniatura
        _M.miniatura = None
    reclassificar()


@bpy.app.handlers.persistent
def _ao_abrir(_arquivo: str, _grafo: object = None) -> None:
    """Os objetos do arquivo anterior morreram. As peças que o arquivo guarda aplicadas (salvamento automático), nesta sessão
    ou numa nova, voltam ao que eram pelas marcas da camada de vista. Um arquivo gravado aplicado antes das marcas (1.11.2)
    só volta se for desta sessão, pelo que a memória guarda das peças. Depois os controles voltam ao que o arquivo guarda (os
    valores de partida, num arquivo de antes) e o Modo leve recomeça do zero, se o arquivo o guarda ligado."""
    escolhas = opcoes.ler(bpy.context.scene, (PROPRIEDADE_DO_BOTAO, *CONTROLES))
    ligado = bool(escolhas.pop(PROPRIEDADE_DO_BOTAO))
    _contorno_guardado.clear()   # as 3D Views do arquivo anterior morreram; o arquivo novo traz o valor salvo
    malhas_leves.apagar_restos()
    _malhas_desejadas.clear()
    reducao.apagar_restos()   # antes das marcas: as cópias da 1.18 têm os nomes das peças nelas
    _devolver_pelas_marcas()
    objetos = _objetos_pelo_nome()
    for peca in _M.pecas.values():
        objeto = objetos.get(peca.nome)
        if objeto is None:
            continue
        peca.objeto = objeto
        if peca.aplicado and _parece_aplicado(peca):
            _devolver(peca)
    _M.pecas.clear()
    _identificadores.clear()
    pontos_da_peca.esquecer_os_grupos()
    desenho_na_placa.liberar_tudo()
    selecao_na_placa.devolver_todas()
    _tirar_handlers()
    _M.ligado = _M.desligando = False
    gerenciador = bpy.context.window_manager
    for nome, valor in escolhas.items():
        if getattr(gerenciador, nome) != valor:
            setattr(gerenciador, nome, valor)
    if not ligado:
        pecas_leves.para_as_completas()   # o arquivo é salvo apontando para as leves
        pecas_vazias.para_as_completas()   # and, with the meshes on, for the empty ones
    if getattr(gerenciador, PROPRIEDADE_DO_BOTAO) != ligado:
        setattr(gerenciador, PROPRIEDADE_DO_BOTAO, ligado)   # o update liga ou só guarda o desligado
    elif ligado:
        _comecar()


HANDLERS_DA_JANELA = ((bpy.app.handlers.depsgraph_update_post, _ao_mudar), (bpy.app.handlers.frame_change_post, _ao_mudar_o_quadro),
                      (bpy.app.handlers.undo_post, _depois_de_desfazer), (bpy.app.handlers.redo_post, _depois_de_desfazer),
                      (bpy.app.handlers.save_pre, _antes_de_salvar), (bpy.app.handlers.save_post, _depois_de_salvar),
                      (bpy.app.handlers.save_post_fail, _depois_de_salvar))


def _por_handlers() -> None:
    if _M.com_handlers:
        return
    for lista, funcao in HANDLERS_DA_JANELA:
        lista.append(funcao)
    _M.com_handlers = True


def _tirar_handlers() -> None:
    if not _M.com_handlers:
        return
    for lista, funcao in HANDLERS_DA_JANELA:
        if funcao in lista:
            lista.remove(funcao)
    _M.com_handlers = False
    if bpy.app.timers.is_registered(_carregar_uma):
        bpy.app.timers.unregister(_carregar_uma)


# ---- ligar e desligar ----

def _comecar() -> None:
    """Liga o Modo leve: as peças sem efeito vão para a placa, uma por vez, e saem do desenho do Blender."""
    _M.pecas.clear()
    _M.erros.clear()
    _M.erro_geral, _M.refazer, _M.salvando = "", False, False
    _M.fator, _M.pedidos, _M.olhos_do_teto = 1.0, 0.0, ()
    _M.sem_liberacao.clear()
    _M.avisos.clear()
    pontos_da_peca.esquecer_os_grupos()
    _M.vazias_conferidas = None
    if _com_malhas():
        para_vazias, _ = pecas_vazias.sincronizar(_sem_os_pontos())
        pecas_leves.para_as_leves(frozenset(b.name for b in para_vazias))   # these go to the empty version on the first timer pass
    else:
        pecas_vazias.para_as_completas()
        pecas_leves.para_as_leves()
    _M.ligado = True
    _liberar_as_vinculadas(bpy.context.view_layer)   # antes da classificação: o objeto liberado já recebe a redução nela
    _por_handlers()
    if not bpy.app.timers.is_registered(_carregar_uma):
        bpy.app.timers.register(_carregar_uma, first_interval=PLACA.intervalo_da_carga_s, persistent=True)
    reclassificar()
    _redesenhar()


def _parar() -> None:
    """Desliga de uma vez: devolve o que mudou nas peças e solta a placa. O botão desliga aos poucos (`_comecar_a_desligar`);
    este é o fim dele e o caminho de descarregar o complemento."""
    _devolver_tudo()
    reducao.esquecer_as_caixas()
    selecao_na_placa.devolver_todas()
    _M.pecas.clear()
    _M.erros.clear()
    _M.erro_geral, _M.refazer = "", False
    _M.ligado = False
    _M.desligando = False   # o `_devolver_uma` que ainda estiver registrado para sozinho
    _tirar_handlers()
    desenho_na_placa.liberar_tudo()
    _redesenhar()


def _comecar_a_desligar() -> None:
    """O botão desligado: as peças voltam ao Geometry Nodes uma por vez (`_devolver_uma`), porque devolver todas no mesmo
    instante faz o Blender calcular todas juntas e pode fechá-lo por falta de memória. Até voltar, cada peça segue pela placa;
    as reduzidas também voltam uma por vez, e as outras saem já. A carga para sozinha (`_carregar_uma` vê o `desligando`)."""
    _M.desligando = True
    _malhas_desejadas.clear()
    malhas_leves.tirar_todas()
    for nome in [n for n, p in _M.pecas.items() if not _a_devolver(p)]:
        desenho_na_placa.liberar(nome)
        del _M.pecas[nome]
    _M.feitas, _M.total = 0, len(_M.pecas)
    if not bpy.app.timers.is_registered(_devolver_uma):
        bpy.app.timers.register(_devolver_uma, first_interval=0.0, persistent=True)
    _redesenhar()


def _a_devolver(peca: Peca) -> bool:
    return peca.aplicado or peca.motivo in COM_REDUCAO


def _devolver_uma() -> float | None:
    """Devolve uma peça ao Geometry Nodes, inteira, e solta os pedaços dela na placa; sem peça a devolver, termina de
    desligar."""
    if not _M.desligando:
        return None
    peca = next((p for p in _M.pecas.values() if _a_devolver(p)), None)
    if peca is None:
        _parar()
        pecas_leves.para_as_completas()
        pecas_vazias.para_as_completas()
        return None
    _devolver(peca)
    if peca.motivo in COM_REDUCAO:
        peca.motivo = "efeito"
        try:
            reducao.tirar(peca.objeto)
        except ReferenceError:
            pass   # o objeto foi apagado: não há o que tirar
    desenho_na_placa.liberar(peca.nome)
    del _M.pecas[peca.nome]
    _M.feitas += 1
    _redesenhar()
    return PLACA.intervalo_ao_desligar_s


def _retomar() -> None:
    """O botão ligado de novo antes de terminar de desligar: as peças que ainda estão na placa ficam, e as já devolvidas voltam
    a ser carregadas."""
    _M.desligando = False
    if not bpy.app.timers.is_registered(_carregar_uma):
        bpy.app.timers.register(_carregar_uma, first_interval=PLACA.intervalo_da_carga_s, persistent=True)
    reclassificar()
    _redesenhar()


def _ao_mudar_o_botao(gerenciador: bpy.types.WindowManager, _contexto: bpy.types.Context) -> None:
    opcoes.guardar(gerenciador, (PROPRIEDADE_DO_BOTAO,))
    ligado = bool(getattr(gerenciador, PROPRIEDADE_DO_BOTAO))
    if ligado and _M.desligando:
        _retomar()
    elif ligado and not _M.ligado:
        _comecar()
    elif not ligado and _M.ligado and not _M.desligando:
        _comecar_a_desligar()


def _ao_mudar_um_controle(gerenciador: bpy.types.WindowManager, _contexto: bpy.types.Context) -> None:
    opcoes.guardar(gerenciador, CONTROLES)
    _M.refazer = True
    _M.vazias_conferidas = None   # a Densidade e o teto mudam as partes: o timer refaz o teto e classifica
    _redesenhar()


# ---- a confirmação ao desligar ----

def pontos_ao_desligar() -> tuple[float | None, bool]:
    """Os pontos que a janela desenharia com todas as peças visíveis inteiras (os de entrada vezes o multiplicador medido) e se
    algum objeto que gera pontos ainda não foi medido (a conta fica abaixo do que será). None sem peça visível."""
    visiveis = [p for p in _M.pecas.values() if p.visivel]
    if not visiveis:
        return None, False
    medidas = [p for p in visiveis if p.multiplicador is not None]
    return float(sum(p.entrada * p.multiplicador for p in medidas)), len(medidas) < len(visiveis)   # type: ignore[operator]


def linhas_ao_desligar() -> list[str]:
    pontos, so_parte = pontos_ao_desligar()
    return teto.linhas_ao_desligar(pontos, so_parte, desenho_na_placa.teto_em_pontos(), PLACA.ao_desligar)


class NUVENS_OT_desligar_modo_leve(bpy.types.Operator):
    """Desliga o Modo leve depois de confirmar: pelo botão, a janela de confirmação diz que tudo volta a ser desenhado inteiro e
    quantos pontos isso dá. Chamado por script (`EXEC_DEFAULT`) ou pela propriedade do botão, desliga sem perguntar."""
    bl_idname = "nuvens.desligar_modo_leve"
    bl_label = PLACA.ao_desligar.titulo
    bl_description = PLACA.ao_desligar.descricao
    bl_options = {"INTERNAL"}

    def invoke(self, contexto: bpy.types.Context, _evento: bpy.types.Event) -> set[str]:
        return contexto.window_manager.invoke_props_dialog(self, width=PLACA.ao_desligar.largura_px, title=PLACA.ao_desligar.titulo,
                                                           confirm_text=PLACA.ao_desligar.confirmar)

    def draw(self, _contexto: bpy.types.Context) -> None:
        coluna = self.layout.column(align=True)
        for linha in linhas_ao_desligar():
            coluna.label(text=linha)

    def execute(self, contexto: bpy.types.Context) -> set[str]:
        setattr(contexto.window_manager, PROPRIEDADE_DO_BOTAO, False)   # o update desliga (`_ao_mudar_o_botao`)
        return {"FINISHED"}


class NUVENS_OT_aviso_do_modo_leve(bpy.types.Operator):
    """Leva um aviso do Modo leve ao relatório do Blender (barra de status e editor Info)."""
    bl_idname = "nuvens.aviso_do_modo_leve"
    bl_label = "Aviso do Modo leve"
    bl_options = {"INTERNAL"}

    nivel: bpy.props.StringProperty()  # type: ignore[valid-type]
    texto: bpy.props.StringProperty()  # type: ignore[valid-type]

    def execute(self, _contexto: bpy.types.Context) -> set[str]:
        self.report({self.nivel}, self.texto)
        return {"FINISHED"}


def _botao(layout: bpy.types.UILayout, contexto: bpy.types.Context, **opcoes_do_botao: object) -> None:
    """O botão do Modo leve: ligado, desliga pela confirmação (`NUVENS_OT_desligar_modo_leve`); desligado ou desligando, liga
    direto pela propriedade."""
    if _M.ligado and not _M.desligando:
        layout.operator(NUVENS_OT_desligar_modo_leve.bl_idname, depress=True, **opcoes_do_botao)
        return
    layout.prop(contexto.window_manager, PROPRIEDADE_DO_BOTAO, toggle=True, **opcoes_do_botao)


# ---- uma peça completa ----

def ver_pecas(bibliotecas: list[bpy.types.Library], completa: bool) -> int:
    """Põe as peças destas bibliotecas na versão completa ou na leve, com o Modo leve ligado."""
    return _trocar_bibliotecas(bibliotecas, lambda b: pecas_leves.trocar_uma(b, completa))


def _trocar_bibliotecas(bibliotecas: list[bpy.types.Library], trocar: Callable[[bpy.types.Library], bool]) -> int:
    """Swaps these libraries with `trocar`, with the Modo leve on. Before, the pieces that come from them leave the GPU and the
    reduction; after, as in an undo, the objects are fetched again and the classification reads them from scratch."""
    nomes = {b.name for b in bibliotecas}
    for nome in [n for n, p in _M.pecas.items() if (b := pecas_leves.biblioteca_de(p.objeto)) is not None and b.name in nomes]:
        peca = _M.pecas.pop(nome)
        _devolver(peca)
        if peca.motivo in COM_REDUCAO:
            reducao.tirar(peca.objeto)
        desenho_na_placa.liberar(nome)
    trocadas = sum(trocar(bpy.data.libraries[nome]) for nome in sorted(nomes))
    _depois_de_desfazer(bpy.context.scene)
    _redesenhar()
    return trocadas


class NUVENS_OT_peca_completa(bpy.types.Operator):
    """Mostra a peça com todos os pontos ou volta à versão leve. Ao abrir o arquivo, todas voltam às leves"""
    bl_idname = "nuvens.peca_completa"
    bl_label = "Peça completa"
    bl_options = {"INTERNAL"}

    biblioteca: bpy.props.StringProperty()  # type: ignore[valid-type]
    completa: bpy.props.BoolProperty()  # type: ignore[valid-type]

    @classmethod
    def poll(cls, _contexto: bpy.types.Context) -> bool:
        return _M.ligado and not _M.desligando

    def execute(self, _contexto: bpy.types.Context) -> set[str]:
        ver_pecas([bpy.data.libraries[self.biblioteca]], self.completa)
        return {"FINISHED"}


class NUVENS_OT_ver_selecionadas(bpy.types.Operator):
    """As peças selecionadas no Outliner com todos os pontos, ou de volta à versão leve. Ao abrir o arquivo, todas voltam às
    leves"""
    bl_idname = "nuvens.ver_selecionadas"
    bl_label = "Peças selecionadas completas"
    bl_options = {"INTERNAL"}

    completa: bpy.props.BoolProperty()  # type: ignore[valid-type]

    @classmethod
    def poll(cls, contexto: bpy.types.Context) -> bool:
        return _M.ligado and not _M.desligando and bool(getattr(contexto, "selected_ids", None))

    def execute(self, contexto: bpy.types.Context) -> set[str]:
        com_as_duas = {b.name for b, _ in pecas_leves.pecas_com_as_duas()}
        bibliotecas = {b.name: b for id_ in contexto.selected_ids
                       if (b := pecas_leves.biblioteca_de(id_)) is not None and b.name in com_as_duas}
        if not bibliotecas:
            self.report({"WARNING"}, pecas_leves.VERSAO_LEVE.sem_pecas)
            return {"CANCELLED"}
        ver_pecas(list(bibliotecas.values()), self.completa)
        return {"FINISHED"}


def _no_outliner(menu: bpy.types.Menu, _contexto: bpy.types.Context) -> None:
    if not _M.ligado:
        return
    menu.layout.separator()
    menu.layout.operator(NUVENS_OT_ver_selecionadas.bl_idname, text=pecas_leves.VERSAO_LEVE.ver_completa,
                         icon="POINTCLOUD_DATA").completa = True
    menu.layout.operator(NUVENS_OT_ver_selecionadas.bl_idname, text=pecas_leves.VERSAO_LEVE.ver_leve).completa = False


MENUS_DO_OUTLINER = (bpy.types.OUTLINER_MT_object, bpy.types.OUTLINER_MT_collection)


def _desenhar_as_completas(layout: bpy.types.UILayout) -> None:
    """Uma linha por peça com as duas versões: apertada, a peça está completa."""
    coluna = layout.column(align=True)
    coluna.label(text=pecas_leves.VERSAO_LEVE.titulo_da_lista)
    if gerando := leves_locais.situacao():
        _texto_em_linhas(coluna, gerando)
    pecas = pecas_leves.pecas_com_as_duas()
    if not pecas:
        _texto_em_linhas(coluna, pecas_leves.VERSAO_LEVE.sem_pecas)
        return
    for biblioteca, completa in pecas:
        botao = coluna.operator(NUVENS_OT_peca_completa.bl_idname, text=pecas_leves.nome_da_peca(biblioteca), depress=completa,
                                icon="CHECKBOX_HLT" if completa else "CHECKBOX_DEHLT")
        botao.biblioteca = biblioteca.name
        botao.completa = not completa


# ---- a interface ----

def _desenhar_o_painel(layout: bpy.types.UILayout, contexto: bpy.types.Context, com_lista: bool) -> None:
    """O menu do cabeçalho mostra só o resumo; a aba Nuvens lista também as peças que ficaram no Geometry Nodes, com o motivo."""
    gerenciador = contexto.window_manager
    _botao(layout, contexto, text=PLACA.nome_do_botao, icon="LIGHTPROBE_SPHERE" if _M.ligado else "POINTCLOUD_DATA")
    coluna = layout.column()
    coluna.prop(gerenciador, desenho_na_placa.PROPRIEDADE_DA_ESCALA)
    coluna.prop(gerenciador, desenho_na_placa.PROPRIEDADE_DA_LUZ)
    coluna.prop(gerenciador, PROPRIEDADE_DAS_MALHAS)
    densidade = layout.column(align=True)
    densidade.label(text=PLACA.titulo_da_densidade)
    for nome in (desenho_na_placa.PROPRIEDADE_DA_PARTE_PERTO, desenho_na_placa.PROPRIEDADE_DA_CHEIA,
                 desenho_na_placa.PROPRIEDADE_DA_PARTE_MINIMA, desenho_na_placa.PROPRIEDADE_DO_TETO):
        densidade.prop(gerenciador, nome)
    caixa = layout.box().column(align=True)
    for linha in (PLACA.painel.aviso_do_modo, PLACA.painel.aviso_da_luz):
        _texto_em_linhas(caixa, linha)
    if not _M.ligado:
        return
    if _M.erro_geral:
        _texto_em_linhas(layout.box().column(align=True), PLACA.painel.erro_da_carga.format(erro=_M.erro_geral))
    for aviso in _M.avisos:
        _texto_em_linhas(layout.box().column(align=True), aviso)
    estados = estado_das_pecas()
    carregando = sum(1 for p in _M.pecas.values() if p.motivo == "carregando" and p.visivel)
    if _M.desligando:
        layout.progress(factor=_M.feitas / max(_M.total, 1), type="BAR",
                        text=PLACA.painel.desligando.format(feitas=_M.feitas, total=_M.total))
    elif carregando or _M.progresso < 1:
        layout.progress(factor=_M.progresso, type="BAR", text=f"{PLACA.painel.carregando} {round(_M.progresso * 100)}%")
    motivos = [p.motivo for p in _M.pecas.values()]
    placa = motivos.count("placa") + motivos.count("efeito_na_placa")
    reduzidas = sum(motivos.count(m) for m in ("reduzida", "medindo", "selecionada_no_teto"))
    ocultas = motivos.count("oculta")
    malhas = motivos.count("malha")
    contagens = layout.column(align=True)
    contagens.label(text=PLACA.painel.teto.format(pedidos=f"{_M.pedidos / teto.PONTOS_POR_MILHAO:.1f}",
                                                  teto=f"{desenho_na_placa.teto_em_pontos() / teto.PONTOS_POR_MILHAO:.1f}"))
    if _M.fator < 1:
        contagens.label(text=PLACA.painel.teto_apertando.format(parte=f"{_M.fator * 100:.1f}"))
    for texto, quantas in ((PLACA.painel.contagem_placa, placa), (PLACA.painel.contagem_reduzidas, reduzidas),
                           (malhas_leves.MALHAS.contagem, malhas),
                           (PLACA.painel.contagem_gn, len(motivos) - placa - reduzidas - ocultas - malhas),
                           (PLACA.painel.contagem_ocultas, ocultas)):
        if texto != malhas_leves.MALHAS.contagem or quantas:
            contagens.label(text=texto.format(quantas=quantas))
    if vazias := len(pecas_vazias.vazias()):
        contagens.label(text=pecas_vazias.VERSAO_VAZIA.contagem.format(quantas=vazias))
    if not com_lista:
        return
    if not _M.desligando:
        _desenhar_as_completas(layout)
    no_gn = [(nome, estado) for nome, estado in estados
             if estado not in (PLACA.motivos["placa"], PLACA.motivos["oculta"]) and _M.pecas[nome].motivo != "malha"]
    coluna = layout.column(align=True)
    for nome, estado in no_gn[:PLACA.painel.linhas_maximas]:
        coluna.label(text=nome.split(" [")[0], icon="DOT")
        _texto_em_linhas(coluna, estado)
    if len(no_gn) > PLACA.painel.linhas_maximas:
        coluna.label(text=f"… e mais {len(no_gn) - PLACA.painel.linhas_maximas}")


def _texto_em_linhas(layout: bpy.types.UILayout, texto: str) -> None:
    largura = PLACA.painel.largura_do_texto
    linha = ""
    for palavra in texto.split():
        if linha and len(linha) + 1 + len(palavra) > largura:
            layout.label(text=linha)
            linha = palavra
        else:
            linha = f"{linha} {palavra}".strip()
    if linha:
        layout.label(text=linha)


class NUVENS_PT_modo_leve(bpy.types.Panel):
    bl_label = PLACA.nome_do_botao
    bl_space_type = "VIEW_3D"
    bl_region_type = "UI"
    bl_category = "Nuvens"

    def draw(self, contexto: bpy.types.Context) -> None:
        _desenhar_o_painel(self.layout, contexto, com_lista=True)


class NUVENS_PT_modo_leve_menu(bpy.types.Panel):
    """O menu ao lado do botão no cabeçalho: os controles do Modo leve, sem a lista das peças."""
    bl_label = PLACA.nome_do_botao
    bl_space_type = "VIEW_3D"
    bl_region_type = "HEADER"

    def draw(self, contexto: bpy.types.Context) -> None:
        _desenhar_o_painel(self.layout, contexto, com_lista=False)


def _no_cabecalho(menu: bpy.types.Header, contexto: bpy.types.Context) -> None:
    linha = menu.layout.row(align=True)
    _botao(linha, contexto, text=PLACA.nome_do_botao)
    linha.popover(panel=NUVENS_PT_modo_leve_menu.__name__, text="")


def _desenhar_o_selo() -> None:
    """O selo fixo no canto da 3D View enquanto o Modo leve está ligado. Enquanto faltam pontos para a vista, ou enquanto as
    peças voltam ao Geometry Nodes, diz isso e ganha uma barra de progresso na borda de baixo."""
    if not _M.ligado:
        return
    selo = PLACA.selo
    if _M.desligando:
        texto, barra = selo.texto_desligando.format(feitas=_M.feitas, total=_M.total), _M.feitas / max(_M.total, 1)
    elif _M.progresso < 1:
        texto, barra = selo.texto_carregando.format(porcentagem=round(_M.progresso * 100)), _M.progresso
    else:
        texto, barra = selo.texto, None
    blf.size(0, selo.tamanho_px)
    largura, altura = blf.dimensions(0, texto)
    x, y = selo.margem_px, selo.margem_px
    p = selo.preenchimento_px
    sombreador = gpu.shader.from_builtin("UNIFORM_COLOR")
    lote = batch_for_shader(sombreador, "TRI_FAN", {"pos": [(x - p, y - p), (x + largura + p, y - p), (x + largura + p, y + altura + p),
                                                          (x - p, y + altura + p)]})
    gpu.state.blend_set("ALPHA")
    sombreador.bind()
    sombreador.uniform_float("color", selo.cor_do_fundo)
    lote.draw(sombreador)
    if barra is not None:
        fim = x - p + (largura + 2 * p) * barra
        cheia = batch_for_shader(sombreador, "TRI_FAN", {"pos": [(x - p, y - p), (fim, y - p), (fim, y - p + selo.altura_da_barra_px),
                                                               (x - p, y - p + selo.altura_da_barra_px)]})
        sombreador.uniform_float("color", selo.cor_da_barra)
        cheia.draw(sombreador)
    blf.color(0, *selo.cor_do_texto)
    blf.position(0, x, y, 0)
    blf.draw(0, texto)
    gpu.state.blend_set("NONE")


def _desenhar_o_contorno() -> None:
    """No desenho 2D de cada 3D View: o contorno das peças selecionadas (da placa e do Geometry Nodes)."""
    if not _M.ligado:
        return
    regiao, dados = bpy.context.region, bpy.context.region_data
    if regiao is None or dados is None:
        return
    recorte = tuple(tuple(p) for p in dados.clip_planes) if dados.use_clip_planes else ()
    desenho_na_placa.desenhar_o_contorno(desenho_na_placa.Vista(dados.view_matrix.copy(), dados.window_matrix.copy(), regiao.width,
                                                                regiao.height, recorte))


def _desenhar_na_vista() -> None:
    """No desenho de cada 3D View: as peças da placa, com o recorte do Alt+B da vista."""
    if not _M.ligado:
        return
    regiao, dados = bpy.context.region, bpy.context.region_data
    if regiao is None or dados is None:
        return
    recorte = tuple(tuple(p) for p in dados.clip_planes) if dados.use_clip_planes else ()
    desenho_na_placa.desenhar(desenho_na_placa.Vista(dados.view_matrix.copy(), dados.window_matrix.copy(), regiao.width,
                                                     regiao.height, recorte))


CLASSES = (NUVENS_PT_modo_leve, NUVENS_PT_modo_leve_menu, NUVENS_OT_peca_completa, NUVENS_OT_ver_selecionadas,
           NUVENS_OT_desligar_modo_leve, NUVENS_OT_aviso_do_modo_leve)


Mudanca = Callable[[bpy.types.WindowManager, bpy.types.Context], None] | None


def definicoes(ao_mudar_o_botao: Mudanca, ao_mudar_um_controle: Mudanca) -> dict[str, Propriedade]:
    """O botão e os controles do Modo leve, que o artista escolhe e o arquivo guarda, com nomes e partida do dados.json."""
    escala, pd, teto_ = PLACA.escala_do_ponto, PLACA.pela_distancia, PLACA.teto_de_pontos
    return {
        PROPRIEDADE_DO_BOTAO: bpy.props.BoolProperty(name=PLACA.nome_do_botao, description=PLACA.descricao_do_botao,
                                                     default=False, update=ao_mudar_o_botao),
        desenho_na_placa.PROPRIEDADE_DA_ESCALA: bpy.props.FloatProperty(
            name=escala.nome, description=escala.descricao, default=escala.partida, min=escala.minimo, max=escala.maximo,
            update=ao_mudar_um_controle),
        desenho_na_placa.PROPRIEDADE_DA_LUZ: bpy.props.BoolProperty(
            name=PLACA.nome_da_luz, description=PLACA.descricao_da_luz, default=True, update=ao_mudar_um_controle),
        PROPRIEDADE_DAS_MALHAS: bpy.props.BoolProperty(
            name=malhas_leves.MALHAS.nome_do_controle, description=malhas_leves.MALHAS.descricao, default=False,
            update=ao_mudar_um_controle),
        **{nome: bpy.props.FloatProperty(name=c.nome, description=c.descricao, default=c.partida, min=c.minimo, max=c.maximo,
                                         unit=unidade, update=ao_mudar_um_controle)
           for nome, c, unidade in ((desenho_na_placa.PROPRIEDADE_DA_PARTE_PERTO, pd.parte_perto, "NONE"),
                                    (desenho_na_placa.PROPRIEDADE_DA_CHEIA, pd.cheia_ate_m, "LENGTH"),
                                    (desenho_na_placa.PROPRIEDADE_DA_PARTE_MINIMA, pd.parte_minima, "NONE"),
                                    (desenho_na_placa.PROPRIEDADE_DO_TETO, teto_, "NONE"))},
    }


def register() -> None:
    for classe in CLASSES:
        bpy.utils.register_class(classe)
    for nome, definicao in definicoes(_ao_mudar_o_botao, _ao_mudar_um_controle).items():
        setattr(bpy.types.WindowManager, nome, definicao)
    _desenhos.append((bpy.types.SpaceView3D, bpy.types.SpaceView3D.draw_handler_add(_desenhar_na_vista, (), "WINDOW", "POST_VIEW")))
    _desenhos.append((bpy.types.SpaceView3D, bpy.types.SpaceView3D.draw_handler_add(_desenhar_o_selo, (), "WINDOW", "POST_PIXEL")))
    _desenhos.append((bpy.types.SpaceView3D, bpy.types.SpaceView3D.draw_handler_add(_desenhar_o_contorno, (), "WINDOW", "POST_PIXEL")))
    bpy.app.handlers.load_post.append(_ao_abrir)
    bpy.types.VIEW3D_HT_header.append(_no_cabecalho)
    for menu in MENUS_DO_OUTLINER:
        menu.append(_no_outliner)
    selecao_na_placa.ao_mudar_a_selecao = reclassificar
    pecas_vazias.ao_trocar = lambda: _depois_de_desfazer(bpy.context.scene)


def unregister() -> None:
    selecao_na_placa.ao_mudar_a_selecao = None
    pecas_vazias.ao_trocar = None
    _parar()
    if _ao_abrir in bpy.app.handlers.load_post:
        bpy.app.handlers.load_post.remove(_ao_abrir)
    bpy.types.VIEW3D_HT_header.remove(_no_cabecalho)
    for menu in MENUS_DO_OUTLINER:
        menu.remove(_no_outliner)
    for espaco, desenho in _desenhos:
        espaco.draw_handler_remove(desenho, "WINDOW")
    _desenhos.clear()
    for nome in (PROPRIEDADE_DO_BOTAO, *CONTROLES):
        delattr(bpy.types.WindowManager, nome)
    for classe in reversed(CLASSES):
        bpy.utils.unregister_class(classe)
