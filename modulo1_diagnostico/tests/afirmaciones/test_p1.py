"""Afirmaciones de P1: cuándo y dónde se satura la operación, y su figura."""
import math
import re

import pytest

import recalculo

pytestmark = pytest.mark.e2e

ID_FIG = "p1_horas_y_zonas"
GRUPOS = recalculo.GRUPOS_HORA


def cerca(a, b):
    return math.isclose(a, b, rel_tol=1e-9, abs_tol=1e-12)


def _filas(datos, **filtros):
    col = datos["columns"]
    return [dict(zip(col, f)) for f in datos["data"]
            if all(f[col.index(k)] == v for k, v in filtros.items())]


# ---- nivel 3 (★): el número coincide con el Excel recalculado con pandas directo
def test_totales_de_saturacion_coinciden(diag, excel):
    r, h = recalculo.saturacion(excel), diag.value("hallazgos_json()")
    assert h["P1.zh_saturadas"] == r["zh"]
    assert cerca(h["P1.pct_saturadas"], r["pct"])
    assert h["P1.pedidos_saturados"] == r["pedidos"]
    assert h["P1.saturadas_sin_pago_extra"] == r["sin_pago_extra"]


@pytest.mark.parametrize("clave, esperado", [("con", "pico_seca_con"), ("sin", "pico_seca_sin")])
def test_saturacion_en_pico_seco_coincide(diag, excel, clave, esperado):
    valor, n = recalculo.saturacion(excel)[esperado]
    est = diag.value("hallazgos_json()")[f"P1.pct_sat_pico_seca_{clave}_pago_extra"]
    assert cerca(est["valor"], valor)
    assert est["n"] == n
    assert est["ic_inferior"] <= est["valor"] <= est["ic_superior"]
    assert est["dias"] == diag.value("d.DATE.nunique()")


# ---- por zona
def test_saturacion_por_zona_coincide(diag, excel):
    r, h = recalculo.saturacion(excel), diag.value("hallazgos_json()")
    assert set(r["pct_zona"]) == set(diag.value("list(raw.ZONE.unique())"))
    for zona, pct in r["pct_zona"].items():
        est = h[f"P1.pct_sat_zona.{zona}"]
        assert cerca(est["valor"], pct)
        assert est["ic_inferior"] <= est["valor"] <= est["ic_superior"]
        assert h[f"P1.pedidos_saturados_zona.{zona}"] == r["pedidos_zona"][zona]


def test_zona_maxima_y_minima_coinciden(diag, excel):
    pct = recalculo.saturacion(excel)["pct_zona"]
    h = diag.value("hallazgos_json()")
    assert h["P1.zona_max"] == max(pct, key=pct.get)
    assert h["P1.zona_min"] == min(pct, key=pct.get)


def test_pedidos_por_zona_suman_el_total(diag):
    h = diag.value("hallazgos_json()")
    assert sum(v for k, v in h.items() if k.startswith("P1.pedidos_saturados_zona.")) == h["P1.pedidos_saturados"]


# ---- nivel 2: lo dibujado coincide con datos_fig
def _lineas_a(diag):
    """[(xs, ys)] sin los huecos, una por grupo y en el orden de GRUPOS."""
    lineas = diag.value(f"lineas(figs['{ID_FIG}'].axes[0])")
    return [([x for x, y in zip(xs, ys) if y is not None], [y for y in ys if y is not None]) for xs, ys in lineas]


def test_panel_a_dibuja_una_linea_por_grupo(diag):
    assert len(_lineas_a(diag)) == len(GRUPOS)


def test_panel_a_coincide_con_el_excel(diag, excel):
    esperado = recalculo.saturacion(excel)["por_hora_grupo"]
    for (xs, ys), grupo in zip(_lineas_a(diag), GRUPOS):
        assert xs == sorted(esperado[grupo])
        assert ys == pytest.approx([100 * esperado[grupo][h] for h in xs], rel=1e-9)


def test_panel_a_coincide_con_datos_fig(diag):
    datos = diag.value(f"datos_fig_json('{ID_FIG}')")
    for (xs, ys), grupo in zip(_lineas_a(diag), GRUPOS):
        filas = sorted(_filas(datos, panel="A", grupo=grupo), key=lambda f: f["x"])
        assert xs == [f["x"] for f in filas]
        assert ys == pytest.approx([f["pct"] for f in filas], rel=1e-9)


def test_panel_a_omite_horas_con_pocas_zona_horas(diag, excel):
    raw = recalculo._con_saturacion(excel)
    datos = diag.value(f"datos_fig_json('{ID_FIG}')")
    for grupo, mascara in recalculo._grupo_de_hora(raw).items():
        tamanos = raw[mascara].groupby("HOUR").size()
        dibujadas = {f["x"] for f in _filas(datos, panel="A", grupo=grupo)}
        assert dibujadas == {int(h) for h, n in tamanos.items() if n >= recalculo.MIN_ZONA_HORAS_GRUPO}
    assert not diag.value(f"bool(datos_fig['{ID_FIG}'].query(\"panel == 'A'\").pct.isna().any())")


def test_panel_b_dibuja_un_punto_por_zona(diag, excel):
    datos = diag.value(f"datos_fig_json('{ID_FIG}')")
    filas = _filas(datos, panel="B")
    pct = recalculo.saturacion(excel)["pct_zona"]
    assert len(filas) == len(pct)
    puntos = diag.value(f"puntos(figs['{ID_FIG}'].axes[1])")
    assert len(puntos) == 1 and len(puntos[0]) == len(pct)
    assert sorted(p[0] for p in puntos[0]) == pytest.approx(sorted(100 * v for v in pct.values()), rel=1e-9)
    assert sorted(p[0] for p in puntos[0]) == pytest.approx(sorted(f["pct"] for f in filas), rel=1e-9)


def test_panel_b_ordena_las_zonas_por_porcentaje(diag):
    datos = diag.value(f"datos_fig_json('{ID_FIG}')")
    filas = sorted(_filas(datos, panel="B"), key=lambda f: f["x"])
    assert [f["pct"] for f in filas] == sorted(f["pct"] for f in filas)
    etiquetas = diag.value(f"[t.get_text() for t in figs['{ID_FIG}'].axes[1].get_yticklabels()]")
    assert etiquetas == [f["zona"] for f in filas]
    puntos = diag.value(f"puntos(figs['{ID_FIG}'].axes[1])")[0]
    assert sorted(p[1] for p in puntos) == [f["x"] for f in filas]


def test_panel_b_trae_ic_y_pedidos_de_hallazgos(diag):
    datos, h = diag.value(f"datos_fig_json('{ID_FIG}')"), diag.value("hallazgos_json()")
    for f in _filas(datos, panel="B"):
        est = h[f"P1.pct_sat_zona.{f['zona']}"]
        assert cerca(f["pct"], 100 * est["valor"])
        assert cerca(f["lo"], 100 * est["ic_inferior"]) and cerca(f["hi"], 100 * est["ic_superior"])
        assert f["pedidos"] == h[f"P1.pedidos_saturados_zona.{f['zona']}"]


def test_panel_b_dibuja_los_ic(diag):
    datos = diag.value(f"datos_fig_json('{ID_FIG}')")
    segmentos = diag.value(f"lineas(figs['{ID_FIG}'].axes[1])")
    dibujados = sorted((min(xs), max(xs)) for xs, ys in segmentos if ys[0] == ys[1] and xs[0] != xs[1])
    esperados = sorted((f["lo"], f["hi"]) for f in _filas(datos, panel="B"))
    assert [v for par in dibujados for v in par] == pytest.approx([v for par in esperados for v in par], rel=1e-9)


# ---- figura ↔ Excel (spec 8.1.1): lo dibujado contra el recálculo directo del Excel, sin pasar por datos_fig
# (los valores y la cobertura de las líneas del panel A ya los comprueba test_panel_a_coincide_con_el_excel)
EJE_A, EJE_B = f"figs['{ID_FIG}'].axes[0]", f"figs['{ID_FIG}'].axes[1]"
CIFRA = re.compile(r"[\d,]+")


def _panel_b(diag):
    """{zona: {"y", "pct", "ic", "pedidos"}} leído del panel B: la zona sale de la etiqueta del eje y en la altura de su
    punto, su barra de IC y su rótulo de pedidos."""
    etiquetas = dict(diag.value(f"[[float(t), l.get_text()] for t, l in zip({EJE_B}.get_yticks(), {EJE_B}.get_yticklabels())]"))
    [puntos_b] = diag.value(f"puntos({EJE_B})")
    ic = {ys[0]: (min(xs), max(xs)) for xs, ys in diag.value(f"lineas({EJE_B})") if ys[0] == ys[1]}
    rotulos = {y: int(t.replace(",", "")) for y, t in diag.value(f"[[float(t.get_position()[1]), t.get_text()] for t in {EJE_B}.texts]")
               if CIFRA.fullmatch(t)}
    return {etiquetas[y]: {"y": y, "pct": x, "ic": ic[y], "pedidos": rotulos[y]} for x, y in puntos_b}


def test_panel_b_cada_zona_coincide_con_el_excel(diag, excel):
    """Valores, cobertura, orden y filtro: un punto por cada zona del Excel, en su fila y con su % de saturación en hora
    pico seca sin pago extra; las filas van de menor a mayor porcentaje."""
    pct = recalculo.saturacion(excel)["pct_zona"]
    panel = _panel_b(diag)
    assert sorted(panel) == sorted(excel["RAW_DATA"].ZONE.unique()) == sorted(pct)
    for zona, dibujado in panel.items():
        assert dibujado["pct"] == pytest.approx(100 * pct[zona], rel=1e-9)
    assert sorted(panel, key=lambda z: panel[z]["y"]) == sorted(pct, key=pct.get)
    assert "hora pico seca sin pago extra" in diag.value(f"{EJE_B}.get_xlabel()")


def test_panel_b_ic_y_pedidos_coinciden_con_el_excel(diag, excel):
    """Valores: la barra de cada zona es el IC bootstrap por día recalculado del Excel y su rótulo, los pedidos del mes
    hechos en zona-horas saturadas."""
    ic, pedidos = recalculo.ic_saturacion_por_zona_p1(excel), recalculo.saturacion(excel)["pedidos_zona"]
    for zona, dibujado in _panel_b(diag).items():
        assert dibujado["ic"] == pytest.approx(tuple(100 * v for v in ic[zona]), rel=1e-9)
        assert dibujado["pedidos"] == pedidos[zona]


def test_marcas_de_p1_coinciden_con_el_excel(diag, excel):
    """Umbrales, marcas y filtro: bandas de las horas pico del Excel en A, cada línea de A nombra su grupo, el eje cita
    el corte de saturación y la línea de la ciudad en B es el % de toda la ciudad en hora pico seca sin pago extra."""
    bandas = diag.value(f"[[float(p.get_x()), float(p.get_width())] for p in {EJE_A}.patches]")
    assert bandas == [[h - 0.5, 1.0] for h in recalculo.horas_pico(excel)]
    assert diag.value(f"[l.get_label() for l in {EJE_A}.lines]") == list(GRUPOS)
    assert f"(ratio > {recalculo.CORTE_SATURACION:g})" in diag.value(f"{EJE_A}.get_ylabel()")
    ciudad = 100 * recalculo.saturacion(excel)["pico_seca_sin"][0]
    verticales = [xs for xs, ys in diag.value(f"lineas({EJE_B})") if xs[0] == xs[1]]
    assert verticales == [pytest.approx([ciudad, ciudad], rel=1e-9)]


def test_textos_de_p1_citan_el_excel(diag, excel):
    """Lo que cita el texto: título, nota, títulos de los paneles y rótulo de la ciudad salen del Excel."""
    r, raw = recalculo.saturacion(excel), excel["RAW_DATA"]
    titulo = diag.value(f"figs['{ID_FIG}']._suptitle.get_text()")
    assert (f"{r['zh']:,} zona-horas saturadas ({r['pct']:.1%}) y {r['pedidos']:,} pedidos afectados en el mes; "
            f"{r['sin_pago_extra']:,} de ellas sin pago extra") in titulo
    nota = " ".join(diag.value(f"[t.get_text() for t in figs['{ID_FIG}'].texts]"))
    assert f"menos de {recalculo.MIN_ZONA_HORAS_GRUPO} zona-horas" in nota
    assert f"N = {len(raw):,} zona-horas, {raw.DATE.nunique()} días" in nota
    assert f"{recalculo.saturadas_en_pico_p1(excel):.0%} de las saturaciones cae en hora pico" in diag.value(f"{EJE_A}.get_title(loc='left')")
    assert f"De {min(r['pct_zona'].values()):.0%} a {max(r['pct_zona'].values()):.0%}" in diag.value(f"{EJE_B}.get_title(loc='left')")
    assert f" ciudad {100 * r['pico_seca_sin'][0]:.0f} %" in diag.value(f"textos({EJE_B})")


def test_conclusiones_de_p1_citan_lo_dibujado(diag):
    """Lo que cita el texto: las zonas extremas (con su IC), el % de la ciudad, las horas pico y los totales de las
    conclusiones son los de la figura."""
    panel = _panel_b(diag)
    zonas = diag.value("rellenar(conclusiones['P1.zonas'])")
    for zona in (min(panel, key=lambda z: panel[z]["pct"]), max(panel, key=lambda z: panel[z]["pct"])):
        lo, hi = panel[zona]["ic"]
        assert f"{panel[zona]['pct'] / 100:.0%} en {zona} (IC [{lo / 100:.0%}, {hi / 100:.0%}])" in zonas

    [[ciudad, _]] = [xs for xs, ys in diag.value(f"lineas({EJE_B})") if xs[0] == xs[1]]
    assert f"Sin pago extra se satura el {ciudad / 100:.0%}" in diag.value("rellenar(conclusiones['P1.pago_extra'])")

    pct_pico = re.search(r"(\d+%) de las saturaciones", diag.value(f"{EJE_A}.get_title(loc='left')")).group(1)
    assert f"El {pct_pico} de las zona-horas saturadas cae en las" in diag.value("rellenar(conclusiones['P1.horas'])")

    zh, pct, pedidos, sin_extra = re.match(r"([\d,]+) zona-horas saturadas \(([\d.]+%)\) y ([\d,]+) pedidos afectados en el mes; "
                                           r"([\d,]+) de ellas", diag.value(f"figs['{ID_FIG}']._suptitle.get_text()")).groups()
    total = diag.value("rellenar(conclusiones['P1.total'])")
    assert f"Hubo {zh} zona-horas saturadas ({pct} de las" in total
    assert f"se hicieron {pedidos} pedidos" in total and f"De las saturadas, {sin_extra} no tenían pago extra" in total


# ---- afirmaciones cualitativas con respaldo
def test_afirmaciones_de_p1_tienen_respaldo(diag, excel):
    h = diag.value("hallazgos_json()")
    r = recalculo.saturacion(excel)
    raw = recalculo._con_saturacion(excel)
    assert h["P1.saturadas_en_pico_seco"] == int((raw.sat & raw.seco & raw.pico).sum())
    assert h["P1.saturadas_con_lluvia"] == int((raw.sat & ~raw.seco).sum())
    assert h["P1.saturadas_seco_fuera_de_pico"] == int((raw.sat & raw.seco & ~raw.pico).sum())
    assert h["P1.dias_con_saturacion"] == int(raw.loc[raw.sat, "DATE"].nunique())
    assert h["P1.zh_saturadas"] == r["zh"]


# ---- el texto de «pago extra» no promete certeza que los datos no dan
def test_pago_extra_sin_saturacion_muestra_el_conteo_y_no_un_ic(diag, excel):
    raw = recalculo._con_saturacion(excel)
    con = raw[raw.seco & raw.pico & raw.extra]
    texto = diag.value("rellenar(conclusiones['P1.pago_extra'])")
    h = diag.value("hallazgos_json()")
    assert h["P1.sat_pico_seca_con_pago_extra.saturadas"] == int(con.sat.sum())
    assert h["P1.sat_pico_seca_con_pago_extra.n"] == len(con)
    assert h["P1.sat_pico_seca_con_pago_extra.dias"] == con.DATE.nunique()
    if con.sat.sum() == 0:
        assert f"0 de {len(con):,} zona-horas en {con.DATE.nunique()} días" in texto
        assert "[0%, 0%]" not in texto and "IC [0" not in texto.split("sin pago extra")[0]


def test_pago_extra_no_afirma_causas_sin_comparacion(diag):
    plantilla = diag.value("conclusiones['P1.pago_extra']")
    assert "falta de incentivo" not in plantilla
