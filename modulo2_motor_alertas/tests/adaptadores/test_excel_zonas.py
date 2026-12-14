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
    libro[hoja].cell(row=fila, column=columna).value = valor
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


# --- Entradas rotas: cada fallo nombra la zona u hoja ---

COLUMNA_NOMBRE_INFO = 1
COLUMNA_NOMBRE_POLIGONO = 2
ZONA_AUSENTE = "Zona Fantasma"
WKT_SIN_AREA = "POLYGON ((0 0, 1 1, 2 2, 3"
TIPO_POLIGONO = "Polygon"
SANTIAGO = "Santiago"


def _guardar(tmp_path: Path, modificar) -> Path:
    destino = tmp_path / "rota.xlsx"
    shutil.copy(RUTA_EXCEL, destino)
    libro = load_workbook(destino)
    modificar(libro)
    libro.save(destino)
    return destino


def test_zona_con_poligono_pero_sin_zone_info(tmp_path):
    ruta = _copia_con_celda(tmp_path, HOJA_INFO, FILA_PRIMERA_ZONA, COLUMNA_NOMBRE_INFO, ZONA_AUSENTE)
    with pytest.raises(ReferenciaInvalida, match=f"Centro.*{HOJA_INFO}"):
        ExcelZonas(ruta).leer()


def test_hoja_ausente_nombra_la_hoja(tmp_path):
    ruta = _guardar(tmp_path, lambda libro: libro.remove(libro[HOJA_POLIGONOS]))
    with pytest.raises(ReferenciaInvalida, match=HOJA_POLIGONOS):
        ExcelZonas(ruta).leer()


def test_hoja_vacia_nombra_la_hoja(tmp_path):
    def vaciar(libro):
        libro.remove(libro[HOJA_INFO])
        libro.create_sheet(HOJA_INFO)

    with pytest.raises(ReferenciaInvalida, match=HOJA_INFO):
        ExcelZonas(_guardar(tmp_path, vaciar)).leer()


def test_columna_ausente_nombra_la_columna(tmp_path):
    ruta = _copia_con_celda(tmp_path, HOJA_POLIGONOS, 1, COLUMNA_WKT, "OTRA")
    with pytest.raises(ReferenciaInvalida, match="GEOMETRY_WKT"):
        ExcelZonas(ruta).leer()


def test_celda_wkt_vacia_nombra_la_zona(tmp_path):
    ruta = _copia_con_celda(tmp_path, HOJA_POLIGONOS, FILA_PRIMERA_ZONA, COLUMNA_WKT, None)
    with pytest.raises(ReferenciaInvalida, match="Centro"):
        ExcelZonas(ruta).leer()


def test_reparacion_sin_parte_poligonal_nombra_la_zona(tmp_path):
    ruta = _copia_con_celda(tmp_path, HOJA_POLIGONOS, FILA_PRIMERA_ZONA, COLUMNA_WKT, WKT_SIN_AREA)
    with pytest.raises(ReferenciaInvalida, match="Centro.*poligonal"):
        ExcelZonas(ruta).leer()


def _centroides_del_excel() -> dict[str, tuple[float, float]]:
    libro = load_workbook(RUTA_EXCEL, read_only=True)
    filas = list(libro[HOJA_INFO].iter_rows(min_row=FILA_PRIMERA_ZONA, values_only=True))
    return {unicodedata.normalize("NFC", f[0]): (f[1], f[2]) for f in filas if len(f) > 2 and f[0]}


def test_las_zonas_con_centroide_dentro_lo_conservan(zonas):
    centroides = _centroides_del_excel()
    for zona in (z for z in zonas if z.nombre != SANTIAGO):
        assert (zona.lat, zona.lon) == centroides[zona.nombre], zona.nombre


def test_santiago_se_repara_con_make_valid_y_usa_punto_interior(zonas):
    santiago = next(z for z in zonas if z.nombre == SANTIAGO)
    assert wkt.loads(santiago.poligono_wkt).geom_type == TIPO_POLIGONO
    assert (santiago.lat, santiago.lon) != _centroides_del_excel()[SANTIAGO]
