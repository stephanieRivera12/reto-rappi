"""Pruebas de `RepeticionExcel` sobre la hoja RAW_DATA del Excel real."""

from datetime import datetime
from pathlib import Path
from zoneinfo import ZoneInfo

import pytest

from motor_alertas.adaptadores.repeticion_excel import RepeticionExcel
from motor_alertas.dominio.tipos import MmPorHora, OrigenPronostico
from motor_alertas.puertos import PronosticoNoDisponible

RUTA_EXCEL = Path(__file__).resolve().parents[3] / "rappi_delivery_case_data.xlsx"
MONTERREY = ZoneInfo("America/Monterrey")
MM_12_MARZO_19H = MmPorHora(2.9)
HORA_12_MARZO_19H = datetime(2024, 3, 12, 19, tzinfo=MONTERREY)
HORA_FUERA_DE_MARZO = datetime(2024, 4, 12, 19, tzinfo=MONTERREY)
ZONAS_ESPERADAS = 14


@pytest.fixture
def repeticion() -> RepeticionExcel:
    return RepeticionExcel(RUTA_EXCEL, MONTERREY)


def test_repeticion_12_marzo_19h(repeticion, zonas_reales):
    pronostico = repeticion.pronosticar(zonas_reales, (HORA_12_MARZO_19H,))

    assert pronostico.origen is OrigenPronostico.REPETICION
    assert len(pronostico.lluvias) == ZONAS_ESPERADAS
    for zona in zonas_reales:
        assert pronostico.lluvias[zona.nombre][HORA_12_MARZO_19H] == MM_12_MARZO_19H


def test_repeticion_varias_horas(repeticion, zonas_reales):
    siguiente = HORA_12_MARZO_19H.replace(hour=20)

    pronostico = repeticion.pronosticar(zonas_reales, (HORA_12_MARZO_19H, siguiente))

    assert set(pronostico.lluvias[zonas_reales[0].nombre]) == {HORA_12_MARZO_19H, siguiente}


def test_repeticion_fuera_de_marzo(repeticion, zonas_reales):
    with pytest.raises(PronosticoNoDisponible):
        repeticion.pronosticar(zonas_reales, (HORA_FUERA_DE_MARZO,))
