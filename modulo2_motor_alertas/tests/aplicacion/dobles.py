"""Dobles en memoria de los puertos, compartidos por las pruebas de aplicación."""

from collections.abc import Mapping
from dataclasses import dataclass, field, replace
from datetime import datetime

from motor_alertas.dominio.tipos import (
    Accion,
    Alerta,
    AvisoPendiente,
    CambiosAlertas,
    DatosModulo1,
    Decision,
    EntradaRegistro,
    GrupoAvisos,
    MmPorHora,
    NombreZona,
    OrigenPronostico,
    Pronostico,
    Referencia,
    ZonaGeografica,
    ZonaReferencia,
)
from motor_alertas.puertos import AlertasCambiaron, NotificacionFallida, PronosticoNoDisponible

SIN_LLUVIA = MmPorHora(0.0)
VERSION_BD = 1
ACCIONES_SOBRE_ABIERTA = frozenset({Accion.ESCALAR, Accion.SUBIR, Accion.CERRAR})


@dataclass
class Llamadas:
    """Bitácora compartida para comprobar el orden entre dobles."""

    eventos: list[str] = field(default_factory=list)


class EsquemaEnMemoria:
    def __init__(self, llamadas: Llamadas) -> None:
        self._llamadas = llamadas

    def migrar(self) -> int:
        self._llamadas.eventos.append("migrar")
        return VERSION_BD


class ReferenciaEnMemoria:
    def __init__(self, llamadas: Llamadas, referencia: Referencia | None = None) -> None:
        self._llamadas = llamadas
        self.referencia = referencia

    def reemplazar(self, referencia: Referencia) -> None:
        self._llamadas.eventos.append("reemplazar")
        self.referencia = referencia

    def leer(self) -> Referencia:
        return self.referencia


class ParametrosEnMemoria:
    def __init__(self, datos: DatosModulo1) -> None:
        self._datos = datos

    def leer(self) -> DatosModulo1:
        return self._datos


class ZonasEnMemoria:
    def __init__(self, zonas: tuple[ZonaGeografica, ...]) -> None:
        self._zonas = zonas

    def leer(self) -> tuple[ZonaGeografica, ...]:
        return self._zonas


class BandejaEnMemoria:
    """Bandeja con grupos pendientes; refleja `intentos` y `ultimo_error`."""

    def __init__(self) -> None:
        self.grupos: list[GrupoAvisos] = []
        self.enviados: list[tuple[GrupoAvisos, datetime]] = []
        self.intentos: dict[datetime, int] = {}
        self.ultimo_error: dict[datetime, str] = {}
        self._siguiente_id = 1

    def agregar(self, revision_en: datetime, decisiones: tuple[Decision, ...]) -> None:
        avisos = []
        for decision in decisiones:
            if decision.aviso is not None:
                avisos.append(AvisoPendiente(self._siguiente_id, revision_en, decision.aviso))
                self._siguiente_id += 1
        if avisos:
            self.grupos.append(GrupoAvisos(revision_en, tuple(avisos)))

    def pendientes(self) -> tuple[GrupoAvisos, ...]:
        return tuple(sorted(self.grupos, key=lambda g: g.revision_en))

    def marcar_enviado(self, grupo: GrupoAvisos, enviado_en: datetime) -> None:
        self.grupos.remove(grupo)
        self.enviados.append((grupo, enviado_en))

    def anotar_fallo(self, grupo: GrupoAvisos, error: str) -> None:
        clave = grupo.revision_en
        self.intentos[clave] = self.intentos.get(clave, 0) + 1
        self.ultimo_error[clave] = error


class AlertasEnMemoria:
    """Repositorio que guarda alertas y avisos pendientes de una sola vez."""

    def __init__(self, bandeja: BandejaEnMemoria, falla_al_guardar: bool = False) -> None:
        self._bandeja = bandeja
        self._falla = falla_al_guardar
        self.alertas: dict[NombreZona, Alerta] = {}
        self.guardados: list[datetime] = []

    def abiertas(self) -> Mapping[NombreZona, Alerta]:
        return dict(self.alertas)

    def guardar(self, cambios: CambiosAlertas) -> None:
        if self._falla:
            raise RuntimeError("disco lleno")
        if cambios.abiertas_previas != self.alertas:
            raise AlertasCambiaron("las abiertas cambiaron")
        for decision in cambios.decisiones:
            self._aplicar(decision)
        self._bandeja.agregar(cambios.revision_en, cambios.decisiones)
        self.guardados.append(cambios.revision_en)

    def _aplicar(self, decision: Decision) -> None:
        if decision.accion in ACCIONES_SOBRE_ABIERTA and decision.zona not in self.alertas:
            raise AlertasCambiaron(f"{decision.zona} no tiene alerta abierta")
        if decision.accion is Accion.CERRAR:
            del self.alertas[decision.zona]
        elif decision.alerta is not None:
            self.alertas[decision.zona] = replace(decision.alerta, id=len(self.alertas) + 1)


class FuenteEnMemoria:
    """Pronóstico fijo por zona (mm en cada hora pedida); 0 si la zona no se indica."""

    def __init__(
        self, mm_por_zona: Mapping[NombreZona, MmPorHora] | None = None, sin_dato: bool = False
    ) -> None:
        self._mm = mm_por_zona or {}
        self._sin_dato = sin_dato
        self.llamadas: list[tuple[tuple[ZonaReferencia, ...], tuple[datetime, ...]]] = []

    def pronosticar(
        self, zonas: tuple[ZonaReferencia, ...], horas: tuple[datetime, ...]
    ) -> Pronostico:
        self.llamadas.append((zonas, horas))
        if self._sin_dato:
            raise PronosticoNoDisponible("sin respuesta")
        lluvias = {
            z.nombre: {h: self._mm.get(z.nombre, SIN_LLUVIA) for h in horas} for z in zonas
        }
        return Pronostico(OrigenPronostico.VIVO, lluvias)


class MotorEspia:
    """Motor que solo cuenta sus llamadas y no decide nada."""

    def __init__(self) -> None:
        self.llamadas = 0

    def decidir(self, entrada) -> tuple[Decision, ...]:
        self.llamadas += 1
        return ()


class RelojFijo:
    def __init__(self, ahora: datetime) -> None:
        self._ahora = ahora

    def ahora(self) -> datetime:
        return self._ahora


class RegistroEnMemoria:
    def __init__(self) -> None:
        self.entradas: list[EntradaRegistro] = []

    def registrar(self, entrada: EntradaRegistro) -> None:
        self.entradas.append(entrada)

    def eventos(self) -> list[str]:
        return [e.evento for e in self.entradas]


class NotificadorEnMemoria:
    """Notificador que falla las primeras `fallos` llamadas y luego acepta."""

    def __init__(self, fallos: int = 0) -> None:
        self._fallos = fallos
        self.recibidos: list[GrupoAvisos] = []

    def enviar(self, grupo: GrupoAvisos) -> None:
        self.recibidos.append(grupo)
        if self._fallos > 0:
            self._fallos -= 1
            raise NotificacionFallida("sin conexión")
