"""Contratos entre la aplicación del agente y la infraestructura (`typing.Protocol`)."""

from collections.abc import Mapping
from datetime import date, datetime
from typing import Protocol

from agente_telegram.dominio.similares import ClaveSimilar, FilaHistorica
from agente_telegram.dominio.tipos import (
    AlertaDelDia,
    Alucinacion,
    EnvioCanal,
    EventoAgente,
    EventosSimilares,
    IdMensajeCanal,
    Redaccion,
    RealDeHora,
    SolicitudRedaccion,
    TextoMensaje,
)
from motor_alertas.dominio.tipos import MmPorHora, NombreZona


class RedaccionFallida(Exception):
    """El LLM no dio un texto: cuota, tiempo, respuesta vacía o bloqueada."""


class PublicacionFallida(Exception):
    """El canal no pudo publicar el mensaje."""


class RedactorMensaje(Protocol):
    def redactar(self, solicitud: SolicitudRedaccion) -> Redaccion:
        """Lanza `RedaccionFallida`."""
        ...


class CanalMensajeria(Protocol):
    def publicar(self, texto: TextoMensaje) -> IdMensajeCanal:
        """Lanza `PublicacionFallida`."""
        ...


class RepositorioAlucinaciones(Protocol):
    def guardar(self, alucinacion: Alucinacion) -> None: ...


class MemoriaEnvios(Protocol):
    def recientes(self, desde: datetime) -> tuple[EnvioCanal, ...]: ...

    def anotar(self, envios: tuple[EnvioCanal, ...]) -> None: ...

    def resumen_enviado(self, fecha: date) -> bool: ...


class FuenteEventosSimilares(Protocol):
    def similares(
        self, zona: NombreZona, hora: datetime, mm: MmPorHora
    ) -> EventosSimilares | None: ...


class FuenteAlertasDelDia(Protocol):
    def del_dia(self, fecha: date) -> tuple[AlertaDelDia, ...]: ...


class FuenteImpactoReal(Protocol):
    def reales(
        self, fecha: date, zonas: tuple[NombreZona, ...]
    ) -> Mapping[tuple[NombreZona, datetime], RealDeHora]: ...


class BitacoraAgente(Protocol):
    def anotar(self, evento: EventoAgente) -> None: ...


class FuenteHistorico(Protocol):
    def filas(self) -> tuple[FilaHistorica, ...]: ...


class RepositorioSimilares(Protocol):
    def reemplazar(self, similares: Mapping[ClaveSimilar, EventosSimilares]) -> None: ...
