"""Conexión SQLite con las reglas comunes: claves foráneas, espera por bloqueo y transacciones explícitas."""

import sqlite3
from collections.abc import Iterator
from contextlib import closing, contextmanager
from pathlib import Path

ESPERA_BLOQUEO_MS = 5000


def abrir(ruta: Path) -> sqlite3.Connection:
    """Abre (y crea si falta) la base; las transacciones las maneja quien llama."""
    ruta.parent.mkdir(parents=True, exist_ok=True)
    conexion = sqlite3.connect(ruta, isolation_level=None)
    conexion.row_factory = sqlite3.Row
    conexion.execute(f"PRAGMA busy_timeout = {ESPERA_BLOQUEO_MS}")
    conexion.execute("PRAGMA foreign_keys = ON")
    return conexion


@contextmanager
def consulta(ruta: Path) -> Iterator[sqlite3.Connection]:
    """Conexión de solo lectura que se cierra al salir."""
    with closing(abrir(ruta)) as conexion:
        yield conexion


@contextmanager
def transaccion(ruta: Path) -> Iterator[sqlite3.Connection]:
    """`BEGIN IMMEDIATE` … `COMMIT`; ante cualquier error deshace todo y lo relanza."""
    with closing(abrir(ruta)) as conexion:
        conexion.execute("BEGIN IMMEDIATE")
        try:
            yield conexion
        except BaseException:
            conexion.execute("ROLLBACK")
            raise
        conexion.execute("COMMIT")
