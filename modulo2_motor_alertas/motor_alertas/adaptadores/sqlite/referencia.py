"""Repositorio de la referencia del Módulo 1 (zonas, base de ratio, secundarias y parámetros)."""

import sqlite3
from datetime import UTC, datetime
from pathlib import Path

from motor_alertas.adaptadores.sqlite.conexion import consulta, transaccion
from motor_alertas.dominio.tipos import (
    Mxn,
    NombreZona,
    ParametrosModulo1,
    Ratio,
    Referencia,
    ZonaReferencia,
)
from motor_alertas.puertos import ReferenciaInvalida

SQL_UPSERT_ZONA = """
INSERT INTO zonas (nombre, lat, lon, poligono_wkt, pendiente_pico_mm_h, pendiente_fuera_pico_mm_h)
VALUES (?, ?, ?, ?, ?, ?)
ON CONFLICT(nombre) DO UPDATE SET
    lat = excluded.lat,
    lon = excluded.lon,
    poligono_wkt = excluded.poligono_wkt,
    pendiente_pico_mm_h = excluded.pendiente_pico_mm_h,
    pendiente_fuera_pico_mm_h = excluded.pendiente_fuera_pico_mm_h
"""
SQL_UPSERT_PARAMETROS = """
INSERT INTO parametros_modulo1 (
    id, version_esquema, cargado_en, corte_saturacion, variacion_p80_pct, variacion_p90_pct,
    pago_normal_mxn, pago_recargo_mxn, repartidores_recargo_pct,
    pago_alto_mxn, repartidores_alto_pct, pago_tope_mxn)
VALUES (1, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)
ON CONFLICT(id) DO UPDATE SET
    version_esquema = excluded.version_esquema,
    cargado_en = excluded.cargado_en,
    corte_saturacion = excluded.corte_saturacion,
    variacion_p80_pct = excluded.variacion_p80_pct,
    variacion_p90_pct = excluded.variacion_p90_pct,
    pago_normal_mxn = excluded.pago_normal_mxn,
    pago_recargo_mxn = excluded.pago_recargo_mxn,
    repartidores_recargo_pct = excluded.repartidores_recargo_pct,
    pago_alto_mxn = excluded.pago_alto_mxn,
    repartidores_alto_pct = excluded.repartidores_alto_pct,
    pago_tope_mxn = excluded.pago_tope_mxn
"""
SQL_ID_DE_ZONA = "SELECT id FROM zonas WHERE nombre = ?"
SQL_NOMBRES_DE_ZONAS = "SELECT nombre FROM zonas"
SQL_ZONAS_CON_ALERTAS = "SELECT DISTINCT z.nombre FROM zonas z JOIN alertas a ON a.zona_id = z.id"
SQL_BORRAR_ZONA = "DELETE FROM zonas WHERE nombre = ?"
SQL_BORRAR_SECUNDARIAS = "DELETE FROM zonas_secundarias"
SQL_BORRAR_BASE_RATIO = "DELETE FROM base_ratio"
SQL_LEER_PARAMETROS = "SELECT * FROM parametros_modulo1"
SQL_LEER_ZONAS = "SELECT * FROM zonas ORDER BY id"
SQL_INSERTAR_BASE_RATIO = "INSERT INTO base_ratio (zona_id, hora, ratio_base, es_pico) VALUES (?, ?, ?, ?)"
SQL_INSERTAR_SECUNDARIA = (
    "INSERT INTO zonas_secundarias (zona_id, secundaria_id) "
    "VALUES ((SELECT id FROM zonas WHERE nombre = ?), (SELECT id FROM zonas WHERE nombre = ?))"
)
SQL_LEER_BASE_RATIO = "SELECT hora, ratio_base, es_pico FROM base_ratio WHERE zona_id = ? ORDER BY hora"
SQL_LEER_SECUNDARIAS = (
    "SELECT z.nombre FROM zonas_secundarias s JOIN zonas z ON z.id = s.secundaria_id "
    "WHERE s.zona_id = ? ORDER BY s.rowid"
)
SEPARADOR_NOMBRES = ", "


class SqliteReferencia:
    def __init__(self, ruta: Path) -> None:
        self._ruta = ruta

    def reemplazar(self, referencia: Referencia) -> None:
        """Recarga la referencia en una transacción conservando los `id` de zona."""
        with transaccion(self._ruta) as conexion:
            self._guardar_parametros(conexion, referencia.parametros)
            conexion.execute(SQL_BORRAR_SECUNDARIAS)
            conexion.execute(SQL_BORRAR_BASE_RATIO)
            self._retirar_zonas_ausentes(conexion, referencia)
            for zona in referencia.zonas:
                self._guardar_zona(conexion, zona)
            for zona in referencia.zonas:
                self._guardar_secundarias(conexion, zona)

    @staticmethod
    def _retirar_zonas_ausentes(conexion: sqlite3.Connection, referencia: Referencia) -> None:
        """Borra las zonas que ya no están; si una tiene alertas, la recarga entera se rechaza."""
        nuevas = {zona.nombre for zona in referencia.zonas}
        ausentes = {f["nombre"] for f in conexion.execute(SQL_NOMBRES_DE_ZONAS)} - nuevas
        con_alertas = {f["nombre"] for f in conexion.execute(SQL_ZONAS_CON_ALERTAS)} & ausentes
        if con_alertas:
            raise ReferenciaInvalida(
                f"la nueva referencia quita zonas con alertas: {SEPARADOR_NOMBRES.join(sorted(con_alertas))}"
            )
        conexion.executemany(SQL_BORRAR_ZONA, [(nombre,) for nombre in ausentes])

    def leer(self) -> Referencia:
        with consulta(self._ruta) as conexion:
            fila = conexion.execute(SQL_LEER_PARAMETROS).fetchone()
            if fila is None:
                raise ReferenciaInvalida("la base no tiene parámetros del Módulo 1")
            zonas = tuple(
                self._leer_zona(conexion, z)
                for z in conexion.execute(SQL_LEER_ZONAS)
            )
        return Referencia(parametros=self._parametros(fila), zonas=zonas)

    @staticmethod
    def _guardar_parametros(conexion: sqlite3.Connection, p: ParametrosModulo1) -> None:
        conexion.execute(
            SQL_UPSERT_PARAMETROS,
            (
                p.version_esquema,
                datetime.now(UTC).isoformat(),
                p.corte_saturacion,
                p.variacion_p80_pct,
                p.variacion_p90_pct,
                p.pago_normal_mxn,
                p.pago_recargo_mxn,
                p.repartidores_recargo_pct,
                p.pago_alto_mxn,
                p.repartidores_alto_pct,
                p.pago_tope_mxn,
            ),
        )

    @staticmethod
    def _guardar_zona(conexion: sqlite3.Connection, zona: ZonaReferencia) -> None:
        conexion.execute(
            SQL_UPSERT_ZONA,
            (
                zona.nombre,
                zona.lat,
                zona.lon,
                zona.poligono_wkt,
                zona.pendiente_pico,
                zona.pendiente_fuera_pico,
            ),
        )
        zona_id = conexion.execute(SQL_ID_DE_ZONA, (zona.nombre,)).fetchone()["id"]
        conexion.executemany(
            SQL_INSERTAR_BASE_RATIO,
            [
                (zona_id, hora, ratio, int(hora in zona.horas_pico))
                for hora, ratio in enumerate(zona.base_por_hora)
            ],
        )

    @staticmethod
    def _guardar_secundarias(conexion: sqlite3.Connection, zona: ZonaReferencia) -> None:
        conexion.executemany(
            SQL_INSERTAR_SECUNDARIA,
            [(zona.nombre, secundaria) for secundaria in zona.secundarias],
        )

    @staticmethod
    def _leer_zona(conexion: sqlite3.Connection, fila: sqlite3.Row) -> ZonaReferencia:
        horas = conexion.execute(
            SQL_LEER_BASE_RATIO,
            (fila["id"],),
        ).fetchall()
        secundarias = conexion.execute(
            SQL_LEER_SECUNDARIAS,
            (fila["id"],),
        ).fetchall()
        return ZonaReferencia(
            nombre=NombreZona(fila["nombre"]),
            lat=fila["lat"],
            lon=fila["lon"],
            poligono_wkt=fila["poligono_wkt"],
            pendiente_pico=fila["pendiente_pico_mm_h"],
            pendiente_fuera_pico=fila["pendiente_fuera_pico_mm_h"],
            base_por_hora=tuple(Ratio(h["ratio_base"]) for h in horas),
            horas_pico=frozenset(h["hora"] for h in horas if h["es_pico"]),
            secundarias=tuple(NombreZona(s["nombre"]) for s in secundarias),
        )

    @staticmethod
    def _parametros(fila: sqlite3.Row) -> ParametrosModulo1:
        return ParametrosModulo1(
            version_esquema=fila["version_esquema"],
            corte_saturacion=Ratio(fila["corte_saturacion"]),
            variacion_p80_pct=fila["variacion_p80_pct"],
            variacion_p90_pct=fila["variacion_p90_pct"],
            pago_normal_mxn=Mxn(fila["pago_normal_mxn"]),
            pago_recargo_mxn=Mxn(fila["pago_recargo_mxn"]),
            repartidores_recargo_pct=fila["repartidores_recargo_pct"],
            pago_alto_mxn=Mxn(fila["pago_alto_mxn"]),
            repartidores_alto_pct=fila["repartidores_alto_pct"],
            pago_tope_mxn=Mxn(fila["pago_tope_mxn"]),
        )
