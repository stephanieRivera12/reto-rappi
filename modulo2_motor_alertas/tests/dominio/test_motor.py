"""Pruebas del motor de reglas del Módulo 1 sobre varias zonas."""

from dataclasses import replace
from datetime import datetime

from motor_alertas.dominio.motor import MotorReglasModulo1
from motor_alertas.dominio.tipos import (
    Accion,
    NivelRiesgo,
    EntradaMotor,
    MmPorHora,
    OrigenPronostico,
    Percentil,
    Politica,
    Pronostico,
    TipoAviso,
    Mxn,
    NombreZona,
)

SANTIAGO = NombreZona("Santiago")
CARRETERA = NombreZona("Carretera Nacional")
AHORA = datetime(2024, 3, 4, 16, 20)
HORA_OBJETIVO = datetime(2024, 3, 4, 17)
LLUVIA_FUERTE = MmPorHora(10.0)
SIN_LLUVIA = MmPorHora(0.0)
POLITICA = Politica(Percentil.P80, 1, Mxn(5.0), 30)


def _entrada(referencia, lluvia_por_zona, abiertas=None) -> EntradaMotor:
    lluvias = {
        z.nombre: {HORA_OBJETIVO: lluvia_por_zona.get(z.nombre, SIN_LLUVIA)}
        for z in referencia.zonas
    }
    return EntradaMotor(
        referencia, POLITICA, Pronostico(OrigenPronostico.VIVO, lluvias), abiertas or {}, AHORA
    )


def _abiertas_de(decisiones) -> dict:
    return {d.zona: d.alerta for d in decisiones if d.alerta and d.accion is not Accion.CERRAR}


def test_una_decision_por_zona_en_orden(referencia_real):
    decisiones = MotorReglasModulo1().decidir(_entrada(referencia_real, {}))
    assert tuple(d.zona for d in decisiones) == tuple(z.nombre for z in referencia_real.zonas)
    assert all(d.accion is Accion.NADA for d in decisiones)


def test_secundarias_excluyen_zonas_con_alerta_propia(referencia_real):
    solo_santiago = _entrada(referencia_real, {SANTIAGO: LLUVIA_FUERTE})
    d_solo = next(
        d for d in MotorReglasModulo1().decidir(solo_santiago) if d.zona == SANTIAGO
    )
    assert CARRETERA in d_solo.aviso.secundarias

    ambas = _entrada(referencia_real, {SANTIAGO: LLUVIA_FUERTE, CARRETERA: LLUVIA_FUERTE})
    d_ambas = next(d for d in MotorReglasModulo1().decidir(ambas) if d.zona == SANTIAGO)
    assert d_ambas.aviso.tipo is TipoAviso.ABRE
    assert CARRETERA not in d_ambas.aviso.secundarias
    assert d_ambas.aviso.secundarias == ()


def test_cierra_sin_secundarias(referencia_real):
    motor = MotorReglasModulo1()
    abre = motor.decidir(_entrada(referencia_real, {SANTIAGO: LLUVIA_FUERTE}))
    cierre = motor.decidir(_entrada(referencia_real, {}, _abiertas_de(abre)))
    d = next(d for d in cierre if d.zona == SANTIAGO)
    assert d.accion is Accion.CERRAR
    assert d.aviso.tipo is TipoAviso.CIERRA
    assert d.aviso.secundarias == ()


def test_misma_hora_dos_veces_no_repite_avisos(referencia_real):
    motor = MotorReglasModulo1()
    lluvias = {z.nombre: LLUVIA_FUERTE for z in referencia_real.zonas}
    primera = motor.decidir(_entrada(referencia_real, lluvias))
    assert any(d.accion is Accion.ABRIR for d in primera)
    abiertas = {n: replace(a, id=i) for i, (n, a) in enumerate(_abiertas_de(primera).items())}
    segunda = motor.decidir(_entrada(referencia_real, lluvias, abiertas))
    assert all(d.accion is Accion.NADA and d.aviso is None for d in segunda)


def _alerta_de(decisiones, zona: NombreZona):
    return next(d for d in decisiones if d.zona == zona).alerta


def _decision_de(decisiones, zona: NombreZona):
    return next(d for d in decisiones if d.zona == zona)


def test_secundarias_en_aviso_de_escalamiento(referencia_real):
    motor = MotorReglasModulo1()
    lluvia = _entrada(referencia_real, {SANTIAGO: LLUVIA_FUERTE})
    abierta = replace(
        _alerta_de(motor.decidir(lluvia), SANTIAGO), nivel=NivelRiesgo.MEDIO, earnings_mxn=None
    )

    decision = _decision_de(motor.decidir(replace(lluvia, abiertas={SANTIAGO: abierta})), SANTIAGO)

    assert decision.aviso.tipo is TipoAviso.ESCALA
    assert CARRETERA in decision.aviso.secundarias


def test_secundarias_en_aviso_de_subida(referencia_real):
    motor = MotorReglasModulo1()
    lluvia = _entrada(referencia_real, {SANTIAGO: LLUVIA_FUERTE})
    pago_actual = _alerta_de(motor.decidir(lluvia), SANTIAGO).earnings_mxn
    abierta = replace(
        _alerta_de(motor.decidir(lluvia), SANTIAGO), earnings_mxn=Mxn(pago_actual - POLITICA.paso_subida_mxn)
    )

    decision = _decision_de(motor.decidir(replace(lluvia, abiertas={SANTIAGO: abierta})), SANTIAGO)

    assert decision.aviso.tipo is TipoAviso.SUBE
    assert CARRETERA in decision.aviso.secundarias


def test_zona_sin_cambio_con_alerta_abierta_no_es_secundaria_de_otra(referencia_real):
    motor = MotorReglasModulo1()
    ambas = _entrada(referencia_real, {SANTIAGO: LLUVIA_FUERTE, CARRETERA: LLUVIA_FUERTE})
    abierta_en_carretera = _alerta_de(motor.decidir(ambas), CARRETERA)

    decisiones = motor.decidir(replace(ambas, abiertas={CARRETERA: abierta_en_carretera}))

    assert _decision_de(decisiones, CARRETERA).accion is Accion.NADA
    santiago = _decision_de(decisiones, SANTIAGO)
    assert santiago.aviso.tipo is TipoAviso.ABRE
    assert CARRETERA not in santiago.aviso.secundarias
