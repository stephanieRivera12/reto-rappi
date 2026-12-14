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
MOTIVO_ESCALA = "la alerta MEDIO pasa a ALTO"
MOTIVO_SUBE = "el pago recomendado sube el paso completo o más"
MOTIVO_CIERRA_ALTO = "la lluvia terminó en todo el horizonte; vuelve el pago normal"
MOTIVO_CIERRA_MEDIO = "la lluvia terminó; nunca se subió el pago"
MOTIVO_SUBE_MENOS_DEL_PASO = "el pago sube menos que el paso; no se vuelve a avisar"
MOTIVO_SIN_CAMBIO = "el pago no baja ni ALTO regresa a MEDIO mientras siga lloviendo"
MOTIVO_SIN_RIESGO = "sin alerta abierta y sin nivel de riesgo"


@dataclass(frozen=True, slots=True)
class ContextoDecision:
    proyeccion: Proyeccion
    politica: Politica
    pago_normal: Mxn
    ahora: datetime


# --- Condiciones: (abierta, contexto) -> bool ---------------------------------


def _earnings(abierta: Alerta) -> Mxn:
    """Earnings de una alerta ALTO; una ALTO sin earnings no existe."""
    if abierta.earnings_mxn is None:
        raise ValueError(f"alerta ALTO sin earnings en {abierta.zona}")
    return abierta.earnings_mxn


def _sin_alerta_con_nivel(abierta: Alerta | None, ctx: ContextoDecision) -> bool:
    return abierta is None and ctx.proyeccion.nivel is not None


def _medio_a_alto(abierta: Alerta | None, ctx: ContextoDecision) -> bool:
    return (
        abierta is not None
        and abierta.nivel is NivelRiesgo.MEDIO
        and ctx.proyeccion.nivel is NivelRiesgo.ALTO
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


def _alto_con_seca(abierta: Alerta | None, ctx: ContextoDecision) -> bool:
    return (
        abierta is not None and abierta.nivel is NivelRiesgo.ALTO and ctx.proyeccion.es_seca
    )


def _medio_con_seca(abierta: Alerta | None, ctx: ContextoDecision) -> bool:
    return (
        abierta is not None and abierta.nivel is NivelRiesgo.MEDIO and ctx.proyeccion.es_seca
    )


def _con_alerta(abierta: Alerta | None, ctx: ContextoDecision) -> bool:
    return abierta is not None


def _siempre(abierta: Alerta | None, ctx: ContextoDecision) -> bool:
    return True


# --- Constructores: (abierta, contexto) -> Decision ---------------------------


def _aviso(ctx: ContextoDecision, **campos) -> Aviso:
    """Aviso con lo común de la proyección; `campos` trae tipo, nivel, pagos y anterior."""
    campos = {"nivel_anterior": None, "pago_a": None} | campos
    return Aviso(
        zona=ctx.proyeccion.zona,
        mm=ctx.proyeccion.mm,
        ratio=ctx.proyeccion.ratio,
        secundarias=(),
        horizonte_h=ctx.politica.horizonte_h,
        minutos_para_actuar=ctx.politica.minutos_para_actuar,
        **campos,
    )


def _decision(ctx: ContextoDecision, **campos) -> Decision:
    """Decisión de la zona; `campos` trae accion, alerta, aviso (opcional) y motivo."""
    return Decision(ctx.proyeccion.zona, proyeccion=ctx.proyeccion, **({"aviso": None} | campos))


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
        ctx, tipo=TipoAviso.ABRE, nivel=p.nivel, pago_de=redondear_mxn(ctx.pago_normal), pago_a=p.pago
    )
    return _decision(ctx, accion=Accion.ABRIR, alerta=alerta, aviso=aviso, motivo=MOTIVO_ABRE)


def _escalar(abierta: Alerta | None, ctx: ContextoDecision) -> Decision:
    aviso = _aviso(
        ctx,
        tipo=TipoAviso.ESCALA,
        nivel=NivelRiesgo.ALTO,
        nivel_anterior=NivelRiesgo.MEDIO,
        pago_de=redondear_mxn(ctx.pago_normal),
        pago_a=ctx.proyeccion.pago,
    )
    alerta = _actualizada(abierta, ctx, NivelRiesgo.ALTO)
    return _decision(ctx, accion=Accion.ESCALAR, alerta=alerta, aviso=aviso, motivo=MOTIVO_ESCALA)


def _subir(abierta: Alerta | None, ctx: ContextoDecision) -> Decision:
    aviso = _aviso(
        ctx,
        tipo=TipoAviso.SUBE,
        nivel=NivelRiesgo.ALTO,
        pago_de=_earnings(abierta),
        pago_a=ctx.proyeccion.pago,
    )
    alerta = _actualizada(abierta, ctx, NivelRiesgo.ALTO)
    return _decision(ctx, accion=Accion.SUBIR, alerta=alerta, aviso=aviso, motivo=MOTIVO_SUBE)


def _cerrar_alto(abierta: Alerta | None, ctx: ContextoDecision) -> Decision:
    aviso = _aviso(
        ctx,
        tipo=TipoAviso.CIERRA,
        nivel=NivelRiesgo.ALTO,
        pago_de=_earnings(abierta),
        pago_a=redondear_mxn(ctx.pago_normal),
    )
    return _decision(
        ctx, accion=Accion.CERRAR, alerta=abierta, aviso=aviso, motivo=MOTIVO_CIERRA_ALTO
    )


def _cerrar_medio(abierta: Alerta | None, ctx: ContextoDecision) -> Decision:
    return _decision(ctx, accion=Accion.CERRAR, alerta=abierta, motivo=MOTIVO_CIERRA_MEDIO)


def _nada_con(motivo: str) -> Callable[[Alerta | None, ContextoDecision], Decision]:
    def constructor(abierta: Alerta | None, ctx: ContextoDecision) -> Decision:
        return _decision(ctx, accion=Accion.NADA, alerta=abierta, motivo=motivo)

    return constructor


Regla = tuple[
    Callable[[Alerta | None, ContextoDecision], bool],
    Callable[[Alerta | None, ContextoDecision], Decision],
]

# Orden = prioridad: gana la primera condición que se cumple.
REGLAS: tuple[Regla, ...] = (
    (_sin_alerta_con_nivel, _abrir),
    (_medio_a_alto, _escalar),
    (_pago_sube_el_paso, _subir),
    (_alto_con_seca, _cerrar_alto),
    (_medio_con_seca, _cerrar_medio),
    (_alto_con_alto, _nada_con(MOTIVO_SUBE_MENOS_DEL_PASO)),
    (_con_alerta, _nada_con(MOTIVO_SIN_CAMBIO)),
    (_siempre, _nada_con(MOTIVO_SIN_RIESGO)),
)


def decidir_zona(abierta: Alerta | None, contexto: ContextoDecision) -> Decision:
    """Primera regla de la tabla cuya condición se cumple."""
    _, constructor = next(r for r in REGLAS if r[0](abierta, contexto))
    return constructor(abierta, contexto)
