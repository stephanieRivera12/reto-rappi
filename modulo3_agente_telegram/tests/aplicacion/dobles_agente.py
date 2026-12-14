"""Dobles de prueba de los puertos del agente."""

from collections.abc import Iterable
from datetime import date, datetime

from agente_telegram.dominio.tipos import (
    Alucinacion,
    EnvioCanal,
    EventoAgente,
    EventosSimilares,
    IdMensajeCanal,
    Redaccion,
    SolicitudRedaccion,
    TextoMensaje,
)
from agente_telegram.puertos import PublicacionFallida
from motor_alertas.dominio.tipos import MmPorHora, NombreZona


class RelojFijoAgente:
    def __init__(self, ahora: datetime) -> None:
        self._ahora = ahora

    def ahora(self) -> datetime:
        return self._ahora


class RedactorGuionado:
    """Devuelve o lanza, en orden, lo guionado; guarda las solicitudes recibidas."""

    def __init__(self, respuestas: Iterable[Redaccion | Exception]) -> None:
        self._respuestas = iter(respuestas)
        self.solicitudes: list[SolicitudRedaccion] = []

    def redactar(self, solicitud: SolicitudRedaccion) -> Redaccion:
        self.solicitudes.append(solicitud)
        respuesta = next(self._respuestas)
        if isinstance(respuesta, Exception):
            raise respuesta
        return respuesta


class CanalEspia:
    def __init__(self) -> None:
        self.publicados: list[TextoMensaje] = []

    def publicar(self, texto: TextoMensaje) -> IdMensajeCanal:
        self.publicados.append(texto)
        return IdMensajeCanal(f"m{len(self.publicados)}")


class CanalQueFalla:
    def publicar(self, texto: TextoMensaje) -> IdMensajeCanal:
        raise PublicacionFallida("canal caído")


class MemoriaEnLista:
    def __init__(self, previos: tuple[EnvioCanal, ...] = ()) -> None:
        self.envios: list[EnvioCanal] = list(previos)
        self.desde: list[datetime] = []

    def recientes(self, desde: datetime) -> tuple[EnvioCanal, ...]:
        self.desde.append(desde)
        return tuple(self.envios)

    def anotar(self, envios: tuple[EnvioCanal, ...]) -> None:
        self.envios.extend(envios)

    def resumen_enviado(self, fecha: date) -> bool:
        return False


class AlucinacionesEnLista:
    def __init__(self) -> None:
        self.guardadas: list[Alucinacion] = []

    def guardar(self, alucinacion: Alucinacion) -> None:
        self.guardadas.append(alucinacion)


class BitacoraEnLista:
    def __init__(self) -> None:
        self.eventos: list[EventoAgente] = []

    def anotar(self, evento: EventoAgente) -> None:
        self.eventos.append(evento)

    def nombres(self) -> list[str]:
        return [e.evento for e in self.eventos]


class SimilaresFijos:
    def __init__(self, por_zona: dict[str, EventosSimilares] | None = None) -> None:
        self._por_zona = por_zona or {}
        self.llamadas: list[tuple[NombreZona, datetime, MmPorHora]] = []

    def similares(self, zona: NombreZona, hora: datetime, mm: MmPorHora) -> EventosSimilares | None:
        self.llamadas.append((zona, hora, mm))
        return self._por_zona.get(zona)
