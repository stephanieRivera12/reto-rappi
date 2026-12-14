"""Pruebas del adaptador de zonas del Excel real."""

import shutil
import unicodedata
from pathlib import Path

import pytest
from openpyxl import load_workbook
from shapely import wkt
from shapely.geometry import Point

from motor_alertas.adaptadores.excel_zonas import ExcelZonas
from motor_alertas.puertos import ReferenciaInvalida

RUTA_EXCEL = Path(__file__).resolve().parents[3] / "rappi_delivery_case_data.xlsx"
HOJA_INFO = "ZONE_INFO"
HOJA_POLIGONOS = "ZONE_POLYGONS"
COLUMNA_WKT = 3
FILA_PRIMERA_ZONA = 2
ZONAS_ESPERADAS = 14
CORTADAS = {"Santiago", "Carretera Nacional"}
ZONA_CON_ACENTO = "San Nicolás"
TEXTO_BASURA = "esto no es un WKT"


@pytest.fixture(scope="module")
def zonas():
    return ExcelZonas(RUTA_EXCEL).leer()


def _copia_con_celda(tmp_path: Path, hoja: str, fila: int, columna: int, valor) -> Path:
    destino = tmp_path / "copia.xlsx"
    shutil.copy(RUTA_EXCEL, destino)
    libro = load_workbook(destino)
    libro[hoja].cell(row=fila, column=columna, value=valor)
    libro.save(destino)
    return destino


def test_reparar_wkt_cortados(zonas):
    assert len(zonas) == ZONAS_ESPERADAS
    reparadas = {z.nombre for z in zonas if z.reparada}
    assert reparadas == CORTADAS
    assert all(wkt.loads(z.poligono_wkt).is_valid for z in zonas)


def test_punto_de_consulta_dentro_del_poligono(zonas):
    for zona in zonas:
        assert wkt.loads(zona.poligono_wkt).contains(Point(zona.lon, zona.lat)), zona.nombre


def test_wkt_ilegible_falla_nombrando_la_zona(tmp_path):
    ruta = _copia_con_celda(tmp_path, HOJA_POLIGONOS, FILA_PRIMERA_ZONA, COLUMNA_WKT, TEXTO_BASURA)
    with pytest.raises(ReferenciaInvalida, match="Centro"):
        ExcelZonas(ruta).leer()


def test_nombres_nfd_casan_con_nfc(tmp_path):
    destino = tmp_path / "nfd.xlsx"
    shutil.copy(RUTA_EXCEL, destino)
    libro = load_workbook(destino)
    for hoja, columna in ((HOJA_INFO, 1), (HOJA_POLIGONOS, 2)):
        for fila in libro[hoja].iter_rows(min_row=FILA_PRIMERA_ZONA):
            celda = fila[columna - 1]
            celda.value = unicodedata.normalize("NFD", celda.value)
    libro.save(destino)
    nombres = {z.nombre for z in ExcelZonas(destino).leer()}
    assert ZONA_CON_ACENTO in nombres
    assert all(n == unicodedata.normalize("NFC", n) for n in nombres)
