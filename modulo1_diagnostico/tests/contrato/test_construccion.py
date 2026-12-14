import copy

import pytest

from contrato_modulo2.construccion import (
    HallazgoFaltante,
    HallazgoInvalido,
    a_diccionario,
    construir_parametros,
)
from contrato_modulo2.tipos import Estimacion, RangoEarnings


def test_construye_desde_hallazgos_completos(hallazgos_ejemplo):
    p = construir_parametros(hallazgos_ejemplo)
    assert p.rango_normal_earnings == RangoEarnings(minimo_mxn=49.0, mediana_mxn=52.6, maximo_mxn=60.0, n=1546)
    assert [c.hasta for c in p.categorias_ratio] == [0.5, 0.9, 1.2, 1.8, None]
    assert [t.hasta_mm_h for t in p.tramos_lluvia] == [0.0, 2.5, 7.6, None]
    assert set(p.zonas) == {"Centro", "San Nicolás"}


def test_hallazgo_faltante_nombra_la_clave(hallazgos_ejemplo):
    del hallazgos_ejemplo["P3.grupo.Centro"]
    with pytest.raises(HallazgoFaltante, match="P3.grupo.Centro"):
        construir_parametros(hallazgos_ejemplo)


def test_hallazgo_de_tipo_incorrecto(hallazgos_ejemplo):
    hallazgos_ejemplo["P2.efecto_lluvia.fuerte"] = 0.61
    with pytest.raises(HallazgoInvalido, match="P2.efecto_lluvia.fuerte"):
        construir_parametros(hallazgos_ejemplo)


def test_zona_sin_umbral_lleva_null(hallazgos_ejemplo):
    hallazgos_ejemplo["P3.umbral_mm_h.Centro"] = None
    assert a_diccionario(construir_parametros(hallazgos_ejemplo))["zonas"]["Centro"]["umbral_mm_h"] is None


def test_estimacion_sin_ic_sale_con_null(hallazgos_ejemplo):
    hallazgos_ejemplo["P5.efecto_rt_pct.alto.fuerte"] = Estimacion(77.0, None, None, 40, 3, significativo=None)
    celda = a_diccionario(construir_parametros(hallazgos_ejemplo))["efecto_pago_repartidores_pct"]["alto"]["fuerte"]
    assert celda == {"valor": 77.0, "ic_inferior": None, "ic_superior": None, "n": 40, "dias": 3, "significativo": None}


def test_celda_de_pago_por_tramo_sin_datos_no_se_inventa(hallazgos_ejemplo):
    del hallazgos_ejemplo["P5.efecto_rt_pct.alto.fuerte"]
    with pytest.raises(HallazgoFaltante, match="P5.efecto_rt_pct.alto.fuerte"):
        construir_parametros(hallazgos_ejemplo)


def test_celda_de_pago_por_tramo_vacia_se_rechaza(hallazgos_ejemplo):
    hallazgos_ejemplo["P5.efecto_rt_pct.alto.fuerte"] = None
    with pytest.raises(HallazgoInvalido, match="P5.efecto_rt_pct.alto.fuerte"):
        construir_parametros(hallazgos_ejemplo)


def test_p5_no_significativo_lleva_estimacion_agrupada(hallazgos_ejemplo):
    hallazgos_ejemplo["P5.efecto_rt_pct.recargo.ligera"] = Estimacion(5.0, -3.0, 12.0, 200, 14, significativo=False)
    d = a_diccionario(construir_parametros(hallazgos_ejemplo))["efecto_pago_repartidores_pct"]
    assert d["agrupado"]["recargo"]["valor"] == hallazgos_ejemplo["P5.efecto_rt_pct_agrupado.recargo"].valor
    assert d["recargo"]["ligera"] == {
        "valor": 5.0, "ic_inferior": -3.0, "ic_superior": 12.0, "n": 200, "dias": 14, "significativo": False,
    }
    agrupado = hallazgos_ejemplo["P5.efecto_rt_pct_agrupado.recargo"]
    assert d["agrupado"]["recargo"] == {
        "valor": agrupado.valor, "ic_inferior": agrupado.ic_inferior, "ic_superior": agrupado.ic_superior,
        "n": agrupado.n, "dias": agrupado.dias, "significativo": agrupado.significativo,
    }


def test_grupo_desconocido_es_invalido(hallazgos_ejemplo):
    hallazgos_ejemplo["P3.grupo.Centro"] = "resistente"
    with pytest.raises(HallazgoInvalido, match="P3.grupo.Centro"):
        construir_parametros(hallazgos_ejemplo)


def test_construccion_no_modifica_hallazgos(hallazgos_ejemplo):
    copia = copy.deepcopy(hallazgos_ejemplo)
    construir_parametros(hallazgos_ejemplo)
    assert hallazgos_ejemplo == copia


def test_numeros_numpy_se_aceptan_y_se_convierten(hallazgos_ejemplo):
    np = pytest.importorskip("numpy")
    hallazgos_ejemplo["E0.rango_normal.minimo"] = np.float64(49.0)
    hallazgos_ejemplo["E0.rango_normal.n"] = np.int64(1546)
    p = construir_parametros(hallazgos_ejemplo)
    assert type(p.rango_normal_earnings.minimo_mxn) is float and type(p.rango_normal_earnings.n) is int


@pytest.mark.parametrize("valor", [True, float("nan"), float("inf"), "49"])
def test_numero_invalido_se_rechaza(hallazgos_ejemplo, valor):
    hallazgos_ejemplo["E0.rango_normal.minimo"] = valor
    with pytest.raises(HallazgoInvalido, match="E0.rango_normal.minimo"):
        construir_parametros(hallazgos_ejemplo)


def test_entero_booleano_se_rechaza(hallazgos_ejemplo):
    hallazgos_ejemplo["P2.desfase_recomendado_h"] = True
    with pytest.raises(HallazgoInvalido, match="P2.desfase_recomendado_h"):
        construir_parametros(hallazgos_ejemplo)


def test_funcion_ratio_ausente_sin_ninguna_pieza(hallazgos_ejemplo):
    p = construir_parametros(hallazgos_ejemplo)
    assert p.zonas["San Nicolás"].funcion_ratio is None
    assert a_diccionario(p)["zonas"]["San Nicolás"]["funcion_ratio"] is None


@pytest.mark.parametrize("clave", ["P3.base_por_hora.Centro", "P3.horas_pico.Centro",
                                   "P3.pendiente_pico_mm_h.Centro", "P3.pendiente_fuera_pico_mm_h.Centro"])
def test_funcion_ratio_con_una_pieza_nula_es_invalida(hallazgos_ejemplo, clave):
    hallazgos_ejemplo[clave] = None
    with pytest.raises(HallazgoInvalido, match=clave):
        construir_parametros(hallazgos_ejemplo)


def test_funcion_ratio_lleva_horas_pico_y_las_dos_pendientes(hallazgos_ejemplo):
    funcion = a_diccionario(construir_parametros(hallazgos_ejemplo))["zonas"]["Centro"]["funcion_ratio"]
    assert list(funcion) == ["base_por_hora", "horas_pico", "pendiente_pico_por_mm_h", "pendiente_fuera_pico_por_mm_h"]
    assert funcion["horas_pico"] == [12, 13, 19, 20]
    assert funcion["pendiente_pico_por_mm_h"]["valor"] == 0.12
    assert funcion["pendiente_fuera_pico_por_mm_h"]["valor"] == -0.05


def test_horas_pico_de_la_zona_deben_ser_enteros(hallazgos_ejemplo):
    hallazgos_ejemplo["P3.horas_pico.Centro"] = ("doce",)
    with pytest.raises(HallazgoInvalido, match="P3.horas_pico.Centro"):
        construir_parametros(hallazgos_ejemplo)


def test_diccionario_usa_horas_como_cadenas_y_orden_del_esquema(hallazgos_ejemplo):
    d = a_diccionario(construir_parametros(hallazgos_ejemplo))
    assert list(d)[:3] == ["version_esquema", "categorias_ratio", "tramos_lluvia"]
    assert list(d["zonas"]["Centro"]["funcion_ratio"]["base_por_hora"]) == [str(h) for h in range(24)]
    assert list(d["zonas"]["Centro"]["ratio_esperado"]["5"]) == ["seco", "ligera", "moderada", "fuerte"]
    assert d["categorias_ratio"][0] == {"categoria": "sobre_oferta", "desde": 0.0, "hasta": 0.5}
    assert d["tramos_lluvia"][0] == {"tramo": "seco", "desde_mm_h": 0.0, "hasta_mm_h": 0.0}


def test_ratio_esperado_con_tramo_desconocido_es_invalido(hallazgos_ejemplo):
    hallazgos_ejemplo["P3.ratio_esperado.Centro"] = {(1, "diluvio"): Estimacion(1.0, None, None, 5, 2)}
    with pytest.raises(HallazgoInvalido, match="P3.ratio_esperado.Centro"):
        construir_parametros(hallazgos_ejemplo)


def test_funcion_ratio_con_solo_pendiente_es_invalida(hallazgos_ejemplo):
    hallazgos_ejemplo["P3.base_por_hora.Centro"] = None
    with pytest.raises(HallazgoInvalido, match="P3.base_por_hora.Centro"):
        construir_parametros(hallazgos_ejemplo)


def test_base_por_hora_sale_ordenada_por_hora(hallazgos_ejemplo):
    horas_barajadas = [13, 2, 23, 0, 7, 19, 1, 11, 5, 17, 3, 21, 9, 15, 4, 22, 8, 12, 6, 20, 10, 16, 14, 18]
    hallazgos_ejemplo["P3.base_por_hora.Centro"] = {h: 1.0 for h in horas_barajadas}
    base = a_diccionario(construir_parametros(hallazgos_ejemplo))["zonas"]["Centro"]["funcion_ratio"]["base_por_hora"]
    assert list(base) == [str(h) for h in range(24)]


def test_booleano_de_numpy_se_acepta_y_se_convierte(hallazgos_ejemplo):
    np = pytest.importorskip("numpy")
    hallazgos_ejemplo["P3.vulnerable.Centro"] = np.bool_(True)
    p = construir_parametros(hallazgos_ejemplo)
    assert p.zonas["Centro"].vulnerable is True


@pytest.mark.parametrize("valor", [1, "si", None])
def test_vulnerable_no_booleano_se_rechaza(hallazgos_ejemplo, valor):
    hallazgos_ejemplo["P3.vulnerable.Centro"] = valor
    with pytest.raises(HallazgoInvalido, match="P3.vulnerable.Centro"):
        construir_parametros(hallazgos_ejemplo)


def test_variacion_de_la_proyeccion_lleva_los_dos_percentiles(hallazgos_ejemplo):
    variacion = a_diccionario(construir_parametros(hallazgos_ejemplo))["variacion_proyeccion_pct"]
    assert list(variacion) == ["p80", "p90"]
    assert variacion["p80"]["valor"] == hallazgos_ejemplo["P3.variacion_proyeccion_pct.p80"].valor
    assert variacion["p90"]["valor"] == hallazgos_ejemplo["P3.variacion_proyeccion_pct.p90"].valor


@pytest.mark.parametrize("percentil", ["p80", "p90"])
def test_variacion_de_la_proyeccion_faltante_nombra_la_clave(hallazgos_ejemplo, percentil):
    del hallazgos_ejemplo[f"P3.variacion_proyeccion_pct.{percentil}"]
    with pytest.raises(HallazgoFaltante, match=f"P3.variacion_proyeccion_pct.{percentil}"):
        construir_parametros(hallazgos_ejemplo)


def test_variacion_de_la_proyeccion_nula_se_rechaza(hallazgos_ejemplo):
    hallazgos_ejemplo["P3.variacion_proyeccion_pct.p90"] = None
    with pytest.raises(HallazgoInvalido, match="P3.variacion_proyeccion_pct.p90"):
        construir_parametros(hallazgos_ejemplo)
