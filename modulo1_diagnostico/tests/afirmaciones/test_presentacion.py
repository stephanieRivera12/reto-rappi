"""Calidad de presentación común a las 12 figuras (spec 8.1.1): título, ejes con nombre y unidad, leyenda,
colores de la paleta (los mismos por tramo y nivel en todas), sin series vacías ni NaN, ejes de % entre 0 y 100,
y estilo a juego con el reporte."""
import re

import pytest

from conftest import IDS_FIGURAS

pytestmark = pytest.mark.e2e

# Unidades que aceptamos en el nombre de un eje numérico (spec: %, MXN, mm/h, pedidos/repartidor; y los conteos y la hora)
UNIDADES = ("%", "MXN", "mm/h", "pedidos / repartidor", "× la ciudad", "zona-horas", "hora del día")
TEXTO_NAN = re.compile(r"\b(nan|inf)\b", re.IGNORECASE)
NOMBRE_TRAMO = re.compile(r"^(?:lluvia )?(seco|ligera|moderada|fuerte)$")
NOMBRE_NIVEL = re.compile(r"^(?:.+ · (?:nivel )?)?(normal|recargo|alto)$")

# Corre en el espacio de nombres del script: describe cada figura con datos JSON
FICHA = r'''
import matplotlib.colors as _mc
from matplotlib.collections import PathCollection as _PathCollection, LineCollection as _LineCollection
from matplotlib.patches import Rectangle as _Rectangle


def _hex(color):
    """Color en hex sin alfa; None si es transparente."""
    rgba = _mc.to_rgba(color)
    return None if rgba[3] == 0 else _mc.to_hex(rgba, keep_alpha=False)


def _hexes(colores):
    return [h for h in (_hex(c) for c in colores) if h]


def _ejes_de_barra(fig):
    """Ejes de las barras de color (colorbar) de la figura."""
    return [m.colorbar.ax for a in fig.axes for m in [*a.images, *a.collections] if getattr(m, "colorbar", None)]


def _ejes_de_datos(fig):
    barras = _ejes_de_barra(fig)
    return [a for a in fig.axes if a not in barras]


def _marcas(eje):
    """Textos visibles y no vacíos de las marcas de un eje (x o y)."""
    return [t.get_text() for t in eje.get_ticklabels() if t.get_visible() and t.get_text().strip()]


def _textos(fig):
    """Todos los textos de la figura: título, textos sueltos, títulos y etiquetas de ejes, marcas, rótulos y leyendas."""
    textos = [*fig.texts] + [t for l in fig.legends for t in l.get_texts()]
    for a in fig.axes:
        textos += [a.title, a._left_title, a._right_title, a.xaxis.label, a.yaxis.label, *a.texts]
        textos += [t for t in [*a.get_xticklabels(), *a.get_yticklabels()] if t.get_visible()]
        if a.get_legend():
            textos += a.get_legend().get_texts()
    return [t for t in textos if t.get_text().strip()]


def _colores_de_datos(eje):
    """Colores de lo dibujado en el eje: líneas, colecciones, parches y flechas de las anotaciones."""
    colores = []
    for l in eje.lines:
        colores += _hexes([l.get_color()])
        if l.get_marker() not in (None, "None", "", " "):
            colores += _hexes([l.get_markerfacecolor(), l.get_markeredgecolor()])
    for c in eje.collections:
        colores += _hexes(c.get_facecolors())
        if (c.get_linewidths() > 0).any():
            colores += _hexes(c.get_edgecolors())
    for p in eje.patches:
        colores += _hexes([p.get_facecolor()])
        if p.get_linewidth() > 0:
            colores += _hexes([p.get_edgecolor()])
    for t in eje.texts:
        flecha = getattr(t, "arrow_patch", None)
        if flecha is not None:
            colores += _hexes([flecha.get_edgecolor()])
    return colores


def _color_de_mano(mano):
    """Color de una entrada de leyenda (línea, parche o colección)."""
    if hasattr(mano, "get_color") and not isinstance(mano, _PathCollection):
        return _hex(mano.get_color())
    if hasattr(mano, "get_facecolors"):
        return _hexes(mano.get_facecolors())[0]
    return _hex(mano.get_facecolor())


def _vacias_o_nan(eje):
    """Descripción de cada serie vacía o con valores no finitos del eje (lista vacía si no hay ninguna)."""
    malas = []
    for l in eje.lines:   # un NaN en una línea es un hueco que no se dibuja; la línea debe tener algún punto
        x, y = np.asarray(l.get_xdata(), dtype=float), np.asarray(l.get_ydata(), dtype=float)
        if not (np.isfinite(x) & np.isfinite(y)).any():
            malas.append(f"línea sin puntos: {l.get_label()}")
    for c in eje.collections:
        if isinstance(c, _PathCollection):
            puntos = np.ma.filled(np.ma.asarray(c.get_offsets(), dtype=float), np.nan)
            if len(puntos) == 0 or not np.isfinite(puntos).all():
                malas.append(f"puntos vacíos o con NaN: {c.get_label()}")
        elif isinstance(c, _LineCollection):
            segmentos = c.get_segments()
            if len(segmentos) == 0 or not all(np.isfinite(s).all() for s in segmentos):
                malas.append(f"segmentos vacíos o con NaN: {c.get_label()}")
        else:
            caminos = c.get_paths()
            if len(caminos) == 0 or not all(np.isfinite(p.vertices).all() for p in caminos):
                malas.append(f"áreas vacías o con NaN: {c.get_label()}")
    for p in eje.patches:
        if isinstance(p, _Rectangle) and not np.isfinite([p.get_x(), p.get_y(), p.get_width(), p.get_height()]).all():
            malas.append("barra con NaN")
    for im in eje.images:
        if not np.isfinite(np.ma.filled(np.ma.asarray(im.get_array(), dtype=float), np.nan)).any():
            malas.append("imagen sin valores")
    return malas


def _ficha_presentacion(clave):
    fig = figs[clave]
    fig.canvas.draw()
    datos = _ejes_de_datos(fig)
    return {
        "titulo": fig._suptitle.get_text() if fig._suptitle else "",
        "ejes": [{"x": [a.get_xlabel(), _marcas(a.xaxis), list(a.get_xlim())],
                  "y": [a.get_ylabel(), _marcas(a.yaxis), list(a.get_ylim())]} for a in datos],
        "barras_de_color": [[b.get_ylabel(), b.get_xlabel()] for b in _ejes_de_barra(fig)],
        "colores_de_series": sorted({c for a in datos for c in _colores_de_datos(a)} | {f"mapa:{im.get_cmap().name}" for a in datos for im in a.images}),
        "colores_de_texto": sorted({_hex(t.get_color()) for t in _textos(fig)} - {None}),
        "mapas": sorted({im.get_cmap().name for a in datos for im in a.images}),
        "leyendas": [[[t.get_text(), _color_de_mano(m)] for t, m in zip(l.get_texts(), l.legend_handles)]
                     for l in [*fig.legends, *(a.get_legend() for a in fig.axes if a.get_legend())]],
        "textos": [t.get_text() for t in _textos(fig)],
        "vacias_o_nan": [m for a in datos for m in _vacias_o_nan(a)],
        "bordes_arriba_derecha": [[a.spines["top"].get_visible(), a.spines["right"].get_visible()] for a in datos],
    }


def _colores_en_marcas_de_tramo():
    """[(tramo de la marca, color)] de cada nube de puntos coloreada como un tramo y situada sobre una marca que nombra un tramo."""
    pares = []
    colores_tramo = set(C_TRAMO.values())
    for fig in figs.values():
        for a in _ejes_de_datos(fig):
            marcas = {round(float(p), 6): t.get_text().split("\n")[0] for p, t in zip(a.get_xticks(), a.get_xticklabels())}
            for c in a.collections:
                if not isinstance(c, _PathCollection) or len(c.get_offsets()) == 0:
                    continue
                color = _hexes(c.get_facecolors())[0]
                x = float(np.median(np.asarray(c.get_offsets(), dtype=float)[:, 0]))
                cercana = min(marcas, key=lambda p: abs(p - x), default=None)
                if color in colores_tramo and cercana is not None and abs(cercana - x) < 0.5 and marcas[cercana] in C_TRAMO:
                    pares.append([marcas[cercana], color])
    return pares
'''


@pytest.fixture(scope="module")
def ficha(diag):
    diag.inject(FICHA)
    return {clave: diag.value(f"_ficha_presentacion({clave!r})") for clave in IDS_FIGURAS}


def _numerico(texto):
    try:
        float(texto.replace("−", "-").replace("×", "").replace("%", "").replace(",", "").replace(" ", ""))
        return True
    except ValueError:
        return False


@pytest.mark.parametrize("clave", IDS_FIGURAS)
def test_tiene_titulo(ficha, clave):
    assert ficha[clave]["titulo"].strip()


@pytest.mark.parametrize("clave", IDS_FIGURAS)
def test_ejes_con_nombre_y_unidad(ficha, clave):
    """Un eje numérico lleva nombre con unidad; uno de categorías se nombra con sus marcas (zonas, tramos, días)."""
    for eje in ficha[clave]["ejes"]:
        for nombre, marcas, _ in (eje["x"], eje["y"]):
            if marcas and all(_numerico(m) for m in marcas):
                assert any(u.lower() in nombre.lower() for u in UNIDADES), f"eje sin unidad: {nombre!r} ({marcas[:3]})"
    for nombre_largo, _ in ficha[clave]["barras_de_color"]:
        assert any(u.lower() in nombre_largo.lower() for u in UNIDADES), f"barra de color sin unidad: {nombre_largo!r}"


@pytest.mark.parametrize("clave", IDS_FIGURAS)
def test_leyenda_si_hay_mas_de_una_serie(ficha, clave):
    f = ficha[clave]
    if len(f["colores_de_series"]) > 1:
        entradas = [t for l in f["leyendas"] for t, _ in l]
        assert (entradas and all(t.strip() for t in entradas)) or f["barras_de_color"]


@pytest.mark.parametrize("clave", IDS_FIGURAS)
def test_colores_solo_de_la_paleta(diag, ficha, clave):
    paleta = set(diag.value("sorted(PALETA)"))
    f = ficha[clave]
    assert {c for c in f["colores_de_series"] if not c.startswith("mapa:")} <= paleta
    assert set(f["colores_de_texto"]) <= paleta
    assert set(f["mapas"]) <= set(diag.value("sorted(MAPAS_COLOR)"))


def test_mismo_color_por_tramo_y_nivel_en_todas_las_figuras(diag, ficha):
    c_tramo, c_nivel = diag.value("C_TRAMO"), diag.value("C_NIVEL")
    vistos = {}
    for f in ficha.values():
        for leyenda in f["leyendas"]:
            for texto, color in leyenda:
                nucleo = texto.lower().split(" (")[0].strip()
                if m := NOMBRE_TRAMO.match(nucleo):
                    vistos.setdefault(("tramo", m.group(1).capitalize()), set()).add(color)
                elif m := NOMBRE_NIVEL.match(nucleo):
                    vistos.setdefault(("nivel", m.group(1).capitalize()), set()).add(color)
    for tramo, color in diag.value("_colores_en_marcas_de_tramo()"):
        vistos.setdefault(("tramo", tramo), set()).add(color)
    assert {n for (tipo, n) in vistos if tipo == "tramo"} == set(c_tramo)
    assert {n for (tipo, n) in vistos if tipo == "nivel"} == set(c_nivel)
    for (tipo, nombre), colores in vistos.items():
        assert colores == {(c_tramo if tipo == "tramo" else c_nivel)[nombre]}, (tipo, nombre, colores)
    assert len(diag.value("_colores_en_marcas_de_tramo()")) >= len(c_tramo)


@pytest.mark.parametrize("clave", IDS_FIGURAS)
def test_sin_series_vacias_ni_nan(ficha, clave):
    f = ficha[clave]
    assert f["vacias_o_nan"] == []
    assert not [t for t in f["textos"] if TEXTO_NAN.search(t)]


@pytest.mark.parametrize("clave", IDS_FIGURAS)
def test_ejes_de_porcentaje_entre_0_y_100(ficha, clave):
    """Un eje que mide una proporción (su nombre empieza por «%») va de 0 a 100; los cambios % pueden ser negativos."""
    for eje in ficha[clave]["ejes"]:
        for nombre, _, limites in (eje["x"], eje["y"]):
            if nombre.strip().startswith("%"):
                assert 0 <= min(limites) and max(limites) <= 100, (nombre, limites)


@pytest.mark.parametrize("clave", IDS_FIGURAS)
def test_estilo_sin_marco_superior_ni_derecho(ficha, clave):
    assert not any(arriba or derecha for arriba, derecha in ficha[clave]["bordes_arriba_derecha"])


def test_estilo_a_juego_con_el_reporte(diag):
    """Tipografía del sistema (la pila del CSS del reporte) y rejilla suave; la fuente que usa matplotlib es una de esa pila."""
    estilo = diag.value("{k: plt.rcParams[k] for k in ('font.sans-serif', 'axes.grid', 'grid.color', 'axes.spines.top', 'axes.spines.right')}")
    assert estilo["font.sans-serif"] == diag.value("FUENTES_SISTEMA")
    assert estilo["axes.grid"] and not estilo["axes.spines.top"] and not estilo["axes.spines.right"]
    assert estilo["grid.color"] == diag.value("C_REJILLA")
    usada = diag.value("plt.matplotlib.font_manager.get_font(plt.matplotlib.font_manager.findfont("
                       "plt.matplotlib.font_manager.FontProperties(family=['sans-serif']))).family_name")
    assert usada in diag.value("FUENTES_SISTEMA")
