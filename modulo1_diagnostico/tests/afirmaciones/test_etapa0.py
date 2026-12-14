"""Afirmaciones de la Etapa 0: calidad del Excel, rango normal, niveles de pago y sus dos figuras."""
import contextlib
import io
import math
import re
from collections import Counter

import numpy as np
import pytest

import recalculo
from conftest import correr_script, importar_script

pytestmark = pytest.mark.e2e

NIVELES = ("normal", "recargo", "alto")
TRAMOS = ("seco", "ligera", "moderada", "fuerte")
ID_HIST, ID_DISP = "e0_histograma_earnings", "e0_dispersion_earnings_hora"


def cerca(a, b):
    return math.isclose(a, b, rel_tol=1e-9, abs_tol=1e-12)


# ---- nivel 3 (★): el número coincide con el Excel recalculado con pandas directo
def test_niveles_coinciden(diag, excel):
    h = diag.value("hallazgos_json()")
    assert [h[f"E0.nivel.{n}.n"] for n in NIVELES] == recalculo.conteo_niveles(excel)


def test_rango_de_cada_nivel_coincide(diag, excel):
    h = diag.value("hallazgos_json()")
    for nivel, (desde, hasta, tipico) in zip(NIVELES, recalculo.rango_por_nivel(excel).values()):
        assert cerca(h[f"E0.nivel.{nivel}.desde"], desde)
        assert cerca(h[f"E0.nivel.{nivel}.hasta"], hasta)
        assert cerca(h[f"E0.nivel.{nivel}.tipico"], tipico)


def test_horas_pico_coinciden_y_marcan_d(diag, excel):
    pico = recalculo.horas_pico(excel)
    assert diag.value("hallazgos_json()")["E0.horas_pico"] == pico
    assert sorted(diag.value("sorted(d.loc[d.pico, 'HOUR'].unique().tolist())")) == pico
    assert diag.value("int(d.pico.sum())") == diag.value(f"int(d.HOUR.isin({pico}).sum())")


def test_dias_por_tramo_coinciden(diag, excel):
    h = diag.value("hallazgos_json()")
    esperado = recalculo.dias_y_filas_por_tramo(excel)
    for tramo, (dias, filas) in zip(TRAMOS, esperado.values()):
        assert h[f"E0.dias_por_tramo.{tramo}"] == dias
        assert h[f"E0.horas_por_tramo.{tramo}"] == filas


def test_comprobaciones_de_calidad_registradas(diag, excel):
    raw = excel["RAW_DATA"]
    h = diag.value("hallazgos_json()")
    assert h["E0.filas"] == len(raw)
    assert h["E0.zonas"] == raw.ZONE.nunique()
    assert h["E0.dias"] == raw.DATE.nunique()
    assert h["E0.horas_sin_repartidores"] == int((raw.CONNECTED_RT == 0).sum())
    assert h["E0.lluvia_igual_en_zonas"] is True


# ---- nivel 2: lo dibujado coincide con datos_fig
def test_histograma_dibuja_todas_las_zona_horas(diag):
    alturas = diag.value(f"alturas_barras(figs['{ID_HIST}'].axes[0])")
    assert sum(alturas) == diag.value("len(d)")


def test_histograma_coincide_con_datos_fig(diag):
    datos = diag.value(f"datos_fig_json('{ID_HIST}')")
    columnas = datos["columns"]
    conteos = [fila[columnas.index("conteo")] for fila in datos["data"]]
    assert diag.value(f"alturas_barras(figs['{ID_HIST}'].axes[0])") == pytest.approx(conteos, rel=1e-9)
    assert sum(conteos) == diag.value("hallazgos['E0.filas']")


def test_histograma_nombra_los_niveles(diag):
    etiquetas = " ".join(diag.value(f"textos(figs['{ID_HIST}'].axes[0])"))
    assert "Recargo" in etiquetas and "Alto" in etiquetas


def test_dispersion_dibuja_los_puntos_de_datos_fig(diag):
    datos = diag.value(f"datos_fig_json('{ID_DISP}')")
    col = datos["columns"]
    por_nivel = {n: [f for f in datos["data"] if f[col.index("nivel")] == n]
                 for n in ("Normal", "Recargo", "Alto")}
    dibujado = diag.value(f"puntos(figs['{ID_DISP}'].axes[0])")
    assert len(dibujado) == 3
    for pts, (nivel, filas) in zip(dibujado, por_nivel.items()):
        assert sorted(p[1] for p in pts) == pytest.approx(sorted(f[col.index("earnings")] for f in filas), rel=1e-9)
        assert Counter(round(p[0]) for p in pts) == Counter(f[col.index("hora")] for f in filas)
        assert len(pts) == diag.value(f"hallazgos['E0.nivel.{nivel.lower()}.n']")


def test_dispersion_marca_las_horas_pico(diag):
    ax = f"figs['{ID_DISP}'].axes[0]"
    bandas = diag.value(f"len(alturas_barras({ax}))")
    assert bandas == len(diag.value("hallazgos['E0.horas_pico']")) + 1  # + la banda del rango normal


# ---- figura ↔ Excel (spec 8.1.1): lo dibujado contra el recálculo directo del Excel, sin pasar por datos_fig
def _eje(id_fig):
    return f"figs['{id_fig}'].axes[0]"


def _rectangulos(diag, id_fig):
    """[x, y, ancho, alto] de cada rectángulo del eje (barras del histograma o bandas), en el orden en que se dibujaron."""
    return diag.value(f"[[float(v) for v in (p.get_x(), p.get_y(), p.get_width(), p.get_height())] "
                      f"for p in {_eje(id_fig)}.patches]")


def _leyenda(diag, id_fig):
    return diag.value(f"[t.get_text() for t in {_eje(id_fig)}.get_legend().get_texts()]")


def _banda_histograma(diag):
    """(desde, hasta) en el eje x de la banda sombreada del rango normal en el histograma."""
    xs = diag.value(f"[float(v) for v in {_eje(ID_HIST)}.collections[0].get_paths()[0].vertices[:, 0]]")
    return min(xs), max(xs)


def test_histograma_barras_coinciden_con_el_excel(diag, excel):
    """Valores, cobertura y filtro: cada barra cuenta las zona-horas del Excel (todas, sin filtro) de su intervalo, y los
    intervalos van seguidos del menor al mayor earnings del Excel."""
    barras = _rectangulos(diag, ID_HIST)
    conteos, bordes = recalculo.histograma_earnings_e0(excel, len(barras))
    assert [alto for *_, alto in barras] == conteos.tolist()
    assert [x for x, *_ in barras] == pytest.approx(bordes[:-1].tolist(), rel=1e-12)
    assert [x + ancho for x, _, ancho, _ in barras] == pytest.approx(bordes[1:].tolist(), rel=1e-12)
    assert sum(conteos) == len(excel["RAW_DATA"])


def test_histograma_marca_el_rango_normal_y_los_niveles_del_excel(diag, excel):
    """Umbrales y marcas: la banda va del mínimo al máximo del rango normal, la línea está en su mediana y cada flecha
    apunta al earnings típico de su nivel, a la altura de la barra que lo contiene."""
    minimo, mediana, maximo, _ = recalculo.rango_normal(excel)
    assert _banda_histograma(diag) == pytest.approx((minimo, maximo), rel=1e-12)
    assert diag.value(f"lineas({_eje(ID_HIST)})") == [[[mediana, mediana], [0.0, 1.0]]]
    conteos, bordes = recalculo.histograma_earnings_e0(excel, len(_rectangulos(diag, ID_HIST)))
    niveles = recalculo.rango_por_nivel(excel)
    flechas = diag.value(f"flechas({_eje(ID_HIST)})")
    assert len(flechas) == len(recalculo.NIVELES) - 1
    for (_, (x, y)), nivel in zip(flechas, recalculo.NIVELES[1:]):
        tipico = niveles[nivel][2]
        barra = min(int(np.searchsorted(bordes, tipico, side="right")) - 1, len(conteos) - 1)
        assert cerca(x, tipico) and y == conteos[barra]


def test_histograma_textos_citan_el_excel(diag, excel):
    """Lo que cita el texto: título, subtítulo, leyenda y rótulos de los niveles salen del Excel."""
    raw = excel["RAW_DATA"]
    minimo, mediana, maximo, _ = recalculo.rango_normal(excel)
    titulo = diag.value(f"figs['{ID_HIST}']._suptitle.get_text()")
    assert titulo.startswith(f"{recalculo.conteo_niveles(excel)[0] / len(raw):.0%} de las zona-horas paga el earnings normal")
    assert f"en {len(recalculo.NIVELES) - 1} niveles aparte" in titulo
    assert f"N = {len(raw):,} zona-horas, {raw.DATE.nunique()} días" in diag.value(f"{_eje(ID_HIST)}.get_title(loc='left')")
    assert _leyenda(diag, ID_HIST) == [f"Rango normal ({minimo:g}–{maximo:g} MXN)", f"Mediana normal: {mediana:g} MXN"]
    assert diag.value(f"textos({_eje(ID_HIST)})") == [
        f"{nivel}: {desde:g}–{hasta:g} MXN" for nivel, (desde, hasta, _) in recalculo.rango_por_nivel(excel).items() if nivel != "Normal"]


def test_dispersion_puntos_coinciden_con_el_excel(diag, excel):
    """Valores, cobertura, orden y filtro: una nube por nivel (Normal, Recargo, Alto) con exactamente las zona-horas del
    Excel de ese nivel, cada una en su hora (± el jitter) y con su earnings."""
    nubes = diag.value(f"puntos({_eje(ID_DISP)})")
    etiquetas = diag.value(f"[c.get_label() for c in {_eje(ID_DISP)}.collections]")
    esperado = recalculo.puntos_por_nivel_e0(excel)
    assert len(nubes) == len(etiquetas) == len(esperado)
    for puntos_nivel, etiqueta, (nivel, pares) in zip(nubes, etiquetas, esperado.items()):
        assert etiqueta.startswith(f"{nivel} (")
        assert sorted((round(x), y) for x, y in puntos_nivel) == pares
    assert sum(map(len, nubes)) == len(excel["RAW_DATA"])


def test_dispersion_marca_rango_normal_horas_pico_y_hueco_del_excel(diag, excel):
    """Umbrales y marcas: la banda horizontal es el rango normal, las verticales son las horas pico del Excel y el texto
    del hueco nombra justo el hueco que hay en el Excel entre el pago Normal y el Recargo."""
    minimo, _, maximo, _ = recalculo.rango_normal(excel)
    (_, y, _, alto), *pico = _rectangulos(diag, ID_DISP)
    assert (y, y + alto) == pytest.approx((minimo, maximo), rel=1e-12)
    assert [(x, ancho) for x, _, ancho, _ in pico] == [(h - 0.5, 1.0) for h in recalculo.horas_pico(excel)]
    [rotulo] = diag.value(f"textos({_eje(ID_DISP)})")
    desde, hasta = map(float, re.fullmatch(r"sin pagos entre (\S+) y (\S+) MXN", rotulo).groups())
    niveles = recalculo.rango_por_nivel(excel)
    assert (desde, hasta) == (niveles["Normal"][1], niveles["Recargo"][0])
    assert not excel["RAW_DATA"].EARNINGS.between(desde, hasta, inclusive="neither").any()


def test_dispersion_textos_citan_el_excel(diag, excel):
    """Lo que cita el texto: la leyenda (rangos y zona-horas de cada nivel), el subtítulo y el título salen del Excel."""
    raw = excel["RAW_DATA"]
    minimo, _, maximo, _ = recalculo.rango_normal(excel)
    por_nivel = zip(recalculo.rango_por_nivel(excel).items(), recalculo.conteo_niveles(excel))
    assert _leyenda(diag, ID_DISP) == [f"Rango normal ({minimo:g}–{maximo:g} MXN)", "Horas pico", *(
        f"{nivel} ({desde:g}–{hasta:g}) · {n:,} zona-horas" for (nivel, (desde, hasta, _)), n in por_nivel)]
    subtitulo = diag.value(f"{_eje(ID_DISP)}.get_title(loc='left')")
    assert f"{recalculo.pago_extra_en_pico_e0(excel):.0%} de las zona-horas en hora pico lleva pago extra" in subtitulo
    assert f"N = {len(raw):,} zona-horas, {raw.DATE.nunique()} días" in subtitulo
    assert f"se paga en {len(recalculo.NIVELES)} niveles" in diag.value(f"figs['{ID_DISP}']._suptitle.get_text()")


def test_conclusiones_de_etapa0_citan_lo_dibujado(diag):
    """Lo que cita el texto: el rango normal, los niveles y las fracciones de las conclusiones son los de las figuras."""
    desde, hasta = _banda_histograma(diag)
    [[[mediana, _], _]] = diag.value(f"lineas({_eje(ID_HIST)})")
    rango = diag.value("rellenar(conclusiones['E0.rango_normal'])")
    assert f"va de {desde:.1f} a {hasta:.1f} MXN, con mediana de {mediana:.1f} MXN" in rango

    niveles = diag.value("rellenar(conclusiones['E0.niveles'])")
    for etiqueta in _leyenda(diag, ID_DISP)[2:]:
        nivel, desde, hasta, n = re.fullmatch(r"(\w+) \((\S+)–(\S+)\) · (\S+) zona-horas", etiqueta).groups()
        assert f"{nivel}: de {desde} a {hasta} MXN" in niveles and f"en {n} zona-horas" in niveles
    pct_normal = diag.value(f"figs['{ID_HIST}']._suptitle.get_text()").split(" ")[0]
    assert f"({pct_normal})" in niveles

    pct_pico = re.search(r"(\d+%) de las zona-horas en hora pico", diag.value(f"{_eje(ID_DISP)}.get_title(loc='left')")).group(1)
    assert f"{pct_pico} de las zona-horas lleva pago extra" in diag.value("rellenar(conclusiones['E0.horas_pico'])")


# ---- el script se detiene con un Excel que no cumple lo esperado
PALABRAS = ("ZONE_INFO", "lluvia", "zona-hora", "hueco")
PREFIJO_ERROR = "Error: "
CASOS = [
    (recalculo.con_zona_renombrada, "ZONE_INFO"),
    (recalculo.con_lluvia_distinta, "lluvia"),
    (recalculo.sin_una_zona_hora, "zona-hora"),
    (recalculo.con_earnings_en_el_hueco, "hueco"),
]


@pytest.fixture(scope="module")
def ejecucion_alterada(excel, tmp_path_factory):
    """Corre `--etapas etapa0` con cada Excel alterado una sola vez; devuelve el proceso terminado de cada caso."""
    procesos = {}

    def correr(fabricar):
        if fabricar not in procesos:
            alterado = fabricar(excel, tmp_path_factory.mktemp(fabricar.__name__))
            procesos[fabricar] = correr_script("--etapas", "etapa0", env={"RAPPI_EXCEL": str(alterado)})
        return procesos[fabricar]
    return correr


@pytest.mark.parametrize("fabricar, texto", CASOS)
def test_etapa0_rechaza_excel_alterado(ejecucion_alterada, fabricar, texto):
    proceso = ejecucion_alterada(fabricar)
    assert proceso.returncode == 1
    assert "Traceback" not in proceso.stderr        # lo detiene una comprobación de calidad, no un fallo imprevisto
    mensajes = [l.removeprefix(PREFIJO_ERROR) for l in proceso.stderr.splitlines() if l.startswith(PREFIJO_ERROR)]
    assert len(mensajes) == 1, proceso.stderr
    assert texto in mensajes[0]
    assert not [otra for otra in PALABRAS if otra != texto and otra in mensajes[0]]


@pytest.mark.parametrize("fabricar, texto", CASOS)
def test_excel_alterado_no_produce_conclusiones(ejecucion_alterada, fabricar, texto):
    salida = ejecucion_alterada(fabricar).stdout
    assert "== etapa0 ==" in salida
    assert [l for l in salida.splitlines() if l.startswith("  ")] == []


# ---- el rango normal no está fijo en el código: se estima con el Excel
AUMENTO_MXN = 5.0
CLAVES_RANGO = ("minimo", "mediana", "maximo", "n")


def _rango(hallazgos):
    return tuple(hallazgos[f"E0.rango_normal.{k}"] for k in CLAVES_RANGO)


def test_rango_normal_se_estima_del_excel(diag, excel, tmp_path, monkeypatch):
    """Con el Excel real el rango coincide con el recálculo y el MXN extra usa su máximo; con los pagos normales
    +AUMENTO_MXN, el rango sube esa cantidad y el MXN extra de cada zona-hora con pago extra baja esa cantidad por pedido."""
    real = _rango(diag.value("hallazgos_json()"))
    esperado = recalculo.rango_normal(excel)
    assert real[3] == esperado[3] and all(cerca(a, b) for a, b in zip(real[:3], esperado[:3]))
    extra_real = diag.value("d.extra.tolist()")
    assert extra_real == pytest.approx(recalculo.mxn_extra(excel).tolist(), rel=1e-12)

    hojas = recalculo.con_pagos_normales_mas(excel, AUMENTO_MXN)
    monkeypatch.setenv("RAPPI_EXCEL", str(recalculo.escribir_excel(hojas, tmp_path, "pagos_normales_mas.xlsx")))
    otro = importar_script("diagnostico_pagos_normales_mas")
    with contextlib.redirect_stdout(io.StringIO()):
        otro.ejecutar([])   # solo la base (carga, horas pico y rango): la etapa 0 rechazaría los pagos que caen en el hueco
    alterado = _rango(otro.hallazgos)
    assert alterado[3] == real[3] and all(cerca(a, b + AUMENTO_MXN) for a, b in zip(alterado[:3], real[:3]))
    assert all(cerca(a, b) for a, b in zip(alterado[:3], recalculo.rango_normal(hojas)[:3]))

    con_extra = recalculo.pago_extra(excel).to_numpy()
    assert con_extra.any()
    esperado_extra = [e - AUMENTO_MXN * p for e, p, x in zip(extra_real, excel["RAW_DATA"].ORDERS, con_extra) if x]
    assert otro.d.extra.to_numpy()[con_extra].tolist() == pytest.approx(esperado_extra, rel=1e-12)


def test_afirmaciones_cualitativas_tienen_respaldo(diag, excel):
    h = diag.value("hallazgos_json()")
    assert h["E0.n_horas_pico"] == len(recalculo.horas_pico(excel))
    assert h["E0.n_niveles"] == len(recalculo.NIVELES)
    assert cerca(h["E0.max_extra_fuera_de_pico"], recalculo.max_fraccion_extra_fuera_de_pico(excel))
