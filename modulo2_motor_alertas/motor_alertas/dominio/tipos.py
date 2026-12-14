"""Tipos del dominio del motor de alertas."""

from collections.abc import Mapping
from dataclasses import dataclass
from datetime import datetime
from enum import StrEnum
from typing import NewType

NombreZona = NewType("NombreZona", str)
MmPorHora = NewType("MmPorHora", float)
Ratio = NewType("Ratio", float)
Mxn = NewType("Mxn", float)


class Modo(StrEnum):
    VIVO = "vivo"
    REPETICION = "repeticion"


class Percentil(StrEnum):
    P80 = "p80"
    P90 = "p90"


class NivelRiesgo(StrEnum):
    MEDIO = "MEDIO"
    ALTO = "ALTO"


class TipoAviso(StrEnum):
    ABRE = "abre"
    ESCALA = "escala"
    SUBE = "sube"
    CIERRA = "cierra"


class Accion(StrEnum):
    ABRIR = "abrir"
    ESCALAR = "escalar"
    SUBIR = "subir"
    CERRAR = "cerrar"
    NADA = "nada"


class OrigenPronostico(StrEnum):
    VIVO = "vivo"
    REPETICION = "repeticion"
    RESPALDO = "respaldo"


@dataclass(frozen=True, slots=True)
class ParametrosModulo1:
    version_esquema: str
    corte_saturacion: Ratio
    variacion_p80_pct: float
    variacion_p90_pct: float
    pago_normal_mxn: Mxn
    pago_recargo_mxn: Mxn
    repartidores_recargo_pct: float
    pago_alto_mxn: Mxn
    repartidores_alto_pct: float
    pago_tope_mxn: Mxn

    def variacion_pct(self, percentil: Percentil) -> float:
        """Variación de la proyección (%) del percentil elegido."""
        if percentil is Percentil.P90:
            return self.variacion_p90_pct
        return self.variacion_p80_pct


@dataclass(frozen=True, slots=True)
class ZonaReferencia:
    nombre: NombreZona
    lat: float
    lon: float
    poligono_wkt: str
    pendiente_pico: float
    pendiente_fuera_pico: float
    base_por_hora: tuple[Ratio, ...]
    horas_pico: frozenset[int]
    secundarias: tuple[NombreZona, ...]


@dataclass(frozen=True, slots=True)
class Referencia:
    parametros: ParametrosModulo1
    zonas: tuple[ZonaReferencia, ...]

    def zona(self, nombre: NombreZona) -> ZonaReferencia:
        """Zona por nombre; KeyError si no existe."""
        for zona in self.zonas:
            if zona.nombre == nombre:
                return zona
        raise KeyError(nombre)


@dataclass(frozen=True, slots=True)
class Politica:
    percentil: Percentil
    horizonte_h: int
    paso_subida_mxn: Mxn
    minutos_para_actuar: int


@dataclass(frozen=True, slots=True)
class Pronostico:
    origen: OrigenPronostico
    lluvias: Mapping[NombreZona, Mapping[datetime, MmPorHora]]


@dataclass(frozen=True, slots=True)
class Proyeccion:
    zona: NombreZona
    hora: datetime
    mm: MmPorHora
    ratio: Ratio
    nivel: NivelRiesgo | None
    pago: Mxn | None

    @property
    def es_seca(self) -> bool:
        """Sin lluvia: no hay alerta posible."""
        return self.mm == 0
