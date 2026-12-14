"""Adaptador de pronóstico sobre Open-Meteo (contrato en `spike/apis/contrato_open_meteo.md`).

Una sola llamada pide las zonas en orden y la respuesta se asigna por posición. Cualquier
respuesta que no cumpla el contrato, o con una hora pedida ausente o nula, es
`PronosticoNoDisponible`: un hueco nunca se trata como 0 mm.
"""

import json
import logging
import math
from collections.abc import Mapping
from dataclasses import dataclass
from datetime import datetime
from http.client import HTTPException
from urllib.error import HTTPError
from urllib.parse import quote, urlencode
from urllib.request import urlopen
from zoneinfo import ZoneInfo

from shapely import wkt
from shapely.geometry import Point

from motor_alertas.dominio.tipos import MmPorHora, NombreZona, OrigenPronostico, Pronostico, ZonaReferencia
from motor_alertas.puertos import PronosticoNoDisponible

VARIABLE_HORARIA = "precipitation"
HORAS_EXTRA_RESPALDO = 3
HORA_EN_CURSO = 1  # Open-Meteo cuenta la hora en curso dentro de `forecast_hours`
DESFASE_MONTERREY_S = -21600
UNIDAD_MM = "mm"
CODIGOS_REINTENTABLES = frozenset({429, 500, 502, 503, 504})
SEPARADOR_LISTA = ","
CARACTERES_SEGUROS = "/,"
CODIFICACION = "utf-8"

PARAM_LATITUD = "latitude"
PARAM_LONGITUD = "longitude"
PARAM_HORARIA = "hourly"
PARAM_ZONA_HORARIA = "timezone"
PARAM_HORAS = "forecast_hours"

CAMPO_LATITUD = "latitude"
CAMPO_LONGITUD = "longitude"
CAMPO_DESFASE = "utc_offset_seconds"
CAMPO_UNIDADES = "hourly_units"
CAMPO_HORARIO = "hourly"
CAMPO_TIEMPO = "time"

registro = logging.getLogger(__name__)


@dataclass(frozen=True, slots=True)
class AjustesOpenMeteo:
    url: str
    zona_horaria: ZoneInfo
    tiempo_espera_s: float
    reintentos: int


def _consulta(zonas: tuple[ZonaReferencia, ...], horas: int) -> str:
    return urlencode(
        {
            PARAM_LATITUD: SEPARADOR_LISTA.join(str(z.lat) for z in zonas),
            PARAM_LONGITUD: SEPARADOR_LISTA.join(str(z.lon) for z in zonas),
            PARAM_HORARIA: VARIABLE_HORARIA,
            PARAM_HORAS: horas,
        },
        quote_via=quote,
        safe=CARACTERES_SEGUROS,
    )


def _es_reintentable(error: OSError | HTTPException) -> bool:
    """Timeout, red caída, lectura cortada o código transitorio; el resto (p. ej. 400) no mejora."""
    if isinstance(error, HTTPError):
        return error.code in CODIGOS_REINTENTABLES
    return True


def _descargar_una_vez(url: str, tiempo_espera_s: float) -> bytes:
    try:
        with urlopen(url, timeout=tiempo_espera_s) as respuesta:
            return respuesta.read()
    except HTTPError as error:
        error.close()
        raise


def _no_respondio(error: Exception) -> PronosticoNoDisponible:
    return PronosticoNoDisponible(f"Open-Meteo no respondió: {error}")


def _descargar(ajustes: AjustesOpenMeteo, url: str) -> bytes:
    """GET con hasta `reintentos` reintentos ante errores transitorios."""
    for intento in range(ajustes.reintentos + 1):
        try:
            return _descargar_una_vez(url, ajustes.tiempo_espera_s)
        except (OSError, HTTPException) as error:
            if intento == ajustes.reintentos or not _es_reintentable(error):
                raise _no_respondio(error) from error
    raise AssertionError("inalcanzable: el último intento devuelve o lanza")


def _invalida(motivo: str) -> PronosticoNoDisponible:
    return PronosticoNoDisponible(f"respuesta de Open-Meteo inválida: {motivo}")


def _leer_json(cuerpo: bytes, cantidad_zonas: int) -> list[dict]:
    try:
        datos = json.loads(cuerpo.decode(CODIFICACION))
    except ValueError as error:
        raise _invalida("no es JSON") from error
    if not isinstance(datos, list) or len(datos) != cantidad_zonas:
        raise _invalida(f"se esperaba una lista de {cantidad_zonas} elementos")
    return datos


def _mm_valido(mm: object) -> MmPorHora | None:
    """None si vino nulo; una lluvia no numérica, infinita o negativa invalida la respuesta."""
    if mm is None:
        return None
    if isinstance(mm, bool) or not isinstance(mm, int | float) or not math.isfinite(mm) or mm < 0:
        raise _invalida(f"precipitación inválida ({mm!r})")
    return MmPorHora(mm)


def _horario_valido(elemento: dict, zona: ZoneInfo) -> dict[datetime, MmPorHora | None]:
    """Valida desfase y unidad del elemento y devuelve hora -> mm (None si vino nulo)."""
    try:
        desfase = elemento[CAMPO_DESFASE]
        unidad = elemento[CAMPO_UNIDADES][VARIABLE_HORARIA]
        etiquetas = elemento[CAMPO_HORARIO][CAMPO_TIEMPO]
        valores = elemento[CAMPO_HORARIO][VARIABLE_HORARIA]
        if desfase != DESFASE_MONTERREY_S or unidad != UNIDAD_MM or len(etiquetas) != len(valores):
            raise _invalida(f"desfase {desfase}, unidad {unidad!r} o series desiguales")
        return {
            datetime.fromisoformat(etiqueta).replace(tzinfo=zona): _mm_valido(mm)
            for etiqueta, mm in zip(etiquetas, valores, strict=True)
        }
    except (KeyError, TypeError, ValueError) as error:
        raise _invalida(f"estructura inesperada ({error!r})") from error


def _avisar_si_cae_fuera(zona: ZonaReferencia, elemento: dict) -> None:
    """Advierte (sin reasignar) si la celda que devolvió el API no está en el polígono de la zona."""
    try:
        celda = Point(elemento[CAMPO_LONGITUD], elemento[CAMPO_LATITUD])
    except (KeyError, TypeError, ValueError) as error:
        raise _invalida(f"coordenada ausente o ilegible ({error!r})") from error
    if not wkt.loads(zona.poligono_wkt).contains(celda):
        registro.warning(
            "la celda de Open-Meteo para la zona %s cae fuera de su polígono: (%s, %s)",
            zona.nombre,
            celda.y,
            celda.x,
        )


def _con_horas_completas(
    horario: dict[datetime, MmPorHora | None], horas: tuple[datetime, ...]
) -> dict[datetime, MmPorHora]:
    """Horas con dato; falla si alguna hora pedida falta o es nula."""
    if any(horario.get(hora) is None for hora in horas):
        raise _invalida("falta una hora pedida o su precipitación es nula")
    return {hora: mm for hora, mm in horario.items() if mm is not None}


class OpenMeteo:
    """Implementa `FuentePronostico` con una llamada HTTP a Open-Meteo."""

    def __init__(self, ajustes: AjustesOpenMeteo) -> None:
        self._ajustes = ajustes

    def _url(self, zonas: tuple[ZonaReferencia, ...], horas: tuple[datetime, ...]) -> str:
        horas_pedidas = len(horas) + HORAS_EXTRA_RESPALDO + HORA_EN_CURSO
        consulta = _consulta(zonas, horas_pedidas)
        zona = quote(self._ajustes.zona_horaria.key, safe=CARACTERES_SEGUROS)
        return f"{self._ajustes.url}?{consulta}&{PARAM_ZONA_HORARIA}={zona}"

    def pronosticar(
        self, zonas: tuple[ZonaReferencia, ...], horas: tuple[datetime, ...]
    ) -> Pronostico:
        cuerpo = _descargar(self._ajustes, self._url(zonas, horas))
        elementos = _leer_json(cuerpo, len(zonas))
        lluvias: dict[NombreZona, Mapping[datetime, MmPorHora]] = {}
        for zona, elemento in zip(zonas, elementos, strict=True):
            horario = _horario_valido(elemento, self._ajustes.zona_horaria)
            lluvias[zona.nombre] = _con_horas_completas(horario, horas)
            _avisar_si_cae_fuera(zona, elemento)
        return Pronostico(origen=OrigenPronostico.VIVO, lluvias=lluvias)
