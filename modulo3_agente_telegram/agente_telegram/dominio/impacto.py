"""Impacto del día: lo proyectado frente a lo real (spec §6.9)."""

from collections.abc import Mapping
from datetime import date, datetime

from agente_telegram.dominio.tipos import AlertaDelDia, ImpactoAlerta, ImpactoDia, RealDeHora
from motor_alertas.dominio.tipos import NombreZona, Ratio


def impacto_del_dia(
    fecha: date,
    alertas: tuple[AlertaDelDia, ...],
    reales: Mapping[tuple[NombreZona, datetime], RealDeHora],
    corte: Ratio,
) -> ImpactoDia:
    """`con_ratio_real` es verdadero si al menos una hora real trae ratio."""
    impactos = tuple(_impacto(a, reales.get((a.zona, a.hora)), corte) for a in alertas)
    con_ratio_real = any(r.ratio is not None for r in reales.values())
    return ImpactoDia(fecha, impactos, con_ratio_real)


def _impacto(alerta: AlertaDelDia, real: RealDeHora | None, corte: Ratio) -> ImpactoAlerta:
    if real is None:
        return ImpactoAlerta(alerta, None, None, None)
    saturo = None if real.ratio is None else real.ratio >= corte
    return ImpactoAlerta(alerta, real, saturo, real.mm == 0)
