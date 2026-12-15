"""Alertas de un día para el resumen: los avisos `abre`, `escala` y `sube` guardados en `mensajes`."""

from datetime import date, datetime
from pathlib import Path

from agente_telegram.dominio.tipos import AlertaDelDia
from motor_alertas.adaptadores.sqlite.aviso_json import desde_json
from motor_alertas.adaptadores.sqlite.conexion import consulta
from motor_alertas.dominio.proyeccion import hora_objetivo
from motor_alertas.dominio.tipos import TipoAviso

TIPOS_DEL_RESUMEN = (TipoAviso.ABRE, TipoAviso.ESCALA, TipoAviso.SUBE)
# `revision_en` se guarda en ISO-8601 con la hora local: sus primeros 10 caracteres son la fecha local.
LARGO_FECHA_ISO = 10
SQL_DEL_DIA = f"""
SELECT revision_en, aviso_json FROM mensajes
WHERE substr(revision_en, 1, {LARGO_FECHA_ISO}) = ?
  AND tipo IN ({", ".join("?" for _ in TIPOS_DEL_RESUMEN)})
ORDER BY revision_en, id
"""


class SqliteAlertasDelDia:
    def __init__(self, ruta: Path) -> None:
        self._ruta = ruta

    def del_dia(self, fecha: date) -> tuple[AlertaDelDia, ...]:
        parametros = (fecha.isoformat(), *(t.value for t in TIPOS_DEL_RESUMEN))
        with consulta(self._ruta) as conexion:
            filas = conexion.execute(SQL_DEL_DIA, parametros).fetchall()
        return tuple(_alerta(f["revision_en"], f["aviso_json"]) for f in filas)


def _alerta(revision_en: str, aviso_json: str) -> AlertaDelDia:
    aviso = desde_json(aviso_json)
    return AlertaDelDia(
        zona=aviso.zona,
        hora=hora_objetivo(datetime.fromisoformat(revision_en)),
        nivel=aviso.nivel,
        mm=aviso.mm,
        ratio=aviso.ratio,
    )
