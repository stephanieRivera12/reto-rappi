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
    """Niveles en orden creciente de gravedad (el orden de declaración manda)."""

    BAJO = "BAJO"
    MEDIO = "MEDIO"
    ALTO = "ALTO"
    CRITICO = "CRITICO"

    def supera(self, otro: "NivelRiesgo") -> bool:
        """Estrictamente más grave que `otro`."""
        niveles = tuple(NivelRiesgo)
        return niveles.index(self) > niveles.index(otro)

    @property
    def sube_pago(self) -> bool:
        """Solo ALTO y CRITICO suben el pago a repartidores."""
        return self in _NIVELES_QUE_SUBEN_PAGO


_NIVELES_QUE_SUBEN_PAGO = frozenset({NivelRiesgo.ALTO, NivelRiesgo.CRITICO})


@dataclass(frozen=True, slots=True)
class Riesgo:
    """Un nivel de riesgo y si la política lo tiene activado."""

    nivel: NivelRiesgo
    activo: bool


RIESGOS_TODOS_ACTIVOS = tuple(Riesgo(nivel, True) for nivel in NivelRiesgo)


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
    riesgos: tuple[Riesgo, ...] = RIESGOS_TODOS_ACTIVOS

    def esta_activo(self, nivel: NivelRiesgo) -> bool:
        """El nivel figura en la política y está activado."""
        return any(r.activo for r in self.riesgos if r.nivel is nivel)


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


@dataclass(frozen=True, slots=True)
class Alerta:
    """Alerta abierta de una zona; `earnings_mxn` es None mientras esté en MEDIO."""

    id: int | None
    zona: NombreZona
    nivel: NivelRiesgo
    mm: MmPorHora
    ratio: Ratio
    earnings_mxn: Mxn | None
    abierta_en: datetime
    actualizada_en: datetime


@dataclass(frozen=True, slots=True)
class Aviso:
    zona: NombreZona
    tipo: TipoAviso
    nivel: NivelRiesgo
    nivel_anterior: NivelRiesgo | None
    mm: MmPorHora
    ratio: Ratio
    pago_de: Mxn
    pago_a: Mxn | None
    secundarias: tuple[NombreZona, ...]
    horizonte_h: int
    minutos_para_actuar: int


@dataclass(frozen=True, slots=True)
class Decision:
    """Resultado de una zona; `alerta` es el estado resultante (o la que se cierra)."""

    zona: NombreZona
    accion: Accion
    proyeccion: Proyeccion
    alerta: Alerta | None
    aviso: Aviso | None
    motivo: str


@dataclass(frozen=True, slots=True)
class CambiosAlertas:
    """Decisiones de una revisión y las alertas abiertas en las que se basaron."""

    revision_en: datetime
    decisiones: tuple[Decision, ...]
    abiertas_previas: Mapping[NombreZona, Alerta]


@dataclass(frozen=True, slots=True)
class EntradaMotor:
    referencia: Referencia
    politica: Politica
    pronostico: Pronostico
    abiertas: Mapping[NombreZona, Alerta]
    ahora: datetime


@dataclass(frozen=True, slots=True)
class FuncionZona:
    """Función de ratio de una zona tal como la entrega el Módulo 1 (sin geografía)."""

    base_por_hora: tuple[Ratio, ...]
    horas_pico: frozenset[int]
    pendiente_pico: float
    pendiente_fuera_pico: float
    secundarias: tuple[NombreZona, ...]


@dataclass(frozen=True, slots=True)
class DatosModulo1:
    parametros: ParametrosModulo1
    funciones: Mapping[NombreZona, FuncionZona]


@dataclass(frozen=True, slots=True)
class ZonaGeografica:
    nombre: NombreZona
    lat: float
    lon: float
    poligono_wkt: str
    reparada: bool


@dataclass(frozen=True, slots=True)
class AvisoPendiente:
    """Aviso guardado en la bandeja; `id_mensaje` viaja para descartar duplicados."""

    id_mensaje: int
    revision_en: datetime
    aviso: Aviso


@dataclass(frozen=True, slots=True)
class GrupoAvisos:
    """Avisos de una misma revisión: se emiten como un solo mensaje."""

    revision_en: datetime
    avisos: tuple[AvisoPendiente, ...]


@dataclass(frozen=True, slots=True)
class EntradaRegistro:
    """Una línea de auditoría; `decision` y `origen` son None si no hubo decisión."""

    revision_en: datetime
    hora_objetivo: datetime
    origen: OrigenPronostico | None
    decision: Decision | None
    evento: str


@dataclass(frozen=True, slots=True)
class ResumenPreparacion:
    version_bd: int
    zonas: int
    poligonos_reparados: tuple[NombreZona, ...]
    version_esquema: str


@dataclass(frozen=True, slots=True)
class ResultadoRevision:
    hora_objetivo: datetime
    decisiones: tuple[Decision, ...]
    sin_dato: bool

    @property
    def avisos(self) -> tuple[Aviso, ...]:
        """Avisos que produjeron las decisiones, en el orden de las zonas."""
        return tuple(d.aviso for d in self.decisiones if d.aviso is not None)


@dataclass(frozen=True, slots=True)
class ResultadoDespacho:
    enviados: int
    pendientes: int
