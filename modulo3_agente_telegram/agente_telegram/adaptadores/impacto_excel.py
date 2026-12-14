"""Impacto real en modo repetición: lluvia y ratio reales de `RAW_DATA` (spec §6.9)."""

from collections.abc import Mapping
from datetime import date, datetime, time
from zoneinfo import ZoneInfo

from agente_telegram.adaptadores.historico_excel import HistoricoExcel
from agente_telegram.dominio.similares import FilaHistorica
from agente_telegram.dominio.tipos import RealDeHora
from motor_alertas.dominio.tipos import NombreZona, Ratio


def _ratio_real(fila: FilaHistorica) -> Ratio | None:
    """Órdenes entre repartidores; None si nadie estaba conectado."""
    return Ratio(fila.ordenes / fila.repartidores) if fila.repartidores else None


class ImpactoExcel:
    """Implementa `FuenteImpactoReal`."""

    def __init__(self, historico: HistoricoExcel, zona_horaria: ZoneInfo) -> None:
        self._historico = historico
        self._zona_horaria = zona_horaria

    def reales(
        self, fecha: date, zonas: tuple[NombreZona, ...]
    ) -> Mapping[tuple[NombreZona, datetime], RealDeHora]:
        return {
            (fila.zona, self._hora_local(fila)): RealDeHora(fila.mm, _ratio_real(fila))
            for fila in self._historico.filas()
            if fila.fecha == fecha and fila.zona in zonas
        }

    def _hora_local(self, fila: FilaHistorica) -> datetime:
        return datetime.combine(fila.fecha, time(fila.hora), tzinfo=self._zona_horaria)
