"""`Registro` de auditoría: una línea JSON por revisión o envío, añadida al final del archivo."""

import json
from collections.abc import Mapping
from datetime import date
from enum import Enum
from pathlib import Path

from motor_alertas.dominio.tipos import EntradaRegistro

CODIFICACION_LOG = "utf-8"
SALTO_DE_LINEA = "\n"
MODO_AÑADIR = "a"


def _serializable(valor: object) -> str:
    """Formato JSON de los valores no nativos: fechas y horas ISO-8601 y enumerados por su valor."""
    if isinstance(valor, date):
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


def añadir_linea_json(ruta: Path, campos: Mapping[str, object]) -> None:
    """Añade una línea JSON al final del archivo (lo crea, con su carpeta, si falta).

    Es el único escritor del archivo de auditoría: lo comparten el Módulo 2 y el agente.
    """
    linea = json.dumps(campos, default=_serializable, ensure_ascii=False)
    ruta.parent.mkdir(parents=True, exist_ok=True)
    with ruta.open(MODO_AÑADIR, encoding=CODIFICACION_LOG) as archivo:
        archivo.write(linea + SALTO_DE_LINEA)


class RegistroJsonl:
    """Implementa `Registro` sobre un archivo JSON Lines."""

    def __init__(self, ruta: Path) -> None:
        self._ruta = ruta

    def registrar(self, entrada: EntradaRegistro) -> None:
        añadir_linea_json(self._ruta, _campos(entrada))
