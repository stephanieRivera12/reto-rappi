"""Tipos del dominio del motor de alertas."""

from enum import StrEnum


class Modo(StrEnum):
    VIVO = "vivo"
    REPETICION = "repeticion"


class Percentil(StrEnum):
    P80 = "p80"
    P90 = "p90"
