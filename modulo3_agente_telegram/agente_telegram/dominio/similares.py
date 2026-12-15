"""Eventos históricos similares: zona x franja x banda de lluvia (spec §6.5)."""

from collections import defaultdict
from collections.abc import Iterable, Mapping
from dataclasses import dataclass
from datetime import date
from statistics import median

from agente_telegram.dominio.formato import MIN_HORAS_SIMILARES
from agente_telegram.dominio.intensidad import banda_de
from agente_telegram.dominio.tipos import BandaLluvia, EventosSimilares
from motor_alertas.dominio.tipos import MmPorHora, NombreZona, Ratio


@dataclass(frozen=True, slots=True)
class FilaHistorica:
    zona: NombreZona
    fecha: date
    hora: int
    mm: MmPorHora
    ordenes: int
    repartidores: int


@dataclass(frozen=True, slots=True)
class ClaveSimilar:
    zona: NombreZona
    es_pico: bool
    banda: BandaLluvia


def calcular_similares(
    filas: Iterable[FilaHistorica],
    horas_pico: Mapping[NombreZona, frozenset[int]],
    corte: Ratio,
) -> Mapping[ClaveSimilar, EventosSimilares]:
    """Resume las horas con lluvia por clave; omite las claves con menos de MIN_HORAS_SIMILARES."""
    ratios: dict[ClaveSimilar, list[float]] = defaultdict(list)
    for fila in filas:
        banda = banda_de(fila.mm)
        if banda is None or fila.repartidores == 0:
            continue
        es_pico = fila.hora in horas_pico.get(fila.zona, frozenset())
        ratios[ClaveSimilar(fila.zona, es_pico, banda)].append(fila.ordenes / fila.repartidores)
    return {
        clave: EventosSimilares(
            horas_parecidas=len(valores),
            horas_saturadas=sum(1 for r in valores if r >= corte),
            ratio_mediano=Ratio(median(valores)),
        )
        for clave, valores in ratios.items()
        if len(valores) >= MIN_HORAS_SIMILARES
    }
