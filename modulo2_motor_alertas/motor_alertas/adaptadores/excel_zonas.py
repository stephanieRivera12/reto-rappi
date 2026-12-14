"""Adaptador que lee las zonas del Excel, repara polígonos cortados y fija el punto de consulta.

Reparación de un WKT cortado: se quita el último par incompleto y se cierra el anillo con el
primer punto. Si la cuerda de cierre se auto-intersecta (Santiago), `make_valid` es el respaldo
y se conserva el `Polygon` de mayor área.
"""

import unicodedata
from pathlib import Path

from openpyxl import load_workbook
from shapely import wkt
from shapely.errors import ShapelyError
from shapely import make_valid
from shapely.geometry import Point, Polygon
from shapely.geometry.base import BaseGeometry

from motor_alertas.dominio.tipos import NombreZona, ZonaGeografica
from motor_alertas.puertos import ReferenciaInvalida

FORMA_NORMAL = "NFC"
HOJA_INFO = "ZONE_INFO"
HOJA_POLIGONOS = "ZONE_POLYGONS"
COLUMNA_INFO_ZONA = "ZONE"
COLUMNA_INFO_LAT = "LATITUDE_CENTER"
COLUMNA_INFO_LON = "LONGITUDE_CENTER"
COLUMNA_POLIGONO_ZONA = "ZONE_NAME"
COLUMNA_POLIGONO_WKT = "GEOMETRY_WKT"
CIERRE_WKT = "))"
INICIO_ANILLO = "(("
SEPARADOR_PUNTOS = ","


def _nfc(texto: str) -> str:
    return unicodedata.normalize(FORMA_NORMAL, texto)


def _filas(hoja) -> list[dict]:
    filas = hoja.iter_rows(values_only=True)
    encabezado = next(filas)
    return [dict(zip(encabezado, fila)) for fila in filas if any(c is not None for c in fila)]


def _cerrar_anillo(texto: str) -> str:
    """Quita el último par (posiblemente incompleto) y cierra con el primer punto."""
    _, _, coordenadas = texto.partition(INICIO_ANILLO)
    primer_punto = coordenadas.split(SEPARADOR_PUNTOS, 1)[0].strip()
    sin_ultimo = texto.rsplit(SEPARADOR_PUNTOS, 1)[0]
    return f"{sin_ultimo}{SEPARADOR_PUNTOS} {primer_punto}{CIERRE_WKT}"


def _parsear(nombre: str, texto: str) -> BaseGeometry:
    try:
        return wkt.loads(texto)
    except (ShapelyError, ValueError) as error:
        raise ReferenciaInvalida(f"el polígono de la zona {nombre} es ilegible: {error}") from error


def _poligono_mayor(geometria: BaseGeometry) -> Polygon | None:
    """El `Polygon` de mayor área dentro de la geometría, o None si no hay ninguno."""
    poligonos = [parte for parte in getattr(geometria, "geoms", [geometria]) if isinstance(parte, Polygon)]
    return max(poligonos, key=lambda poligono: poligono.area, default=None)


def _cerrar_y_validar(nombre: str, texto: str) -> BaseGeometry:
    cerrada = _parsear(nombre, _cerrar_anillo(texto))
    if cerrada.is_valid:
        return cerrada
    mayor = _poligono_mayor(make_valid(cerrada))
    if mayor is None or mayor.is_empty:
        raise ReferenciaInvalida(f"el polígono reparado de la zona {nombre} no tiene parte poligonal")
    return mayor


def _leer_completo(nombre: str, texto: str) -> BaseGeometry:
    poligono = _parsear(nombre, texto)
    if not poligono.is_valid:
        raise ReferenciaInvalida(f"el polígono de la zona {nombre} no es válido")
    return poligono


def _leer_poligono(nombre: str, texto: str) -> tuple[BaseGeometry, bool]:
    """Polígono válido de la zona y si hubo que repararlo por estar cortado."""
    texto = texto.strip()
    if texto.endswith(CIERRE_WKT):
        return _leer_completo(nombre, texto), False
    return _cerrar_y_validar(nombre, texto), True


def _punto_de_consulta(poligono: BaseGeometry, lat: float, lon: float) -> Point:
    centroide = Point(lon, lat)
    return centroide if poligono.contains(centroide) else poligono.representative_point()


def _zona(nombre: str, texto_wkt: str, lat: float, lon: float) -> ZonaGeografica:
    poligono, reparada = _leer_poligono(nombre, texto_wkt)
    punto = _punto_de_consulta(poligono, lat, lon)
    return ZonaGeografica(
        nombre=NombreZona(nombre),
        lat=punto.y,
        lon=punto.x,
        poligono_wkt=poligono.wkt,
        reparada=reparada,
    )


class ExcelZonas:
    """Implementa `FuenteZonas` sobre las hojas `ZONE_INFO` y `ZONE_POLYGONS`."""

    def __init__(self, ruta_excel: Path) -> None:
        self._ruta_excel = ruta_excel

    def leer(self) -> tuple[ZonaGeografica, ...]:
        libro = load_workbook(self._ruta_excel, read_only=True, data_only=True)
        try:
            centros = {
                _nfc(f[COLUMNA_INFO_ZONA]): (f[COLUMNA_INFO_LAT], f[COLUMNA_INFO_LON])
                for f in _filas(libro[HOJA_INFO])
            }
            poligonos = _filas(libro[HOJA_POLIGONOS])
        finally:
            libro.close()
        return tuple(
            _zona(nombre, fila[COLUMNA_POLIGONO_WKT], *centros[nombre])
            for fila in poligonos
            for nombre in (_nfc(fila[COLUMNA_POLIGONO_ZONA]),)
        )
