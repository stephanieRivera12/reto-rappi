"""Relojes y pausa de la infraestructura (`Reloj`, `Pausa`)."""

import time
from datetime import datetime, timedelta
from zoneinfo import ZoneInfo

MINUTOS_ANTES_EN_REPETICION = 30
SEGUNDOS_POR_MINUTO = 60


class RelojSistema:
    """Implementa `Reloj` con la hora real en la zona horaria dada."""

    def __init__(self, zona_horaria: ZoneInfo) -> None:
        self._zona_horaria = zona_horaria

    def ahora(self) -> datetime:
        return datetime.now(self._zona_horaria)


class RelojRepeticion:
    """Implementa `Reloj` para repetir un día: siempre media hora antes de la hora objetivo."""

    def __init__(self, objetivo: datetime) -> None:
        self._ahora = objetivo - timedelta(minutes=MINUTOS_ANTES_EN_REPETICION)

    def ahora(self) -> datetime:
        return self._ahora


class PausaSistema:
    """Implementa `Pausa` durmiendo el proceso."""

    def esperar(self, minutos: float) -> None:
        time.sleep(minutos * SEGUNDOS_POR_MINUTO)
