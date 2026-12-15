"""Dobles de prueba de los puertos del agente."""

from collections.abc import Iterable, Mapping
from datetime import date, datetime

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
    TipoEnvio,
)
from agente_telegram.puertos import PublicacionFallida
from motor_alertas.dominio.tipos import MmPorHora, NombreZona, Referencia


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


class CanalQueFallaAntesDeFuncionar(CanalEspia):
    """Falla las primeras `fallos` veces y después publica."""

    def __init__(self, fallos: int) -> None:
        super().__init__()
        self._fallos = fallos

    def publicar(self, texto: TextoMensaje) -> IdMensajeCanal:
        if self._fallos:
            self._fallos -= 1
            raise PublicacionFallida("canal caído")
        return super().publicar(texto)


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
        return any(
            e.tipo is TipoEnvio.RESUMEN and e.fecha_resumen == fecha for e in self.envios
        )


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


class AlertasDelDiaFijas:
    def __init__(self, alertas: tuple[AlertaDelDia, ...]) -> None:
        self._alertas = alertas
        self.fechas: list[date] = []

    def del_dia(self, fecha: date) -> tuple[AlertaDelDia, ...]:
        self.fechas.append(fecha)
        return self._alertas


class ImpactoRealFijo:
    def __init__(self, reales: Mapping[tuple[NombreZona, datetime], RealDeHora]) -> None:
        self._reales = reales
        self.zonas: list[tuple[NombreZona, ...]] = []

    def reales(
        self, fecha: date, zonas: tuple[NombreZona, ...]
    ) -> Mapping[tuple[NombreZona, datetime], RealDeHora]:
        self.zonas.append(zonas)
        return self._reales


class ReferenciaFija:
    def __init__(self, referencia: Referencia) -> None:
        self._referencia = referencia

    def leer(self) -> Referencia:
        return self._referencia


class HistoricoFijo:
    def __init__(self, filas: tuple[FilaHistorica, ...]) -> None:
        self._filas = filas

    def filas(self) -> tuple[FilaHistorica, ...]:
        return self._filas


class SimilaresGuardados:
    def __init__(self) -> None:
        self.guardados: Mapping[ClaveSimilar, EventosSimilares] = {}

    def reemplazar(self, similares: Mapping[ClaveSimilar, EventosSimilares]) -> None:
        self.guardados = dict(similares)
