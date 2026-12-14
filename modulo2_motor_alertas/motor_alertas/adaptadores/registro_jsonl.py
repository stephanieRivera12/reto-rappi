"""`Registro` de auditoría: una línea JSON por revisión o envío, añadida al final del archivo."""

import json
from datetime import datetime
from enum import Enum
from pathlib import Path

from motor_alertas.dominio.tipos import EntradaRegistro

CODIFICACION_LOG = "utf-8"
SALTO_DE_LINEA = "\n"
MODO_AÑADIR = "a"


def _serializable(valor: object) -> str:
    """Formato JSON de los valores no nativos: fechas ISO-8601 y enumerados por su valor."""
    if isinstance(valor, datetime):
        return valor.isoformat()
    if isinstance(valor, Enum):
        return valor.value
    raise TypeError(valor)


def _campos(entrada: EntradaRegistro) -> dict[str, object]:
    decision = entrada.decision
    proyeccion = decision.proyeccion if decision else None
    return {
        "revision_en": entrada.revision_en,
        "hora_objetivo": entrada.hora_objetivo,
        "origen": entrada.origen,
        "zona": decision.zona if decision else None,
        "mm": proyeccion.mm if proyeccion else None,
        "ratio": proyeccion.ratio if proyeccion else None,
        "nivel": proyeccion.nivel if proyeccion else None,
        "accion": decision.accion if decision else None,
        "motivo": decision.motivo if decision else None,
        "evento": entrada.evento,
    }


class RegistroJsonl:
    """Implementa `Registro` sobre un archivo JSON Lines."""

    def __init__(self, ruta: Path) -> None:
        self._ruta = ruta

    def registrar(self, entrada: EntradaRegistro) -> None:
        linea = json.dumps(_campos(entrada), default=_serializable, ensure_ascii=False)
        self._ruta.parent.mkdir(parents=True, exist_ok=True)
        with self._ruta.open(MODO_AÑADIR, encoding=CODIFICACION_LOG) as archivo:
            archivo.write(linea + SALTO_DE_LINEA)
