"""Tablas de texto alineado; cada canal decide cómo mostrar el bloque monoespaciado."""

from collections.abc import Sequence

# Línea que abre y cierra un bloque monoespaciado (Telegram lo pinta como <pre>).
MARCA_MONOESPACIO = "```"
SEPARADOR_COLUMNAS = "  "
SEPARADOR_FILAS = "\n"

Fila = Sequence[str]


def tabla(encabezado: Fila, filas: Sequence[Fila]) -> str:
    """Encabezado y filas con cada columna al ancho de su celda más larga."""
    todas = (encabezado, *filas)
    anchos = [max(len(celda) for celda in columna) for columna in zip(*todas, strict=True)]
    lineas = (_alinear(fila, anchos) for fila in todas)
    return SEPARADOR_FILAS.join((MARCA_MONOESPACIO, *lineas, MARCA_MONOESPACIO))


def _alinear(fila: Fila, anchos: Sequence[int]) -> str:
    celdas = (celda.ljust(ancho) for celda, ancho in zip(fila, anchos, strict=True))
    return SEPARADOR_COLUMNAS.join(celdas).rstrip()
