"""Fixtures de las pruebas de adaptadores: servidor de clima local y zonas reales."""

from collections.abc import Iterator
from dataclasses import replace
from pathlib import Path

import pytest

from motor_alertas.adaptadores.excel_zonas import ExcelZonas
from motor_alertas.dominio.tipos import Referencia, ZonaReferencia
from servidor_clima import ServidorClima, servidor_clima_local

RUTA_EXCEL = Path(__file__).resolve().parents[3] / "rappi_delivery_case_data.xlsx"


@pytest.fixture
def servidor_clima() -> Iterator[ServidorClima]:
    with servidor_clima_local() as servidor:
        yield servidor


@pytest.fixture(scope="session")
def zonas_reales_geografia():
    return ExcelZonas(RUTA_EXCEL).leer()


@pytest.fixture
def zonas_reales(
    referencia_real: Referencia, zonas_reales_geografia
) -> tuple[ZonaReferencia, ...]:
    """Las 14 zonas con la geografía real del Excel (punto de consulta y polígono)."""
    geografia = {z.nombre: z for z in zonas_reales_geografia}
    return tuple(
        replace(
            z,
            lat=geografia[z.nombre].lat,
            lon=geografia[z.nombre].lon,
            poligono_wkt=geografia[z.nombre].poligono_wkt,
        )
        for z in referencia_real.zonas
    )
