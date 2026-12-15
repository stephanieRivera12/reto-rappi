"""Impacto del día: lo proyectado frente a lo real (spec §6.9)."""

from collections.abc import Mapping
from dataclasses import dataclass
from datetime import date, datetime

from agente_telegram.dominio.tipos import AlertaDelDia, ImpactoAlerta, ImpactoDia, RealDeHora
from motor_alertas.dominio.tipos import NivelRiesgo, NombreZona, Ratio


def impacto_del_dia(
    fecha: date,
    alertas: tuple[AlertaDelDia, ...],
    reales: Mapping[tuple[NombreZona, datetime], RealDeHora],
    corte: Ratio,
) -> ImpactoDia:
    """`con_ratio_real` es verdadero si al menos una hora real trae ratio, y decide qué es un falso positivo."""
    con_ratio_real = any(r.ratio is not None for r in reales.values())
    juez = _Juez(corte, con_ratio_real)
    impactos = tuple(juez.impacto(a, reales.get((a.zona, a.hora))) for a in alertas)
    return ImpactoDia(fecha, impactos, con_ratio_real)


@dataclass(frozen=True, slots=True)
class _Juez:
    """Spec §6.9: con ratio real (repetición), cada alerta se juzga por lo que predijo su nivel: ALTO y
    CRITICO, que satura; BAJO, que no. MEDIO es seguimiento: ni acierto ni falso positivo.
    Sin ratio real (vivo), falso positivo = no llovió."""

    corte: Ratio
    con_ratio_real: bool

    def impacto(self, alerta: AlertaDelDia, real: RealDeHora | None) -> ImpactoAlerta:
        if real is None:
            return ImpactoAlerta(alerta, None, None, None)
        saturo = None if real.ratio is None else real.ratio >= self.corte
        return ImpactoAlerta(alerta, real, saturo, self._falso_positivo(alerta, real, saturo), _acierto(alerta, saturo))

    def _falso_positivo(self, alerta: AlertaDelDia, real: RealDeHora, saturo: bool | None) -> bool | None:
        if not self.con_ratio_real:
            return real.mm == 0
        return None if saturo is None else alerta.nivel.sube_pago and not saturo


def _acierto(alerta: AlertaDelDia, saturo: bool | None) -> bool | None:
    if saturo is None or alerta.nivel is NivelRiesgo.MEDIO:
        return None
    return saturo == alerta.nivel.sube_pago
