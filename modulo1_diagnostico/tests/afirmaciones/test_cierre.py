"""Afirmaciones del cierre: las catorce figuras y el JSON del contrato con el módulo siguiente."""
import json
import math

import pytest

import recalculo
from conftest import IDS_FIGURAS, MODULO, correr_script
from contrato_modulo2.validacion import validar

pytestmark = pytest.mark.e2e

RUTA_JSON = MODULO / "salidas/parametros_modulo2.json"
RUTA_REPORTE = MODULO / "reporte.html"


def _json():
    return json.loads(RUTA_JSON.read_text(encoding="utf-8"))


def test_se_generan_las_catorce_figuras(diag):
    assert sorted(p.stem for p in (MODULO / "figuras").glob("*.png")) == sorted(IDS_FIGURAS)


# ---------------------------------------------------------------- JSON (contrato y nivel 3)
def test_json_real_valida(diag):
    validar(_json())


def test_ruta_json_del_script_apunta_al_archivo_escrito(diag):
    assert diag.value("str(ruta_json)") == str(RUTA_JSON)


def test_json_coincide_con_recalculo(diag, excel):
    datos = _json()
    assert datos["rango_normal_earnings"]["mediana_mxn"] == recalculo.rango_normal(excel)[1]
    sensibles = {z for z, v in datos["zonas"].items() if v["grupo_sensibilidad"] == "mas_sensible"}
    assert sensibles == recalculo.zonas_sensibles(excel)
    assert datos["efecto_lluvia_ratio"]["fuerte"]["valor"] == pytest.approx(
        recalculo.efecto_lluvia(excel)["Fuerte"][0], rel=1e-6)
    assert datos["efecto_pago_repartidores_pct"]["recargo"]["seco"]["valor"] == pytest.approx(
        recalculo.efecto_pago(excel)["rt_pct"][("Recargo", "Seco")][0], rel=1e-6)


def _cerca(a, b):
    return math.isclose(a, b, rel_tol=1e-9, abs_tol=1e-12)


def test_json_horas_pico_coinciden_con_recalculo(diag, excel):
    assert _json()["horas_pico"] == recalculo.horas_pico(excel)


def test_json_niveles_pago_coinciden_con_recalculo(diag, excel):
    niveles = _json()["niveles_pago"]
    conteos = recalculo.conteo_niveles(excel)
    rangos = recalculo.rango_por_nivel(excel)
    assert [n["nivel"] for n in niveles] == [n.lower() for n in recalculo.NIVELES]
    assert len(niveles) == len(conteos) == len(rangos) == 3
    for nivel, conteo, (desde, hasta, tipico) in zip(niveles, conteos, rangos.values()):
        assert nivel["n"] == conteo
        assert _cerca(nivel["desde_mxn"], desde) and _cerca(nivel["hasta_mxn"], hasta)
        assert _cerca(nivel["tipico_mxn"], tipico)


def test_json_desfase_recomendado_coincide_con_recalculo(diag, excel):
    assert _json()["desfase_recomendado_h"] == recalculo.desfase_recomendado(excel)


def test_json_trae_el_ratio_esperado_de_cada_zona_hora_y_tramo(diag, excel):
    zonas_excel = set(excel["RAW_DATA"].ZONE.unique())
    zonas = _json()["zonas"]
    assert set(zonas) == zonas_excel
    tramos = {t.lower() for t in recalculo.TRAMOS}
    for nombre, zona in zonas.items():
        ratio = zona["ratio_esperado"]
        assert sorted(ratio, key=int) == [str(h) for h in range(24)], nombre
        assert all(set(celdas) == tramos for celdas in ratio.values()), nombre
    assert sum(len(c) for z in zonas.values() for c in z["ratio_esperado"].values()) \
        == len(zonas_excel) * 24 * len(tramos)


def test_json_efecto_de_lluvia_de_los_tres_tramos_coincide_con_recalculo(diag, excel):
    esperado = recalculo.efecto_lluvia(excel)
    for tramo in recalculo.TRAMOS[1:]:
        celda = _json()["efecto_lluvia_ratio"][tramo.lower()]
        valor, inferior, superior, n, dias = esperado[tramo]
        assert celda["valor"] == pytest.approx(valor, rel=1e-6)
        assert celda["ic_inferior"] == pytest.approx(inferior, rel=1e-6)
        assert celda["ic_superior"] == pytest.approx(superior, rel=1e-6)
        assert (celda["n"], celda["dias"]) == (n, dias)


def _significativo(inferior, superior):
    """None sin IC; con IC, significativo si el IC no contiene 0."""
    return None if inferior is None else not inferior <= 0 <= superior


def test_json_efecto_del_pago_en_todas_las_celdas_coincide_con_recalculo(diag, excel):
    esperado = recalculo.efecto_pago(excel)
    pago = _json()["efecto_pago_repartidores_pct"]
    for nivel in recalculo.NIVELES[1:]:
        for tramo in recalculo.TRAMOS:
            celda, (valor, inferior, superior, n, dias) = pago[nivel.lower()][tramo.lower()], esperado["rt_pct"][(nivel, tramo)]
            assert celda["valor"] == pytest.approx(valor, rel=1e-6)
            assert (celda["n"], celda["dias"]) == (n, dias)
            assert (celda["ic_inferior"] is None) == (inferior is None)
            assert celda["significativo"] == _significativo(inferior, superior)
            if inferior is not None:
                assert celda["ic_inferior"] == pytest.approx(inferior, rel=1e-6)
                assert celda["ic_superior"] == pytest.approx(superior, rel=1e-6)
        valor, inferior, superior, n, dias = esperado["agrupado"][nivel]
        agrupado = pago["agrupado"][nivel.lower()]
        assert agrupado["valor"] == pytest.approx(valor, rel=1e-6)
        assert (agrupado["n"], agrupado["dias"]) == (n, dias)
        assert agrupado["significativo"] == _significativo(inferior, superior)


TOLERANCIA_BASE_VS_ESPERADO = 0.05     # la base de la función puede quedar este margen por debajo del ratio esperado en seco, en promedio
MAX_FRACCION_BASE_POR_DEBAJO = 0.5


def test_base_de_la_funcion_no_queda_sistematicamente_bajo_el_ratio_esperado_en_seco(diag):
    """Las dos series describen la misma zona-hora en seco; si la función se ajusta con horas de pago extra (más repartidores,
    ratio menor), su base en hora pico queda casi siempre por debajo del ratio esperado (pago normal)."""
    datos = _json()
    diferencias = [zona["funcion_ratio"]["base_por_hora"][str(hora)] - zona["ratio_esperado"][str(hora)]["seco"]["valor"]
                   for zona in datos["zonas"].values() if zona["funcion_ratio"] is not None
                   for hora in datos["horas_pico"]]
    assert diferencias
    assert sum(diferencias) / len(diferencias) >= -TOLERANCIA_BASE_VS_ESPERADO
    assert sum(d < 0 for d in diferencias) / len(diferencias) <= MAX_FRACCION_BASE_POR_DEBAJO


def test_json_conserva_acentos_sin_escapes(diag):
    crudo = RUTA_JSON.read_text(encoding="utf-8")
    assert "San Nicolás" in crudo and "\\u" not in crudo


def _intervalos(nodo):
    """Todos los pares (ic_inferior, ic_superior) del JSON, en orden de aparición."""
    if isinstance(nodo, dict):
        propios = [(nodo["ic_inferior"], nodo["ic_superior"])] if "ic_inferior" in nodo else []
        return propios + [par for valor in nodo.values() for par in _intervalos(valor)]
    if isinstance(nodo, list):
        return [par for valor in nodo for par in _intervalos(valor)]
    return []


def _salidas_escritas():
    return RUTA_JSON.read_bytes(), RUTA_REPORTE.read_bytes()


def test_json_y_reporte_son_reproducibles(diag, tmp_path):
    """Dos ejecuciones completas en procesos nuevos, desde carpetas distintas, escriben el mismo JSON y el mismo reporte
    byte a byte que la ejecución compartida de las pruebas, con los mismos IC."""
    compartida = _salidas_escritas()
    ejecuciones = []
    for carpeta in (tmp_path / "primera", tmp_path / "segunda"):
        carpeta.mkdir()
        proceso = correr_script(cwd=carpeta)
        assert proceso.returncode == 0, proceso.stderr
        ejecuciones.append(_salidas_escritas())
    assert ejecuciones[0] == ejecuciones[1] == compartida
    intervalos = [_intervalos(json.loads(json_)) for json_, _ in (compartida, *ejecuciones)]
    assert [par for par in intervalos[0] if par[0] is not None], "el JSON debe traer IC calculados"
    assert intervalos[0] == intervalos[1] == intervalos[2]


def test_ejecucion_completa_imprime_las_rutas_escritas(diag):
    """Spec 5: al final se imprimen las rutas escritas, relativas a la raíz del repositorio."""
    proceso = correr_script()
    assert proceso.returncode == 0, proceso.stderr
    assert proceso.stderr == ""
    escritas = [MODULO / "salidas/parametros_modulo2.json", RUTA_REPORTE, MODULO / "figuras"]
    assert proceso.stdout.splitlines()[-len(escritas) - 1:] == (
        ["Archivos escritos:"] + [f"- {ruta.relative_to(MODULO.parent).as_posix()}" for ruta in escritas])


def test_ejecucion_parcial_no_escribe_json_ni_reporte(diag):
    antes = [ruta.stat().st_mtime_ns for ruta in (RUTA_JSON, RUTA_REPORTE)]
    proceso = correr_script("--etapas", "etapa0")
    assert proceso.returncode == 0, proceso.stderr
    assert [ruta.stat().st_mtime_ns for ruta in (RUTA_JSON, RUTA_REPORTE)] == antes
