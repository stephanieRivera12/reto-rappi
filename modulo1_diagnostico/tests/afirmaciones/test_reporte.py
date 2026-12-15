"""Afirmaciones del reporte HTML: autocontenido, KPI, gráficas y tablas contra el Excel, sin marcadores ni cifras inventadas,
resumen en la primera página y anexo plegado."""
import base64
import re
from datetime import date
from html.parser import HTMLParser

import pytest

import recalculo
from conftest import MODULO, correr_script

pytestmark = pytest.mark.e2e

RUTA_REPORTE = MODULO / "reporte.html"
RUTA_PLANTILLA = MODULO / "reporte_plantilla.html"
VACIOS = {"meta", "img", "br", "hr", "input", "link"}
NO_VISIBLES = {"head", "style", "script"}
GRAFICAS = {"svg"}                    # sus rótulos se comprueban contra el Excel, no contra los marcadores
MARCADOR_VALOR = re.compile(r"\$\{([^{}$]+)\}")
MARCADOR_BLOQUE = re.compile(r"\$[A-Za-z_]\w*")
MARCADOR_CONCLUSION = re.compile(r"\{([^{}]*)\}")
ROTULOS_CON_CIFRA = re.compile(r"\b(?:Etapa 0|Módulo 2)\b|(?m:^\s*[1-4] · )")   # nombres de sección y de módulo, no datos
CIFRA = re.compile(r"\d+(?:,\d{3})*(?:\.\d+)?")
SECCIONES = ["resumen", "e0", "p1", "lluvia", "pago", "limites", "anexo-s"]
SECCIONES_CON_GRAFICA = ["e0", "p1", "lluvia", "pago"]
FIGURAS_APOYO = ["p2_2_mecanismo", "p3_por_que_zonas", "p5_interaccion_pago_lluvia"]
MAX_PALABRAS_RESUMEN = 400
MAX_BYTES = 1_000_000                  # para que se abra en visores con límite de tamaño
MESES = ("enero", "febrero", "marzo", "abril", "mayo", "junio", "julio", "agosto", "septiembre", "octubre", "noviembre", "diciembre")


# ---------------------------------------------------------------- lectura del HTML
class _Nodo:
    def __init__(self, tag, attrs, padre):
        self.tag, self.attrs, self.padre, self.hijos = tag, dict(attrs), padre, []

    def texto(self, sin=frozenset(NO_VISIBLES)):
        return "".join(h if isinstance(h, str) else ("" if h.tag in sin else h.texto(sin)) for h in self.hijos)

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


# ---------------------------------------------------------------- autocontenido y figuras
def test_reporte_existe_y_es_autocontenido(diag):
    texto = _html()
    assert "http://" not in texto and "https://" not in texto
    enlaces = [n.attrs.get(a) for n in _dom().nodos() for a in ("src", "href") if n.attrs.get(a) is not None]
    assert enlaces and all(e.startswith(("data:image/png;base64,", "#")) for e in enlaces), enlaces
    assert not re.search(r"<link\b|<script\b[^>]*\bsrc=|@import|url\((?!#)", texto)


def test_anexo_trae_las_figuras_de_apoyo_identicas_a_los_png(diag):
    imagenes = [n for n in _dom().por_id("anexo").nodos() if n.tag == "img"]
    assert [n.attrs["alt"] for n in imagenes] == FIGURAS_APOYO
    for img in imagenes:
        datos = base64.b64decode(img.attrs["src"].removeprefix("data:image/png;base64,"))
        assert datos == (MODULO / "figuras" / f"{img.attrs['alt']}.png").read_bytes(), img.attrs["alt"]


def test_reporte_pesa_poco(diag):
    assert RUTA_REPORTE.stat().st_size <= MAX_BYTES


# ---------------------------------------------------------------- KPI, gráficas y tablas contra el Excel
def test_kpi_coinciden_con_el_excel(diag, excel):
    k = recalculo.kpis_reporte(excel)
    dom = _dom()
    tarjetas = {ident: dom.por_id(ident) for ident in ("kpi-saturadas", "kpi-pico", "kpi-mxn", "kpi-lluvia")}
    esperado = {
        "kpi-saturadas": (f"{k['zh']:,}", f"{k['pct']:.1%} del mes", f"{k['pedidos']:,} pedidos afectados"),
        "kpi-pico": (f"{k['pct_en_pico']:.0%}", f"{k['n_horas_pico']} h del día", f"{k['dias_con_saturacion']} de {k['dias']} días"),
        "kpi-mxn": (f"{k['mxn_ineficiente']:,.0f} MXN", f"{k['pct_ineficiente']:.0%} del extra", f"de {k['mxn_extra_total']:,.0f} MXN"),
        "kpi-lluvia": (f"{k['efecto_fuerte'][0]:+.2f}", "en el ratio", "frente a la misma hora en seco"),
    }
    for ident, (valor, chip, contexto) in esperado.items():
        tarjeta = tarjetas[ident]
        assert (tarjeta.uno("kpi-v"), tarjeta.uno("chip"), tarjeta.uno("muted")) == (valor, chip, contexto), ident


def _rotulos(seccion, descripcion):
    """Textos de la gráfica SVG de `seccion` cuya descripción empieza por `descripcion`."""
    grafica = next(n for n in _dom().por_id(seccion).nodos() if n.tag == "svg" and n.attrs["aria-label"].startswith(descripcion))
    return [n.texto() for n in grafica.nodos() if n.tag == "text"]


def test_grafica_de_saturacion_por_hora_y_zona_coincide_con_el_excel(diag, excel):
    esperado = recalculo.graficas_reporte(excel)
    for grupo, serie in esperado["sat_por_hora"].items():
        registrada = {int(h): v for h, v in diag.value(f"hallazgos['reporte.sat_por_hora.{grupo}']").items()}
        assert registrada == pytest.approx(serie), grupo
    por_zona = diag.value("hallazgos['reporte.sat_por_zona']")
    assert dict(por_zona) == pytest.approx(esperado["sat_por_zona"])
    valores = [v for _, v in por_zona]
    assert valores == sorted(valores, reverse=True)
    rotulos = _rotulos("p1", "Porcentaje de saturación")
    assert rotulos[-2 * len(valores):][1::2] == [f"{v:.0%}" for v in valores]


def test_grafica_de_lluvia_coincide_con_el_excel(diag, excel):
    efectos = recalculo.efecto_lluvia(excel)
    rotulos = _rotulos("lluvia", "Aumento del ratio")
    assert [r for r in rotulos if r[0] in "+-"] == [f"{efectos[t][0]:+.2f}" for t in recalculo.TRAMOS[1:]]


def test_grafica_de_zonas_trae_todas_y_destaca_las_sensibles(diag, excel):
    grafica = next(n for n in _dom().por_id("lluvia").nodos() if n.tag == "svg" and n.attrs["aria-label"].startswith("Ratio"))
    nombres = {n.texto(): n.attrs["font-weight"] for n in grafica.nodos() if n.tag == "text" and n.attrs["text-anchor"] == "end"}
    cortos = {z.replace("MTY_", "").replace("_", " ") for z in excel["RAW_DATA"].ZONE.unique()}
    assert set(nombres) == cortos
    assert {z for z, peso in nombres.items() if peso == "700"} == {z.replace("MTY_", "") for z in recalculo.zonas_sensibles(excel)}


def test_graficas_de_pago_coinciden_con_el_excel(diag, excel):
    esperado = recalculo.graficas_reporte(excel)
    miles = (recalculo.calendario_p4(excel)[0].sum() / 1000).tolist()
    assert diag.value("hallazgos['reporte.miles_ineficientes_por_hora']") == pytest.approx(miles, abs=1e-9)
    assert diag.value("hallazgos['reporte.sin_extra_por_hora']") == esperado["sin_extra_por_hora"]
    rotulos = _rotulos("pago", "Pago ineficiente")
    for texto in [f"{v:.1f}" for v in miles if v > 0] + [str(v) for v in esperado["sin_extra_por_hora"] if v > 0]:
        assert texto in rotulos, texto
    sat = esperado["sat_pico"]
    porcentajes = [r for r in _rotulos("pago", "Saturación en hora pico") if r.endswith("%")][-4:]
    assert porcentajes == [f"{sat[t][p]:.0%}" for t in ("seco", "lluvia") for p in ("normal", "extra")]
    assert diag.value("hallazgos['reporte.sat_pico_lluvia_zona_min']") == pytest.approx(esperado["zona_min_lluvia"])


def test_dispersion_del_pago_es_una_imagen_con_descripcion(diag):
    imagenes = [n for n in _dom().por_id("e0").nodos() if n.tag == "img"]
    assert len(imagenes) == 1 and imagenes[0].attrs["alt"]
    assert base64.b64decode(imagenes[0].attrs["src"].partition(",")[2]).startswith(b"\x89PNG")


def _filas(tabla):
    """Celdas de texto de cada fila con datos (sin la de encabezado)."""
    filas = [[c.texto().strip() for c in fila.hijos if isinstance(c, _Nodo) and c.tag == "td"] for fila in tabla.nodos() if fila.tag == "tr"]
    return [f for f in filas if f]


def test_tabla_de_dias_con_gasto_ineficiente_coincide_con_el_excel(diag, excel):
    mxn, _ = recalculo.calendario_p4(excel)
    esperado = []
    for fecha, por_hora in mxn[mxn.sum(axis=1) > 0].iterrows():
        dia = date.fromisoformat(str(fecha)[:10])
        esperado.append(([int(h) for h in por_hora.index[por_hora > 0]], f"{dia.day} de {MESES[dia.month - 1]}", f"{por_hora.sum():,.0f} MXN"))
    filas = _filas(next(n for n in _dom().por_id("pago").nodos() if n.tag == "table"))
    assert [([int(h) for h in re.findall(r"\d+", horas)], dia, total) for dia, horas, total in filas] == esperado


def _filas_de_tabla(dom, ident):
    tablas = [n for n in dom.por_id("definiciones").nodos() if n.tag == "table"]
    return _filas(tablas[["tabla-ratio", "tabla-lluvia"].index(ident)])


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
        assert fila[2] == f"{zh:,} ({zh / total_zh:.1%})"
        assert fila[3] == f"{ped:,} ({ped / total_ped:.1%})"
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
    texto = re.sub(r'<nav.*?</nav>|<a href="#[^"]*"><span>.*?</span>', "", texto, flags=re.S)
    texto = ROTULOS_CON_CIFRA.sub("", re.sub(r"<[^>]*>", "\n", texto))
    assert not re.findall(r".{0,20}\d.{0,20}", texto)


def test_marcadores_de_la_plantilla_existen_en_hallazgos(diag):
    claves = set(diag.value("list(hallazgos)"))
    marcadores = {m.partition(":")[0].partition("|")[0] for m in MARCADOR_VALOR.findall(_plantilla())}
    assert marcadores and marcadores <= claves, marcadores - claves


def _textos_rellenados(diag):
    """Texto rellenado de cada marcador de la plantilla y de las conclusiones, y de las filas de tablas que arma el script."""
    marcadores = set(MARCADOR_VALOR.findall(_plantilla()))
    for plantilla in diag.value("list(conclusiones.values())"):
        marcadores |= set(MARCADOR_CONCLUSION.findall(plantilla))
    return diag.value(f"[rellenar('{{' + m + '}}') for m in {sorted(marcadores)!r}] + [filas_dias_ineficiente(), filas_ic_zonas()]")


def test_cada_cifra_visible_sale_de_hallazgos(diag):
    rellenados = "\n".join(_textos_rellenados(diag))
    separado = _Arbol(_html().replace("</", "\n</")).raiz   # sin pegar cifras de elementos vecinos
    cifras = set(CIFRA.findall(ROTULOS_CON_CIFRA.sub("", separado.texto(NO_VISIBLES | GRAFICAS))))
    assert cifras
    assert sorted(c for c in cifras if c not in rellenados) == []


# ---------------------------------------------------------------- estructura, primera página e impresión
def test_secciones_en_orden_y_con_enlace(diag):
    dom = _dom()
    assert [n.attrs["id"] for n in dom.nodos() if n.tag == "section"] == SECCIONES
    identificadores = {n.attrs["id"] for n in dom.nodos() if "id" in n.attrs}
    enlaces = {n.attrs["href"].removeprefix("#") for n in dom.nodos() if n.tag == "a"}
    assert enlaces and enlaces <= identificadores


def test_cada_seccion_con_grafica_trae_conclusion_metodo_y_accion(diag):
    dom = _dom()
    for ident in SECCIONES_CON_GRAFICA:
        seccion = dom.por_id(ident)
        assert seccion.uno("concl"), ident
        assert [n for n in seccion.nodos() if n.tag in ("svg", "img")], ident
        if ident != "e0":              # la Etapa 0 es el punto de partida: no tiene método ni acción propios
            assert seccion.uno("metodo") and seccion.uno("hacer"), ident


def test_resumen_es_corto_y_va_solo_en_la_primera_pagina(diag):
    resumen = _dom().por_id("resumen")
    assert len(resumen.texto().split()) <= MAX_PALABRAS_RESUMEN
    assert len(resumen.por_clase("kpi")) == 4
    impresion = re.search(r"@media print\{(.*)\}", _estilo(), flags=re.S).group(1)
    assert re.search(r"\.side[^{]*\{display:none", impresion)
    assert re.search(r"\.pag:not\(\.ult\):not\(#e0\)\{break-after:page", impresion)


def test_anexo_va_plegado_y_no_se_imprime_cerrado(diag):
    dom = _dom()
    anexo = dom.por_id("anexo")
    assert anexo.tag == "details" and "open" not in anexo.attrs
    assert re.search(r"\.anexo:not\(\[open\]\)\{display:none", _estilo())
    assert len([n for n in dom.por_id("m2").nodos() if n.tag == "tr"]) >= 5


def test_script_propio_no_carga_nada_de_fuera(diag):
    scripts = [n for n in _dom().nodos() if n.tag == "script"]
    assert len(scripts) == 1 and "src" not in scripts[0].attrs
    codigo = "".join(h for h in scripts[0].hijos if isinstance(h, str))
    assert not re.search(r"https?:|fetch\(|\bimport\b|XMLHttpRequest|\.src\b", codigo)


def test_ejecucion_parcial_no_escribe_el_reporte(diag):
    antes = RUTA_REPORTE.stat().st_mtime_ns
    proceso = correr_script("--etapas", "etapa0")
    assert proceso.returncode == 0, proceso.stderr
    assert RUTA_REPORTE.stat().st_mtime_ns == antes
