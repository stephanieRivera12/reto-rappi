"""Pruebas de la decisión por zona: una por fila de la tabla de reglas."""

from datetime import datetime

from motor_alertas.dominio.decision import ContextoDecision, decidir_zona
from motor_alertas.dominio.tipos import (
    Accion,
    Alerta,
    MmPorHora,
    Mxn,
    NivelRiesgo,
    NombreZona,
    Percentil,
    Politica,
    Proyeccion,
    Ratio,
    TipoAviso,
)

SANTIAGO = NombreZona("Santiago")
AHORA = datetime(2024, 3, 4, 16, 20)
HORA_OBJETIVO = datetime(2024, 3, 4, 17)
PAGO_NORMAL = Mxn(55.0)
PASO = Mxn(5.0)
HORIZONTE_H = 1
MINUTOS = 30
POLITICA = Politica(Percentil.P80, HORIZONTE_H, PASO, MINUTOS)
MM_ALTO = MmPorHora(7.2)
RATIO_ALTO = Ratio(2.4)
MM_MEDIO = MmPorHora(1.2)
RATIO_MEDIO = Ratio(1.7)


def _proyeccion(nivel, pago=None, mm=MM_ALTO, ratio=RATIO_ALTO) -> Proyeccion:
    return Proyeccion(SANTIAGO, HORA_OBJETIVO, mm, ratio, nivel, pago)


def _seca() -> Proyeccion:
    return Proyeccion(SANTIAGO, HORA_OBJETIVO, MmPorHora(0.0), Ratio(0.9), None, None)


def _abierta(nivel, earnings) -> Alerta:
    return Alerta(7, SANTIAGO, nivel, MM_ALTO, RATIO_ALTO, earnings, AHORA, AHORA)


def _decidir(abierta, proyeccion):
    return decidir_zona(abierta, ContextoDecision(proyeccion, POLITICA, PAGO_NORMAL, AHORA))


def test_abre_alto():
    d = _decidir(None, _proyeccion(NivelRiesgo.ALTO, Mxn(74.0)))
    assert d.accion is Accion.ABRIR
    assert d.aviso.tipo is TipoAviso.ABRE
    assert (d.aviso.nivel, d.aviso.nivel_anterior) == (NivelRiesgo.ALTO, None)
    assert (d.aviso.pago_de, d.aviso.pago_a) == (55.0, 74.0)
    assert (d.aviso.horizonte_h, d.aviso.minutos_para_actuar) == (HORIZONTE_H, MINUTOS)
    assert d.alerta.id is None
    assert d.alerta.earnings_mxn == 74.0
    assert d.alerta.abierta_en == d.alerta.actualizada_en == AHORA


def test_abre_medio_sin_pago():
    d = _decidir(None, _proyeccion(NivelRiesgo.MEDIO, None, MM_MEDIO, RATIO_MEDIO))
    assert d.accion is Accion.ABRIR
    assert (d.aviso.pago_de, d.aviso.pago_a) == (55.0, None)
    assert d.alerta.nivel is NivelRiesgo.MEDIO
    assert d.alerta.earnings_mxn is None


def test_escala_de_medio_a_alto():
    abierta = _abierta(NivelRiesgo.MEDIO, None)
    d = _decidir(abierta, _proyeccion(NivelRiesgo.ALTO, Mxn(63.0)))
    assert d.accion is Accion.ESCALAR
    assert d.aviso.tipo is TipoAviso.ESCALA
    assert d.aviso.nivel_anterior is NivelRiesgo.MEDIO
    assert (d.aviso.pago_de, d.aviso.pago_a) == (55.0, 63.0)
    assert (d.alerta.id, d.alerta.nivel, d.alerta.earnings_mxn) == (7, NivelRiesgo.ALTO, 63.0)
    assert d.alerta.abierta_en == abierta.abierta_en


def test_sube_con_paso_completo():
    d = _decidir(_abierta(NivelRiesgo.ALTO, Mxn(74.0)), _proyeccion(NivelRiesgo.ALTO, Mxn(79.0)))
    assert d.accion is Accion.SUBIR
    assert d.aviso.tipo is TipoAviso.SUBE
    assert (d.aviso.pago_de, d.aviso.pago_a) == (74.0, 79.0)
    assert d.alerta.earnings_mxn == 79.0


def test_no_sube_con_menos_del_paso():
    abierta = _abierta(NivelRiesgo.ALTO, Mxn(74.0))
    d = _decidir(abierta, _proyeccion(NivelRiesgo.ALTO, Mxn(78.0)))
    assert d.accion is Accion.NADA
    assert d.aviso is None
    assert d.alerta == abierta


def test_pago_no_baja():
    abierta = _abierta(NivelRiesgo.ALTO, Mxn(74.0))
    d = _decidir(abierta, _proyeccion(NivelRiesgo.ALTO, Mxn(65.0)))
    assert (d.accion, d.aviso, d.alerta) == (Accion.NADA, None, abierta)


def test_alto_no_regresa_a_medio():
    abierta = _abierta(NivelRiesgo.ALTO, Mxn(74.0))
    d = _decidir(abierta, _proyeccion(NivelRiesgo.MEDIO, None, MM_MEDIO, RATIO_MEDIO))
    assert (d.accion, d.aviso, d.alerta) == (Accion.NADA, None, abierta)


def test_medio_sigue_medio_no_cambia():
    abierta = _abierta(NivelRiesgo.MEDIO, None)
    d = _decidir(abierta, _proyeccion(NivelRiesgo.MEDIO, None, MM_MEDIO, RATIO_MEDIO))
    assert (d.accion, d.aviso, d.alerta) == (Accion.NADA, None, abierta)


def test_lluvia_sin_nivel_no_cambia_la_alerta_abierta():
    abierta = _abierta(NivelRiesgo.ALTO, Mxn(74.0))
    d = _decidir(abierta, _proyeccion(None, None, MmPorHora(0.3), Ratio(1.0)))
    assert (d.accion, d.aviso, d.alerta) == (Accion.NADA, None, abierta)


def test_cierra_alto_avisa_de_earnings_a_55():
    abierta = _abierta(NivelRiesgo.ALTO, Mxn(88.0))
    d = _decidir(abierta, _seca())
    assert d.accion is Accion.CERRAR
    assert d.aviso.tipo is TipoAviso.CIERRA
    assert (d.aviso.pago_de, d.aviso.pago_a) == (88.0, 55.0)
    assert d.alerta == abierta


def test_cierra_medio_sin_aviso():
    abierta = _abierta(NivelRiesgo.MEDIO, None)
    d = _decidir(abierta, _seca())
    assert (d.accion, d.aviso, d.alerta) == (Accion.CERRAR, None, abierta)


def test_sin_alerta_ni_nivel_nada():
    for proyeccion in (_seca(), _proyeccion(None, None, MmPorHora(0.3), Ratio(1.0))):
        d = _decidir(None, proyeccion)
        assert (d.accion, d.aviso, d.alerta) == (Accion.NADA, None, None)


def test_abre_bajo_sin_pago():
    d = _decidir(None, _proyeccion(NivelRiesgo.BAJO, None, MM_MEDIO, RATIO_MEDIO))
    assert (d.accion, d.aviso.tipo, d.aviso.nivel) == (
        Accion.ABRIR,
        TipoAviso.ABRE,
        NivelRiesgo.BAJO,
    )
    assert d.aviso.pago_a is None
    assert d.alerta.earnings_mxn is None


def test_escala_de_bajo_a_medio():
    d = _decidir(
        _abierta(NivelRiesgo.BAJO, None),
        _proyeccion(NivelRiesgo.MEDIO, None, MM_MEDIO, RATIO_MEDIO),
    )
    assert (d.accion, d.aviso.tipo) == (Accion.ESCALAR, TipoAviso.ESCALA)
    assert (d.aviso.nivel, d.aviso.nivel_anterior) == (NivelRiesgo.MEDIO, NivelRiesgo.BAJO)
    assert d.aviso.pago_a is None


def test_escala_salta_niveles_de_bajo_a_alto():
    d = _decidir(_abierta(NivelRiesgo.BAJO, None), _proyeccion(NivelRiesgo.ALTO, Mxn(74.0)))
    assert d.accion is Accion.ESCALAR
    assert (d.aviso.nivel, d.aviso.nivel_anterior) == (NivelRiesgo.ALTO, NivelRiesgo.BAJO)
    assert (d.aviso.pago_de, d.aviso.pago_a) == (55.0, 74.0)
    assert (d.alerta.nivel, d.alerta.earnings_mxn) == (NivelRiesgo.ALTO, 74.0)


def test_escala_de_alto_a_critico_parte_del_pago_ya_subido():
    d = _decidir(_abierta(NivelRiesgo.ALTO, Mxn(80.0)), _proyeccion(NivelRiesgo.CRITICO, Mxn(97.0)))
    assert d.accion is Accion.ESCALAR
    assert (d.aviso.pago_de, d.aviso.pago_a) == (80.0, 97.0)
    assert (d.aviso.nivel, d.aviso.nivel_anterior) == (NivelRiesgo.CRITICO, NivelRiesgo.ALTO)


def test_critico_no_regresa_a_alto():
    abierta = _abierta(NivelRiesgo.CRITICO, Mxn(97.0))
    d = _decidir(abierta, _proyeccion(NivelRiesgo.ALTO, Mxn(80.0)))
    assert (d.accion, d.aviso, d.alerta) == (Accion.NADA, None, abierta)


def test_medio_no_regresa_a_bajo():
    abierta = _abierta(NivelRiesgo.MEDIO, None)
    d = _decidir(abierta, _proyeccion(NivelRiesgo.BAJO, None, MM_MEDIO, RATIO_MEDIO))
    assert (d.accion, d.aviso, d.alerta) == (Accion.NADA, None, abierta)


def test_critico_con_critico_no_avisa_sube():
    abierta = _abierta(NivelRiesgo.CRITICO, Mxn(97.0))
    d = _decidir(abierta, _proyeccion(NivelRiesgo.CRITICO, Mxn(97.0)))
    assert (d.accion, d.aviso, d.alerta) == (Accion.NADA, None, abierta)


def test_cierra_critico_avisa_de_97_a_55():
    abierta = _abierta(NivelRiesgo.CRITICO, Mxn(97.0))
    d = _decidir(abierta, _seca())
    assert (d.accion, d.aviso.tipo) == (Accion.CERRAR, TipoAviso.CIERRA)
    assert (d.aviso.pago_de, d.aviso.pago_a) == (97.0, 55.0)
    assert d.alerta == abierta


def test_cierra_bajo_sin_aviso():
    abierta = _abierta(NivelRiesgo.BAJO, None)
    d = _decidir(abierta, _seca())
    assert (d.accion, d.aviso, d.alerta) == (Accion.CERRAR, None, abierta)


def test_bajo_abierta_con_nivel_desactivado_sigue_igual_y_cierra_sin_aviso():
    abierta = _abierta(NivelRiesgo.BAJO, None)
    con_lluvia = _decidir(abierta, _proyeccion(None, None, MmPorHora(0.3), Ratio(1.0)))
    assert (con_lluvia.accion, con_lluvia.aviso, con_lluvia.alerta) == (Accion.NADA, None, abierta)
    seca = _decidir(abierta, _seca())
    assert (seca.accion, seca.aviso, seca.alerta) == (Accion.CERRAR, None, abierta)
