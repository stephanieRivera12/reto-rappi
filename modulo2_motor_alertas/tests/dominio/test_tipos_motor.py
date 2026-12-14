"""Pruebas de los tipos de riesgo: orden de niveles y activación en la política."""

from motor_alertas.dominio.tipos import Mxn, NivelRiesgo, Percentil, Politica, Riesgo


def test_orden_de_los_niveles():
    assert list(NivelRiesgo) == [
        NivelRiesgo.BAJO,
        NivelRiesgo.MEDIO,
        NivelRiesgo.ALTO,
        NivelRiesgo.CRITICO,
    ]
    assert NivelRiesgo.CRITICO.supera(NivelRiesgo.ALTO)
    assert NivelRiesgo.MEDIO.supera(NivelRiesgo.BAJO)
    assert not NivelRiesgo.ALTO.supera(NivelRiesgo.ALTO)
    assert not NivelRiesgo.BAJO.supera(NivelRiesgo.CRITICO)


def test_solo_alto_y_critico_suben_pago():
    assert [n for n in NivelRiesgo if n.sube_pago] == [NivelRiesgo.ALTO, NivelRiesgo.CRITICO]


def test_politica_por_omision_tiene_los_cuatro_activos():
    politica = Politica(Percentil.P80, 1, Mxn(5.0), 30)
    assert all(politica.esta_activo(n) for n in NivelRiesgo)


def test_politica_con_bajo_desactivado():
    riesgos = tuple(Riesgo(n, n is not NivelRiesgo.BAJO) for n in NivelRiesgo)
    politica = Politica(Percentil.P80, 1, Mxn(5.0), 30, riesgos)
    assert not politica.esta_activo(NivelRiesgo.BAJO)
    assert politica.esta_activo(NivelRiesgo.MEDIO)
