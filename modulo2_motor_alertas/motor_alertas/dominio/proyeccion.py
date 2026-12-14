"""Proyección del ratio por lluvia y pago recomendado (fórmulas 1 a 6 del motor)."""

from dataclasses import dataclass
from datetime import datetime, timedelta
from decimal import ROUND_HALF_UP, Decimal

from motor_alertas.dominio.tipos import (
    MmPorHora,
    Mxn,
    NivelRiesgo,
    ParametrosModulo1,
    Percentil,
    Politica,
    Pronostico,
    Proyeccion,
    Ratio,
    Referencia,
    ZonaReferencia,
)

PORCENTAJE = 100
MXN_ENTERO = Decimal("1")
UNA_HORA = timedelta(hours=1)
SIN_LLUVIA = MmPorHora(0.0)


@dataclass(frozen=True, slots=True)
class ContextoPago:
    parametros: ParametrosModulo1
    objetivo: Ratio


@dataclass(frozen=True, slots=True)
class EntradaProyeccion:
    referencia: Referencia
    politica: Politica
    pronostico: Pronostico
    objetivo: datetime


def hora_objetivo(ahora: datetime) -> datetime:
    """Siguiente hora en punto, estrictamente posterior a `ahora`."""
    return ahora.replace(minute=0, second=0, microsecond=0) + UNA_HORA


def horas_del_horizonte(objetivo: datetime, politica: Politica) -> tuple[datetime, ...]:
    """Horas en punto que cubre la revisión, desde la hora objetivo."""
    return tuple(objetivo + i * UNA_HORA for i in range(politica.horizonte_h))


def ratio_objetivo(parametros: ParametrosModulo1, percentil: Percentil) -> Ratio:
    """Ratio al que se apunta: corte ÷ (1 + V/100)."""
    variacion = parametros.variacion_pct(percentil)
    return Ratio(parametros.corte_saturacion / (1 + variacion / PORCENTAJE))


def _pendiente(zona: ZonaReferencia, hora: datetime) -> float:
    return zona.pendiente_pico if hora.hour in zona.horas_pico else zona.pendiente_fuera_pico


def ratio_proyectado(zona: ZonaReferencia, hora: datetime, mm: MmPorHora) -> Ratio:
    """Ratio base de la hora más lo que sube por la lluvia."""
    return Ratio(zona.base_por_hora[hora.hour] + _pendiente(zona, hora) * mm)


def mm_para_ratio(zona: ZonaReferencia, hora: datetime, umbral: Ratio) -> MmPorHora:
    """mm/h con los que el ratio de la zona llega al umbral (0 si ya lo supera)."""
    faltante = (umbral - zona.base_por_hora[hora.hour]) / _pendiente(zona, hora)
    return MmPorHora(max(SIN_LLUVIA, faltante))


def redondear_mxn(valor: float) -> Mxn:
    """MXN entero más cercano; las mitades hacia arriba."""
    entero = Decimal(str(valor)).quantize(MXN_ENTERO, rounding=ROUND_HALF_UP)
    return Mxn(float(entero))


def _pago_sin_tope(faltan_pct: float, p: ParametrosModulo1) -> float:
    """Interpola entre los tres niveles de pago; después del último sigue su pendiente."""
    tramo_alto = p.repartidores_alto_pct - p.repartidores_recargo_pct
    if faltan_pct <= p.repartidores_recargo_pct:
        avance = faltan_pct / p.repartidores_recargo_pct
        return p.pago_normal_mxn + avance * (p.pago_recargo_mxn - p.pago_normal_mxn)
    if faltan_pct <= p.repartidores_alto_pct:
        avance = (faltan_pct - p.repartidores_recargo_pct) / tramo_alto
        return p.pago_recargo_mxn + avance * (p.pago_alto_mxn - p.pago_recargo_mxn)
    avance = (faltan_pct - p.repartidores_alto_pct) / tramo_alto
    return p.pago_alto_mxn + avance * (p.pago_alto_mxn - p.pago_recargo_mxn)


def _faltan_pct(ratio: Ratio, contexto: ContextoPago) -> float:
    """Porcentaje de repartidores que faltan para bajar el ratio al objetivo."""
    return PORCENTAJE * (ratio / contexto.objetivo - 1)


def pago_recomendado(ratio: Ratio, contexto: ContextoPago) -> Mxn:
    """Pago que trae los repartidores que faltan para bajar el ratio al objetivo."""
    pago = _pago_sin_tope(_faltan_pct(ratio, contexto), contexto.parametros)
    return redondear_mxn(min(pago, contexto.parametros.pago_tope_mxn))


def _nivel(ratio: Ratio, contexto: ContextoPago) -> NivelRiesgo:
    """CRITICO cuando el pago necesario supera el tope; ALTO si aún cabe en él."""
    if ratio < contexto.objetivo:
        return NivelRiesgo.BAJO
    if ratio < contexto.parametros.corte_saturacion:
        return NivelRiesgo.MEDIO
    pago = _pago_sin_tope(_faltan_pct(ratio, contexto), contexto.parametros)
    return NivelRiesgo.CRITICO if pago > contexto.parametros.pago_tope_mxn else NivelRiesgo.ALTO


@dataclass(frozen=True, slots=True)
class _HoraProyectada:
    hora: datetime
    mm: MmPorHora
    ratio: Ratio


def _proyeccion_de_hora(zona: ZonaReferencia, hora_y_mm: tuple[datetime, MmPorHora]) -> _HoraProyectada:
    hora, mm = hora_y_mm
    return _HoraProyectada(hora, mm, ratio_proyectado(zona, hora, mm))


def proyectar(zona: ZonaReferencia, entrada: EntradaProyeccion) -> Proyeccion:
    """Proyección de la hora lluviosa del horizonte con mayor ratio; seca si ninguna llueve."""
    parametros = entrada.referencia.parametros
    lluvias = entrada.pronostico.lluvias[zona.nombre]
    horas = horas_del_horizonte(entrada.objetivo, entrada.politica)
    con_lluvia = [_proyeccion_de_hora(zona, (hora, lluvias[hora])) for hora in horas if lluvias[hora] > 0]
    if not con_lluvia:
        seca = _proyeccion_de_hora(zona, (entrada.objetivo, SIN_LLUVIA))
        return Proyeccion(zona.nombre, seca.hora, seca.mm, seca.ratio, None, None)
    mayor = max(con_lluvia, key=lambda candidata: candidata.ratio)
    contexto = ContextoPago(parametros, ratio_objetivo(parametros, entrada.politica.percentil))
    politica = entrada.politica
    nivel = _nivel(mayor.ratio, contexto)
    if not politica.esta_activo(nivel):
        return Proyeccion(zona.nombre, mayor.hora, mayor.mm, mayor.ratio, None, None)
    pago = pago_recomendado(mayor.ratio, contexto) if nivel.sube_pago else None
    return Proyeccion(zona.nombre, mayor.hora, mayor.mm, mayor.ratio, nivel, pago)
