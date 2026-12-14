"""Ayudas para leer figuras de matplotlib. Corren en el espacio de nombres del script
(la fixture `diag` inyecta este archivo) y devuelven solo datos serializables a JSON."""
import numpy as np
from matplotlib.collections import PathCollection
from matplotlib.patches import Rectangle
from matplotlib.text import Annotation


def _seguro(valores):
    """Lista anidada con NaN convertidos a None (JSON válido)."""
    return [None if (isinstance(v, float) and v != v) else v for v in valores]


def alturas_barras(ax):
    """Altura de cada barra (rectángulos del eje, sin fondos del propio eje)."""
    return [float(p.get_height()) for p in ax.patches if isinstance(p, Rectangle)]


def puntos(ax):
    """Offsets [x, y] de cada PathCollection, una lista por colección."""
    return [np.asarray(c.get_offsets(), dtype=float).tolist()
            for c in ax.collections if isinstance(c, PathCollection)]


def lineas(ax):
    """Pares (x, y) de cada línea del eje."""
    return [[_seguro(np.asarray(l.get_xdata(), dtype=float).tolist()),
             _seguro(np.asarray(l.get_ydata(), dtype=float).tolist())] for l in ax.lines]


def flechas(ax):
    """Pares [xytext, xy] de las anotaciones con flecha."""
    return [[[float(v) for v in t.xyann], [float(v) for v in t.xy]]
            for t in ax.texts if isinstance(t, Annotation) and t.arrow_patch is not None]


def imagen(ax):
    """Matriz de la primera imagen del eje (NaN como None)."""
    matriz = np.ma.filled(np.ma.asarray(ax.images[0].get_array()).astype(float), np.nan)
    return [_seguro(fila) for fila in matriz.tolist()]


def textos(ax):
    """Texto de cada etiqueta del eje (anotaciones incluidas)."""
    return [t.get_text() for t in ax.texts]


def cajas_p2(ax):
    """[x centro, cuartil 1, mediana, cuartil 3] de cada caja de un boxplot (línea cerrada de 5 puntos y su mediana:
    la línea de 2 puntos con los mismos extremos en x), ordenadas por x."""
    lineas_eje = [(np.asarray(l.get_xdata(), dtype=float), np.asarray(l.get_ydata(), dtype=float)) for l in ax.lines]
    cajas = []
    for xs, ys in lineas_eje:
        if len(xs) == 5 and xs[0] == xs[-1] and ys[0] == ys[-1]:
            medianas = [float(my[0]) for mx, my in lineas_eje if len(mx) == 2 and my[0] == my[1]
                        and (mx.min(), mx.max()) == (xs.min(), xs.max())]
            cajas.append([float((xs.min() + xs.max()) / 2), float(ys.min()), *medianas, float(ys.max())])
    return sorted(cajas)


def colores_flechas_p3(ax):
    """[y, color hex] de la flecha de cada fila (anotaciones con flecha), ordenadas por y."""
    from matplotlib.colors import to_hex
    return sorted([float(t.xy[1]), to_hex(t.arrow_patch.get_edgecolor())]
                  for t in ax.texts if isinstance(t, Annotation) and t.arrow_patch is not None)


def escala_imagen_p4(ax):
    """[vmin, vmax, nombre del mapa de color] de la primera imagen del eje (calendario de P4)."""
    imagen_eje = ax.images[0]
    return [float(imagen_eje.norm.vmin), float(imagen_eje.norm.vmax), imagen_eje.get_cmap().name]


def lineas_sin_gid_p5(ax):
    """[x, y, marcador] de las líneas del eje sin `gid` (línea de cero y topes de las barras de error de P5)."""
    return [[_seguro(np.asarray(l.get_xdata(), dtype=float).tolist()), _seguro(np.asarray(l.get_ydata(), dtype=float).tolist()),
             str(l.get_marker())] for l in ax.lines if not l.get_gid()]
