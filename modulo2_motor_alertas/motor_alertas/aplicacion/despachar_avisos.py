"""Despacho de la bandeja de salida: emite los grupos pendientes en orden."""

from dataclasses import dataclass

from motor_alertas.dominio.proyeccion import hora_objetivo
from motor_alertas.dominio.tipos import EntradaRegistro, GrupoAvisos, ResultadoDespacho
from motor_alertas.puertos import (
    BandejaSalida,
    NotificacionFallida,
    Notificador,
    Registro,
    Reloj,
)

EVENTO_ENVIADO = "enviado"
EVENTO_FALLO_ENVIO = "fallo_envio"


@dataclass(frozen=True, slots=True)
class DependenciasDespacho:
    bandeja: BandejaSalida
    notificador: Notificador
    reloj: Reloj
    registro: Registro


class DespacharAvisos:
    def __init__(self, dependencias: DependenciasDespacho) -> None:
        self._d = dependencias

    def ejecutar(self) -> ResultadoDespacho:
        """Envía cada grupo en orden; ante un fallo lo anota y deja el resto pendiente."""
        pendientes = self._d.bandeja.pendientes()
        enviados = 0
        for grupo in pendientes:
            if not self._enviar(grupo):
                break
            enviados += 1
        return ResultadoDespacho(enviados, len(pendientes) - enviados)

    def _enviar(self, grupo: GrupoAvisos) -> bool:
        try:
            self._d.notificador.enviar(grupo)
        except NotificacionFallida as error:
            self._d.bandeja.anotar_fallo(grupo, str(error))
            self._registrar(grupo, EVENTO_FALLO_ENVIO)
            return False
        self._d.bandeja.marcar_enviado(grupo, self._d.reloj.ahora())
        self._registrar(grupo, EVENTO_ENVIADO)
        return True

    def _registrar(self, grupo: GrupoAvisos, evento: str) -> None:
        entrada = EntradaRegistro(
            grupo.revision_en, hora_objetivo(grupo.revision_en), None, None, evento
        )
        self._d.registro.registrar(entrada)
