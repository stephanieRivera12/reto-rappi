from datetime import date, datetime

import pytest

from agente_telegram.dominio.impacto import impacto_del_dia
from agente_telegram.dominio.tipos import AlertaDelDia, RealDeHora
from motor_alertas.dominio.tipos import MmPorHora, NivelRiesgo, NombreZona, Ratio

CORTE = Ratio(1.8)
FECHA = date(2026, 3, 12)
ZONA = NombreZona("Santiago")


def alerta(hora: int, zona=ZONA, nivel=NivelRiesgo.ALTO) -> AlertaDelDia:
    return AlertaDelDia(zona, datetime(2026, 3, 12, hora), nivel, MmPorHora(7.2), Ratio(1.9))


def real(mm: float, ratio: float | None) -> RealDeHora:
    return RealDeHora(MmPorHora(mm), None if ratio is None else Ratio(ratio))


def test_impacto_repeticion_saturo_y_no_saturo():
    a1, a2 = alerta(19), alerta(20)
    reales = {(ZONA, a1.hora): real(6.0, 2.1), (ZONA, a2.hora): real(1.0, 1.2)}
    dia = impacto_del_dia(FECHA, (a1, a2), reales, CORTE)
    assert dia.con_ratio_real is True
    assert [i.saturo for i in dia.impactos] == [True, False]
    assert [i.falso_positivo for i in dia.impactos] == [False, True]  # se alertó y no pasó el corte
    assert dia.fecha == FECHA


@pytest.mark.parametrize(
    ("nivel", "ratio_real", "acierto", "falso_positivo"),
    [
        (NivelRiesgo.BAJO, 1.2, True, False),  # predijo que no saturaría y no saturó
        (NivelRiesgo.BAJO, 2.1, False, False),
        (NivelRiesgo.MEDIO, 1.2, None, False),  # seguimiento: no pide cambiar el pago
        (NivelRiesgo.MEDIO, 2.1, None, False),
        (NivelRiesgo.ALTO, 1.2, False, True),
        (NivelRiesgo.ALTO, 2.1, True, False),
        (NivelRiesgo.CRITICO, 1.2, False, True),
        (NivelRiesgo.CRITICO, 2.1, True, False),
    ],
)
def test_impacto_repeticion_juzga_cada_alerta_segun_su_nivel(nivel, ratio_real, acierto, falso_positivo):
    a = alerta(19, nivel=nivel)
    dia = impacto_del_dia(FECHA, (a,), {(ZONA, a.hora): real(5.0, ratio_real)}, CORTE)
    assert (dia.impactos[0].acierto, dia.impactos[0].falso_positivo) == (acierto, falso_positivo)


def test_impacto_repeticion_falso_positivo_lo_decide_el_ratio_no_la_lluvia():
    a1, a2 = alerta(19), alerta(20)
    reales = {(ZONA, a1.hora): real(0.0, 2.0), (ZONA, a2.hora): real(5.0, 1.0)}
    dia = impacto_del_dia(FECHA, (a1, a2), reales, CORTE)
    assert [i.falso_positivo for i in dia.impactos] == [False, True]


def test_impacto_repeticion_hora_sin_ratio_queda_indeterminada():
    a1, a2 = alerta(19), alerta(20)
    reales = {(ZONA, a1.hora): real(0.0, None), (ZONA, a2.hora): real(5.0, 2.0)}
    dia = impacto_del_dia(FECHA, (a1, a2), reales, CORTE)
    assert (dia.impactos[0].saturo, dia.impactos[0].falso_positivo) == (None, None)


def test_impacto_ratio_igual_al_corte_satura():
    a = alerta(19)
    dia = impacto_del_dia(FECHA, (a,), {(ZONA, a.hora): real(3.0, 1.8)}, CORTE)
    assert dia.impactos[0].saturo is True


def test_impacto_vivo_falso_positivo_sin_ratio():
    a1, a2 = alerta(19), alerta(20)
    reales = {(ZONA, a1.hora): real(0.0, None), (ZONA, a2.hora): real(4.0, None)}
    dia = impacto_del_dia(FECHA, (a1, a2), reales, CORTE)
    assert dia.con_ratio_real is False
    assert [i.saturo for i in dia.impactos] == [None, None]
    assert [i.falso_positivo for i in dia.impactos] == [True, False]


def test_impacto_alerta_sin_real_queda_indeterminada():
    a = alerta(19)
    dia = impacto_del_dia(FECHA, (a,), {}, CORTE)
    imp = dia.impactos[0]
    assert (imp.real, imp.saturo, imp.falso_positivo) == (None, None, None)
    assert dia.con_ratio_real is False


def test_impacto_con_ratio_real_si_alguna_lo_trae():
    a1, a2 = alerta(19), alerta(20)
    reales = {(ZONA, a1.hora): real(1.0, None), (ZONA, a2.hora): real(1.0, 1.0)}
    assert impacto_del_dia(FECHA, (a1, a2), reales, CORTE).con_ratio_real is True


def test_impacto_sin_alertas():
    dia = impacto_del_dia(FECHA, (), {}, CORTE)
    assert dia.impactos == ()
    assert dia.con_ratio_real is False
