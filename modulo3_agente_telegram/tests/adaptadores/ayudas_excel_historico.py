"""Escribe un Excel mínimo con la hoja `RAW_DATA` para probar los lectores del histórico."""

from pathlib import Path

import pandas as pd

HOJA = "RAW_DATA"
COLUMNAS = ("DATE", "HOUR", "ZONE", "PRECIPITATION_MM", "ORDERS", "CONNECTED_RT")


def escribir_excel(ruta: Path, filas: list[tuple]) -> Path:
    """Cada fila sigue el orden de `COLUMNAS`."""
    pd.DataFrame(filas, columns=list(COLUMNAS)).to_excel(ruta, sheet_name=HOJA, index=False)
    return ruta
