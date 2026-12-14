"""Repositorio de alertas: aplica decisiones y deja sus avisos en la bandeja, en una transacción."""

import sqlite3
from collections.abc import Mapping
from datetime import datetime
from pathlib import Path

from motor_alertas.adaptadores.sqlite.aviso_json import a_json
from motor_alertas.adaptadores.sqlite.conexion import consulta, transaccion
from motor_alertas.dominio.tipos import (
    Accion,
    Alerta,
    Aviso,
    CambiosAlertas,
    Decision,
    MmPorHora,
    Mxn,
    NivelRiesgo,
    NombreZona,
    Ratio,
)
from motor_alertas.puertos import AlertasCambiaron

ESTADO_ABIERTA = "abierta"
ESTADO_CERRADA = "cerrada"

SQL_ABIERTAS = """
SELECT a.*, z.nombre AS zona FROM alertas a JOIN zonas z ON z.id = a.zona_id
WHERE a.estado = ? ORDER BY a.id
"""
SQL_ABRIR = """
INSERT INTO alertas (zona_id, nivel, estado, mm_h, ratio_proyectado, earnings_mxn,
                     abierta_en, actualizada_en)
VALUES ((SELECT id FROM zonas WHERE nombre = ?), ?, ?, ?, ?, ?, ?, ?)
"""
SQL_ACTUALIZAR = """
UPDATE alertas SET nivel = ?, mm_h = ?, ratio_proyectado = ?, earnings_mxn = ?, actualizada_en = ?
WHERE id = ?
"""
SQL_CERRAR = "UPDATE alertas SET estado = ?, cerrada_en = ?, actualizada_en = ? WHERE id = ?"
SQL_ID_ABIERTA = """
SELECT a.id FROM alertas a JOIN zonas z ON z.id = a.zona_id
WHERE z.nombre = ? AND a.estado = ?
"""
SQL_AVISO = """
INSERT INTO mensajes (alerta_id, revision_en, tipo, earnings_de_mxn, earnings_a_mxn,
                      aviso_json, creado_en)
VALUES (?, ?, ?, ?, ?, ?, ?)
"""


def _alerta(fila: sqlite3.Row) -> Alerta:
    return Alerta(
        id=fila["id"],
        zona=NombreZona(fila["zona"]),
        nivel=NivelRiesgo(fila["nivel"]),
        mm=MmPorHora(fila["mm_h"]),
        ratio=Ratio(fila["ratio_proyectado"]),
        earnings_mxn=Mxn(fila["earnings_mxn"]) if fila["earnings_mxn"] is not None else None,
        abierta_en=datetime.fromisoformat(fila["abierta_en"]),
        actualizada_en=datetime.fromisoformat(fila["actualizada_en"]),
    )


def _leer_abiertas(conexion: sqlite3.Connection) -> dict[NombreZona, Alerta]:
    filas = conexion.execute(SQL_ABIERTAS, (ESTADO_ABIERTA,)).fetchall()
    return {NombreZona(f["zona"]): _alerta(f) for f in filas}


class _Escritor:
    """Aplica las decisiones de una revisión sobre una transacción abierta."""

    def __init__(self, conexion: sqlite3.Connection, revision_en: datetime) -> None:
        self._conexion = conexion
        self._momento = revision_en.isoformat()

    def escribir(self, decision: Decision) -> None:
        alerta_id = self._aplicar(decision)
        if decision.aviso is not None:
            self._insertar_aviso(decision.aviso, alerta_id)

    def _aplicar(self, d: Decision) -> int | None:
        if d.accion is Accion.ABRIR:
            return self._abrir(d.alerta)
        if d.accion is Accion.NADA:
            return None
        alerta_id = self._id_abierta(d.zona)
        if d.accion is Accion.CERRAR:
            self._conexion.execute(
                SQL_CERRAR, (ESTADO_CERRADA, self._momento, self._momento, alerta_id)
            )
        else:
            self._actualizar(d.alerta, alerta_id)
        return alerta_id

    def _abrir(self, alerta: Alerta) -> int | None:
        cursor = self._conexion.execute(
            SQL_ABRIR,
            (
                alerta.zona,
                alerta.nivel.value,
                ESTADO_ABIERTA,
                alerta.mm,
                alerta.ratio,
                alerta.earnings_mxn,
                alerta.abierta_en.isoformat(),
                alerta.actualizada_en.isoformat(),
            ),
        )
        return cursor.lastrowid

    def _actualizar(self, alerta: Alerta, alerta_id: int) -> None:
        self._conexion.execute(
            SQL_ACTUALIZAR,
            (
                alerta.nivel.value,
                alerta.mm,
                alerta.ratio,
                alerta.earnings_mxn,
                alerta.actualizada_en.isoformat(),
                alerta_id,
            ),
        )

    def _id_abierta(self, zona: NombreZona) -> int:
        fila = self._conexion.execute(SQL_ID_ABIERTA, (zona, ESTADO_ABIERTA)).fetchone()
        if fila is None:
            raise AlertasCambiaron(f"{zona} ya no tiene alerta abierta")
        return fila["id"]

    def _insertar_aviso(self, aviso: Aviso, alerta_id: int | None) -> None:
        self._conexion.execute(
            SQL_AVISO,
            (
                alerta_id,
                self._momento,
                aviso.tipo.value,
                aviso.pago_de,
                aviso.pago_a,
                a_json(aviso),
                self._momento,
            ),
        )


class SqliteAlertas:
    def __init__(self, ruta: Path) -> None:
        self._ruta = ruta

    def abiertas(self) -> Mapping[NombreZona, Alerta]:
        with consulta(self._ruta) as conexion:
            return _leer_abiertas(conexion)

    def guardar(self, cambios: CambiosAlertas) -> None:
        """Todo o nada; las abiertas se releen dentro de la transacción y deben seguir iguales."""
        with transaccion(self._ruta) as conexion:
            if _leer_abiertas(conexion) != dict(cambios.abiertas_previas):
                raise AlertasCambiaron("las alertas abiertas cambiaron desde la decisión")
            escritor = _Escritor(conexion, cambios.revision_en)
            for decision in cambios.decisiones:
                escritor.escribir(decision)
