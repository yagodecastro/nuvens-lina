"""Lê dados.json, ao lado deste arquivo. Não depende do Blender, para os scripts do nuvens-blender lerem o mesmo arquivo."""
import json
import os
from dataclasses import dataclass
from pathlib import Path

ARQUIVO = Path(__file__).resolve().parent / "dados.json"


@dataclass(frozen=True)
class Reducao:
    """Os nomes da redução das peças com efeito no Modo leve (reducao.py)."""
    nome_do_modificador: str
    nome_do_grupo: str                # com {atributos}
    propriedade_do_grupo: str         # no grupo de nós, com os atributos de ponto que ele leva
    entrada_da_parte: str             # a entrada do grupo com a parte dos pontos, de 0 a 1
    entrada_do_material: str          # a entrada do grupo com o material da peça, que os pontos novos levam
    atributo_do_id: str               # o número de cada ponto na peça inteira


@dataclass(frozen=True)
class RestosDaCopia:
    """As marcas da cópia reduzida da 1.17 e da 1.18, que um salvamento automático dessas versões pode ter gravado."""
    propriedade_da_copia: str         # no objeto da cópia e na coleção dela
    propriedade_da_amostra: str       # nos dados reduzidos


@dataclass(frozen=True)
class ModoLeve:
    propriedade_da_cena: str          # até a 1.16, a fração na janela; o complemento só a apaga, o nuvens-blender ainda a lê
    nome_do_no: str
    semente: int
    propriedades_da_cena: dict[str, str]   # as do foco, que a 1.13 gravava; o complemento só as apaga das cenas
    sem_limite_m: float
    raio_da_selecao_px: int           # o quadrado lido em volta do mouse na seleção por clique do Modo leve
    reducao: Reducao
    restos_da_copia: RestosDaCopia


@dataclass(frozen=True)
class VersaoLeve:
    """As peças leves (pecas_leves.py): o fim do nome do arquivo, os textos da lista do painel e do Outliner e, para o
    versao_leve.py do nuvens-blender, a parte dos pontos que ficam e a semente do sorteio."""
    sufixo: str
    fracao_dos_pontos: float
    semente: int
    titulo_da_lista: str
    ver_completa: str
    ver_leve: str
    sem_pecas: str

    def leve_de(self, caminho: str) -> str | None:
        """O caminho da versão leve de uma peça, ou None se `caminho` já é a leve ou não é um .blend."""
        raiz, extensao = os.path.splitext(caminho)
        if extensao != ".blend" or raiz.endswith(self.sufixo):
            return None
        return raiz + self.sufixo + extensao

    def completa_de(self, caminho: str) -> str | None:
        """O caminho da peça completa de uma versão leve, ou None se `caminho` não é uma versão leve."""
        raiz, extensao = os.path.splitext(caminho)
        if extensao != ".blend" or not raiz.endswith(self.sufixo):
            return None
        return raiz[:-len(self.sufixo)] + extensao


@dataclass(frozen=True)
class GeradasNoComplemento:
    """As versões leves que o próprio complemento grava (leves_locais.py), para as peças sem a versão leve na biblioteca."""
    pasta: str                                   # dentro da pasta de usuário do complemento
    intervalo_s: float                           # entre uma conferência da fila e a seguinte
    nice_fora_do_windows: int
    classes_do_processo_no_windows: tuple[str, ...]   # nomes de constantes do módulo subprocess
    texto_gerando: str                           # com {peca} e {fila}


def _tabela(arquivo: Path) -> dict[str, dict[str, object]]:
    return json.loads(arquivo.read_text(encoding="utf-8"))


def complemento_da_sala(arquivo: Path = ARQUIVO) -> str:
    """O id do complemento Sala imersiva, cujo visor também desenha as peças do Modo leve (no_visor.py)."""
    return str(_tabela(arquivo)["complemento_da_sala"])


def modo_leve(arquivo: Path = ARQUIVO) -> ModoLeve:
    m = _tabela(arquivo)["modo_leve"]
    propriedades = {str(k): str(v) for k, v in m["propriedades_da_cena"].items()}
    faltam = {"foco", "raio_do_foco_m", "fim_da_transicao_m", "fracao_fora_do_foco"} - set(propriedades)
    if faltam:
        raise ValueError(f"modo_leve.propriedades_da_cena: faltam {sorted(faltam)}")
    leve = ModoLeve(str(m["propriedade_da_cena"]), str(m["nome_do_no"]), int(m["semente"]), propriedades, float(m["sem_limite_m"]),
                    int(m["raio_da_selecao_px"]), Reducao(**{k: str(v) for k, v in m["reducao"].items()}),
                    RestosDaCopia(**{k: str(v) for k, v in m["restos_da_copia_reduzida"].items()}))
    if "{atributos}" not in leve.reducao.nome_do_grupo:
        raise ValueError("modo_leve.reducao.nome_do_grupo: precisa de {atributos}")
    if leve.raio_da_selecao_px < 0:
        raise ValueError("modo_leve.raio_da_selecao_px: não pode ser negativo")
    return leve


@dataclass(frozen=True)
class VersaoVazia:
    """The empty version of a piece (pecas_vazias.py, gerar_vazia.py): `<piece><sufixo>.blend` next to the full one."""
    sufixo: str
    propriedade_dos_pontos: str    # on each empty point cloud: how many points the full one has
    contagem: str                  # with {quantas}
    aviso_no_render: str           # with {quantas}

    def vazia_de(self, caminho: str) -> str | None:
        """The path of the empty version of a piece, written the same way (relative stays relative), or None if `caminho`
        is already an empty version or not a .blend."""
        raiz, extensao = os.path.splitext(caminho)
        if extensao.lower() != ".blend" or raiz.endswith(self.sufixo):
            return None
        return raiz + self.sufixo + extensao

    def completa_de(self, caminho: str) -> str | None:
        """The path of the full piece of an empty version, or None if `caminho` is not an empty version."""
        raiz, extensao = os.path.splitext(caminho)
        if extensao.lower() != ".blend" or not raiz.endswith(self.sufixo):
            return None
        return raiz[:-len(self.sufixo)] + extensao


def versao_vazia(arquivo: Path = ARQUIVO) -> VersaoVazia:
    v = _tabela(arquivo)["modo_leve"]["versao_vazia"]
    vazia = VersaoVazia(str(v["sufixo"]), str(v["propriedade_dos_pontos"]), str(v["contagem"]), str(v["aviso_no_render"]))
    if not vazia.sufixo:
        raise ValueError("modo_leve.versao_vazia.sufixo: não pode ser vazio")
    if vazia.sufixo == versao_leve(arquivo).sufixo:
        raise ValueError("modo_leve.versao_vazia.sufixo: tem de ser outro que o da versão leve")
    return vazia


def versao_leve(arquivo: Path = ARQUIVO) -> VersaoLeve:
    v = _tabela(arquivo)["modo_leve"]["versao_leve"]
    leve = VersaoLeve(str(v["sufixo"]), float(v["fracao_dos_pontos"]), int(v["semente"]), str(v["titulo_da_lista"]),
                      str(v["ver_completa"]), str(v["ver_leve"]), str(v["sem_pecas"]))
    if not leve.sufixo:
        raise ValueError("modo_leve.versao_leve.sufixo: não pode ser vazio")
    if not 0 < leve.fracao_dos_pontos < 1:
        raise ValueError(f"modo_leve.versao_leve.fracao_dos_pontos vai de 0 a 1, exclusivos; veio {leve.fracao_dos_pontos}")
    return leve


@dataclass(frozen=True)
class Arquivo:
    arquivo: str
    colecao: str


@dataclass(frozen=True)
class MalhaDeColecao:
    lugar: str      # a pasta da biblioteca (`biblioteca/<lugar>/`) de que a cena tem de ter peça para a troca valer
    arquivo: str    # relativo à pasta das malhas
    colecao: str


@dataclass(frozen=True)
class MalhaGerada:
    grupo: str              # o nome do Geometry Nodes e do modificador
    pasta: str              # dentro da pasta de usuário do complemento, onde as malhas geradas ficam guardadas
    malha: str              # o nome da malha dentro de cada arquivo guardado
    divisoes: float         # o voxel é a diagonal da peça dividida por isto, entre o mínimo e o máximo
    voxel_min_m: float
    voxel_max_m: float
    raio_por_voxel: float
    amostra: int            # quantos pontos, no máximo, entram na cor média
    cor_sem_cor: tuple[float, float, float, float]


@dataclass(frozen=True)
class Malhas:
    """As malhas do projeto que o Modo leve mostra no lugar das nuvens (malhas_leves.py)."""
    pasta: str                                   # relativa à pasta da biblioteca da peça
    nome_do_controle: str
    descricao: str
    colecao_do_complemento: str
    propriedade_do_objeto: str
    nome_do_objeto: str                          # com {chave}
    contagem: str                                # com {quantas}
    sem_arquivo: str                             # com {chave} e {arquivo}
    pecas: dict[str, str]                        # nome do objeto da peça -> chave da malha
    arquivos: dict[str, Arquivo]                 # chave da malha -> o .blend e a coleção
    colecoes: dict[str, MalhaDeColecao]          # nome da coleção da cena -> a malha que entra no lugar dela inteira
    gerada: MalhaGerada                          # a malha leve feita dos pontos, para a peça sem malha no disco

    def chave_da_peca(self, nome_do_objeto: str) -> str | None:
        """A malha do objeto de peça (com ou sem o ` [biblioteca]` que o Blender põe nos vinculados), ou None."""
        return self.pecas.get(nome_do_objeto.split(" [")[0])

    def caminho(self, pasta_da_biblioteca: str, chave: str) -> str:
        """O `.blend` da malha `chave`, a partir da pasta da biblioteca da peça."""
        return os.path.normpath(os.path.join(pasta_da_biblioteca, self.pasta, self.arquivos[chave].arquivo))


def malhas(arquivo: Path = ARQUIVO) -> Malhas:
    m = _tabela(arquivo)["modo_leve"]["malhas"]
    arquivos = {str(k): Arquivo(str(v["arquivo"]), str(v["colecao"])) for k, v in m["arquivos"].items()}
    pecas = {str(k): str(v) for k, v in m["pecas"].items()}
    sem_malha = sorted(set(pecas.values()) - set(arquivos))
    if sem_malha:
        raise ValueError(f"modo_leve.malhas.pecas: sem arquivo em `arquivos`: {sem_malha}")
    colecoes = {str(k): MalhaDeColecao(str(v["lugar"]), str(v["arquivo"]), str(v["colecao"])) for k, v in m["colecoes"].items()}
    return Malhas(str(m["pasta"]), str(m["nome_do_controle"]), str(m["descricao"]), str(m["colecao_do_complemento"]),
                  str(m["propriedade_do_objeto"]), str(m["nome_do_objeto"]), str(m["contagem"]), str(m["sem_arquivo"]), pecas, arquivos,
                  colecoes, _gerada(m["gerada"]))


def _gerada(g: dict) -> MalhaGerada:  # type: ignore[type-arg]
    return MalhaGerada(str(g["grupo"]), str(g["pasta"]), str(g["malha"]), float(g["divisoes"]), float(g["voxel_min_m"]), float(g["voxel_max_m"]),
                       float(g["raio_por_voxel"]), int(g["amostra"]), tuple(float(x) for x in g["cor_sem_cor"]))  # type: ignore[arg-type]


def geradas_no_complemento(arquivo: Path = ARQUIVO) -> GeradasNoComplemento:
    g = _tabela(arquivo)["modo_leve"]["versao_leve"]["geradas_no_complemento"]
    geradas = GeradasNoComplemento(str(g["pasta"]), float(g["intervalo_s"]), int(g["nice_fora_do_windows"]),
                                   tuple(str(c) for c in g["classes_do_processo_no_windows"]), str(g["texto_gerando"]))
    if not geradas.pasta:
        raise ValueError("modo_leve.versao_leve.geradas_no_complemento.pasta: não pode ser vazia")
    if geradas.intervalo_s <= 0:
        raise ValueError(f"modo_leve.versao_leve.geradas_no_complemento.intervalo_s precisa ser positivo; veio {geradas.intervalo_s}")
    return geradas
