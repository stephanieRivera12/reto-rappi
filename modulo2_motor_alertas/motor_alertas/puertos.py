"""Contratos entre la aplicación y la infraestructura (`typing.Protocol`)."""

from collections.abc import Mapping
from datetime import datetime
from typing import Protocol

from motor_alertas.dominio.tipos import (
    Alerta,
    DatosModulo1,
    Decision,
    EntradaMotor,
    EntradaRegistro,
    GrupoAvisos,
    NombreZona,
    Pronostico,
    Referencia,
    ZonaGeografica,
    ZonaReferencia,
)


class PronosticoNoDisponible(Exception):
    """La fuente no pudo dar un pronóstico válido para las horas pedidas."""


class NotificacionFallida(Exception):
    """El notificador no pudo emitir el grupo de avisos."""


class ReferenciaInvalida(Exception):
    """Las zonas del Módulo 1 y las geográficas no se pueden unir."""


class FuentePronostico(Protocol):
    def pronosticar(
        self, zonas: tuple[ZonaReferencia, ...], horas: tuple[datetime, ...]
    ) -> Pronostico:
        """Lluvia (mm/h) por zona y hora; lanza `PronosticoNoDisponible`."""
        ...


class MotorDecision(Protocol):
    def decidir(self, entrada: EntradaMotor) -> tuple[Decision, ...]: ...


class EsquemaBD(Protocol):
    def migrar(self) -> int:
        """Deja la base en la última versión y la devuelve."""
        ...


class RepositorioReferencia(Protocol):
    def reemplazar(self, referencia: Referencia) -> None: ...

    def leer(self) -> Referencia: ...


class RepositorioAlertas(Protocol):
    def abiertas(self) -> Mapping[NombreZona, Alerta]: ...

    def guardar(self, revision_en: datetime, decisiones: tuple[Decision, ...]) -> None:
        """En una sola transacción aplica las alertas e inserta los avisos pendientes."""
        ...


class BandejaSalida(Protocol):
    def pendientes(self) -> tuple[GrupoAvisos, ...]:
        """Grupos sin enviar, por `revision_en` y luego por id."""
        ...

    def marcar_enviado(self, grupo: GrupoAvisos, enviado_en: datetime) -> None: ...

    def anotar_fallo(self, grupo: GrupoAvisos, error: str) -> None: ...


class Notificador(Protocol):
    def enviar(self, grupo: GrupoAvisos) -> None:
        """Emite el grupo como un solo mensaje; lanza `NotificacionFallida`."""
        ...


class FuenteParametrosModulo1(Protocol):
    def leer(self) -> DatosModulo1: ...


class FuenteZonas(Protocol):
    def leer(self) -> tuple[ZonaGeografica, ...]: ...


class Reloj(Protocol):
    def ahora(self) -> datetime: ...


class Pausa(Protocol):
    def esperar(self, minutos: float) -> None: ...


class Registro(Protocol):
    def registrar(self, entrada: EntradaRegistro) -> None: ...
