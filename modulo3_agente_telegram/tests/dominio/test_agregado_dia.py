from datetime import datetime

import pytest
from fabrica_avisos_agente import impacto, impacto_dia

from agente_telegram.dominio.agregado_dia import agregado_del_dia


def test_promedia_ratio_y_lluvia_de_las_alertas_de_cada_hora():
    dia = impacto_dia(
        impacto(zona="Centro", hora_h=20, mm=8.0, ratio=2.0, real_mm=7.0, real_ratio=1.0),
        impacto(zona="Santiago", hora_h=19, mm=3.0, ratio=2.0, real_mm=2.0, real_ratio=1.0),
        impacto(zona="Cumbres", hora_h=19, mm=3.0, ratio=3.0, real_mm=4.0, real_ratio=1.5),
    )

    por_hora = agregado_del_dia(dia).por_hora

    assert [h.hora for h in por_hora] == [datetime(2026, 3, 12, 19), datetime(2026, 3, 12, 20)]
    assert [(h.ratio_proyectado, h.ratio_real) for h in por_hora] == [(2.5, 1.25), (2.0, 1.0)]
    assert [(h.mm_pronosticada, h.mm_real) for h in por_hora] == [(3.0, 3.0), (8.0, 7.0)]


def test_el_promedio_general_es_la_media_de_todas_las_alertas_no_de_las_horas():
    dia = impacto_dia(
        impacto(hora_h=19, ratio=2.0, real_ratio=1.0),
        impacto(hora_h=19, ratio=2.0, real_ratio=1.0),
        impacto(hora_h=20, ratio=5.0, real_ratio=2.5),
    )

    agregado = agregado_del_dia(dia)

    assert (agregado.promedio_proyectado, agregado.promedio_real) == (3.0, 1.5)


def test_sin_ratio_real_no_hay_promedio_real_ni_desviaciones():
    dia = impacto_dia(impacto(real_ratio=None, saturo=None), con_ratio_real=False)

    agregado = agregado_del_dia(dia)

    assert agregado.promedio_real is None
    assert agregado.por_hora[0].ratio_real is None
    assert agregado.desviaciones == ()


def test_las_tres_mayores_desviaciones_van_de_mayor_a_menor():
    dia = impacto_dia(
        impacto(zona="Centro", hora_h=19, ratio=2.0, real_ratio=1.5),
        impacto(zona="Santiago", hora_h=20, ratio=4.1, real_ratio=1.2),
        impacto(zona="Cumbres", hora_h=19, ratio=1.0, real_ratio=2.5),
        impacto(zona="Santiago", hora_h=19, ratio=2.7, real_ratio=1.5),
        impacto(zona="La Fe", hora_h=21, ratio=1.9, real_ratio=None),
    )

    desviaciones = agregado_del_dia(dia).desviaciones

    assert [(d.alerta.zona, d.alerta.hora.hour) for d in desviaciones] == [
        ("Santiago", 20), ("Cumbres", 19), ("Santiago", 19),
    ]
    assert desviaciones[0].ratio_real == pytest.approx(1.2)


def test_dia_sin_alertas_no_tiene_horas_ni_promedios():
    agregado = agregado_del_dia(impacto_dia())

    assert agregado.por_hora == ()
    assert (agregado.promedio_proyectado, agregado.promedio_real) == (None, None)
