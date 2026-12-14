import json
from typing import Any

import pytest

from contrato_modulo2 import constantes
from contrato_modulo2.construccion import a_diccionario, construir_parametros
from contrato_modulo2.validacion import ParametrosInvalidos, validar


def poner(datos: dict[str, Any], ruta: tuple[str, ...], valor: object) -> None:
    destino = datos
    for clave in ruta[:-1]:
        destino = destino[clave]
    destino[ruta[-1]] = valor


def test_json_construido_valida(hallazgos_ejemplo):
    validar(a_diccionario(construir_parametros(hallazgos_ejemplo)))


def test_clave_desconocida_se_rechaza(datos_validos):
    datos_validos["extra"] = 1
    with pytest.raises(ParametrosInvalidos, match="extra"):
        validar(datos_validos)


def test_clave_desconocida_anidada_se_rechaza(datos_validos):
    datos_validos["zonas"]["Centro"]["comentario"] = "x"
    with pytest.raises(ParametrosInvalidos):
        validar(datos_validos)


def test_falta_campo_obligatorio(datos_validos):
    del datos_validos["rango_normal_earnings"]["mediana_mxn"]
    with pytest.raises(ParametrosInvalidos, match="mediana_mxn"):
        validar(datos_validos)


@pytest.mark.parametrize("ruta,valor", [(("desfase_recomendado_h",), 4), (("horas_pico",), [24]),
                                        (("rango_normal_earnings", "minimo_mxn"), -1),
                                        (("zonas", "Centro", "funcion_ratio", "horas_pico"), [24]),
                                        (("zonas", "Centro", "funcion_ratio", "horas_pico"), [12, 12]),
                                        (("zonas", "Centro", "funcion_ratio", "horas_pico"), [])])
def test_valores_fuera_de_rango(datos_validos, ruta, valor):
    poner(datos_validos, ruta, valor)
    with pytest.raises(ParametrosInvalidos):
        validar(datos_validos)


def test_nombre_de_zona_con_control_se_rechaza(datos_validos):
    datos_validos["zonas"]["Centro\n"] = datos_validos["zonas"]["Centro"]
    with pytest.raises(ParametrosInvalidos):
        validar(datos_validos)


@pytest.mark.parametrize("corte", [0.9, 1.2, 1.8])
def test_cortes_del_ratio_en_el_limite_se_conservan(hallazgos_ejemplo, corte):
    d = a_diccionario(construir_parametros(hallazgos_ejemplo))
    assert corte in [c["hasta"] for c in d["categorias_ratio"]]


def test_ratio_esperado_sin_un_tramo_se_rechaza(datos_validos):
    del datos_validos["zonas"]["Centro"]["ratio_esperado"]["3"]["fuerte"]
    with pytest.raises(ParametrosInvalidos, match="fuerte"):
        validar(datos_validos)


def test_ratio_esperado_con_23_horas_se_rechaza(datos_validos):
    del datos_validos["zonas"]["Centro"]["ratio_esperado"]["3"]
    with pytest.raises(ParametrosInvalidos, match="ratio_esperado"):
        validar(datos_validos)


def test_categorias_fuera_de_orden_se_rechazan(datos_validos):
    datos_validos["categorias_ratio"].reverse()
    with pytest.raises(ParametrosInvalidos, match="categorias_ratio"):
        validar(datos_validos)


def _con_clave_renombrada(objeto: dict[str, Any], clave: str, nueva: str) -> None:
    objeto[nueva] = objeto.pop(clave)


@pytest.mark.parametrize("ruta", [("ratio_esperado",), ("funcion_ratio", "base_por_hora")])
@pytest.mark.parametrize("clave_mala", ["5\n", "05", "24", " 5", "5.0"])
def test_clave_de_hora_inexacta_se_rechaza(datos_validos, ruta, clave_mala):
    objeto = datos_validos["zonas"]["Centro"]
    for parte in ruta:
        objeto = objeto[parte]
    _con_clave_renombrada(objeto, "5", clave_mala)
    with pytest.raises(ParametrosInvalidos):
        validar(datos_validos)


def _valor_en(datos: dict[str, Any], ruta: tuple[str | int, ...]) -> Any:
    for parte in ruta:
        datos = datos[parte]
    return datos


@pytest.mark.parametrize("ruta,corte", [
    (("tramos_lluvia", 2, "desde_mm_h"), 2.5),
    (("tramos_lluvia", 1, "hasta_mm_h"), 2.5),
    (("tramos_lluvia", 3, "desde_mm_h"), 7.6),
    (("tramos_lluvia", 2, "hasta_mm_h"), 7.6),
    (("rango_normal_earnings", "maximo_mxn"), 60.0),
    (("niveles_pago", 0, "hasta_mxn"), 60.0),
    (("niveles_pago", 1, "desde_mxn"), 60.0),
    (("niveles_pago", 1, "hasta_mxn"), 90.0),
    (("niveles_pago", 2, "desde_mxn"), 90.0),
    (("categorias_ratio", 2, "desde"), 0.9),
    (("categorias_ratio", 3, "desde"), 1.2),
    (("categorias_ratio", 4, "desde"), 1.8),
])
def test_valores_justo_en_los_cortes_se_conservan_y_validan(hallazgos_ejemplo, ruta, corte):
    datos = a_diccionario(construir_parametros(hallazgos_ejemplo))
    assert _valor_en(datos, ruta) == corte
    validar(datos)


def test_celda_de_pago_sin_datos_no_valida_como_nula(datos_validos):
    datos_validos["efecto_pago_repartidores_pct"]["alto"]["fuerte"] = None
    with pytest.raises(ParametrosInvalidos, match="fuerte"):
        validar(datos_validos)


def _esquema() -> dict[str, Any]:
    return json.loads(constantes.RUTA_ESQUEMA.read_text(encoding=constantes.CODIFICACION_ESQUEMA))


RUTAS_CON_SEMANTICA_DOCUMENTADA = [
    ("properties", "categorias_ratio"),
    ("properties", "tramos_lluvia"),
    ("properties", "efecto_lluvia_ratio"),
    ("properties", "umbral_lluvia", "properties", "unico_mm_h"),
    ("properties", "efecto_pago_repartidores_pct"),
    ("properties", "efecto_pago_repartidores_pct", "properties", "agrupado"),
    ("$defs", "estimacion", "properties", "significativo"),
    ("$defs", "funcion_ratio", "properties", "base_por_hora"),
    ("$defs", "funcion_ratio", "properties", "horas_pico"),
    ("$defs", "funcion_ratio", "properties", "pendiente_pico_por_mm_h"),
    ("$defs", "funcion_ratio", "properties", "pendiente_fuera_pico_por_mm_h"),
    ("$defs", "parametros_zona", "properties", "ratio_esperado"),
    ("$defs", "parametros_zona", "properties", "umbral_mm_h"),
    ("properties", "variacion_proyeccion_pct"),
]


@pytest.mark.parametrize("ruta", RUTAS_CON_SEMANTICA_DOCUMENTADA, ids="/".join)
def test_campos_con_semantica_no_obvia_tienen_description(ruta):
    nodo = _valor_en(_esquema(), ruta)
    assert nodo.get("description", "").strip()


RUTAS_AJUSTADAS_CON_PAGO_NORMAL = [
    ("$defs", "funcion_ratio", "properties", "base_por_hora"),
    ("$defs", "funcion_ratio", "properties", "pendiente_pico_por_mm_h"),
    ("$defs", "funcion_ratio", "properties", "pendiente_fuera_pico_por_mm_h"),
    ("$defs", "parametros_zona", "properties", "umbral_mm_h"),
    ("properties", "variacion_proyeccion_pct"),
]
TEXTO_PAGO_NORMAL = "pago normal"


@pytest.mark.parametrize("ruta", RUTAS_AJUSTADAS_CON_PAGO_NORMAL, ids="/".join)
def test_la_funcion_del_ratio_documenta_que_se_ajusta_solo_con_pago_normal(ruta):
    assert TEXTO_PAGO_NORMAL in _valor_en(_esquema(), ruta)["description"]


@pytest.mark.parametrize("percentil", ["p80", "p90"])
def test_variacion_de_la_proyeccion_sin_un_percentil_se_rechaza(datos_validos, percentil):
    del datos_validos["variacion_proyeccion_pct"][percentil]
    with pytest.raises(ParametrosInvalidos, match=percentil):
        validar(datos_validos)
