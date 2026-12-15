"""El día agrupado por hora: promedios de proyectado contra real y las mayores desviaciones (spec §6.9)."""

from collections.abc import Iterable
from datetime import datetime
from itertools import groupby
from statistics import fmean
from typing import cast

from agente_telegram.dominio.tipos import (
    AgregadoDia,
    Desviacion,
    HoraDelDia,
    ImpactoAlerta,
    ImpactoDia,
)
from motor_alertas.dominio.tipos import MmPorHora, Ratio

MAXIMO_DESVIACIONES = 3


def agregado_del_dia(impacto: ImpactoDia) -> AgregadoDia:
    impactos = impacto.impactos
    return AgregadoDia(
        por_hora=_por_hora(impactos),
        promedio_proyectado=_media(i.alerta.ratio for i in impactos),
        promedio_real=_media(_ratios_reales(impactos)),
        desviaciones=_mayores_desviaciones(impactos),
    )


def _por_hora(impactos: tuple[ImpactoAlerta, ...]) -> tuple[HoraDelDia, ...]:
    ordenados = sorted(impactos, key=_hora)
    return tuple(_hora_del_dia(hora, tuple(grupo)) for hora, grupo in groupby(ordenados, key=_hora))


def _hora(impacto: ImpactoAlerta) -> datetime:
    return impacto.alerta.hora


def _hora_del_dia(hora: datetime, impactos: tuple[ImpactoAlerta, ...]) -> HoraDelDia:
    return HoraDelDia(
        hora=hora,
        ratio_proyectado=Ratio(fmean(i.alerta.ratio for i in impactos)),
        ratio_real=_media(_ratios_reales(impactos)),
        mm_pronosticada=MmPorHora(fmean(i.alerta.mm for i in impactos)),
        mm_real=_media(i.real.mm for i in impactos if i.real is not None),
    )


def _media[T: float](valores: Iterable[T]) -> T | None:
    """Media aritmética, o None si no hay valores (el dato real puede faltar)."""
    lista = tuple(valores)
    return cast(T, fmean(lista)) if lista else None


def _desviaciones(impactos: Iterable[ImpactoAlerta]) -> tuple[Desviacion, ...]:
    """Una por alerta con ratio real."""
    return tuple(
        Desviacion(i.alerta, i.real.ratio)
        for i in impactos
        if i.real is not None and i.real.ratio is not None
    )


def _ratios_reales(impactos: Iterable[ImpactoAlerta]) -> tuple[Ratio, ...]:
    return tuple(d.ratio_real for d in _desviaciones(impactos))


def _mayores_desviaciones(impactos: tuple[ImpactoAlerta, ...]) -> tuple[Desviacion, ...]:
    """De mayor a menor |proyectado − real|; con empate, la hora más temprana y luego la zona."""
    ordenadas = sorted(_desviaciones(impactos), key=lambda d: (-d.magnitud, d.alerta.hora, d.alerta.zona))
    return tuple(ordenadas[:MAXIMO_DESVIACIONES])
