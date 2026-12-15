"""Tablas de texto alineado; cada canal decide cómo mostrar el bloque monoespaciado."""

from collections.abc import Iterable, Sequence

# Línea que abre y cierra un bloque monoespaciado (Telegram lo pinta como <pre>).
MARCA_MONOESPACIO = "```"
SEPARADOR_COLUMNAS = "  "
SEPARADOR_FILAS = "\n"
GUION_PIE = "-"

Fila = Sequence[str]


def tabla(encabezado: Fila, filas: Sequence[Fila]) -> str:
    """Encabezado y filas con cada columna al ancho de su celda más larga."""
    anchos = _anchos((encabezado, *filas))
    lineas = (_alinear(fila, anchos) for fila in (encabezado, *filas))
    return _bloque(lineas)


def tabla_con_pie(encabezado: Fila, filas: Sequence[Fila], pie: Fila) -> str:
    """Como `tabla`, con una fila de total separada por guiones (tres partes distintas de una tabla)."""
    anchos = _anchos((encabezado, *filas, pie))
    cuerpo = (_alinear(fila, anchos) for fila in (encabezado, *filas))
    separador = GUION_PIE * (sum(anchos) + len(SEPARADOR_COLUMNAS) * (len(anchos) - 1))
    return _bloque((*cuerpo, separador, _alinear(pie, anchos)))


def _anchos(todas: Sequence[Fila]) -> list[int]:
    return [max(len(celda) for celda in columna) for columna in zip(*todas, strict=True)]


def _bloque(lineas: Iterable[str]) -> str:
    return SEPARADOR_FILAS.join((MARCA_MONOESPACIO, *lineas, MARCA_MONOESPACIO))


def _alinear(fila: Fila, anchos: Sequence[int]) -> str:
    celdas = (celda.ljust(ancho) for celda, ancho in zip(fila, anchos, strict=True))
    return SEPARADOR_COLUMNAS.join(celdas).rstrip()
