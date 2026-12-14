"""Fuente de pronóstico que repite la lluvia registrada en `RAW_DATA` (modo repetición)."""

import unicodedata
from collections.abc import Mapping
from datetime import datetime
from pathlib import Path
from zoneinfo import ZoneInfo

import pandas as pd

from motor_alertas.adaptadores.errores_excel import ERRORES_DE_LECTURA
from motor_alertas.dominio.tipos import MmPorHora, NombreZona, OrigenPronostico, Pronostico, ZonaReferencia
from motor_alertas.puertos import PronosticoNoDisponible, ReferenciaInvalida

HOJA_DATOS = "RAW_DATA"
COLUMNA_FECHA = "DATE"
COLUMNA_HORA = "HOUR"
COLUMNA_ZONA = "ZONE"
COLUMNA_LLUVIA = "PRECIPITATION_MM"
COLUMNAS = (COLUMNA_FECHA, COLUMNA_HORA, COLUMNA_ZONA, COLUMNA_LLUVIA)
FORMATO_FECHA = "%Y-%m-%d"
FORMA_NORMAL = "NFC"

ClaveLluvia = tuple[str, int, NombreZona]


def _leer_lluvias(ruta_excel: Path) -> dict[ClaveLluvia, MmPorHora]:
    try:
        datos = pd.read_excel(ruta_excel, sheet_name=HOJA_DATOS, usecols=list(COLUMNAS))
    except ERRORES_DE_LECTURA as error:
        raise ReferenciaInvalida(f"no se pudo leer el Excel {ruta_excel}: {error}") from error
    return {
        (fecha, int(hora), NombreZona(unicodedata.normalize(FORMA_NORMAL, zona))): MmPorHora(mm)
        for fecha, hora, zona, mm in zip(
            datos[COLUMNA_FECHA], datos[COLUMNA_HORA], datos[COLUMNA_ZONA], datos[COLUMNA_LLUVIA], strict=True
        )
        if pd.notna(mm)
    }


class RepeticionExcel:
    """Implementa `FuentePronostico` leyendo `RAW_DATA` una sola vez."""

    def __init__(self, ruta_excel: Path, zona_horaria: ZoneInfo) -> None:
        self._lluvias = _leer_lluvias(ruta_excel)
        self._zona_horaria = zona_horaria

    def _mm(self, zona: NombreZona, hora: datetime) -> MmPorHora:
        local = hora.astimezone(self._zona_horaria)
        clave = (local.strftime(FORMATO_FECHA), local.hour, zona)
        if clave not in self._lluvias:
            raise PronosticoNoDisponible(f"RAW_DATA no tiene lluvia de {zona} para {local:%Y-%m-%d %H}h")
        return self._lluvias[clave]

    def pronosticar(
        self, zonas: tuple[ZonaReferencia, ...], horas: tuple[datetime, ...]
    ) -> Pronostico:
        lluvias: dict[NombreZona, Mapping[datetime, MmPorHora]] = {
            zona.nombre: {hora: self._mm(zona.nombre, hora) for hora in horas} for zona in zonas
        }
        return Pronostico(origen=OrigenPronostico.REPETICION, lluvias=lluvias)
