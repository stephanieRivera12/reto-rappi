"""Eventos históricos similares (`eventos_similares`) y su consulta por zona, franja y banda.

La franja (pico o no) se lee de la referencia del Módulo 2 en cada consulta y no se guarda en
caché: la referencia puede recargarse con otro proceso (`preparar`) y una copia vieja daría una
franja equivocada sin avisar. La lectura es de ~14 zonas en SQLite local y se hace una vez por
zona de cada revisión, así que no compensa el riesgo.
"""

from collections.abc import Mapping
from datetime import datetime
from pathlib import Path

from agente_telegram.dominio.intensidad import banda_de
from agente_telegram.dominio.similares import ClaveSimilar
from agente_telegram.dominio.tipos import EventosSimilares
from motor_alertas.adaptadores.sqlite.conexion import consulta, transaccion
from motor_alertas.dominio.tipos import MmPorHora, NombreZona, Ratio
from motor_alertas.puertos import RepositorioReferencia

SQL_BORRAR = "DELETE FROM eventos_similares"
SQL_INSERTAR = """
INSERT INTO eventos_similares (zona, es_pico, banda, horas_parecidas, horas_saturadas, ratio_mediano)
VALUES (?, ?, ?, ?, ?, ?)
"""
SQL_BUSCAR = """
SELECT horas_parecidas, horas_saturadas, ratio_mediano FROM eventos_similares
WHERE zona = ? AND es_pico = ? AND banda = ?
"""


class SqliteSimilares:
    def __init__(self, ruta: Path, referencia: RepositorioReferencia) -> None:
        self._ruta = ruta
        self._referencia = referencia

    def reemplazar(self, similares: Mapping[ClaveSimilar, EventosSimilares]) -> None:
        with transaccion(self._ruta) as conexion:
            conexion.execute(SQL_BORRAR)
            conexion.executemany(
                SQL_INSERTAR,
                [
                    (
                        clave.zona,
                        int(clave.es_pico),
                        clave.banda.value,
                        eventos.horas_parecidas,
                        eventos.horas_saturadas,
                        eventos.ratio_mediano,
                    )
                    for clave, eventos in similares.items()
                ],
            )

    def similares(
        self, zona: NombreZona, hora: datetime, mm: MmPorHora
    ) -> EventosSimilares | None:
        banda = banda_de(mm)
        es_pico = self._es_pico(zona, hora)
        if banda is None or es_pico is None:
            return None
        with consulta(self._ruta) as conexion:
            fila = conexion.execute(SQL_BUSCAR, (zona, int(es_pico), banda.value)).fetchone()
        if fila is None:
            return None
        return EventosSimilares(
            horas_parecidas=fila["horas_parecidas"],
            horas_saturadas=fila["horas_saturadas"],
            ratio_mediano=Ratio(fila["ratio_mediano"]),
        )

    def _es_pico(self, zona: NombreZona, hora: datetime) -> bool | None:
        """None si la zona no está en la referencia."""
        for conocida in self._referencia.leer().zonas:
            if conocida.nombre == zona:
                return hora.hour in conocida.horas_pico
        return None
