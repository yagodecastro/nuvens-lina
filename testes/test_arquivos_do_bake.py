import importlib.util
from pathlib import Path

_spec = importlib.util.spec_from_file_location("arquivos_do_bake", Path(__file__).parent.parent / "arquivos_do_bake.py")
assert _spec is not None and _spec.loader is not None
arquivos_do_bake = importlib.util.module_from_spec(_spec)
_spec.loader.exec_module(arquivos_do_bake)
Nivel = arquivos_do_bake.Nivel


def test_nivel_sem_meta_ou_com_meta_vazia_falta(tmp_path: Path) -> None:
    gravado, vazio, ausente = Nivel("Nível leve", 11), Nivel("Nível inteiro", 22), Nivel("Outro", 33)
    (tmp_path / "11" / "meta").mkdir(parents=True)
    (tmp_path / "11" / "meta" / "00001_00000.json").write_text("{}")
    (tmp_path / "22" / "meta").mkdir(parents=True)

    assert arquivos_do_bake.niveis_sem_arquivo(tmp_path, [gravado, vazio, ausente]) == [vazio, ausente]


def test_pasta_inexistente_falta_tudo(tmp_path: Path) -> None:
    niveis = [Nivel("Nível leve", 1)]
    assert arquivos_do_bake.niveis_sem_arquivo(tmp_path / "nao-existe", niveis) == niveis
