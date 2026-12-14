"""Pruebas de la proyección de ratio y del pago recomendado."""

from dataclasses import dataclass
from datetime import datetime, timedelta

import pytest

from motor_alertas.dominio.proyeccion import (
    ContextoPago,
    EntradaProyeccion,
    hora_objetivo,
    horas_del_horizonte,
    mm_para_ratio,
    pago_recomendado,
    proyectar,
    ratio_objetivo,
    redondear_mxn,
)
from motor_alertas.dominio.tipos import (
    MmPorHora,
    Mxn,
    NivelRiesgo,
    NombreZona,
    OrigenPronostico,
    Percentil,
    Politica,
    Pronostico,
    Ratio,
)

DIA = datetime(2024, 3, 4)
UNA_HORA = timedelta(hours=1)
PASO_DE_PRUEBA_MXN = Mxn(5.0)
MINUTOS_DE_PRUEBA = 30
TABLA_DE_PAGOS = [
    (1.8, 61),
    (1.9, 63),
    (2.0, 65),
    (2.2, 69),
    (2.5, 75),
    (3.0, 84),
    (3.5, 93),
    (3.73, 97),
    (5.0, 97),
]
UMBRALES_ALTO = [
    ("Santiago", 13, 0.37),
    ("Santiago", 20, 0.79),
    ("Santiago", 17, 4.53),
    ("Centro", 20, 2.95),
    ("Centro", 17, 18.74),
    ("Santa Catarina", 13, 0.0),
]


def _politica(horizonte_h: int = 1) -> Politica:
    return Politica(
        percentil=Percentil.P80,
        horizonte_h=horizonte_h,
        paso_subida_mxn=PASO_DE_PRUEBA_MXN,
        minutos_para_actuar=MINUTOS_DE_PRUEBA,
    )


@dataclass(frozen=True)
class _Lluvia:
    """Lluvia pronosticada de una zona desde la hora objetivo, una cifra por hora."""

    zona: str
    hora_h: int
    mm_por_hora: tuple[float, ...]


def _entrada(referencia, lluvia: _Lluvia, horizonte_h: int = 1) -> EntradaProyeccion:
    objetivo = DIA.replace(hour=lluvia.hora_h)
    por_hora = {objetivo + i * UNA_HORA: MmPorHora(mm) for i, mm in enumerate(lluvia.mm_por_hora)}
    pronostico = Pronostico(
        origen=OrigenPronostico.VIVO, lluvias={NombreZona(lluvia.zona): por_hora}
    )
    return EntradaProyeccion(
        referencia=referencia,
        politica=_politica(horizonte_h),
        pronostico=pronostico,
        objetivo=objetivo,
    )


def test_ratio_objetivo_p80(referencia_real):
    assert round(ratio_objetivo(referencia_real.parametros, Percentil.P80), 2) == 1.51


@pytest.mark.parametrize(("ratio", "esperado"), TABLA_DE_PAGOS)
def test_tabla_de_pagos(referencia_real, ratio, esperado):
    p = referencia_real.parametros
    contexto = ContextoPago(p, ratio_objetivo(p, Percentil.P80))
    assert pago_recomendado(Ratio(ratio), contexto) == esperado


def test_ejemplo_del_caso(referencia_real):
    p = referencia_real.parametros
    contexto = ContextoPago(p, ratio_objetivo(p, Percentil.P80))
    assert redondear_mxn(p.pago_normal_mxn) == 55
    assert pago_recomendado(Ratio(1.9), contexto) == 63


@pytest.mark.parametrize(("nombre", "hora", "esperado"), UMBRALES_ALTO)
def test_mm_para_alto(referencia_real, nombre, hora, esperado):
    zona = referencia_real.zona(NombreZona(nombre))
    umbral = referencia_real.parametros.corte_saturacion
    assert round(mm_para_ratio(zona, DIA.replace(hour=hora), umbral), 2) == esperado


def test_nivel(referencia_real):
    alto = proyectar(
        referencia_real.zona(NombreZona("Santiago")),
        _entrada(referencia_real, _Lluvia("Santiago", 17, (7.2,))),
    )
    assert alto.nivel is NivelRiesgo.ALTO
    assert round(alto.ratio, 1) == 2.4
    assert alto.pago == 74

    medio = proyectar(
        referencia_real.zona(NombreZona("San Pedro")),
        _entrada(referencia_real, _Lluvia("San Pedro", 20, (1.2,))),
    )
    assert medio.nivel is NivelRiesgo.MEDIO
    assert medio.pago is None


def test_sin_lluvia_es_seca(referencia_real):
    seca = proyectar(
        referencia_real.zona(NombreZona("Santiago")),
        _entrada(referencia_real, _Lluvia("Santiago", 17, (0.0,))),
    )
    assert seca.es_seca
    assert seca.nivel is None
    assert seca.pago is None


@pytest.mark.parametrize(
    ("ahora", "esperado"),
    [
        (datetime(2024, 3, 4, 19, 58), datetime(2024, 3, 4, 20)),
        (datetime(2024, 3, 4, 20, 0, 0), datetime(2024, 3, 4, 21)),
        (datetime(2024, 3, 4, 23, 30), datetime(2024, 3, 5, 0)),
    ],
)
def test_hora_objetivo(ahora, esperado):
    assert hora_objetivo(ahora) == esperado


def test_horas_del_horizonte():
    objetivo = DIA.replace(hour=17)
    assert horas_del_horizonte(objetivo, _politica(3)) == tuple(
        objetivo + i * UNA_HORA for i in range(3)
    )


def test_horizonte_toma_la_hora_lluviosa_de_mayor_ratio(referencia_real):
    entrada = _entrada(referencia_real, _Lluvia("Santiago", 18, (0.0, 2.0, 1.0)), horizonte_h=3)
    proyeccion = proyectar(referencia_real.zona(NombreZona("Santiago")), entrada)
    assert proyeccion.hora == entrada.objetivo + UNA_HORA


def test_horizonte_seco_entero(referencia_real):
    entrada = _entrada(referencia_real, _Lluvia("Santiago", 17, (0.0, 0.0, 0.0)), horizonte_h=3)
    assert proyectar(referencia_real.zona(NombreZona("Santiago")), entrada).es_seca
