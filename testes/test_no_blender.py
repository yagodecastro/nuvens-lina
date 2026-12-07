"""Os testes que precisam do Blender: rodam `testes/no_blender/*.py` num Blender sem janela, o da variável BLENDER. Sem ela,
ficam de fora (pulados, com o motivo no relatório do pytest)."""
import os
import subprocess
from pathlib import Path

import pytest

RAIZ = Path(__file__).resolve().parent.parent
BLENDER = os.environ.get("BLENDER")


SEM_BLENDER = "defina BLENDER com o executável do Blender 5.2 para rodar no Blender"


def _rodar(script: str) -> str:
    assert BLENDER is not None
    rodada = subprocess.run([BLENDER, "--background", "--factory-startup", "--python-exit-code", "1", "--python",
                             str(RAIZ / "testes" / "no_blender" / script), "--", str(RAIZ)],
                            capture_output=True, text=True, timeout=600, check=False)
    assert rodada.returncode == 0, rodada.stdout[-3000:] + rodada.stderr[-3000:]
    return rodada.stdout


@pytest.mark.skipif(BLENDER is None, reason=SEM_BLENDER)
def test_objetos_que_geram_pontos_reducao_da_malha_e_cor_pelo_material() -> None:
    assert "PECAS_QUE_GERAM: tudo confere" in _rodar("pecas_que_geram.py")


@pytest.mark.skipif(BLENDER is None, reason=SEM_BLENDER)
def test_liberacao_do_vinculado_que_gera_pontos_aviso_e_desligar_sem_janela() -> None:
    saida = _rodar("liberar_e_desligar.py")
    assert "LIBERAR_E_DESLIGAR: tudo confere" in saida
    assert "WARNING" in saida or "foram liberados" in saida   # o aviso chega ao relatório do Blender


@pytest.mark.skipif(BLENDER is None, reason=SEM_BLENDER)
def test_malha_do_projeto_no_lugar_da_nuvem_entra_sai_e_nao_fica_no_arquivo() -> None:
    assert "MALHAS_NO_LUGAR: tudo confere" in _rodar("malhas_no_lugar.py")


@pytest.mark.skipif(BLENDER is None, reason=SEM_BLENDER)
def test_versao_vazia_abre_sem_a_completa_e_o_render_nesta_janela_tem_os_pontos() -> None:
    assert "PECAS_VAZIAS: tudo confere" in _rodar("pecas_vazias.py")
