"""`BitacoraAgente` sobre el mismo archivo JSON Lines de auditoría del Módulo 2."""

from pathlib import Path

from agente_telegram.dominio.tipos import EventoAgente
from motor_alertas.adaptadores.registro_jsonl import añadir_linea_json

CAMPO_EVENTO = "evento"
CAMPO_MOMENTO = "momento"


class BitacoraJsonl:
    """Una línea por evento: el detalle va en el nivel superior y `evento`/`momento` no se pueden pisar."""

    def __init__(self, ruta: Path) -> None:
        self._ruta = ruta

    def anotar(self, evento: EventoAgente) -> None:
        añadir_linea_json(
            self._ruta,
            {
                **evento.detalle,
                CAMPO_EVENTO: evento.evento,
                CAMPO_MOMENTO: evento.momento,
            },
        )
