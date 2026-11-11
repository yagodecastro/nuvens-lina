"""Níveis dos pontos de uma peça, para o Modo leve desenhar mais pontos perto e menos longe sem ler a peça inteira.

A peça é regravada uma vez (`niveis.py`, na raiz do repositório) com os vértices e a cor `Col` numa ordem nova, sem tirar nem
acrescentar ponto: primeiro uma amostra da peça inteira (o nó 0, nível 0), depois as amostras de cada oitavo da caixa dela
(nível 1), e assim por diante, como no Potree. Cada nó guarda uma amostra dos pontos que caem na caixa dele; os filhos guardam
o resto. Dentro de cada nó os pontos ficam embaralhados, então os primeiros N de um nó são uma amostra espalhada dele.

A tabela dos nós fica na própria malha, na propriedade `PROPRIEDADE` (um dicionário de listas, que o Blender grava como
propriedade de ID). Sem bpy, para os testes rodarem fora do Blender.

Contrato entre as frentes do Modo leve: as assinaturas e o formato abaixo são fixos; o corpo das funções é da frente dos
níveis. O tipo da posição compacta (16 bits por eixo, relativa à caixa do nó) só fecha depois do teste de 16 bits no Metal.
"""
from dataclasses import dataclass

import numpy as np

PROPRIEDADE = "nuvens_niveis"
VERSAO_DO_FORMATO = 1
CHAVES = ("versao", "inicio", "contagem", "nivel", "pai", "minimo", "maximo")


@dataclass(frozen=True)
class RegrasDosNiveis:
    """Vêm do dados.json (`modo_leve.niveis`)."""
    pontos_por_no: int          # amostra que cada nó guarda; o nó com menos pontos que isso não se divide
    nivel_maximo: int
    semente: int                # do embaralhamento dentro de cada nó; a mesma peça sai sempre na mesma ordem


@dataclass(frozen=True)
class Tabela:
    """Um nó por linha, em ordem: o nó i ocupa os pontos inicio[i] até inicio[i] + contagem[i] - 1 da peça regravada.
    Os nós de um nível vêm todos antes dos do nível seguinte, e o pai vem antes dos filhos."""
    inicio: np.ndarray      # int64 (n,)
    contagem: np.ndarray    # int64 (n,)
    nivel: np.ndarray       # int32 (n,)
    pai: np.ndarray         # int32 (n,); -1 no nó 0
    minimo: np.ndarray      # float32 (n, 3), caixa do nó nas coordenadas da malha
    maximo: np.ndarray      # float32 (n, 3)

    def para_propriedade(self) -> dict[str, int | list[int] | list[float]]:
        """O dicionário gravado em `PROPRIEDADE` (caixas achatadas em listas de 3n números)."""
        raise NotImplementedError

    @staticmethod
    def de_propriedade(valor: dict) -> "Tabela":
        """Lê o que `para_propriedade` gravou. Erro se faltar chave ou a versão não for `VERSAO_DO_FORMATO`."""
        raise NotImplementedError


@dataclass(frozen=True)
class Niveis:
    ordem: np.ndarray       # int64 (N,): o ponto k da peça regravada é o ponto ordem[k] da peça original
    tabela: Tabela


def montar(pontos: np.ndarray, regras: RegrasDosNiveis) -> Niveis:
    """Os níveis de uma peça a partir das posições (float32 (N, 3), coordenadas da malha). `ordem` é uma permutação de
    0..N-1: nenhum ponto some nem se repete."""
    raise NotImplementedError


def compactar(pontos: np.ndarray, minimo: np.ndarray, maximo: np.ndarray) -> np.ndarray:
    """Posições de um nó em 16 bits por eixo, relativas à caixa dele: uint16 (n, 3), 0 no mínimo e 65535 no máximo."""
    raise NotImplementedError


def descompactar(compactos: np.ndarray, minimo: np.ndarray, maximo: np.ndarray) -> np.ndarray:
    """O inverso de `compactar`, em float32 (n, 3); o erro fica abaixo de um passo de 16 bits da caixa."""
    raise NotImplementedError
