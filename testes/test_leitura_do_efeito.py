import importlib.util
from pathlib import Path

_spec = importlib.util.spec_from_file_location("leitura_do_efeito", Path(__file__).parent.parent / "leitura_do_efeito.py")
assert _spec is not None and _spec.loader is not None
leitura_do_efeito = importlib.util.module_from_spec(_spec)
_spec.loader.exec_module(leitura_do_efeito)

REPOUSO_S = 0.5


def test_peca_nunca_lida_nao_esta_em_dia_e_pode_ser_lida_na_hora() -> None:
    leitura = leitura_do_efeito.Leitura()
    assert not leitura.em_dia()
    assert leitura.parada(agora=0.0, repouso_s=REPOUSO_S)


def test_a_leitura_vale_ate_o_blender_refazer_a_geometria() -> None:
    leitura = leitura_do_efeito.Leitura()
    leitura.refeita(agora=10.0)
    leitura.marcar_lida()
    assert leitura.em_dia()
    leitura.refeita(agora=11.0)   # um efeito mudou depois da leitura
    assert not leitura.em_dia()


def test_so_ha_nova_leitura_depois_do_repouso_sem_geometria_refeita() -> None:
    leitura = leitura_do_efeito.Leitura()
    leitura.refeita(agora=10.0)
    assert not leitura.parada(agora=10.0 + REPOUSO_S - 0.01, repouso_s=REPOUSO_S)
    assert leitura.parada(agora=10.0 + REPOUSO_S, repouso_s=REPOUSO_S)
    leitura.refeita(agora=10.4)   # o artista segue arrastando o valor: a espera recomeça
    assert not leitura.parada(agora=10.4 + REPOUSO_S - 0.01, repouso_s=REPOUSO_S)


def test_esquecer_a_leitura_a_deixa_fora_de_dia_mesmo_sem_geometria_refeita() -> None:
    leitura = leitura_do_efeito.Leitura()
    leitura.marcar_lida()
    leitura.esquecer()
    assert not leitura.em_dia()
