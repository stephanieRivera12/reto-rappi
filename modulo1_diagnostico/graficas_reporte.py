"""Gráficas SVG del reporte: versiones simples de los hallazgos, dibujadas solo con los datos que reciben.

Cada función devuelve el `<svg>` como texto; no leen el Excel ni el estado del análisis.
"""
import html
import math

MORADO, GRIS, AZUL, NARANJA, ROJO, NEGRO = "#6d4fe0", "#c3c6d8", "#1b4f9c", "#f47230", "#ec4647", "#191919"
GRIS_LINEA, NARANJA_TEXTO, ROJO_TEXTO = "#a3a6b8", "#b4480f", "#b83a3a"
FONDO_PICO, FONDO_SATURACION = "#fde3cf", "#fdf1f0"
TEXTO, TEXTO_SUAVE, REJILLA, EJE = "#4a4e6b", "#71758f", "#e3e5ef", "#c9cbe0"
AZULES_LLUVIA = ("#9cc7f2", "#4a8fe0", AZUL)
AZUL_LLUVIA = AZULES_LLUVIA[1]
HORAS = range(24)
BARRA_MINIMA = 2   # alto de una barra en 0, para que se vea


def nombre_corto(zona):
    """Nombre de la zona sin el prefijo de ciudad ni guiones bajos."""
    return zona.replace("MTY_", "").replace("_", " ")


def _texto(x, y, contenido, ancla="middle", color=TEXTO, peso=400, tam=12):
    return (f'<text x="{x:.1f}" y="{y:.1f}" text-anchor="{ancla}" fill="{color}" font-weight="{peso}" '
            f'font-size="{tam}">{html.escape(str(contenido))}</text>')


def _titulo_eje_y(y, contenido):
    return (f'<text transform="translate(11 {y:.1f}) rotate(-90)" text-anchor="middle" fill="{TEXTO_SUAVE}" '
            f'font-size="11">{html.escape(contenido)}</text>')


def _barra(x, y, ancho, alto, color):
    return f'<rect x="{x:.1f}" y="{y:.1f}" width="{ancho:.1f}" height="{alto:.1f}" fill="{color}" rx="2"/>'


def _linea(x1, y1, x2, y2, color, grosor=1.0):
    return (f'<line x1="{x1:.1f}" y1="{y1:.1f}" x2="{x2:.1f}" y2="{y2:.1f}" stroke="{color}" '
            f'stroke-width="{grosor}"/>')


def _punto(x, y, radio, relleno, borde=None):
    trazo = f' stroke="{borde}" stroke-width="2"' if borde else ""
    return f'<circle cx="{x:.1f}" cy="{y:.1f}" r="{radio}" fill="{relleno}"{trazo}/>'


def _svg(ancho, alto, descripcion, partes):
    return (f'<svg class="gr" viewBox="0 0 {ancho} {alto}" role="img" aria-label="{html.escape(descripcion)}">'
            f'{"".join(partes)}</svg>')


def _marcas(maximo, paso):
    """Marcas del eje de 0 al primer múltiplo de `paso` que cubre `maximo`."""
    return [i * paso for i in range(max(1, math.ceil(maximo / paso)) + 1)]


def rachas(horas):
    """Horas seguidas agrupadas: (12, 13, 14, 19) → [(12, 14), (19, 19)]."""
    grupos = []
    for hora in sorted(horas):
        if grupos and hora == grupos[-1][1] + 1:
            grupos[-1] = (grupos[-1][0], hora)
        else:
            grupos.append((hora, hora))
    return grupos


def saturacion_por_hora_y_zona(por_hora, por_zona, horas_pico, n_destacadas):
    """Izquierda: % saturado por hora en cada grupo (`por_hora`: {"lluvia"|"normal"|"extra": {hora: fracción}}).
    Derecha: % saturado por zona, de mayor a menor (`por_zona`: [(zona, fracción)])."""
    base, alto, derecha = 238, 205, 511
    grupos = (("lluvia", AZUL_LLUVIA, "Con lluvia", 34), ("normal", NEGRO, "Sin lluvia, pago normal", 130),
              ("extra", NARANJA, "Sin lluvia, pago extra", 310))
    marcas = _marcas(100 * max(v for serie in por_hora.values() for v in serie.values()), 20)

    def x(hora):
        return 34 + hora * 20.3

    def y(fraccion):
        return base - 100 * fraccion / marcas[-1] * alto

    partes = [_texto(0, 14, "% de zona-horas saturadas, por hora", "start", peso=600)]
    partes += [f'<rect x="{x(a) - 10:.1f}" y="{base - alto}" width="{x(b) - x(a) + 20:.1f}" height="{alto}" fill="{FONDO_PICO}"/>'
               for a, b in rachas(horas_pico)]
    for marca in marcas:
        partes += [_linea(24, y(marca / 100), derecha, y(marca / 100), REJILLA), _texto(19, y(marca / 100) + 4, marca, "end", tam=11)]
    partes += [_texto(x(h), base + 16, h, tam=11) for h in HORAS]
    for clave, color, rotulo, x_leyenda in grupos:
        serie = por_hora[clave]
        for hora, valor in serie.items():
            if hora + 1 in serie:
                partes.append(_linea(x(hora), y(valor), x(hora + 1), y(serie[hora + 1]), color, 2.4))
            partes.append(_punto(x(hora), y(valor), 3, color))
        partes += [_linea(x_leyenda, 278, x_leyenda + 18, 278, color, 3), _texto(x_leyenda + 24, 282, rotulo, "start")]

    partes.append(_texto(555, 14, "% saturado en hora pico, sin lluvia y con pago normal", "start", peso=600))
    escala = 175 / max(v for _, v in por_zona)
    for i, (zona, valor) in enumerate(por_zona):
        arriba, ancho = 26 + i * 17.6, valor * escala
        partes += [_texto(675, arriba + 11, nombre_corto(zona), "end", tam=11),
                   _barra(682, arriba, ancho, 13, MORADO if i < n_destacadas else GRIS),
                   _texto(688 + ancho, arriba + 11, f"{valor:.0%}", "start", peso=700, tam=11)]
    return _svg(900, 290, "Porcentaje de saturación por hora y por zona", partes)


def efecto_de_la_lluvia(tramos):
    """Cuánto sube el ratio en cada tramo (`tramos`: [(nombre, rango, aumento)])."""
    base, escala = 250, 200 / max(v for *_, v in tramos)
    partes = []
    for i, (nombre, rango, valor) in enumerate(tramos):
        x, alto = 25 + i * 115, max(valor * escala, 0)
        partes += [_barra(x, base - alto, 80, alto, AZULES_LLUVIA[i]), _texto(x + 40, base - 8 - alto, f"{valor:+.2f}", peso=800, tam=16),
                   _texto(x + 40, base + 20, nombre, peso=700), _texto(x + 40, base + 36, rango, color=TEXTO_SUAVE, tam=11)]
    return _svg(360, 295, "Aumento del ratio por tramo de lluvia", partes)


def ratio_por_zona(zonas, corte, sensibles):
    """Ratio en seco (hueco) y con lluvia (lleno) de cada zona (`zonas`: [(zona, seco, lluvia)]), con el corte de saturación."""
    arriba, abajo, izquierda, derecha = 14, 22 + 18 * len(zonas), 150, 480
    minimo = math.floor(10 * min(seco for _, seco, _ in zonas) - 1) / 10
    maximo = math.ceil(10 * max(max(lluvia for *_, lluvia in zonas), corte) + 1) / 10

    def x(ratio):
        return izquierda + (ratio - minimo) / (maximo - minimo) * (derecha - izquierda)

    partes = [_barra(x(corte), arriba, derecha - x(corte), abajo - arriba, FONDO_SATURACION),
              _linea(x(corte), arriba, x(corte), abajo, ROJO, 1.5),
              _texto(x(corte), arriba - 4, f"Saturación: {corte:g}", color=ROJO_TEXTO, peso=600, tam=11)]
    for i, (zona, seco, lluvia) in enumerate(zonas):
        y, destacada = 26 + i * 18, zona in sensibles
        color = AZUL if destacada else GRIS_LINEA
        partes += [_texto(140, y + 4, nombre_corto(zona), "end", peso=700 if destacada else 400, tam=11.5),
                   _linea(x(seco), y, x(lluvia), y, color, 3), _punto(x(seco), y, 4, "#ffffff", color), _punto(x(lluvia), y, 5, color)]
    primera = math.ceil(minimo / 0.4 - 1e-9)
    ultima = math.floor(maximo / 0.4 + 1e-9)
    partes += [_texto(x(i * 0.4), abajo + 14, f"{i * 0.4:.1f}", color=TEXTO_SUAVE, tam=11) for i in range(primera, ultima + 1)]
    partes.append(_texto((izquierda + derecha) / 2, abajo + 30, "Pedidos por repartidor", color=TEXTO_SUAVE, tam=11))
    return _svg(490, abajo + 36, "Ratio en seco y con lluvia por zona", partes)


def _barras_por_hora(arriba, titulo, colores, valores, paso, eje_y, formato):
    alto, (color, color_titulo) = 110, colores
    base = arriba + 28 + alto
    marcas = _marcas(max(valores), paso)

    def y(valor):
        return base - valor / marcas[-1] * alto

    partes = [_texto(0, arriba + 10, titulo, "start", color_titulo, 700), _titulo_eje_y(base - alto / 2, eje_y)]
    for marca in marcas:
        partes += [_linea(46, y(marca), 500, y(marca), EJE if marca == 0 else REJILLA),
                   _texto(41, y(marca) + 4, marca, "end", TEXTO_SUAVE, tam=11)]
    for hora in HORAS:
        x, valor = 50 + hora * 18.8, valores[hora]
        if valor > 0:
            partes += [_barra(x, y(valor), 14.5, base - y(valor), color), _texto(x + 7.2, y(valor) - 4, formato.format(valor), peso=700, tam=10)]
        partes.append(_texto(x + 7.2, base + 15, hora, tam=11))
    return partes + [_texto(273, base + 32, "Hora del día", color=TEXTO_SUAVE, tam=11)]


def pago_por_hora(miles_ineficientes, saturadas_sin_extra):
    """Dos barras por hora del día (24 valores cada una): miles de MXN que sobran y zona-horas a las que les faltó pago extra."""
    return _svg(500, 366, "Pago ineficiente y falta de pago extra por hora",
                _barras_por_hora(0, "Sobra: pago extra ineficiente", (NARANJA, NARANJA_TEXTO), miles_ineficientes, 2, "Miles de MXN", "{:.1f}")
                + _barras_por_hora(190, "Falta: zonas saturadas sin pago extra", (MORADO, MORADO), saturadas_sin_extra, 40, "Zona-horas", "{:d}"))


def saturacion_con_y_sin_pago_extra(grupos):
    """% saturado en hora pico con pago normal y con pago extra (`grupos`: [(rótulo, normal, extra)])."""
    base, alto = 305, 280
    partes = [_titulo_eje_y(base - alto / 2, "% de zona-horas saturadas")]
    for marca in range(0, 101, 20):
        y = base - marca / 100 * alto
        partes += [_linea(46, y, 360, y, EJE if marca == 0 else REJILLA), _texto(41, y + 4, f"{marca}%", "end", TEXTO_SUAVE, tam=11)]
    for i, (rotulo, normal, extra) in enumerate(grupos):
        for j, (nombre, valor, color) in enumerate((("Pago normal", normal, GRIS), ("Pago extra", extra, MORADO))):
            x, altura = 56 + i * 156 + j * 72, max(valor * alto, BARRA_MINIMA)
            partes += [_barra(x, base - altura, 64, altura, color), _texto(x + 32, base - 8 - valor * alto, f"{valor:.0%}", peso=800, tam=16),
                       _texto(x + 32, base + 17, nombre, tam=11)]
        partes.append(_texto(124 + i * 156, base + 38, rotulo, peso=700))
    return _svg(360, 366, "Saturación en hora pico con y sin pago extra", partes)
