"""Histórico de `RAW_DATA`: lo lee una vez y lo guarda en memoria del proceso (spec §6.5)."""

from datetime import date
from pathlib import Path

import pandas as pd

from agente_telegram.dominio.similares import FilaHistorica
from motor_alertas.adaptadores.errores_excel import ERRORES_DE_LECTURA
from motor_alertas.adaptadores.nombres import a_nfc
from motor_alertas.dominio.tipos import MmPorHora, NombreZona
from motor_alertas.puertos import ReferenciaInvalida

HOJA_DATOS = "RAW_DATA"
COLUMNA_FECHA = "DATE"
COLUMNA_HORA = "HOUR"
COLUMNA_ZONA = "ZONE"
COLUMNA_LLUVIA = "PRECIPITATION_MM"
COLUMNA_ORDENES = "ORDERS"
COLUMNA_REPARTIDORES = "CONNECTED_RT"
COLUMNAS = (
    COLUMNA_FECHA,
    COLUMNA_HORA,
    COLUMNA_ZONA,
    COLUMNA_LLUVIA,
    COLUMNA_ORDENES,
    COLUMNA_REPARTIDORES,
)


def _leer_filas(ruta_excel: Path) -> tuple[FilaHistorica, ...]:
    try:
        datos = pd.read_excel(ruta_excel, sheet_name=HOJA_DATOS, usecols=list(COLUMNAS))
    except ERRORES_DE_LECTURA as error:
        raise ReferenciaInvalida(f"no se pudo leer el Excel {ruta_excel}: {error}") from error
    return tuple(
        FilaHistorica(
            zona=NombreZona(a_nfc(zona)),
            fecha=date.fromisoformat(str(fecha)),
            hora=int(hora),
            mm=MmPorHora(mm),
            ordenes=int(ordenes),
            repartidores=int(repartidores),
        )
        for fecha, hora, zona, mm, ordenes, repartidores in zip(
            *(datos[columna] for columna in COLUMNAS), strict=True
        )
        if pd.notna(mm)
    )


class HistoricoExcel:
    """Implementa `FuenteHistorico`."""

    def __init__(self, ruta_excel: Path) -> None:
        self._filas = _leer_filas(ruta_excel)

    def filas(self) -> tuple[FilaHistorica, ...]:
        return self._filas
