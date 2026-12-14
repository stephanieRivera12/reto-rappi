import contextlib
import io
import re
import time

import pytest

from conftest import MODULO, RUTA_SCRIPT, correr_script, importar_script

pytestmark = pytest.mark.e2e


def test_script_corre_y_registra(diag):
    assert diag.value("len(hallazgos)") > 0


def test_plantillas_sin_numeros_escritos(diag):
    for clave, plantilla in diag.value("conclusiones").items():
        assert not re.search(r"\d", re.sub(r"\{[^{}]*\}", "", plantilla)), clave


def test_todos_los_marcadores_existen(diag):
    claves = set(diag.value("list(hallazgos)"))
    for plantilla in diag.value("conclusiones").values():
        for m in re.findall(r"\{([^{}|:]+)", plantilla):
            assert m in claves, m


def test_rellenar_formatea_estimacion(diag):
    diag.inject("registrar('prueba.e', Estimacion(0.5, 0.25, 0.75, 10, 5))")
    assert diag.value("rellenar('{prueba.e:.2f} {prueba.e|ic:.2f}')") == "0.50 [0.25, 0.75]"


def test_ic_por_dia_es_determinista(diag):
    assert diag.value("ic_por_dia(d[d.tramo != 'Seco'], 'ratio') == ic_por_dia(d[d.tramo != 'Seco'], 'ratio')")


def test_ic_por_dia_sin_dias_suficientes(diag):
    assert diag.value("ic_por_dia(d[d.DATE.isin(sorted(d.DATE.unique())[:4])], 'ratio') is None")


def _conclusiones(salida):
    """Líneas de conclusión de la salida del script (empiezan con dos espacios; sin la línea del tiempo de cada etapa)."""
    return [l for l in salida.splitlines() if l.startswith("  ") and not l.strip().startswith("(")]


def test_rutas_no_dependen_del_cwd(diag, tmp_path):
    """Desde otra carpeta el script lee el mismo Excel, escribe en `modulo1_diagnostico/` y no deja nada en la carpeta actual."""
    assert diag.value("str(RAIZ)") == str(RUTA_SCRIPT.parents[1])
    inicio = time.time_ns()
    desde_otra = correr_script("--etapas", "etapa0", cwd=tmp_path)
    desde_la_raiz = correr_script("--etapas", "etapa0", cwd=RUTA_SCRIPT.parents[1])
    assert desde_otra.returncode == 0, desde_otra.stderr
    assert _conclusiones(desde_otra.stdout) and _conclusiones(desde_otra.stdout) == _conclusiones(desde_la_raiz.stdout)
    assert list(tmp_path.iterdir()) == []
    figuras = [MODULO / "figuras" / f"{clave}.png" for clave in ("e0_histograma_earnings", "e0_dispersion_earnings_hora")]
    assert all(f.stat().st_mtime_ns >= inicio for f in figuras)


MODELO = "ols_agrupada('ratio ~ C(nivel)', d)"
PESOS_BASE = "{'Intercept': 1, 'C(nivel)[T.Alto]': 1}"
PESOS_CON_REFERENCIA = "{'Intercept': 1, 'C(nivel)[T.Alto]': 1, 'C(nivel)[T.Normal]': 1}"


def test_estimacion_lineal_ignora_niveles_de_referencia(diag):
    diag.inject(f"_m = {MODELO}")
    sin = diag.value(f"_json_seguro(estimacion_lineal(_m, {PESOS_BASE}, d))")
    con = diag.value(f"_json_seguro(estimacion_lineal(_m, {PESOS_CON_REFERENCIA}, d))")
    assert con == sin
    esperado = diag.value("float(_m.params['Intercept'] + _m.params['C(nivel)[T.Alto]'])")
    assert sin["valor"] == pytest.approx(esperado, rel=1e-12)


def test_estimacion_lineal_ic_normal_y_significativo(diag):
    diag.inject(f"_m = {MODELO}")
    est = diag.value(f"_json_seguro(estimacion_lineal(_m, {PESOS_BASE}, d))")
    se = diag.value("float(((_m.cov_params().loc[['Intercept', 'C(nivel)[T.Alto]'], "
                  "['Intercept', 'C(nivel)[T.Alto]']]).to_numpy().sum()) ** 0.5)")
    z = diag.value("float(stats.norm.ppf(0.975))")
    assert est["ic_inferior"] == pytest.approx(est["valor"] - z * se, rel=1e-9)
    assert est["ic_superior"] == pytest.approx(est["valor"] + z * se, rel=1e-9)
    assert est["significativo"] == (not est["ic_inferior"] <= 0 <= est["ic_superior"])
    assert est["n"] == diag.value("len(d)")
    assert est["dias"] == diag.value("d.DATE.nunique()")


def test_estimacion_lineal_sin_dias_suficientes_no_da_ic(diag):
    diag.inject(f"_m = {MODELO}")
    est = diag.value("_json_seguro(estimacion_lineal(_m, " + PESOS_BASE +
                   ", d[d.DATE.isin(sorted(d.DATE.unique())[:4])]))")
    assert est["ic_inferior"] is None and est["ic_superior"] is None
    assert est["significativo"] is None
    assert est["dias"] == 4


def test_estimacion_media_coincide_con_pandas(diag, excel):
    raw = excel["RAW_DATA"]
    validos = raw.assign(ratio=raw.ORDERS / raw.CONNECTED_RT.replace(0, float("nan"))).dropna(subset=["ratio"])
    est = diag.value("_json_seguro(estimacion_media(d, 'ratio'))")
    assert est["valor"] == pytest.approx(validos.ratio.mean(), rel=1e-9)
    assert est["n"] == len(validos)
    assert est["dias"] == validos.DATE.nunique()
    assert est["ic_inferior"] <= est["valor"] <= est["ic_superior"]


def test_ols_agrupada_agrupa_por_fecha(diag, excel):
    raw = excel["RAW_DATA"]
    usadas = raw[raw.CONNECTED_RT > 0]
    assert diag.value(f"{MODELO}.cov_type") == "cluster"
    assert diag.value(f"len(set({MODELO}.cov_kwds['groups']))") == usadas.DATE.nunique()
    assert diag.value(f"int({MODELO}.nobs)") == len(usadas)


PRUEBA_IC = "ic_por_dia(d[d.tramo != 'Seco'], 'ratio')"


def _ejecutar_en_silencio(modulo, etapas):
    with contextlib.redirect_stdout(io.StringIO()):
        modulo.ejecutar(etapas)


def test_reejecutar_no_cambia_el_ic():
    """Un módulo propio (no el compartido): `ejecutar()` dos veces en el mismo proceso; la segunda resetea el estado,
    no falla y da el mismo IC y los mismos hallazgos."""
    modulo = importar_script("diagnostico_reejecutado")
    _ejecutar_en_silencio(modulo, ["etapa0"])
    antes, hallazgos_antes = eval(PRUEBA_IC, vars(modulo)), modulo.hallazgos_json()
    modulo.registrar("prueba.sobrante", 1)
    _ejecutar_en_silencio(modulo, ["etapa0"])
    assert antes is not None and eval(PRUEBA_IC, vars(modulo)) == antes
    assert "prueba.sobrante" not in modulo.hallazgos
    assert modulo.hallazgos_json() == hallazgos_antes


def test_reejecutar_no_deja_el_modulo_compartido_sin_hallazgos(diag):
    assert diag.value("len(hallazgos)") > 0


# ---- ejecución parcial (--etapas o variable RAPPI_ETAPAS)
@pytest.fixture(scope="module")
def script():
    """El script importado sin ejecutar el análisis."""
    return importar_script("diagnostico_sin_ejecutar")


def _etapas_corridas(salida):
    return re.findall(r"^== (\w+) ==$", salida, re.MULTILINE)


@pytest.mark.parametrize("valor", [None, "", "  ", " , "])
def test_sin_etapas_se_ejecuta_el_analisis_entero(script, valor):
    assert script.etapas_pedidas(valor) is None


def test_las_etapas_pedidas_van_en_el_orden_del_analisis(script):
    assert script.etapas_pedidas(" p2, etapa0 ,ha") == ["etapa0", "ha", "p2"]


@pytest.mark.parametrize("texto, esperadas", [
    ("p1,p2", ["etapa0", "p1", "p2"]),
    ("p2", ["etapa0", "p2"]),
    ("p4", ["etapa0", "p2", "p4"]),
    ("p5, p3", ["etapa0", "p2", "p3", "p5"]),
])
def test_las_etapas_pedidas_incluyen_sus_previas_en_orden(script, texto, esperadas):
    assert script.etapas_pedidas(texto) == esperadas


def test_cada_etapa_declara_previas_validas_y_anteriores(script):
    orden = list(script.ETAPAS)
    assert set(script.PREVIAS_ETAPAS) == set(script.ETAPAS)
    for etapa, previas in script.PREVIAS_ETAPAS.items():
        assert all(orden.index(p) < orden.index(etapa) for p in previas), etapa


def test_etapa_desconocida_lista_las_validas(script):
    with pytest.raises(ValueError, match="p9") as error:
        script.etapas_pedidas("etapa0, p9")
    assert all(etapa in str(error.value) for etapa in script.ETAPAS)


def test_con_etapas_solo_se_ejecutan_la_base_y_las_pedidas_en_orden():
    proceso = correr_script("--etapas", "ha,etapa0")
    assert proceso.returncode == 0, proceso.stderr
    assert _etapas_corridas(proceso.stdout) == ["etapa0", "ha"]
    assert _conclusiones(proceso.stdout)


def test_etapas_sin_sus_previas_corren_con_ellas_sin_error():
    """El ejemplo del docstring (`--etapas p1,p2`) no pide etapa0, pero p1 y p2 la necesitan: se añade sola."""
    proceso = correr_script("--etapas", "p1,p2")
    assert proceso.returncode == 0, proceso.stderr
    assert "Traceback" not in proceso.stderr
    assert _etapas_corridas(proceso.stdout) == ["etapa0", "p1", "p2"]


def test_la_variable_de_entorno_elige_las_etapas():
    proceso = correr_script(env={"RAPPI_ETAPAS": "etapa0"})
    assert proceso.returncode == 0, proceso.stderr
    assert _etapas_corridas(proceso.stdout) == ["etapa0"]


def test_etapa_desconocida_termina_con_codigo_1_y_la_lista_de_validas(script):
    proceso = correr_script("--etapas", "etapa0,p9")
    assert proceso.returncode == 1
    assert proceso.stdout == ""
    assert proceso.stderr.startswith("Error: Etapa desconocida: p9.") and "Traceback" not in proceso.stderr
    assert all(etapa in proceso.stderr for etapa in script.ETAPAS)


def test_excel_inexistente_termina_con_codigo_1_y_dice_cual_falta(tmp_path):
    ruta = tmp_path / "no_existe.xlsx"
    proceso = correr_script("--etapas", "etapa0", env={"RAPPI_EXCEL": str(ruta)})
    assert proceso.returncode == 1
    assert proceso.stdout == ""
    assert proceso.stderr == f"Error: no se encuentra el Excel: {ruta}\n"
