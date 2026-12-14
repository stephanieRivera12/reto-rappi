import dataclasses
import math

import pytest

from contrato_modulo2.tipos import Estimacion, EstimacionInvalida, NivelPago, Tramo


def test_estimacion_valida_se_crea():
    e = Estimacion(valor=0.61, ic_inferior=0.25, ic_superior=0.96, n=126, dias=5)
    assert e.valor == 0.61 and e.dias == 5


@pytest.mark.parametrize("valor", [math.nan, math.inf, -math.inf])
def test_estimacion_rechaza_valor_no_finito(valor):
    with pytest.raises(EstimacionInvalida, match="valor"):
        Estimacion(valor=valor, ic_inferior=None, ic_superior=None, n=3, dias=1)


def test_estimacion_rechaza_ic_a_medias():
    with pytest.raises(EstimacionInvalida, match="IC"):
        Estimacion(valor=1.0, ic_inferior=0.5, ic_superior=None, n=10, dias=5)


def test_estimacion_rechaza_ic_invertido():
    with pytest.raises(EstimacionInvalida, match="IC"):
        Estimacion(valor=1.0, ic_inferior=2.0, ic_superior=0.5, n=10, dias=5)


def test_estimacion_sin_ic_es_valida_con_pocos_dias():
    assert Estimacion(valor=1.0, ic_inferior=None, ic_superior=None, n=52, dias=2).ic_inferior is None


@pytest.mark.parametrize("n,dias", [(-1, 0), (3, -1), (2, 3)])
def test_estimacion_rechaza_conteos_imposibles(n, dias):
    with pytest.raises(EstimacionInvalida):
        Estimacion(valor=1.0, ic_inferior=None, ic_superior=None, n=n, dias=dias)


def test_estimacion_es_inmutable():
    e = Estimacion(valor=1.0, ic_inferior=None, ic_superior=None, n=1, dias=1)
    with pytest.raises(dataclasses.FrozenInstanceError):
        e.valor = 2.0


def test_enums_usan_valores_del_json():
    assert [t.value for t in Tramo] == ["seco", "ligera", "moderada", "fuerte"]
    assert [n.value for n in NivelPago] == ["normal", "recargo", "alto"]
