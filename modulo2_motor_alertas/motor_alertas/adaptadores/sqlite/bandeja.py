"""Bandeja de salida (outbox): avisos guardados que aún no se emiten.

Cada instancia reserva los mensajes que entrega para que otro proceso sobre la misma base no
los envíe a la vez. La reserva se suelta al marcar el envío o el fallo, y caduca sola si el
proceso muere antes.
"""

import sqlite3
import time
from datetime import datetime, timedelta
from itertools import groupby
from pathlib import Path
from uuid import uuid4

from motor_alertas.adaptadores.sqlite.aviso_json import desde_json
from motor_alertas.adaptadores.sqlite.conexion import transaccion
from motor_alertas.dominio.tipos import AvisoPendiente, GrupoAvisos

CADUCIDAD_RESERVA = timedelta(minutes=5)

SQL_PENDIENTES = """
SELECT m.id, m.revision_en, m.aviso_json FROM mensajes m
LEFT JOIN reservas_envio r ON r.mensaje_id = m.id
WHERE m.enviado_en IS NULL
  AND (r.mensaje_id IS NULL OR r.dueno = ? OR r.caduca_en <= ?)
ORDER BY m.revision_en, m.id
"""
SQL_RESERVAR = "INSERT OR REPLACE INTO reservas_envio (mensaje_id, dueno, caduca_en) VALUES (?, ?, ?)"
SQL_SOLTAR = "DELETE FROM reservas_envio WHERE mensaje_id = ?"
SQL_ENVIADO = "UPDATE mensajes SET enviado_en = ? WHERE id = ?"
SQL_FALLO = "UPDATE mensajes SET intentos = intentos + 1, ultimo_error = ? WHERE id = ?"


def _grupos(filas: list[sqlite3.Row]) -> tuple[GrupoAvisos, ...]:
    return tuple(
        _grupo(datetime.fromisoformat(revision), del_grupo)
        for revision, del_grupo in groupby(filas, key=lambda f: f["revision_en"])
    )


def _grupo(momento: datetime, filas) -> GrupoAvisos:
    avisos = tuple(AvisoPendiente(f["id"], momento, desde_json(f["aviso_json"])) for f in filas)
    return GrupoAvisos(momento, avisos)


def _ids(grupo: GrupoAvisos) -> list[tuple[int]]:
    return [(a.id_mensaje,) for a in grupo.avisos]


class SqliteBandejaSalida:
    def __init__(self, ruta: Path, caducidad: timedelta = CADUCIDAD_RESERVA) -> None:
        self._ruta = ruta
        self._caducidad_s = caducidad.total_seconds()
        self._dueno = uuid4().hex

    def pendientes(self) -> tuple[GrupoAvisos, ...]:
        """Grupos libres (o ya reservados por esta instancia), que quedan reservados para ella."""
        ahora = time.time()
        caduca_en = ahora + self._caducidad_s
        with transaccion(self._ruta) as conexion:
            filas = conexion.execute(SQL_PENDIENTES, (self._dueno, ahora)).fetchall()
            conexion.executemany(SQL_RESERVAR, [(f["id"], self._dueno, caduca_en) for f in filas])
        return _grupos(filas)

    def marcar_enviado(self, grupo: GrupoAvisos, enviado_en: datetime) -> None:
        momento = enviado_en.isoformat()
        with transaccion(self._ruta) as conexion:
            conexion.executemany(SQL_ENVIADO, [(momento, a.id_mensaje) for a in grupo.avisos])
            conexion.executemany(SQL_SOLTAR, _ids(grupo))

    def anotar_fallo(self, grupo: GrupoAvisos, error: str) -> None:
        with transaccion(self._ruta) as conexion:
            conexion.executemany(SQL_FALLO, [(error, a.id_mensaje) for a in grupo.avisos])
            conexion.executemany(SQL_SOLTAR, _ids(grupo))
