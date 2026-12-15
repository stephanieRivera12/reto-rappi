"""Tipos del dominio del agente de Telegram."""

from collections.abc import Mapping
from dataclasses import dataclass
from datetime import date, datetime
from enum import StrEnum
from typing import NewType

from motor_alertas.dominio.tipos import MmPorHora, Mxn, NivelRiesgo, NombreZona, Ratio

TextoMensaje = NewType("TextoMensaje", str)
NombreModelo = NewType("NombreModelo", str)
IdMensajeCanal = NewType("IdMensajeCanal", str)
Segundos = NewType("Segundos", float)


class OrigenTexto(StrEnum):
    LLM = "llm"
    LLM_CORREGIDO = "llm_corregido"
    PLANTILLA_ALUCINACION = "plantilla_alucinacion"
    PLANTILLA_FALLO_LLM = "plantilla_fallo_llm"


class BandaLluvia(StrEnum):
    LIGERA = "ligera"
    MODERADA = "moderada"
    FUERTE = "fuerte"


class TipoEnvio(StrEnum):
    """Valores de `TipoAviso` del Módulo 2 más el resumen diario; una prueba vigila que no se desfasen."""

    ABRE = "abre"
    ESCALA = "escala"
    SUBE = "sube"
    CIERRA = "cierra"
    RESUMEN = "resumen"


class TipoSolicitud(StrEnum):
    """Elige el prompt."""

    ALERTA = "alerta"
    RESUMEN = "resumen"


@dataclass(frozen=True, slots=True)
class Cifra:
    etiqueta: str
    texto: str
    obligatoria: bool


@dataclass(frozen=True, slots=True)
class EventosSimilares:
    horas_parecidas: int
    horas_saturadas: int
    ratio_mediano: Ratio


@dataclass(frozen=True, slots=True)
class ContextoGrupo:
    eventos: Mapping[NombreZona, EventosSimilares | None]


@dataclass(frozen=True, slots=True)
class Correccion:
    faltan: tuple[str, ...]
    sobran: tuple[str, ...]


@dataclass(frozen=True, slots=True)
class SolicitudRedaccion:
    """`datos` es el JSON del spec §6.12 sin `correccion`; el adaptador la añade al serializar."""

    tipo: TipoSolicitud
    datos: Mapping[str, object]
    cifras: tuple[Cifra, ...]
    correccion: Correccion | None = None


@dataclass(frozen=True, slots=True)
class Redaccion:
    texto: TextoMensaje
    modelo: NombreModelo
    tokens_entrada: int
    tokens_salida: int


@dataclass(frozen=True, slots=True)
class ResultadoVerificacion:
    faltantes: tuple[Cifra, ...]
    inventadas: tuple[str, ...]

    @property
    def valido(self) -> bool:
        """No falta ninguna cifra obligatoria ni sobra una inventada."""
        return not self.faltantes and not self.inventadas


@dataclass(frozen=True, slots=True)
class Alucinacion:
    revision_en: datetime
    zonas: tuple[NombreZona, ...]
    modelo: NombreModelo
    intento: int
    texto_llm: TextoMensaje
    verificacion: ResultadoVerificacion
    creada_en: datetime


@dataclass(frozen=True, slots=True)
class EnvioCanal:
    tipo: TipoEnvio
    zona: NombreZona | None
    nivel: NivelRiesgo | None
    pago_a: Mxn | None
    fecha_resumen: date | None
    origen: OrigenTexto
    id_mensaje: IdMensajeCanal | None
    publicado_en: datetime


@dataclass(frozen=True, slots=True)
class AlertaDelDia:
    zona: NombreZona
    hora: datetime
    nivel: NivelRiesgo
    mm: MmPorHora
    ratio: Ratio


@dataclass(frozen=True, slots=True)
class RealDeHora:
    mm: MmPorHora
    ratio: Ratio | None


@dataclass(frozen=True, slots=True)
class ImpactoAlerta:
    alerta: AlertaDelDia
    real: RealDeHora | None
    saturo: bool | None
    falso_positivo: bool | None
    acierto: bool | None = None


@dataclass(frozen=True, slots=True)
class ImpactoDia:
    fecha: date
    impactos: tuple[ImpactoAlerta, ...]
    con_ratio_real: bool


@dataclass(frozen=True, slots=True)
class HoraDelDia:
    """Promedios de las alertas de una hora; los reales son None si ninguna trae el dato."""

    hora: datetime
    ratio_proyectado: Ratio
    ratio_real: Ratio | None
    mm_pronosticada: MmPorHora
    mm_real: MmPorHora | None


@dataclass(frozen=True, slots=True)
class Desviacion:
    alerta: AlertaDelDia
    ratio_real: Ratio

    @property
    def magnitud(self) -> float:
        return abs(self.alerta.ratio - self.ratio_real)


@dataclass(frozen=True, slots=True)
class AgregadoDia:
    por_hora: tuple[HoraDelDia, ...]
    promedio_proyectado: Ratio | None
    promedio_real: Ratio | None
    desviaciones: tuple[Desviacion, ...]


@dataclass(frozen=True, slots=True)
class PoliticaReintentos:
    reintentos: int
    base: Segundos
    maximo: Segundos


@dataclass(frozen=True, slots=True)
class EventoAgente:
    evento: str
    momento: datetime
    detalle: Mapping[str, object]


@dataclass(frozen=True, slots=True)
class RespaldoRedaccion:
    """Lo que se necesita si el LLM no entrega un texto válido: la plantilla y a qué revisión y zonas pertenece."""

    plantilla_texto: TextoMensaje
    revision_en: datetime
    zonas: tuple[NombreZona, ...]
