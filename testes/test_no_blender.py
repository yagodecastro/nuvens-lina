"""Os testes que precisam do Blender: rodam `testes/no_blender/*.py` num Blender sem janela, o da variável BLENDER. Sem ela,
ficam de fora (pulados, com o motivo no relatório do pytest)."""
import os
import subprocess
from pathlib import Path

import pytest

RAIZ = Path(__file__).resolve().parent.parent
BLENDER = os.environ.get("BLENDER")


@pytest.mark.skipif(BLENDER is None, reason="defina BLENDER com o executável do Blender 5.2 para rodar no Blender")
def test_objetos_que_geram_pontos_reducao_da_malha_e_cor_pelo_material() -> None:
    assert BLENDER is not None
    rodada = subprocess.run([BLENDER, "--background", "--factory-startup", "--python-exit-code", "1", "--python",
                             str(RAIZ / "testes" / "no_blender" / "pecas_que_geram.py"), "--", str(RAIZ)],
                            capture_output=True, text=True, timeout=600, check=False)
    assert rodada.returncode == 0, rodada.stdout[-3000:] + rodada.stderr[-3000:]
    assert "PECAS_QUE_GERAM: tudo confere" in rodada.stdout
