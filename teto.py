"""Contas do teto de pontos na janela e do que é um objeto que gera pontos, sem bpy, para os testes rodarem fora do Blender.

O *Teto de pontos na janela* (`placa.teto_de_pontos`) limita a soma dos pontos que a janela mostra, somadas as peças na placa e
as no Geometry Nodes. Cada peça pede uma parte dos pontos (a da *Densidade* pela distância do olho; a peça com efeito
selecionada pede todos), e o pedido em pontos é essa parte vezes os pontos que a peça mostraria inteira. As peças que o Modo
leve não pode reduzir (só vinculadas, em edição, mexidas à mão, com erro) contam inteiras e fixas; as outras dividem o que sobra
do teto por um mesmo fator (`fator`). Na placa, o fator multiplica a parte de cada ponto; no Geometry Nodes, a parte da redução
desce ao degrau de `degraus_da_reducao` que fica abaixo dela (`campo_de_visao.parte_da_reducao`), para a soma não passar do
teto.

Os pontos que uma peça com efeito mostra inteira são os pontos de entrada vezes o multiplicador, medido no resultado dos
modificadores (`multiplicador`): o objeto do artista que põe uma esfera ou um pedaço de nuvem em cada vértice multiplica os
pontos, e só a avaliação diz por quanto. Até a primeira medida, a peça fica no menor degrau.
"""
from collections.abc import Iterable
from dataclasses import dataclass

import numpy as np

PONTOS_POR_MILHAO = 1_000_000


@dataclass(frozen=True)
class Pedido:
    """O que uma peça pede ao teto, em pontos: `fixo` quando o Modo leve não pode reduzi-la."""
    pontos: float
    fixo: bool


def fator(pedidos: Iterable[Pedido], teto_em_pontos: float) -> float:
    """A parte, de 0 a 1, que cada peça redutível recebe do que pediu: 1 quando tudo cabe no teto; o que sobra do teto depois
    das fixas, dividido pelo que as redutíveis pedem, quando não cabe; 0 quando as fixas já passam dele."""
    fixos = variaveis = 0.0
    for pedido in pedidos:
        if pedido.fixo:
            fixos += pedido.pontos
        else:
            variaveis += pedido.pontos
    if fixos + variaveis <= teto_em_pontos:
        return 1.0
    if variaveis <= 0:
        return 1.0
    return max(0.0, teto_em_pontos - fixos) / variaveis


def pontos_que_ficam(entrada: int, parte: float) -> int:
    """Quantos pontos de entrada a redução deixa (`reducao._montar`: arredonda e deixa pelo menos um)."""
    return max(1, round(entrada * parte))


def multiplicador(saida: int, entrada: int, parte: float | None) -> float:
    """Quantos pontos saem dos modificadores por ponto de entrada, medido com a redução na `parte` (None: sem redução)."""
    if entrada <= 0:
        raise ValueError("a peça não tem pontos de entrada")
    ficaram = entrada if parte is None else pontos_que_ficam(entrada, parte)
    return saida / ficaram


@dataclass(frozen=True)
class Geradores:
    """O que faz de um objeto do artista um objeto que gera pontos (`placa.geradores` no dados.json)."""
    tipos_de_objeto: tuple[str, ...]          # os tipos de objeto aceitos (malha, nuvem de pontos)
    nos_que_geram_pontos: tuple[str, ...]     # os nós do Geometry Nodes que fazem pontos ou instâncias dos pontos de entrada


def gera_pontos(tipo: str, arestas: int, faces: int, nos: Iterable[str], geradores: Geradores) -> bool:
    """Se o objeto gera pontos ou instâncias a partir dos próprios pontos: tipo aceito, malha só de vértices (a redução troca a
    malha pelos vértices que ficam, e arestas e faces se perderiam) e algum modificador ligado na janela com um nó que gera."""
    if tipo not in geradores.tipos_de_objeto:
        return False
    if arestas or faces:
        return False
    return any(no in geradores.nos_que_geram_pontos for no in nos)


def linear_para_srgb(cor: np.ndarray) -> np.ndarray:
    """A cor linear do Blender (0 a 1) em sRGB, como o desenho pela placa a recebe."""
    c = np.clip(np.asarray(cor, np.float64), 0.0, 1.0)
    return np.where(c <= 0.0031308, c * 12.92, 1.055 * np.power(c, 1 / 2.4) - 0.055)


def cor_do_material(fonte: str, viewport_display: tuple[float, ...] | None, cor_base: tuple[float, ...] | None,
                    cor_sem_material: tuple[float, float, float]) -> np.ndarray:
    """A cor de uma peça sem o atributo de cor, em sRGB e RGBA: a do material, pela `fonte` escolhida no dados.json
    (`viewport_display`, a cor do *Viewport Display* do material; `cor_base`, a *Base Color* do Principled BSDF dele), ou
    `cor_sem_material` quando a peça não tem material (o cinza com que o Blender a mostra). `None` em `viewport_display` e
    `cor_base` quer dizer sem material; `cor_base` também é None quando o material não tem Principled BSDF, e aí é erro."""
    if viewport_display is None and cor_base is None:
        linear = cor_sem_material
    elif fonte == "viewport_display":
        if viewport_display is None:
            raise ValueError("a peça tem material, mas a cor do Viewport Display não veio")
        linear = viewport_display[:3]
    elif fonte == "cor_base":
        if cor_base is None:
            raise ValueError("o material da peça não tem Principled BSDF com a Base Color num valor (sem nó ligado)")
        linear = cor_base[:3]
    else:
        raise ValueError(f"fonte da cor pelo material desconhecida: {fonte!r}")
    return np.array([*linear_para_srgb(np.array(linear)), 1.0], np.float32)


@dataclass(frozen=True)
class Liberacao:
    """Os avisos da liberação dos objetos só vinculados que geram pontos (`placa.liberacao` no dados.json)."""
    aviso: str              # com {quantos} e {nomes}
    falha: str              # com {quantos} e {nomes}
    sem_raiz: str           # o motivo da falha do objeto que não chega à cena por uma coleção local
    nomes_no_aviso: int
    e_mais: str             # com {resto}
    titulo: str             # o título da janela do aviso
    largura_do_aviso: int   # em caracteres, para quebrar o aviso em linhas


def _nomes(nomes: list[str], textos: Liberacao) -> str:
    mostrados = nomes[:textos.nomes_no_aviso]
    resto = len(nomes) - len(mostrados)
    return ", ".join(mostrados) + (f", {textos.e_mais.format(resto=resto)}" if resto else "")


def aviso_da_liberacao(nomes: list[str], textos: Liberacao) -> str:
    """O aviso dos objetos liberados, com quantos e os nomes (até `nomes_no_aviso`)."""
    return textos.aviso.format(quantos=len(nomes), nomes=_nomes(nomes, textos))


def aviso_de_falha(falhas: list[tuple[str, str]], textos: Liberacao) -> str:
    """O aviso dos objetos que não foram liberados, cada nome com o motivo."""
    return textos.falha.format(quantos=len(falhas), nomes=_nomes([f"{nome} ({motivo})" for nome, motivo in falhas], textos))


@dataclass(frozen=True)
class AoDesligar:
    """A confirmação ao desligar o Modo leve (`placa.ao_desligar` no dados.json)."""
    titulo: str
    confirmar: str
    descricao: str
    explicacao: str
    pontos: str              # com {pontos}, em milhões
    pontos_pelo_menos: str   # com {pontos}, quando algum objeto que gera pontos ainda não foi medido
    memoria: str             # com {teto}, em milhões
    largura_px: int


def linhas_ao_desligar(pontos_inteiros: float | None, so_parte_medida: bool, teto_em_pontos: float,
                       textos: AoDesligar) -> list[str]:
    """As linhas da confirmação: o que acontece e, quando dá para estimar, os pontos que a janela passa a desenhar, com o aviso de
    memória se eles passam do teto. `pontos_inteiros` None: sem estimativa (nenhuma peça visível)."""
    linhas = [textos.explicacao]
    if pontos_inteiros is None:
        return linhas
    milhoes = f"{pontos_inteiros / PONTOS_POR_MILHAO:,.1f}".replace(",", " ")
    linhas.append((textos.pontos_pelo_menos if so_parte_medida else textos.pontos).format(pontos=milhoes))
    if pontos_inteiros > teto_em_pontos:
        linhas.append(textos.memoria.format(teto=f"{teto_em_pontos / PONTOS_POR_MILHAO:.0f}"))
    return linhas
