"""Reintentos con backoff exponencial compartidos por los adaptadores de red (LLM y Telegram)."""

from collections.abc import Callable
from dataclasses import dataclass
from enum import StrEnum

from agente_telegram.dominio.reintentos import espera_backoff
from agente_telegram.dominio.tipos import EventoAgente, PoliticaReintentos, Segundos
from agente_telegram.puertos import BitacoraAgente
from motor_alertas.puertos import Pausa, Reloj

EVENTO_REINTENTO = "reintento"
CAMPO_SERVICIO = "servicio"
CAMPO_INTENTO = "intento"
CAMPO_ESPERA_S = "espera_s"
CAMPO_MOTIVO = "motivo"
SEGUNDOS_POR_MINUTO = 60
SIN_ESPERA_MINIMA = Segundos(0)


class ServicioRemoto(StrEnum):
    LLM = "llm"
    TELEGRAM = "telegram"


class ErrorTransitorio(Exception):
    """Falla que puede pasar sola (cuota, 5xx, red, tiempo). El mensaje es el motivo: sin URL ni secretos."""

    def __init__(self, motivo: str, espera_minima: Segundos = SIN_ESPERA_MINIMA) -> None:
        super().__init__(motivo)
        self.espera_minima = espera_minima


@dataclass(frozen=True, slots=True)
class EntornoReintentos:
    """Efectos que usa `ConReintentos`: esperar y dejar constancia de cada reintento."""

    pausa: Pausa
    bitacora: BitacoraAgente
    reloj: Reloj


class ConReintentos:
    def __init__(
        self, politica: PoliticaReintentos, servicio: ServicioRemoto, entorno: EntornoReintentos
    ) -> None:
        self._politica = politica
        self._servicio = servicio
        self._entorno = entorno

    def ejecutar[T](self, operacion: Callable[[], T]) -> T:
        """Reintenta solo `ErrorTransitorio`; al agotar los reintentos deja salir el último."""
        for intento in range(self._politica.reintentos):
            try:
                return operacion()
            except ErrorTransitorio as error:
                self._esperar(intento, error)
        return operacion()

    def _esperar(self, intento: int, error: ErrorTransitorio) -> None:
        espera = self._espera(intento, error)
        self._anotar(intento, espera, error)
        self._entorno.pausa.esperar(espera / SEGUNDOS_POR_MINUTO)

    def _espera(self, intento: int, error: ErrorTransitorio) -> Segundos:
        """La mayor entre el backoff y la que pide el servicio, sin pasar del máximo."""
        espera = max(error.espera_minima, espera_backoff(intento, self._politica))
        return Segundos(min(self._politica.maximo, espera))

    def _anotar(self, intento: int, espera: Segundos, error: ErrorTransitorio) -> None:
        detalle = {
            CAMPO_SERVICIO: self._servicio.value,
            CAMPO_INTENTO: intento + 1,  # el intento que falló, contando desde 1
            CAMPO_ESPERA_S: espera,
            CAMPO_MOTIVO: str(error),
        }
        self._entorno.bitacora.anotar(
            EventoAgente(EVENTO_REINTENTO, self._entorno.reloj.ahora(), detalle)
        )
