"""Lê o bloco `modo_leve.placa` do dados.json: os valores do desenho pela placa. Sem bpy, como `dados.py`."""
import json
import sys
from dataclasses import dataclass
from itertools import pairwise
from pathlib import Path

from . import dados, teto


@dataclass(frozen=True)
class Controle:
    nome: str
    descricao: str
    partida: float
    minimo: float
    maximo: float
    passo: float


@dataclass(frozen=True)
class Selo:
    texto: str
    texto_carregando: str       # com {porcentagem}
    texto_desligando: str       # com {feitas} e {total}
    altura_da_barra_px: int
    cor_da_barra: tuple[float, float, float, float]
    tamanho_px: int
    margem_px: int
    preenchimento_px: int
    cor_do_texto: tuple[float, float, float, float]
    cor_do_fundo: tuple[float, float, float, float]


@dataclass(frozen=True)
class Painel:
    aviso_do_modo: str
    aviso_da_luz: str
    linhas_maximas: int
    largura_do_texto: int       # em caracteres, para quebrar os avisos
    carregando: str
    desligando: str             # com {feitas} e {total}
    contagem_placa: str         # uma linha por estado, com {quantas}: quantas peças estão nele
    contagem_gn: str
    contagem_reduzidas: str
    contagem_ocultas: str
    erro_da_carga: str          # com {erro}: o erro da carga que não é de uma peça
    teto: str                   # com {pedidos} e {teto}, em milhões de pontos
    teto_apertando: str         # com {parte}: a porcentagem que o teto deixa às peças redutíveis


@dataclass(frozen=True)
class Contorno:
    cor: tuple[float, float, float, float]
    escala_do_ponto: float      # quantas vezes o ponto da peça selecionada na silhueta, que fecha os vãos entre os pontos
    raio_px: int                # a espessura do contorno, fora da silhueta
    vao_px: int                 # vão entre pontos que não leva contorno: a distância em que a silhueta tem de aparecer em todas as direções


@dataclass(frozen=True)
class LuzDePartida:
    direcao: tuple[float, float, float]
    cor: tuple[float, float, float]
    forca: float
    ambiente: tuple[float, float, float]


@dataclass(frozen=True)
class PelaDistancia:
    cheia_ate_m: Controle         # em metros; o valor em uso é o do painel (`desenho_na_placa.pela_distancia`)
    parte_minima: Controle        # em porcentagem
    parte_perto: Controle         # em porcentagem
    antecipacao: float          # de 0 a 1: a peça recebe os pontos que o olho pediria a esta fração da distância
    pontos_por_envio: int
    degraus_da_reducao: tuple[float, ...]   # as partes da redução das peças com efeito, crescentes, a última 1


@dataclass(frozen=True)
class CorPeloMaterial:
    """A cor da peça sem o atributo de cor (`teto.cor_do_material`)."""
    fonte: str                                   # "viewport_display" ou "cor_base"
    cor_sem_material: tuple[float, float, float]  # linear: a peça sem material


MINIATURAS = ("NONE", "SCREENSHOT")   # as do File Preview Type que não avaliam a cena pela câmera
FONTES_DA_COR = ("viewport_display", "cor_base")


@dataclass(frozen=True)
class EfeitoAvaliado:
    repouso_s: float            # segundos sem o Blender refazer a geometria da peça com efeito para o resultado ir à placa


@dataclass(frozen=True)
class Placa:
    nome_do_grupo: str
    atributo_da_cor: str
    tipo_da_peca_nativa: str    # o tipo do objeto da peça em nuvem de pontos nativa
    atributo_do_raio: str       # o atributo de ponto da peça nativa com o raio do ponto, em metros
    geradores: teto.Geradores   # o que faz de um objeto do artista um que gera pontos
    cor_pelo_material: CorPeloMaterial
    teto_de_pontos: Controle    # em milhões de pontos; o valor em uso é o do painel (`desenho_na_placa.teto_em_pontos`)
    # A miniatura do arquivo (Preferences > Save & Load > File Preview Type) durante o salvamento com peças reduzidas: o save_pre
    # tira a redução, e a miniatura da câmera avaliaria a cena inteira (no corte do Sertão de 04/12/2026, de 2,9 a 6,6 GB).
    miniatura_ao_salvar: str
    liberacao: teto.Liberacao    # os avisos da liberação dos objetos só vinculados que geram pontos
    ao_desligar: teto.AoDesligar  # a confirmação ao desligar o Modo leve pelo botão
    entrada_do_tamanho: str
    entrada_dos_pontos: str
    nome_do_botao: str
    descricao_do_botao: str
    escala_do_ponto: Controle
    nome_da_luz: str
    titulo_da_densidade: str
    descricao_da_luz: str
    pela_distancia: PelaDistancia
    memoria_maxima_mb: int                # a do sistema em que o Blender roda
    intervalo_da_carga_s: float
    espera_pelo_preparo_s: float
    intervalo_ao_desligar_s: float
    ponto_minimo_px: float
    ponto_maximo_px: float
    luzes_maximas: int
    planos_maximos: int
    ubos_em_anel: int
    luz_de_partida: LuzDePartida
    divisor_da_luz_de_ponto: float
    semente: int
    contorno: Contorno
    selo: Selo
    painel: Painel
    efeito_avaliado: EfeitoAvaliado
    motivos: dict[str, str]


def _controle(t: dict) -> Controle:
    c = Controle(str(t["nome"]), str(t["descricao"]), float(t["partida"]), float(t["minimo"]), float(t["maximo"]),
                 float(t.get("passo", 0)))
    if not c.minimo <= c.partida <= c.maximo:
        raise ValueError(f"modo_leve.placa: precisa de mínimo <= partida <= máximo; veio {c}")
    return c


def _vetor(valor: object, tamanho: int) -> tuple[float, ...]:
    v = tuple(float(x) for x in valor)  # type: ignore[attr-defined]
    if len(v) != tamanho:
        raise ValueError(f"modo_leve.placa: esperava {tamanho} números; veio {valor}")
    return v


def placa(arquivo: Path = dados.ARQUIVO, sistema: str | None = None) -> Placa:
    sistema = sys.platform if sistema is None else sistema
    m = json.loads(arquivo.read_text(encoding="utf-8"))["modo_leve"]
    p = m["placa"]
    memoria = p["memoria_maxima_mb"]
    s, e = p["selo"], p["painel"]
    luz = p["luz_de_partida"]
    d = p["pela_distancia"]
    resultado = Placa(
        str(p["nome_do_grupo"]), str(p["atributo_da_cor"]), str(p["tipo_da_peca_nativa"]), str(p["atributo_do_raio"]),
        teto.Geradores(tuple(str(t) for t in p["geradores"]["tipos_de_objeto"]),
                       tuple(str(n) for n in p["geradores"]["nos_que_geram_pontos"])),
        CorPeloMaterial(str(p["cor_pelo_material"]["fonte"]), _vetor(p["cor_pelo_material"]["cor_sem_material"], 3)),  # type: ignore[arg-type]
        _controle(p["teto_de_pontos"]),
        str(p["miniatura_ao_salvar"]),
        teto.Liberacao(**{k: (int(v) if k in ("nomes_no_aviso", "largura_do_aviso") else str(v)) for k, v in p["liberacao"].items()}),
        teto.AoDesligar(**{k: (int(v) if k == "largura_px" else str(v)) for k, v in p["ao_desligar"].items()}),
        str(p["entrada_do_tamanho"]), str(p["entrada_dos_pontos"]), str(p["botao"]["nome"]),
        str(p["botao"]["descricao"]), _controle(p["escala_do_ponto"]), str(p["com_luz"]["nome"]), str(p["titulo_da_densidade"]),
        str(p["com_luz"]["descricao"]), PelaDistancia(_controle(d["cheia_ate_m"]), _controle(d["parte_minima"]), _controle(d["parte_perto"]), float(d["antecipacao"]),
                      int(d["pontos_por_envio"]), tuple(float(x) for x in d["degraus_da_reducao"])), int(memoria.get(sistema, memoria["padrao"])),
        float(p["intervalo_da_carga_s"]), float(p["espera_pelo_preparo_s"]), float(p["intervalo_ao_desligar_s"]), float(p["ponto_minimo_px"]), float(p["ponto_maximo_px"]), int(p["luzes_maximas"]),
        int(p["planos_maximos"]), int(p["ubos_em_anel"]),
        LuzDePartida(_vetor(luz["direcao"], 3), _vetor(luz["cor"], 3), float(luz["forca"]), _vetor(luz["ambiente"], 3)),  # type: ignore[arg-type]
        float(p["divisor_da_luz_de_ponto"]), int(m["semente"]),
        Contorno(_vetor(p["contorno"]["cor"], 4), float(p["contorno"]["escala_do_ponto"]),
                 int(p["contorno"]["raio_px"]), int(p["contorno"]["vao_px"])),  # type: ignore[arg-type]
        Selo(str(s["texto"]), str(s["texto_carregando"]), str(s["texto_desligando"]), int(s["altura_da_barra_px"]),
             _vetor(s["cor_da_barra"], 4), int(s["tamanho_px"]), int(s["margem_px"]), int(s["preenchimento_px"]),
             _vetor(s["cor_do_texto"], 4), _vetor(s["cor_do_fundo"], 4)),  # type: ignore[arg-type]
        Painel(str(e["aviso_do_modo"]), str(e["aviso_da_luz"]), int(e["linhas_maximas"]), int(e["largura_do_texto"]), str(e["carregando"]),
               str(e["desligando"]), str(e["contagem_placa"]), str(e["contagem_gn"]), str(e["contagem_reduzidas"]), str(e["contagem_ocultas"]),
               str(e["erro_da_carga"]), str(e["teto"]), str(e["teto_apertando"])),
        EfeitoAvaliado(float(p["efeito_avaliado"]["repouso_s"])),
        {str(k): str(v) for k, v in p["motivos"].items()})
    if resultado.luzes_maximas < 1 or resultado.planos_maximos < 1 or resultado.ubos_em_anel < 1:
        raise ValueError("modo_leve.placa: luzes_maximas, planos_maximos e ubos_em_anel precisam ser pelo menos 1")
    if resultado.contorno.escala_do_ponto <= 1:
        raise ValueError("modo_leve.placa.contorno: a escala do ponto precisa passar de 1, ou o contorno não aparece")
    if resultado.contorno.raio_px < 1 or resultado.contorno.vao_px < 1:
        raise ValueError("modo_leve.placa.contorno: raio_px e vao_px precisam ser pelo menos 1")
    pd = resultado.pela_distancia
    if not 0 < pd.antecipacao <= 1 or pd.pontos_por_envio < 1 or pd.cheia_ate_m.minimo <= 0 \
            or not all(0 < c.minimo <= c.maximo <= 100 for c in (pd.parte_minima, pd.parte_perto)):
        raise ValueError("modo_leve.placa.pela_distancia: antecipação entre 0 e 1, pelo menos um ponto por envio, distância positiva "
                         "e partes de longe e de perto entre 0 e 100%")
    degraus = pd.degraus_da_reducao
    if not degraus or degraus[-1] != 1 or degraus[0] <= 0 or any(a >= b for a, b in pairwise(degraus)):
        raise ValueError(f"modo_leve.placa.pela_distancia.degraus_da_reducao: partes crescentes, acima de 0, a última 1; veio {degraus}")
    if resultado.cor_pelo_material.fonte not in FONTES_DA_COR:
        raise ValueError(f"modo_leve.placa.cor_pelo_material.fonte: uma de {FONTES_DA_COR}; veio {resultado.cor_pelo_material.fonte!r}")
    if not resultado.geradores.tipos_de_objeto or not resultado.geradores.nos_que_geram_pontos:
        raise ValueError("modo_leve.placa.geradores: precisa de pelo menos um tipo de objeto e um nó")
    if resultado.liberacao.nomes_no_aviso < 1:
        raise ValueError("modo_leve.placa.liberacao.nomes_no_aviso: precisa ser pelo menos 1")
    if resultado.miniatura_ao_salvar not in MINIATURAS:
        raise ValueError(f"modo_leve.placa.miniatura_ao_salvar: use um de {MINIATURAS}")
    if resultado.teto_de_pontos.minimo <= 0:
        raise ValueError("modo_leve.placa.teto_de_pontos: o mínimo precisa ser positivo")
    if resultado.efeito_avaliado.repouso_s <= 0:
        raise ValueError("modo_leve.placa.efeito_avaliado: o repouso precisa ser positivo, ou a peça seria lida a cada quadro")
    if not 0 < resultado.ponto_minimo_px <= resultado.ponto_maximo_px:
        raise ValueError("modo_leve.placa: o ponto mínimo na tela precisa ser positivo e não passar do máximo")
    return resultado
