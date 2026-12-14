"""Configuración compartida de las pruebas del Módulo 2."""

import json
from collections.abc import Iterator
from pathlib import Path

import pytest

from motor_alertas.dominio.tipos import (
    Mxn,
    NombreZona,
    ParametrosModulo1,
    Ratio,
    Referencia,
    ZonaReferencia,
)
from servidor_clima import ServidorClima, servidor_clima_local


@pytest.fixture
def servidor_clima() -> Iterator[ServidorClima]:
    """Servidor HTTP local que hace de Open-Meteo (adaptadores y E2E)."""
    with servidor_clima_local() as servidor:
        yield servidor


@pytest.fixture
def raiz(tmp_path: Path) -> Path:
    """Raíz de repositorio simulada para resolver rutas relativas."""
    return tmp_path


RUTA_PARAMETROS_REALES = (
    Path(__file__).resolve().parents[2]
    / "modulo1_diagnostico"
    / "salidas"
    / "parametros_modulo2.json"
)
CATEGORIA_SATURACION = "saturacion"
NIVEL_NORMAL = "normal"
NIVEL_RECARGO = "recargo"
NIVEL_ALTO = "alto"
HORAS_DEL_DIA = 24
# El JSON no trae geografía y la proyección nunca la lee: marcadores de prueba.
LAT_DE_PRUEBA = 0.0
LON_DE_PRUEBA = 0.0
POLIGONO_DE_PRUEBA = "POLYGON EMPTY"


def _nivel_de_pago(datos: dict, nivel: str) -> dict:
    return next(n for n in datos["niveles_pago"] if n["nivel"] == nivel)


def _parametros_desde_json(datos: dict) -> ParametrosModulo1:
    saturacion = next(
        c for c in datos["categorias_ratio"] if c["categoria"] == CATEGORIA_SATURACION
    )
    variacion = datos["variacion_proyeccion_pct"]
    efecto = datos["efecto_pago_repartidores_pct"]["agrupado"]
    return ParametrosModulo1(
        version_esquema=datos["version_esquema"],
        corte_saturacion=Ratio(saturacion["desde"]),
        variacion_p80_pct=variacion["p80"]["valor"],
        variacion_p90_pct=variacion["p90"]["valor"],
        pago_normal_mxn=Mxn(_nivel_de_pago(datos, NIVEL_NORMAL)["tipico_mxn"]),
        pago_recargo_mxn=Mxn(_nivel_de_pago(datos, NIVEL_RECARGO)["tipico_mxn"]),
        repartidores_recargo_pct=efecto[NIVEL_RECARGO]["valor"],
        pago_alto_mxn=Mxn(_nivel_de_pago(datos, NIVEL_ALTO)["tipico_mxn"]),
        repartidores_alto_pct=efecto[NIVEL_ALTO]["valor"],
        pago_tope_mxn=Mxn(_nivel_de_pago(datos, NIVEL_ALTO)["hasta_mxn"]),
    )


def _zona_desde_json(nombre: str, datos: dict) -> ZonaReferencia:
    funcion = datos["funcion_ratio"]
    base = funcion["base_por_hora"]
    return ZonaReferencia(
        nombre=NombreZona(nombre),
        lat=LAT_DE_PRUEBA,
        lon=LON_DE_PRUEBA,
        poligono_wkt=POLIGONO_DE_PRUEBA,
        pendiente_pico=funcion["pendiente_pico_por_mm_h"]["valor"],
        pendiente_fuera_pico=funcion["pendiente_fuera_pico_por_mm_h"]["valor"],
        base_por_hora=tuple(Ratio(base[str(h)]) for h in range(HORAS_DEL_DIA)),
        horas_pico=frozenset(funcion["horas_pico"]),
        secundarias=tuple(NombreZona(s) for s in datos["zonas_secundarias"]),
    )


@pytest.fixture
def referencia_real() -> Referencia:
    """Referencia armada con el JSON real del Módulo 1 (solo para pruebas)."""
    datos = json.loads(RUTA_PARAMETROS_REALES.read_text(encoding="utf-8"))
    return Referencia(
        parametros=_parametros_desde_json(datos),
        zonas=tuple(_zona_desde_json(n, z) for n, z in datos["zonas"].items()),
    )
