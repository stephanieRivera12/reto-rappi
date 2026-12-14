from datetime import date
from pathlib import Path

import pytest

from agente_telegram.adaptadores.historico_excel import HistoricoExcel
from agente_telegram.dominio.similares import FilaHistorica
from motor_alertas.dominio.tipos import MmPorHora, NombreZona
from motor_alertas.puertos import ReferenciaInvalida

from ayudas_excel_historico import escribir_excel

RUTA_EXCEL_REAL = Path(__file__).resolve().parents[3] / "rappi_delivery_case_data.xlsx"
FILAS_DEL_EXCEL_REAL = 10080
ZONA_NFD = "San Nicolás"
ZONA_NFC = "San Nicolás"


@pytest.mark.e2e
def test_historico_lee_las_10080_filas_del_excel_real():
    assert len(HistoricoExcel(RUTA_EXCEL_REAL).filas()) == FILAS_DEL_EXCEL_REAL


def test_historico_convierte_columnas_y_normaliza_la_zona(tmp_path):
    ruta = escribir_excel(tmp_path / "h.xlsx", [("2024-03-01", 19, ZONA_NFD, 1.5, 12, 4)])

    filas = HistoricoExcel(ruta).filas()

    assert filas == (
        FilaHistorica(NombreZona(ZONA_NFC), date(2024, 3, 1), 19, MmPorHora(1.5), 12, 4),
    )


def test_historico_excel_ilegible_da_referencia_invalida(tmp_path):
    ruta = tmp_path / "roto.xlsx"
    ruta.write_bytes(b"no es un excel")

    with pytest.raises(ReferenciaInvalida):
        HistoricoExcel(ruta)
