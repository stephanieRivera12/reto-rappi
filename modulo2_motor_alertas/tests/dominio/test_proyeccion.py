"""Pruebas de la proyección de ratio y del pago recomendado."""

from dataclasses import dataclass, replace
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
    Riesgo,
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


def _politica(horizonte_h: int = 1, riesgos: tuple[Riesgo, ...] | None = None) -> Politica:
    if riesgos is not None:
        return replace(_politica(horizonte_h), riesgos=riesgos)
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


def _entrada(referencia, lluvia: _Lluvia, horizonte_h: int = 1, riesgos=None) -> EntradaProyeccion:
    objetivo = DIA.replace(hour=lluvia.hora_h)
    por_hora = {objetivo + i * UNA_HORA: MmPorHora(mm) for i, mm in enumerate(lluvia.mm_por_hora)}
    pronostico = Pronostico(
        origen=OrigenPronostico.VIVO, lluvias={NombreZona(lluvia.zona): por_hora}
    )
    return EntradaProyeccion(
        referencia=referencia,
        politica=_politica(horizonte_h, riesgos),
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


def _referencia_simple(referencia_real):
    """Zona de base 0.5 y pendiente 0.5 con corte 2.0 y objetivo 1.0: umbrales exactos en binario."""
    parametros = replace(referencia_real.parametros, corte_saturacion=Ratio(2.0), variacion_p80_pct=100.0)
    zona = replace(
        referencia_real.zona(NombreZona("Santiago")),
        base_por_hora=tuple(Ratio(0.5) for _ in range(24)),
        pendiente_pico=0.5,
        pendiente_fuera_pico=0.5,
    )
    return replace(referencia_real, parametros=parametros, zonas=(zona,))


@pytest.mark.parametrize(
    ("mm", "esperado"),
    [
        (3.0, NivelRiesgo.ALTO),  # ratio == corte
        (2.99, NivelRiesgo.MEDIO),
        (1.0, NivelRiesgo.MEDIO),  # ratio == objetivo
        (0.99, NivelRiesgo.BAJO),
        (3.9, NivelRiesgo.ALTO),  # pago sin tope ~96.75, bajo el tope
        (4.0, NivelRiesgo.CRITICO),  # pago sin tope ~98.09, sobre el tope
    ],
)
def test_niveles_en_la_frontera(referencia_real, mm, esperado):
    referencia = _referencia_simple(referencia_real)
    entrada = _entrada(referencia, _Lluvia("Santiago", 17, (mm,)))
    assert proyectar(referencia.zonas[0], entrada).nivel is esperado


def test_critico_recomienda_el_tope(referencia_real):
    referencia = _referencia_simple(referencia_real)
    entrada = _entrada(referencia, _Lluvia("Santiago", 17, (4.0,)))
    proyeccion = proyectar(referencia.zonas[0], entrada)
    assert proyeccion.nivel is NivelRiesgo.CRITICO
    assert proyeccion.pago == referencia.parametros.pago_tope_mxn


def test_bajo_no_recomienda_pago(referencia_real):
    referencia = _referencia_simple(referencia_real)
    proyeccion = proyectar(referencia.zonas[0], _entrada(referencia, _Lluvia("Santiago", 17, (0.5,))))
    assert proyeccion.nivel is NivelRiesgo.BAJO
    assert proyeccion.pago is None


def _sin(nivel: NivelRiesgo) -> tuple[Riesgo, ...]:
    return tuple(Riesgo(n, n is not nivel) for n in NivelRiesgo)


@pytest.mark.parametrize(
    ("desactivado", "mm"),
    [(NivelRiesgo.BAJO, 0.5), (NivelRiesgo.MEDIO, 2.0), (NivelRiesgo.CRITICO, 4.0)],
)
def test_nivel_desactivado_no_da_nivel(referencia_real, desactivado, mm):
    referencia = _referencia_simple(referencia_real)
    entrada = _entrada(referencia, _Lluvia("Santiago", 17, (mm,)), riesgos=_sin(desactivado))
    proyeccion = proyectar(referencia.zonas[0], entrada)
    assert proyeccion.nivel is None
    assert proyeccion.pago is None


def test_sin_lluvia_es_seca_con_bajo_activo(referencia_real):
    entrada = _entrada(referencia_real, _Lluvia("Santiago", 17, (0.0,)), riesgos=_sin(NivelRiesgo.CRITICO))
    seca = proyectar(referencia_real.zona(NombreZona("Santiago")), entrada)
    assert seca.es_seca
    assert seca.nivel is None


def test_tercer_tramo_de_pago_queda_por_debajo_del_tope(referencia_real):
    p = referencia_real.parametros
    objetivo = ratio_objetivo(p, Percentil.P80)
    ratio = Ratio(3.3)
    faltan_pct = 100 * (ratio / objetivo - 1)
    assert faltan_pct > p.repartidores_alto_pct  # tercer tramo
    avance = (faltan_pct - p.repartidores_alto_pct) / (p.repartidores_alto_pct - p.repartidores_recargo_pct)
    esperado = redondear_mxn(p.pago_alto_mxn + avance * (p.pago_alto_mxn - p.pago_recargo_mxn))
    assert esperado < p.pago_tope_mxn
    assert pago_recomendado(ratio, ContextoPago(p, objetivo)) == esperado


def test_mm_para_ratio_no_baja_de_cero_si_la_hora_ya_supera_el_umbral(referencia_real):
    zona = referencia_real.zona(NombreZona("Santiago"))
    umbral_bajo = Ratio(0.1)  # la base de la hora ya lo supera
    assert mm_para_ratio(zona, DIA.replace(hour=17), umbral_bajo) == 0.0
