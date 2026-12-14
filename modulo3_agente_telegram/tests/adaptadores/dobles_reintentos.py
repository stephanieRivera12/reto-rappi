"""Dobles para probar `ConReintentos` y los adaptadores que lo usan (LLM, Telegram)."""

from datetime import datetime

from agente_telegram.adaptadores.reintentos import ConReintentos, EntornoReintentos, ServicioRemoto
from agente_telegram.dominio.tipos import EventoAgente, PoliticaReintentos, Segundos

SEGUNDOS_POR_MINUTO = 60
MOMENTO_FIJO = datetime(2026, 3, 12, 19, 0)
BASE_S = Segundos(1)
MAXIMO_S = Segundos(16)


class PausaEspia:
    """No espera: guarda cada espera pedida (en minutos, como el puerto `Pausa` del Módulo 2)."""

    def __init__(self) -> None:
        self.minutos: list[float] = []

    def esperar(self, minutos: float) -> None:
        self.minutos.append(minutos)

    @property
    def segundos(self) -> list[float]:
        return [minutos * SEGUNDOS_POR_MINUTO for minutos in self.minutos]


class BitacoraEspia:
    def __init__(self) -> None:
        self.eventos: list[EventoAgente] = []

    def anotar(self, evento: EventoAgente) -> None:
        self.eventos.append(evento)


class RelojQuieto:
    def ahora(self) -> datetime:
        return MOMENTO_FIJO


def con_reintentos_espia(
    reintentos: int, servicio: ServicioRemoto = ServicioRemoto.LLM
) -> tuple[ConReintentos, PausaEspia, BitacoraEspia]:
    """`ConReintentos` con base 1 s y máximo 16 s, más la pausa y la bitácora que observa la prueba."""
    pausa, bitacora = PausaEspia(), BitacoraEspia()
    politica = PoliticaReintentos(reintentos=reintentos, base=BASE_S, maximo=MAXIMO_S)
    entorno = EntornoReintentos(pausa=pausa, bitacora=bitacora, reloj=RelojQuieto())
    return ConReintentos(politica, servicio, entorno), pausa, bitacora
