"""Bandeja de salida (outbox): avisos guardados que aún no se emiten."""

from datetime import datetime
from itertools import groupby
from pathlib import Path

from motor_alertas.adaptadores.sqlite.aviso_json import desde_json
from motor_alertas.adaptadores.sqlite.conexion import consulta, transaccion
from motor_alertas.dominio.tipos import AvisoPendiente, GrupoAvisos

SQL_PENDIENTES = """
SELECT id, revision_en, aviso_json FROM mensajes
WHERE enviado_en IS NULL ORDER BY revision_en, id
"""
SQL_ENVIADO = "UPDATE mensajes SET enviado_en = ? WHERE id = ?"
SQL_FALLO = "UPDATE mensajes SET intentos = intentos + 1, ultimo_error = ? WHERE id = ?"


class SqliteBandejaSalida:
    def __init__(self, ruta: Path) -> None:
        self._ruta = ruta

    def pendientes(self) -> tuple[GrupoAvisos, ...]:
        with consulta(self._ruta) as conexion:
            filas = conexion.execute(SQL_PENDIENTES).fetchall()
        grupos = []
        for revision, del_grupo in groupby(filas, key=lambda f: f["revision_en"]):
            momento = datetime.fromisoformat(revision)
            avisos = tuple(
                AvisoPendiente(f["id"], momento, desde_json(f["aviso_json"])) for f in del_grupo
            )
            grupos.append(GrupoAvisos(momento, avisos))
        return tuple(grupos)

    def marcar_enviado(self, grupo: GrupoAvisos, enviado_en: datetime) -> None:
        momento = enviado_en.isoformat()
        with transaccion(self._ruta) as conexion:
            conexion.executemany(SQL_ENVIADO, [(momento, a.id_mensaje) for a in grupo.avisos])

    def anotar_fallo(self, grupo: GrupoAvisos, error: str) -> None:
        with transaccion(self._ruta) as conexion:
            conexion.executemany(SQL_FALLO, [(error, a.id_mensaje) for a in grupo.avisos])
