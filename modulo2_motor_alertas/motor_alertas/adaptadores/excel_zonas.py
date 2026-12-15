"""Adaptador que lee las zonas del Excel, repara polígonos cortados y fija el punto de consulta.

Reparación de un WKT cortado: se quita el último par incompleto y se cierra el anillo con el
primer punto. Si la cuerda de cierre se auto-intersecta (Santiago), `make_valid` es el respaldo
y se conserva el `Polygon` de mayor área.
"""

from dataclasses import dataclass
from pathlib import Path

from openpyxl import load_workbook
from shapely import wkt
from shapely.errors import ShapelyError
from shapely import make_valid
from shapely.geometry import Point, Polygon
from shapely.geometry.base import BaseGeometry

from motor_alertas.adaptadores.errores_excel import ERRORES_DE_LECTURA
from motor_alertas.adaptadores.nombres import a_nfc
from motor_alertas.dominio.tipos import NombreZona, ZonaGeografica
from motor_alertas.puertos import ReferenciaInvalida

HOJA_INFO = "ZONE_INFO"
HOJA_POLIGONOS = "ZONE_POLYGONS"
COLUMNA_INFO_ZONA = "ZONE"
COLUMNA_INFO_LAT = "LATITUDE_CENTER"
COLUMNA_INFO_LON = "LONGITUDE_CENTER"
COLUMNA_POLIGONO_ZONA = "ZONE_NAME"
COLUMNA_POLIGONO_WKT = "GEOMETRY_WKT"
COLUMNAS_INFO = (COLUMNA_INFO_ZONA, COLUMNA_INFO_LAT, COLUMNA_INFO_LON)
COLUMNAS_POLIGONOS = (COLUMNA_POLIGONO_ZONA, COLUMNA_POLIGONO_WKT)
CIERRE_WKT = "))"
INICIO_ANILLO = "(("
SEPARADOR_PUNTOS = ","


def _filas(libro, nombre_hoja: str, columnas: tuple[str, ...]) -> list[dict]:
    """Filas con datos de la hoja como diccionarios; falla nombrando la hoja o columna ausente."""
    if nombre_hoja not in libro.sheetnames:
        raise ReferenciaInvalida(f"el Excel no tiene la hoja {nombre_hoja}")
    filas = libro[nombre_hoja].iter_rows(values_only=True)
    encabezado = next(filas, None)
    if encabezado is None:
        raise ReferenciaInvalida(f"la hoja {nombre_hoja} está vacía")
    faltantes = [c for c in columnas if c not in encabezado]
    if faltantes:
        raise ReferenciaInvalida(f"la hoja {nombre_hoja} no tiene la columna {', '.join(faltantes)}")
    return [dict(zip(encabezado, fila)) for fila in filas if any(c is not None for c in fila)]


def _celda(fila: dict, columna: str, nombre_hoja: str):
    """Valor de la celda; una vacía falla nombrando hoja y columna (y la zona si se conoce)."""
    valor = fila[columna]
    if valor is None:
        zona = fila.get(COLUMNA_INFO_ZONA) or fila.get(COLUMNA_POLIGONO_ZONA)
        raise ReferenciaInvalida(f"celda vacía en {nombre_hoja}.{columna} (zona {zona})")
    return valor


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
    # Santiago y Carretera Nacional vienen mal en el Excel: su WKT supera el límite de 32,767
    # caracteres por celda y llega cortado. Los puntos perdidos no se pueden recuperar, así que
    # se cierra el polígono con los que sí llegaron. Pasa en cada carga: no es un error nuevo.
    return _cerrar_y_validar(nombre, texto), True


Centro = tuple[float, float]  # (latitud, longitud) de ZONE_INFO


@dataclass(frozen=True, slots=True)
class _PoligonoLeido:
    nombre: str
    geometria: BaseGeometry
    reparada: bool


def _punto_de_consulta(poligono: BaseGeometry, centro: Centro) -> Point:
    lat, lon = centro
    centroide = Point(lon, lat)
    return centroide if poligono.contains(centroide) else poligono.representative_point()


def _zona(leido: _PoligonoLeido, centro: Centro) -> ZonaGeografica:
    punto = _punto_de_consulta(leido.geometria, centro)
    return ZonaGeografica(
        nombre=NombreZona(leido.nombre),
        lat=punto.y,
        lon=punto.x,
        poligono_wkt=leido.geometria.wkt,
        reparada=leido.reparada,
    )


def _centros(filas: list[dict]) -> dict[str, Centro]:
    return {
        a_nfc(_celda(f, COLUMNA_INFO_ZONA, HOJA_INFO)): (
            _celda(f, COLUMNA_INFO_LAT, HOJA_INFO),
            _celda(f, COLUMNA_INFO_LON, HOJA_INFO),
        )
        for f in filas
    }


def _zona_de_fila(fila: dict, centros: dict[str, Centro]) -> ZonaGeografica:
    nombre = a_nfc(_celda(fila, COLUMNA_POLIGONO_ZONA, HOJA_POLIGONOS))
    if nombre not in centros:
        raise ReferenciaInvalida(f"la zona {nombre} no está en {HOJA_INFO}")
    texto_wkt = _celda(fila, COLUMNA_POLIGONO_WKT, HOJA_POLIGONOS)
    geometria, reparada = _leer_poligono(nombre, texto_wkt)
    return _zona(_PoligonoLeido(nombre, geometria, reparada), centros[nombre])


def _abrir(ruta_excel: Path):
    try:
        return load_workbook(ruta_excel, read_only=True, data_only=True)
    except ERRORES_DE_LECTURA as error:
        raise ReferenciaInvalida(f"no se pudo leer el Excel {ruta_excel}: {error}") from error


class ExcelZonas:
    """Implementa `FuenteZonas` sobre las hojas `ZONE_INFO` y `ZONE_POLYGONS`."""

    def __init__(self, ruta_excel: Path) -> None:
        self._ruta_excel = ruta_excel

    def leer(self) -> tuple[ZonaGeografica, ...]:
        libro = _abrir(self._ruta_excel)
        try:
            centros = _centros(_filas(libro, HOJA_INFO, COLUMNAS_INFO))
            poligonos = _filas(libro, HOJA_POLIGONOS, COLUMNAS_POLIGONOS)
        finally:
            libro.close()
        return tuple(_zona_de_fila(fila, centros) for fila in poligonos)
