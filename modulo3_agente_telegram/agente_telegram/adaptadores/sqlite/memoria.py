"""Memoria de lo publicado en el canal (`envios_canal`).

Un segundo resumen para la misma fecha lo rechaza el índice único `un_resumen_por_dia`:
`anotar` lanza `sqlite3.IntegrityError` y no guarda ningún envío del lote (es una sola transacción).
"""

import sqlite3
from collections.abc import Callable
from datetime import date, datetime
from operator import attrgetter
from pathlib import Path

from agente_telegram.dominio.tipos import (
    EnvioCanal,
    IdMensajeCanal,
    OrigenTexto,
    TipoEnvio,
)
from motor_alertas.adaptadores.sqlite.conexion import consulta, transaccion
from motor_alertas.dominio.tipos import Mxn, NivelRiesgo, NombreZona

# `julianday` entiende ISO-8601 con desfase horario: compara instantes, no texto.
SQL_RECIENTES = """
SELECT * FROM envios_canal WHERE julianday(publicado_en) >= julianday(?)
ORDER BY publicado_en, id
"""
SQL_ANOTAR = """
INSERT INTO envios_canal (tipo, zona, nivel, pago_a_mxn, fecha_resumen, origen_texto,
                          id_mensaje_canal, publicado_en)
VALUES (?, ?, ?, ?, ?, ?, ?, ?)
"""
SQL_RESUMEN_ENVIADO = "SELECT 1 FROM envios_canal WHERE tipo = ? AND fecha_resumen = ?"


def _si_hay[T, R](valor: T | None, convertir: Callable[[T], R]) -> R | None:
    return None if valor is None else convertir(valor)


def _parametros(envio: EnvioCanal) -> tuple[object, ...]:
    return (
        envio.tipo.value,
        envio.zona,
        _si_hay(envio.nivel, attrgetter("value")),
        envio.pago_a,
        _si_hay(envio.fecha_resumen, date.isoformat),
        envio.origen.value,
        envio.id_mensaje,
        envio.publicado_en.isoformat(),
    )


def _envio(fila: sqlite3.Row) -> EnvioCanal:
    return EnvioCanal(
        tipo=TipoEnvio(fila["tipo"]),
        zona=_si_hay(fila["zona"], NombreZona),
        nivel=_si_hay(fila["nivel"], NivelRiesgo),
        pago_a=_si_hay(fila["pago_a_mxn"], Mxn),
        fecha_resumen=_si_hay(fila["fecha_resumen"], date.fromisoformat),
        origen=OrigenTexto(fila["origen_texto"]),
        id_mensaje=_si_hay(fila["id_mensaje_canal"], IdMensajeCanal),
        publicado_en=datetime.fromisoformat(fila["publicado_en"]),
    )


class SqliteMemoriaEnvios:
    def __init__(self, ruta: Path) -> None:
        self._ruta = ruta

    def recientes(self, desde: datetime) -> tuple[EnvioCanal, ...]:
        with consulta(self._ruta) as conexion:
            filas = conexion.execute(SQL_RECIENTES, (desde.isoformat(),)).fetchall()
        return tuple(_envio(f) for f in filas)

    def anotar(self, envios: tuple[EnvioCanal, ...]) -> None:
        """Todo el lote o nada; un resumen repetido para la misma fecha lanza `sqlite3.IntegrityError`."""
        with transaccion(self._ruta) as conexion:
            conexion.executemany(SQL_ANOTAR, [_parametros(e) for e in envios])

    def resumen_enviado(self, fecha: date) -> bool:
        with consulta(self._ruta) as conexion:
            fila = conexion.execute(
                SQL_RESUMEN_ENVIADO, (TipoEnvio.RESUMEN.value, fecha.isoformat())
            ).fetchone()
        return fila is not None
