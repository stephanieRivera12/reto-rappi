"""Decisión de alerta por zona: tabla de reglas ordenada (motor_decision.md §4)."""

from collections.abc import Callable
from dataclasses import dataclass, replace
from datetime import datetime

from motor_alertas.dominio.proyeccion import redondear_mxn
from motor_alertas.dominio.tipos import (
    Accion,
    Alerta,
    Aviso,
    Decision,
    Mxn,
    NivelRiesgo,
    Politica,
    Proyeccion,
    TipoAviso,
)

MOTIVO_ABRE = "sin alerta abierta y el nivel proyectado es de riesgo"
MOTIVO_ESCALA = "el nivel de riesgo sube"
MOTIVO_SUBE = "el pago recomendado sube el paso completo o más"
MOTIVO_CIERRA_CON_PAGO = "la lluvia terminó en todo el horizonte; vuelve el pago normal"
MOTIVO_CIERRA_SIN_PAGO = "la lluvia terminó; nunca se subió el pago"
MOTIVO_SUBE_MENOS_DEL_PASO = "el pago sube menos que el paso; no se vuelve a avisar"
MOTIVO_SIN_CAMBIO = "el nivel y el pago no bajan mientras siga lloviendo"
MOTIVO_SIN_RIESGO = "sin alerta abierta y sin nivel de riesgo"


@dataclass(frozen=True, slots=True)
class ContextoDecision:
    proyeccion: Proyeccion
    politica: Politica
    pago_normal: Mxn
    ahora: datetime


# --- Condiciones: (abierta, contexto) -> bool ---------------------------------


def _earnings(abierta: Alerta) -> Mxn:
    """Earnings de una alerta que sube el pago; sin earnings no existe."""
    if abierta.earnings_mxn is None:
        raise ValueError(f"alerta {abierta.nivel.value} sin earnings en {abierta.zona}")
    return abierta.earnings_mxn


def _sin_alerta_con_nivel(abierta: Alerta | None, ctx: ContextoDecision) -> bool:
    return abierta is None and ctx.proyeccion.nivel is not None


def _sube_de_nivel(abierta: Alerta | None, ctx: ContextoDecision) -> bool:
    return (
        abierta is not None
        and ctx.proyeccion.nivel is not None
        and ctx.proyeccion.nivel.supera(abierta.nivel)
    )


def _alto_con_alto(abierta: Alerta | None, ctx: ContextoDecision) -> bool:
    return (
        abierta is not None
        and abierta.nivel is NivelRiesgo.ALTO
        and ctx.proyeccion.nivel is NivelRiesgo.ALTO
    )


def _pago_sube_el_paso(abierta: Alerta | None, ctx: ContextoDecision) -> bool:
    if not _alto_con_alto(abierta, ctx):
        return False
    return ctx.proyeccion.pago >= _earnings(abierta) + ctx.politica.paso_subida_mxn


def _con_pago_y_seca(abierta: Alerta | None, ctx: ContextoDecision) -> bool:
    return abierta is not None and abierta.nivel.sube_pago and ctx.proyeccion.es_seca


def _sin_pago_y_seca(abierta: Alerta | None, ctx: ContextoDecision) -> bool:
    return abierta is not None and not abierta.nivel.sube_pago and ctx.proyeccion.es_seca


def _con_alerta(abierta: Alerta | None, ctx: ContextoDecision) -> bool:
    return abierta is not None


def _siempre(abierta: Alerta | None, ctx: ContextoDecision) -> bool:
    return True


# --- Constructores: (abierta, contexto) -> Decision ---------------------------


@dataclass(frozen=True, slots=True)
class _DatosAviso:
    """Lo propio de cada aviso; el resto sale de la proyección y la política."""

    tipo: TipoAviso
    nivel: NivelRiesgo
    pago_de: Mxn
    pago_a: Mxn
    nivel_anterior: NivelRiesgo | None = None


def _aviso(ctx: ContextoDecision, datos: _DatosAviso) -> Aviso:
    return Aviso(
        zona=ctx.proyeccion.zona,
        tipo=datos.tipo,
        nivel=datos.nivel,
        nivel_anterior=datos.nivel_anterior,
        mm=ctx.proyeccion.mm,
        ratio=ctx.proyeccion.ratio,
        pago_de=datos.pago_de,
        pago_a=datos.pago_a,
        secundarias=(),
        horizonte_h=ctx.politica.horizonte_h,
        minutos_para_actuar=ctx.politica.minutos_para_actuar,
    )


def _actualizada(abierta: Alerta, ctx: ContextoDecision, nivel: NivelRiesgo) -> Alerta:
    return replace(
        abierta,
        nivel=nivel,
        mm=ctx.proyeccion.mm,
        ratio=ctx.proyeccion.ratio,
        earnings_mxn=ctx.proyeccion.pago,
        actualizada_en=ctx.ahora,
    )


def _abrir(abierta: Alerta | None, ctx: ContextoDecision) -> Decision:
    p = ctx.proyeccion
    alerta = Alerta(None, p.zona, p.nivel, p.mm, p.ratio, p.pago, ctx.ahora, ctx.ahora)
    aviso = _aviso(
        ctx, _DatosAviso(TipoAviso.ABRE, p.nivel, redondear_mxn(ctx.pago_normal), p.pago)
    )
    return Decision(p.zona, Accion.ABRIR, p, alerta, aviso, MOTIVO_ABRE)


def _pago_previo(abierta: Alerta, ctx: ContextoDecision) -> Mxn:
    """Lo que cobra hoy la zona: el earnings de la alerta o el pago normal."""
    if abierta.earnings_mxn is None:
        return redondear_mxn(ctx.pago_normal)
    return abierta.earnings_mxn


def _escalar(abierta: Alerta | None, ctx: ContextoDecision) -> Decision:
    p = ctx.proyeccion
    datos = _DatosAviso(
        TipoAviso.ESCALA, p.nivel, _pago_previo(abierta, ctx), p.pago, nivel_anterior=abierta.nivel
    )
    alerta = _actualizada(abierta, ctx, p.nivel)
    return Decision(p.zona, Accion.ESCALAR, p, alerta, _aviso(ctx, datos), MOTIVO_ESCALA)


def _subir(abierta: Alerta | None, ctx: ContextoDecision) -> Decision:
    p = ctx.proyeccion
    datos = _DatosAviso(TipoAviso.SUBE, NivelRiesgo.ALTO, _earnings(abierta), p.pago)
    alerta = _actualizada(abierta, ctx, NivelRiesgo.ALTO)
    return Decision(p.zona, Accion.SUBIR, p, alerta, _aviso(ctx, datos), MOTIVO_SUBE)


def _cerrar_con_aviso(abierta: Alerta | None, ctx: ContextoDecision) -> Decision:
    p = ctx.proyeccion
    datos = _DatosAviso(
        TipoAviso.CIERRA, abierta.nivel, _earnings(abierta), redondear_mxn(ctx.pago_normal)
    )
    return Decision(
        p.zona, Accion.CERRAR, p, abierta, _aviso(ctx, datos), MOTIVO_CIERRA_CON_PAGO
    )


def _cerrar_sin_aviso(abierta: Alerta | None, ctx: ContextoDecision) -> Decision:
    p = ctx.proyeccion
    return Decision(p.zona, Accion.CERRAR, p, abierta, None, MOTIVO_CIERRA_SIN_PAGO)


def _nada_con(motivo: str) -> Callable[[Alerta | None, ContextoDecision], Decision]:
    def constructor(abierta: Alerta | None, ctx: ContextoDecision) -> Decision:
        p = ctx.proyeccion
        return Decision(p.zona, Accion.NADA, p, abierta, None, motivo)

    return constructor


Regla = tuple[
    Callable[[Alerta | None, ContextoDecision], bool],
    Callable[[Alerta | None, ContextoDecision], Decision],
]

# Orden = prioridad: gana la primera condición que se cumple.
REGLAS: tuple[Regla, ...] = (
    (_sin_alerta_con_nivel, _abrir),
    (_sube_de_nivel, _escalar),
    (_pago_sube_el_paso, _subir),
    (_con_pago_y_seca, _cerrar_con_aviso),
    (_sin_pago_y_seca, _cerrar_sin_aviso),
    (_alto_con_alto, _nada_con(MOTIVO_SUBE_MENOS_DEL_PASO)),
    (_con_alerta, _nada_con(MOTIVO_SIN_CAMBIO)),
    (_siempre, _nada_con(MOTIVO_SIN_RIESGO)),
)


def decidir_zona(abierta: Alerta | None, contexto: ContextoDecision) -> Decision:
    """Primera regla de la tabla cuya condición se cumple."""
    _, constructor = next(r for r in REGLAS if r[0](abierta, contexto))
    return constructor(abierta, contexto)
