import pytest

from agente_telegram.dominio.reintentos import espera_backoff
from agente_telegram.dominio.tipos import PoliticaReintentos, Segundos


def _politica(base: float, maximo: float) -> PoliticaReintentos:
    return PoliticaReintentos(reintentos=5, base=Segundos(base), maximo=Segundos(maximo))


def test_espera_backoff_crece_al_doble():
    politica = _politica(base=1, maximo=16)

    esperas = [espera_backoff(intento, politica) for intento in range(6)]

    assert esperas == [1, 2, 4, 8, 16, 16]


def test_espera_backoff_respeta_el_maximo_con_base_grande():
    politica = _politica(base=10, maximo=15)

    esperas = [espera_backoff(intento, politica) for intento in range(2)]

    assert esperas == [10, 15]


def test_espera_backoff_no_desborda_con_intentos_enormes():
    assert espera_backoff(10_000, _politica(base=1, maximo=16)) == 16


def test_espera_backoff_rechaza_intento_negativo():
    with pytest.raises(ValueError):
        espera_backoff(-1, _politica(base=1, maximo=16))
