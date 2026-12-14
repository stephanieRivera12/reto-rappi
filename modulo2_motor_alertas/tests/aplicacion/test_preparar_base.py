"""Pruebas del paso 0: migrar y reemplazar la referencia."""

import pytest
from dobles import (
    EsquemaEnMemoria,
    Llamadas,
    ParametrosEnMemoria,
    ReferenciaEnMemoria,
    VERSION_BD,
    ZonasEnMemoria,
)

from motor_alertas.aplicacion.preparar_base import DependenciasPreparacion, PrepararBase
from motor_alertas.dominio.tipos import DatosModulo1, FuncionZona, NombreZona, Ratio, ZonaGeografica
from motor_alertas.puertos import ReferenciaInvalida

SANTIAGO = NombreZona("Santiago")
CARRETERA = NombreZona("Carretera Nacional")
FUNCION = FuncionZona(
    base_por_hora=tuple(Ratio(1.0) for _ in range(24)),
    horas_pico=frozenset({13, 14}),
    pendiente_pico=0.3,
    pendiente_fuera_pico=0.2,
    secundarias=(CARRETERA,),
)
POLIGONO = "POLYGON ((0 0, 1 0, 1 1, 0 0))"


def _geografica(nombre: NombreZona, reparada: bool = False) -> ZonaGeografica:
    return ZonaGeografica(nombre, 25.5, -100.2, POLIGONO, reparada)


def _preparar(referencia_real, funciones, geograficas):
    llamadas = Llamadas()
    repositorio = ReferenciaEnMemoria(llamadas)
    datos = DatosModulo1(referencia_real.parametros, funciones)
    caso = PrepararBase(
        DependenciasPreparacion(
            EsquemaEnMemoria(llamadas),
            ParametrosEnMemoria(datos),
            ZonasEnMemoria(geograficas),
            repositorio,
        )
    )
    return caso, repositorio, llamadas


def test_preparar_base_migra_antes_de_reemplazar(referencia_real):
    caso, _, llamadas = _preparar(
        referencia_real, {SANTIAGO: FUNCION}, (_geografica(SANTIAGO),)
    )
    caso.ejecutar()
    assert llamadas.eventos == ["migrar", "reemplazar"]


def test_preparar_base_une_funcion_y_geografia_por_nombre(referencia_real):
    caso, repositorio, _ = _preparar(
        referencia_real, {SANTIAGO: FUNCION}, (_geografica(SANTIAGO),)
    )
    resumen = caso.ejecutar()
    zona = repositorio.referencia.zona(SANTIAGO)
    assert (zona.lat, zona.lon, zona.poligono_wkt) == (25.5, -100.2, POLIGONO)
    assert zona.pendiente_pico == FUNCION.pendiente_pico
    assert zona.secundarias == (CARRETERA,)
    assert repositorio.referencia.parametros == referencia_real.parametros
    assert resumen.version_bd == VERSION_BD
    assert resumen.zonas == 1
    assert resumen.version_esquema == referencia_real.parametros.version_esquema


def test_preparar_base_resume_poligonos_reparados(referencia_real):
    caso, _, _ = _preparar(
        referencia_real,
        {SANTIAGO: FUNCION, CARRETERA: FUNCION},
        (_geografica(SANTIAGO, reparada=True), _geografica(CARRETERA)),
    )
    assert caso.ejecutar().poligonos_reparados == (SANTIAGO,)


def test_preparar_base_zonas_que_no_casan(referencia_real):
    caso, repositorio, _ = _preparar(
        referencia_real, {SANTIAGO: FUNCION}, (_geografica(CARRETERA),)
    )
    with pytest.raises(ReferenciaInvalida) as error:
        caso.ejecutar()
    assert SANTIAGO in str(error.value)
    assert CARRETERA in str(error.value)
    assert repositorio.referencia is None


def test_preparar_base_rechaza_zonas_duplicadas_en_el_excel(referencia_real):
    caso, repositorio, _ = _preparar(
        referencia_real, {SANTIAGO: FUNCION}, (_geografica(SANTIAGO), _geografica(SANTIAGO))
    )
    with pytest.raises(ReferenciaInvalida, match=f"Excel.*{SANTIAGO}"):
        caso.ejecutar()
    assert repositorio.referencia is None
