"""Afirmaciones del reporte HTML (spec 8.1.2): autocontenido con las catorce figuras, línea base y KPI contra el Excel,
sin marcadores ni cifras inventadas, una tarjeta por pregunta con su veredicto, resumen de una página e impresión."""
import base64
import math
import re
from html.parser import HTMLParser

import pytest

import recalculo
from conftest import IDS_FIGURAS, MODULO, correr_script

pytestmark = pytest.mark.e2e

RUTA_REPORTE = MODULO / "reporte.html"
RUTA_PLANTILLA = MODULO / "reporte_plantilla.html"
RUTA_RESUMEN_PLANTILLA = MODULO / "resumen_plantilla.md"
VACIOS = {"meta", "img", "br", "hr", "input", "link"}
NO_VISIBLES = {"head", "style", "script"}
MARCADOR_VALOR = re.compile(r"\$\{([^{}$]+)\}")
MARCADOR_BLOQUE = re.compile(r"\$[A-Za-z_]\w*")
MARCADOR_RESUMEN = re.compile(r"\{([^{}]*)\}")
ROTULOS_CON_CIFRA = re.compile(r"\b(?:P[1-5]|Etapa 0|Módulo 2)\b")   # nombres de pregunta y de módulo, no datos
CIFRA = re.compile(r"\d+(?:,\d{3})*(?:\.\d+)?")
SECCIONES = ["e0", "p1", "ha", "p2", "p3", "p4", "p5"]
BLOQUES_RESUMEN = ["Saturación", "Diferencias estructurales (H-A)", "Lluvia", "Zonas", "Earnings", "Pago y repartidores"]
VEREDICTO_DE_SECCION = {"p1": "P1.veredicto", "ha": "HA.veredicto", "p2": "P2.veredicto", "p3": "P3.veredicto_desigual",
                        "p4": "P4.veredicto", "p5": "P5.veredicto"}
MAX_PALABRAS_RESUMEN, MAX_CARACTERES_PAGINA = 600, 4000   # resumen; resumen + limitaciones
TOL_POSICION = 0.05            # % de la escala: el HTML redondea a 0.1
TOL_MINISERIE = 0.01           # fracción del alto: las coordenadas van redondeadas a 0.1 sobre ~36 unidades


# ---------------------------------------------------------------- lectura del HTML
class _Nodo:
    def __init__(self, tag, attrs, padre):
        self.tag, self.attrs, self.padre, self.hijos = tag, dict(attrs), padre, []

    def texto(self):
        return "".join(h if isinstance(h, str) else ("" if h.tag in NO_VISIBLES else h.texto()) for h in self.hijos)

    def nodos(self):
        for h in self.hijos:
            if isinstance(h, _Nodo):
                yield h
                yield from h.nodos()

    def por_id(self, ident):
        return next(n for n in self.nodos() if n.attrs.get("id") == ident)

    def por_clase(self, clase):
        return [n for n in self.nodos() if clase in (n.attrs.get("class") or "").split()]

    def uno(self, clase):
        encontrados = self.por_clase(clase)
        assert len(encontrados) == 1, clase
        return encontrados[0].texto().strip()


class _Arbol(HTMLParser):
    def __init__(self, texto):
        super().__init__(convert_charrefs=True)
        self.raiz = self.actual = _Nodo("documento", {}, None)
        self.feed(texto)
        self.close()

    def handle_starttag(self, tag, attrs):
        nodo = _Nodo(tag, attrs, self.actual)
        self.actual.hijos.append(nodo)
        if tag not in VACIOS:
            self.actual = nodo

    def handle_endtag(self, tag):
        if tag in VACIOS:
            return
        nodo = self.actual
        while nodo.tag != tag and nodo.padre is not None:
            nodo = nodo.padre
        self.actual = nodo.padre or self.raiz

    def handle_data(self, data):
        self.actual.hijos.append(data)


def _html():
    return RUTA_REPORTE.read_text(encoding="utf-8")


def _dom():
    return _Arbol(_html()).raiz


def _visible():
    return _dom().texto()


def _estilo():
    return "".join(h for n in _dom().nodos() if n.tag == "style" for h in n.hijos if isinstance(h, str))


def _plantilla():
    return RUTA_PLANTILLA.read_text(encoding="utf-8")


def _cerca(texto_porcentaje, esperado):
    return math.isclose(float(texto_porcentaje), esperado, abs_tol=TOL_POSICION)


# ---------------------------------------------------------------- autocontenido y figuras
def test_reporte_existe_y_es_autocontenido(diag):
    texto = _html()
    assert "http://" not in texto and "https://" not in texto
    enlaces = [n.attrs.get(a) for n in _dom().nodos() for a in ("src", "href") if n.attrs.get(a) is not None]
    assert enlaces and all(e.startswith(("data:image/png;base64,", "#")) for e in enlaces), enlaces
    assert not re.search(r"<link\b|<script\b[^>]*\bsrc=|@import|url\((?!#)", texto)


def test_reporte_trae_las_catorce_figuras_identicas_a_los_png(diag):
    imagenes = [n for n in _dom().nodos() if n.tag == "img"]
    assert sorted(n.attrs["alt"] for n in imagenes) == sorted(IDS_FIGURAS)
    for img in imagenes:
        datos = base64.b64decode(img.attrs["src"].removeprefix("data:image/png;base64,"))
        assert datos == (MODULO / "figuras" / f"{img.attrs['alt']}.png").read_bytes(), img.attrs["alt"]


def test_cada_figura_va_en_la_tarjeta_de_su_pregunta(diag):
    dom = _dom()
    for seccion in SECCIONES:
        figuras = [n.attrs["alt"] for n in dom.por_id(seccion).nodos() if n.tag == "img"]
        assert figuras == [f for f in IDS_FIGURAS if f.startswith(f"{seccion}_")], seccion


# ---------------------------------------------------------------- línea base y KPI contra el Excel (nivel 3)
def test_linea_base_coincide_con_el_excel(diag, excel):
    base = recalculo.linea_base_reporte(excel)
    dom = _dom()
    datos = dom.por_id("base-datos")
    assert datos.uno("b-v") == f"{base['filas']:,} zona-horas"
    assert datos.uno("muted").startswith(f"{base['zonas']} zonas · {base['dias']} días · ")

    pico = dom.por_id("base-pico")
    celdas = [n for n in pico.por_clase("dia")[0].nodos() if n.tag == "i"]
    assert len(celdas) == len(base["horas_dia"])
    assert [h for h, c in zip(base["horas_dia"], celdas) if "on" in (c.attrs.get("class") or "").split()] == base["horas_pico"]
    assert pico.uno("b-v") == f"{len(base['horas_pico'])} de {len(base['horas_dia'])} h"
    rotulos = [n.texto() for n in pico.por_clase("dia-l")[0].nodos() if n.tag == "span"]
    assert rotulos[0] == f"{base['horas_dia'][0]} h" and rotulos[-1] == f"{base['horas_dia'][-1]} h"

    minimo, mediana, maximo, _ = base["rango"]
    pago = dom.por_id("base-pago")
    assert pago.uno("b-v") == f"{minimo:.1f} – {maximo:.1f} MXN · mediana {mediana:.1f}"
    barra = re.fullmatch(r"left:([\d.]+)%;width:([\d.]+)%", pago.por_clase("r-bar")[0].attrs["style"])
    marca = re.fullmatch(r"left:([\d.]+)%", pago.por_clase("r-med")[0].attrs["style"])
    posicion = base["posicion"]
    assert _cerca(barra.group(1), posicion["minimo"])
    assert _cerca(barra.group(2), posicion["maximo"] - posicion["minimo"])
    assert _cerca(marca.group(1), posicion["mediana"])
    escala = [n.texto() for n in pago.por_clase("dia-l")[0].nodos() if n.tag == "span"]
    assert escala[0] == f"{base['escala'][0]:g} MXN" and escala[-1] == f"{base['escala'][1]:g}"


def test_kpi_coinciden_con_el_excel(diag, excel):
    k = recalculo.kpis_reporte(excel)
    dom = _dom()
    tarjetas = {ident: dom.por_id(ident) for ident in ("kpi-saturadas", "kpi-pico", "kpi-mxn", "kpi-lluvia")}
    esperado = {
        "kpi-saturadas": (f"{k['zh']:,}", f"{k['pct']:.1%} del mes", f"{k['pedidos']:,} pedidos afectados"),
        "kpi-pico": (f"{k['pct_en_pico']:.0%}", f"{k['n_horas_pico']} h del día", f"en {k['dias_con_saturacion']} de {k['dias']} días"),
        "kpi-mxn": (f"{k['mxn_ineficiente']:,.0f} MXN", f"{k['pct_ineficiente']:.0%} del extra", f"de {k['mxn_extra_total']:,.0f} MXN"),
        "kpi-lluvia": (f"{k['efecto_fuerte'][0]:+.2f}", f"IC [{k['efecto_fuerte'][1]:+.2f}, {k['efecto_fuerte'][2]:+.2f}]",
                       "en el ratio pedidos/repartidor"),
    }
    for ident, (valor, chip, contexto) in esperado.items():
        tarjeta = tarjetas[ident]
        assert (tarjeta.uno("kpi-v"), tarjeta.uno("chip"), tarjeta.uno("muted")) == (valor, chip, contexto), ident


SERIES = {"saturadas": "saturadas", "pico": "pct_pico", "mxn": "mxn_ineficiente", "lluvia": "mm_max"}


def _normalizada(valores):
    minimo, rango = min(valores), (max(valores) - min(valores)) or 1
    return [(v - minimo) / rango for v in valores]


def test_series_de_los_kpi_registradas_coinciden_con_el_excel(diag, excel):
    series = recalculo.series_reporte(excel)
    assert diag.value("list(hallazgos['reporte.serie.fechas'])") == series["fechas"]
    for clave in SERIES.values():
        assert diag.value(f"list(hallazgos['reporte.serie.{clave}'])") == pytest.approx(series[clave], rel=1e-9, abs=1e-9), clave
    k = recalculo.kpis_reporte(excel)
    assert sum(series["saturadas"]) == k["zh"]
    assert sum(series["mxn_ineficiente"]) == pytest.approx(k["mxn_ineficiente"], rel=1e-9)


def test_miniseries_dibujan_cada_dia_del_excel(diag, excel):
    series = recalculo.series_reporte(excel)
    dom = _dom()
    for nombre, clave in SERIES.items():
        svg = dom.por_id(f"serie-{nombre}")
        linea = next(n for n in svg.nodos() if n.tag == "polyline")
        puntos = [tuple(map(float, p.split(","))) for p in linea.attrs["points"].split()]
        assert len(puntos) == len(series["fechas"]), nombre
        xs, ys = zip(*puntos)
        assert all(a < b for a, b in zip(xs, xs[1:])), nombre
        alto = max(ys) - min(ys) or 1
        dibujada = [(max(ys) - y) / alto for y in ys]
        assert dibujada == pytest.approx(_normalizada(series[clave]), abs=TOL_MINISERIE), nombre


def _filas_de_tabla(dom, ident):
    """Celdas de texto de cada fila con datos (sin la de encabezado) de la tabla que sigue al título `ident`."""
    seccion = dom.por_id("definiciones")
    tablas = [n for n in seccion.nodos() if n.tag == "table"]
    tabla = tablas[["tabla-ratio", "tabla-lluvia"].index(ident)]
    return [[c.texto().strip() for c in fila.hijos if isinstance(c, _Nodo) and c.tag == "td"]
            for fila in tabla.nodos() if fila.tag == "tr" and any(isinstance(c, _Nodo) and c.tag == "td" for c in fila.hijos)]


def test_tabla_de_categorias_del_ratio_coincide_con_el_excel(diag, excel):
    esperado = recalculo.tabla_categorias_ratio(excel)
    total_zh = len(excel["RAW_DATA"])
    total_ped = int(excel["RAW_DATA"].ORDERS.sum())
    filas = _filas_de_tabla(_dom(), "tabla-ratio")
    assert [f[0] for f in filas] == list(recalculo.CATEGORIAS_RATIO)
    rangos = ["< 0.5", "0.5 – 0.9", "0.9 – 1.2", "1.2 – 1.8", "> 1.8"]
    for fila, rango in zip(filas, rangos):
        zh, ped = esperado[fila[0]]
        assert fila[1] == rango
        assert fila[3] == f"{zh:,} ({zh / total_zh:.1%})"
        assert fila[4] == f"{ped:,} ({ped / total_ped:.1%})"
    assert sum(zh for zh, _ in esperado.values()) == total_zh


def test_tabla_de_tramos_de_lluvia_coincide_con_el_excel(diag, excel):
    esperado = recalculo.tabla_tramos_lluvia(excel)
    filas = _filas_de_tabla(_dom(), "tabla-lluvia")
    assert [f[0] for f in filas] == list(recalculo.TRAMOS)
    rangos = ["0", "> 0 y ≤ 2.5", "> 2.5 y ≤ 7.6", "> 7.6"]
    for fila, rango in zip(filas, rangos):
        zh, horas, dias, pct = esperado[fila[0]]
        assert fila[1:] == [rango, f"{zh:,}", f"{horas:,}", str(dias), f"{pct:.1%}"]


# ---------------------------------------------------------------- marcadores y cifras (nivel 1)
def test_reporte_sin_marcadores_sin_rellenar_ni_errores(diag):
    texto = _html()
    assert "${" not in texto and not MARCADOR_BLOQUE.search(texto)
    assert not re.search(r"[{}]|\bnan\b|\bNone\b|\binf\b|Traceback", _visible())


def test_plantilla_del_reporte_sin_cifras(diag):
    texto = re.sub(r"<style>.*?</style>|<!--.*?-->", "", _plantilla(), flags=re.S)
    texto = MARCADOR_BLOQUE.sub("", MARCADOR_VALOR.sub("", texto))
    texto = ROTULOS_CON_CIFRA.sub("", re.sub(r"<[^>]*>", " ", texto))
    assert not re.findall(r".{0,20}\d.{0,20}", texto)


def test_marcadores_de_la_plantilla_existen_en_hallazgos(diag):
    claves = set(diag.value("list(hallazgos)"))
    marcadores = {m.partition(":")[0].partition("|")[0] for m in MARCADOR_VALOR.findall(_plantilla())}
    assert marcadores and marcadores <= claves, marcadores - claves


def _textos_rellenados(diag):
    """Texto rellenado de cada marcador de la plantilla del reporte, del resumen y de las conclusiones."""
    marcadores = set(MARCADOR_VALOR.findall(_plantilla()))
    marcadores |= set(MARCADOR_RESUMEN.findall(RUTA_RESUMEN_PLANTILLA.read_text(encoding="utf-8")))
    for plantilla in diag.value("list(conclusiones.values())"):
        marcadores |= set(MARCADOR_RESUMEN.findall(plantilla))
    return diag.value(f"[rellenar('{{' + m + '}}') for m in {sorted(marcadores)!r}]")


def test_cada_cifra_visible_sale_de_hallazgos(diag):
    rellenados = "\n".join(_textos_rellenados(diag))
    cifras = set(CIFRA.findall(ROTULOS_CON_CIFRA.sub("", _visible())))
    assert cifras
    assert sorted(c for c in cifras if c not in rellenados) == []


# ---------------------------------------------------------------- estructura y veredictos
def test_un_bloque_y_una_tarjeta_por_pregunta_con_limitaciones_y_modulo_2(diag):
    dom = _dom()
    resumen = dom.por_id("resumen-hallazgos")
    titulos = [n.texto().rstrip(".:") for p in resumen.nodos() if p.tag == "p" for n in p.hijos[:1] if isinstance(n, _Nodo) and n.tag == "strong"]
    assert titulos == BLOQUES_RESUMEN
    assert [n.attrs["id"] for n in dom.nodos() if n.tag == "section" and "hallazgo" in n.attrs.get("class", "")] == SECCIONES
    assert [n for n in dom.por_id("limitaciones").nodos() if n.tag == "li"]
    assert len([n for n in dom.por_id("m2").nodos() if n.tag == "tr"]) >= 5


def _etiqueta_esperada(veredicto):
    if veredicto.startswith("se confirma"):
        return "Se confirma"
    return "Se descarta" if veredicto.startswith("se descarta") else "Tendencia"


def test_etiqueta_de_cada_tarjeta_coincide_con_el_veredicto_calculado(diag, excel):
    dom = _dom()
    etiquetas = {s: dom.por_id(s).uno("verd") for s in VEREDICTO_DE_SECCION}
    assert etiquetas == {s: _etiqueta_esperada(diag.value(f"hallazgos[{c!r}]")) for s, c in VEREDICTO_DE_SECCION.items()}
    assert etiquetas["ha"] == ("Se confirma" if recalculo.veredicto_ha(excel) else "Se descarta")
    assert etiquetas["p2"] == ("Se confirma" if recalculo.veredicto_p2(excel) else "Se descarta")
    assert etiquetas["p3"] == ("Se confirma" if recalculo.zonas_sensibles(excel) else "Se descarta")


def test_cada_tarjeta_trae_su_conclusion_rellenada(diag):
    dom = _dom()
    conclusiones = diag.value("{k: rellenar(v) for k, v in conclusiones.items()}")
    for seccion in SECCIONES:
        texto = re.sub(r"\s+", " ", dom.por_id(seccion).texto())
        propias = [k for k in conclusiones if k.startswith(f"{seccion.upper()}.")]
        assert propias, seccion
        for clave in propias:
            assert re.sub(r"\s+", " ", conclusiones[clave].replace("**", "").replace("`", "")) in texto, clave


# ---------------------------------------------------------------- una página e impresión
def test_resumen_cabe_en_una_pagina(diag):
    dom = _dom()
    resumen, limitaciones = dom.por_id("resumen-hallazgos").texto(), dom.por_id("limitaciones").texto()
    assert len(resumen.split()) <= MAX_PALABRAS_RESUMEN
    assert len(resumen) + len(limitaciones) <= MAX_CARACTERES_PAGINA
    pagina = dom.por_id("resumen-pag")
    assert {"linea-base", "kpi-saturadas", "resumen-hallazgos", "limitaciones"} <= {n.attrs.get("id") for n in pagina.nodos()}


def test_hoja_de_impresion_pone_el_resumen_en_la_pagina_uno(diag):
    impresion = re.search(r"@media print\{(.*)\}", _estilo(), flags=re.S)
    assert impresion, "falta la hoja de estilos @media print"
    reglas = impresion.group(1)
    assert re.search(r"\.side[^{]*\{display:none", reglas)
    assert re.search(r"#resumen-pag\{break-after:page", reglas)
    assert re.search(r"\.hallazgo[^{]*\{break-inside:avoid", reglas)


def test_al_imprimir_se_abren_los_detalles_con_un_script_propio(diag):
    """Un <details> cerrado no pinta su contenido ni con CSS de impresión: un script en línea los abre en `beforeprint`
    y los vuelve a cerrar en `afterprint`; no carga nada de fuera."""
    scripts = [n for n in _dom().nodos() if n.tag == "script"]
    assert len(scripts) == 1 and "src" not in scripts[0].attrs
    codigo = "".join(h for h in scripts[0].hijos if isinstance(h, str))
    assert re.search(r'addEventListener\("beforeprint".*querySelectorAll\("details"\).*\.open = true', codigo, flags=re.S)
    assert re.search(r'addEventListener\("afterprint".*\.open = false', codigo, flags=re.S)
    assert not re.search(r"https?:|fetch\(|\bimport\b|XMLHttpRequest|\.src\b", codigo)
    assert not re.search(r"details>\*\{display:block", _estilo())


def test_ejecucion_parcial_no_escribe_el_reporte(diag):
    antes = RUTA_REPORTE.stat().st_mtime_ns
    proceso = correr_script("--etapas", "etapa0")
    assert proceso.returncode == 0, proceso.stderr
    assert RUTA_REPORTE.stat().st_mtime_ns == antes
