"""Módulo 1 · Diagnóstico operacional de oferta y demanda de repartidores.

Script reproducible: responde P1–P5 y H-A con los datos de `rappi_delivery_case_data.xlsx`,
dibuja una figura por hallazgo y escribe `salidas/parametros_modulo2.json`
y `reporte.html`.

Uso:
    uv run python modulo1_diagnostico/diagnostico.py                 # análisis completo
    uv run python modulo1_diagnostico/diagnostico.py --etapas p1,p2  # base + esas etapas y sus previas (para iterar)

Cada número del texto sale de `hallazgos`; la plantilla solo lleva marcadores.
"""

# ==================== Configuración
import argparse, base64, html, io, json, os, re, sys, time
from dataclasses import asdict, is_dataclass
from datetime import date
from pathlib import Path
from string import Template

import matplotlib
matplotlib.use("Agg")
import matplotlib.pyplot as plt
import matplotlib.ticker as mticker
from matplotlib.patches import Patch, Rectangle
from matplotlib.ticker import FuncFormatter, StrMethodFormatter
import numpy as np
import pandas as pd
import statsmodels.formula.api as smf
from scipy import stats

RAIZ = Path(__file__).resolve().parents[1]
RUTA_EXCEL = Path(os.environ.get("RAPPI_EXCEL", RAIZ / "rappi_delivery_case_data.xlsx"))
DIR_MODULO = RAIZ / "modulo1_diagnostico"
DIR_FIGURAS = DIR_MODULO / "figuras"
DIR_SALIDAS = DIR_MODULO / "salidas"

CORTES_RATIO = (0.5, 0.9, 1.2, 1.8)        # categorías del ratio pedidos / repartidor
CORTE_SATURACION = 1.8
CORTE_INEFICIENTE = 1.2
CORTES_LLUVIA = (2.5, 7.6)                  # mm/h: Ligera ≤ 2.5 < Moderada ≤ 7.6 < Fuerte
TRAMOS = ("Seco", "Ligera", "Moderada", "Fuerte")
NIVELES = ("Normal", "Recargo", "Alto")
CORTES_NIVEL = (64.0, 79.5)                 # Normal ≤ 64.0 < Recargo ≤ 79.5 < Alto
HUECO_EARNINGS = (61.0, 67.0)               # no hay pagos dentro del intervalo abierto
RATIO_SALUDABLE = CORTES_RATIO[1:3]         # [0.9, 1.2]: ratio Saludable
CATEGORIAS_RATIO = ("Sobre-oferta", "Holgura", "Saludable", "Zona de riesgo", "Saturación")   # en el orden de CORTES_RATIO
N_BINS_HISTOGRAMA = 50
JITTER_HORA = 0.32                          # separación horizontal de los puntos de la dispersión
FRECUENCIA_HORA_PICO = 0.3
SEMILLA = 42
N_BOOTSTRAP = 2000
NIVEL_IC = 0.95
PORCENTAJE = 100
MIN_DIAS_IC = 5
MIN_ZONA_HORAS_GRUPO = 20
N_HORAS_PICO_ZONA = 6
N_SECUNDARIAS = 2
DIST_MAX_SECUNDARIA_KM = 20.0
RESALTE_SUBINVERSION = 30
TITULO_PAD = 22                            # separación del título de los paneles de P1 (deja sitio a sus rótulos)
BANDA_HA = 0.10                            # H-A: la zona se aparta de la ciudad si su desviación supera ±10 %
MARGEN_PICO_HA = 0.05                      # H-A: en hora pico seca todas las zonas deberían quedar a ±5 % de la ciudad
HOLGURA_EJES_HA = 1.3                      # H-A: factor multiplicativo de margen de los ejes logarítmicos
MARCAS_EJES_HA = (0.5, 0.75, 1, 1.5, 2)    # H-A: marcas de los ejes (× la ciudad)
TOL_ROTULO_HA = 0.012                      # H-A: puntos a menos de esta distancia (log10) comparten rótulo
CENTRO_ROTULO_HA = 0.01                    # H-A: un punto a menos de esta distancia (log10) del (1, 1) lleva el rótulo a su izquierda
DESPLAZ_ROTULO_HA = (10, 0)                # H-A: separación (puntos) del rótulo respecto de su punto
DESPLAZ_ROTULO_CENTRO_HA = (-10, 6)        # H-A: ídem para el punto cercano al (1, 1)
X_TEXTO_DIAGONAL_HA = 1.12                 # H-A: posición x del texto de la diagonal
ALTURA_TEXTO_DIAGONAL_HA = 1.13            # H-A: el texto de la diagonal va a esta razón y/x
LEYENDA_Y_HA = -0.1                        # H-A: posición vertical de la leyenda bajo los ejes
FORMULA_P2 = "ratio ~ C(tramo) + C(nivel) + C(HOUR) + C(ZONE) + C(dow)"   # P2: efecto de la lluvia descontando nivel de pago, hora, zona y día de la semana
K_DESFASE_MAX = 3                          # P2: se mira el exceso hasta k horas después de la lluvia
LIMITES_EXCESO_P2 = (-1.6, 4.5)            # P2: eje del exceso de ratio; lo que queda fuera se dibuja en el borde y se cuenta
LIMITES_CAMBIO_P2 = (-105.0, 105.0)        # P2: eje del cambio % de pedidos y repartidores; lo que queda fuera se dibuja en el borde
JITTER_P2 = 0.28                           # P2: separación horizontal de los puntos de la dosis-respuesta
JITTER_MEC_P2 = 0.10                       # P2: ídem en el mecanismo
JITTER_DESFASE_P2 = 0.22                   # P2: ídem en el desfase
DESPL_ROMBO_P2 = 0.3                       # P2: el rombo se desplaza a la derecha de la nube para no taparla
DESPL_NUBES_MEC_P2 = 0.18                  # P2: separación de las dos nubes del mecanismo respecto del centro del tramo
DESPL_ETIQUETA_MEC_P2 = 0.07               # P2: separación de la etiqueta de la media respecto de su rombo
PASO_EJE_DESFASE_P2 = 0.5                  # P2: el eje del desfase se redondea a múltiplos de este paso
LIMITES_X_DOSIS_P2 = (-0.6, 3.6)           # P2: eje horizontal de la dosis-respuesta (deja sitio a los rótulos del margen derecho)
DESPL_ROTULO_UMBRAL_P2 = (8, 0)            # P2: separación (puntos) del rótulo de la línea roja respecto del borde derecho
DESPL_ROTULO_CERO_P2 = (8, -4)             # P2: ídem para el rótulo de la línea de 0
MIN_FILAS_CELDA_BASE = 5                   # P3: mínimo de filas de la celda base (zona-hora en seco con pago normal) del ratio esperado
NIVEL_FUNCION_RATIO_P3 = "Normal"            # P3: la función del ratio (base por hora, pendiente, umbral) se ajusta solo con este nivel de pago, como el ratio esperado
COLUMNA_PICO_P3 = "pico_zona"              # P3: 1 si la hora es una de las horas pico de la zona (sus N_HORAS_PICO_ZONA con más pedidos en seco)
TERMINO_LLUVIA_P3 = "PRECIPITATION_MM"     # P3: coeficiente de la lluvia = pendiente fuera de hora pico
TERMINO_LLUVIA_PICO_P3 = f"PRECIPITATION_MM:{COLUMNA_PICO_P3}"   # P3: lo que la lluvia suma de más en hora pico
FORMULA_QUIEBRE_P3 = f"ratio ~ {TERMINO_LLUVIA_P3} + {TERMINO_LLUVIA_PICO_P3} + C(HOUR)"   # P3: base por hora y pendientes por mm/h en hora pico y fuera de ella
RADIO_TIERRA_KM = 6371.0                   # P3: radio medio de la Tierra para la distancia haversine entre centroides de zona
LIMITES_X_P3 = (0.8, 2.6)                  # P3: eje del ratio de la figura de sensibilidad (si un ratio cae fuera, el script se detiene)
X_TEXTO_P3 = 2.82                          # P3: posición x (datos) de la columna derecha del aumento
DESPL_COLUMNA_P3 = 0.12                    # P3: separación de la segunda columna derecha (diferencia frente al resto)
MARGENES_FIG_P3 = {"left": 0.17, "right": 0.72, "top": 0.86, "bottom": 0.14}   # P3: deja sitio a las columnas de la derecha
TITULO_PAD_P3 = 22                         # P3: separación del subtítulo de las figuras «por qué» y «pico» respecto del eje
DESPL_PUNTOS_PICO_P3 = 0.13                # P3 (pico): separación vertical de los dos puntos de una zona (fuera de pico abajo, pico arriba)
X_TEXTO_PICO_P3 = 1.03                     # P3 (pico): posición x (fracción del eje) de la columna «lluvia que satura»
MARGEN_X_PICO_P3 = 0.02                    # P3 (pico): margen del eje horizontal alrededor de los IC
YA_SATURADA_P3 = "ya satura sin lluvia"    # P3 (pico): rótulo de la zona cuya hora pico pasa el corte en seco
PERCENTILES_VARIACION_P3 = {"p80": 80, "p90": 90}   # P3: percentiles de la variación de la proyección que pasan al módulo siguiente
ANCHO_BIN_VARIACION_P3 = 5.0               # P3 (variación): ancho en puntos porcentuales de cada barra del histograma
ALTURA_IC_VARIACION_P3 = {"p80": 1.5, "p90": 1.23}   # P3 (variación): altura del IC de cada percentil, en múltiplos de la barra más alta
TECHO_Y_VARIACION_P3 = 1.75                # P3 (variación): techo del eje vertical, en múltiplos de la barra más alta
SEPARACION_TEXTO_VARIACION_P3 = 2.0        # P3 (variación): separación (puntos porcentuales) del rótulo respecto del extremo del IC
TOPE_EJES_VARIACION_P3 = 0.8               # P3 (variación): borde superior del eje (fracción de la figura): deja sitio al título y al subtítulo
MIN_DIAS_PATRON_P4 = 2                     # P4: un patrón necesita repetirse en al menos estos días para llamarse indicio
VENTANA_INERCIA_DIAS_P4 = 3                # P4: inercia = día seco con MXN ineficiente y lluvia en alguno de estos días previos
DIAS_FIJOS_P4 = (1, 15, 30)                # P4: días del mes del calendario fijo (inicio de mes y quincenas)
DOW_FIN_DE_SEMANA_P4 = (5, 6)              # P4: días de la semana (lunes = 0) que cuentan como fin de semana
K_RESPUESTA_TARDIA_P4 = 3                  # P4: horas previas (t−1 … t−k) del ratio frente al earnings en t
CORR_MIN_RESPUESTA_TARDIA_P4 = 0.3         # P4: correlación mínima del earnings con el ratio rezagado para hablar de indicio
FRACCION_DIA_ENTERO_P4 = 0.5               # P4: un día afectado es «día entero» si su MXN ineficiente cubre al menos esta fracción de las horas
HORAS_DIA_P4 = 24                          # P4: horas del día del calendario
DIAS_SEMANA_ES = ("lu", "ma", "mi", "ju", "vi", "sá", "do")
MESES_ES = ("enero", "febrero", "marzo", "abril", "mayo", "junio", "julio", "agosto", "septiembre", "octubre", "noviembre", "diciembre")
TAM_DIA_A_DIA_P4 = (14.0, 7.0)             # P4: tamaño (pulgadas) de las barras por día
PROPORCION_FRANJA_P4 = (1, 6)              # P4: altura relativa de la franja superior y de las barras
ESPACIO_FRANJA_P4 = 0.05                   # P4: separación entre la franja y las barras
ANCHO_BARRA_P4 = 0.78                      # P4: ancho de cada barra diaria
LIMITES_FRANJA_P4 = (-0.6, 1.6)            # P4: eje vertical de la franja (fila 0 = sub-inversión, fila 1 = lluvia)
RECT_LLUVIA_P4 = (0.6, 0.8, 0.8)           # P4: y inicial, alto y ancho del rectángulo del tramo de lluvia
MARGENES_DIA_A_DIA_P4 = {"left": 0.13, "right": 0.99, "top": 0.82, "bottom": 0.21}
POS_TEXTOS_DIA_P4 = (0.995, 0.935)         # P4: y del título y del subtítulo de las barras por día
TAM_CALENDARIO_P4 = (15.0, 8.0)            # P4: tamaño (pulgadas) del calendario
MARGENES_CALENDARIO_P4 = {"left": 0.06, "right": 0.99, "top": 0.84, "bottom": 0.07, "wspace": 0.08}
POS_TEXTOS_CALENDARIO_P4 = (0.995, 0.945)  # P4: y del título y del subtítulo del calendario
X_TEXTOS_P4 = 0.03                         # P4: x (fracción de la figura) del título y del subtítulo
MIN_FILAS_CELDA_P5 = 20                    # P5: una celda nivel × tramo con menos filas va con marcador vacío y sin IC
FORMULA_INTERACCION_P5 = "{y} ~ C(nivel) * C(tramo) + C(HOUR) + C(ZONE)"   # P5: efecto del nivel de pago según el tramo de lluvia, con hora y zona
FORMULA_AGRUPADA_P5 = "{y} ~ C(nivel) + C(tramo) + C(HOUR) + C(ZONE)"      # P5: mismo modelo sin interacción (efecto medio de cada nivel)
P_MINIMO_TEXTO_P5 = 0.001                  # P5: un valor p menor se escribe «p < 0.001»
DESPL_X_TRAMO_P5 = 0.07                    # P5: separación horizontal entre las líneas de los tramos para que no se tapen
TAM_P5 = (13.5, 6.6)                       # P5: tamaño (pulgadas) de la figura de interacción
MARCADOR_P5 = {"ms": 7, "mew": 1.6, "capsize": 3, "lw": 1.3}   # P5: marcador, borde, tapa y grosor de las barras de error
GROSOR_LINEA_P5 = 2                        # P5: grosor de la línea de cada tramo
MARGENES_P5 = {"left": 0.07, "right": 0.99, "top": 0.74, "bottom": 0.2, "wspace": 0.16}
POS_TEXTOS_P5 = (0.995, 0.935)             # P5: y del título y del subtítulo
X_TEXTOS_P5 = 0.03                         # P5: x (fracción de la figura) del título y del subtítulo
POS_LEYENDA_P5 = (0.5, 0.0)                # P5: posición de la leyenda bajo los ejes

# Configuración del H-A: atributos de zona (plan_analisis 1.7) y grupos de la hipótesis
# categoria = color de la figura; grupo = zonas que nombra la hipótesis; nse = el nivel socioeconómico es explícito en su descripción
ATRIBUTOS_HA = pd.DataFrame([
    ("Centro",              "dens", "Densidad alta, uso mixto",                                  "densidad alta",              None,             False),
    ("Mitras Centro",       "sin",  "Uso mixto",                                                 "",                           None,             False),
    ("Apodaca Centro",      "sin",  "Suburbano, industrial",                                     "",                           None,             False),
    ("Escobedo",            "sin",  "Suburbano, residencial",                                    "",                           None,             False),
    ("Carretera Nacional",  "elev", "Acceso por carretera, oferta de restaurantes",              "carretera",                  None,             False),
    ("MTY_Apodaca_Huinalá", "sin",  "Industrial",                                                "",                           None,             False),
    ("San Nicolás",         "sin",  "Residencial",                                               "",                           None,             False),
    ("Santa Catarina",      "elev", "Elevación (~150 m)",                                        "150 m",                      "lejana_montana", False),
    ("San Pedro",           "elev", "Nivel socioeconómico alto, elevación (~100 m)",             "100 m, NSE alto",            None,             True),
    ("Cumbres Poniente",    "elev", "Elevación (~80 m)",                                         "80 m",                       None,             False),
    ("La Fe",               "sin",  "Residencial",                                               "",                           None,             False),
    ("MTY_Guadalupe",       "sin",  "Residencial",                                               "",                           None,             False),
    ("Independencia",       "dens", "Densidad alta, nivel socioeconómico popular",               "NSE popular, densidad alta", "popular",        True),
    ("Santiago",            "elev", "Elevación (~500 m), acceso por carretera, rural",           "500 m, carretera",           "lejana_montana", False),
], columns=["zona", "categoria", "atributos", "etiqueta", "grupo", "nse"]).set_index("zona")
# lado de la razón que mueve el mecanismo esperado de cada grupo: pocos repartidores (montaña) o muchos pedidos (popular)
MECANISMO_HA = {"lejana_montana": "repartidores", "popular": "pedidos"}


# ==================== Estilo
# Estilo: paleta común de la spec (sección 6) y aspecto a juego con el reporte HTML (tipografía y colores de su CSS)
C_TRAMO = {"Seco": "#a3a3a3", "Ligera": "#9cc7f2", "Moderada": "#4a8fe0", "Fuerte": "#1b4f9c"}
C_NIVEL = {"Normal": "#8c8c8c", "Recargo": "#f47230", "Alto": "#257de0"}
C_PED, C_RT = "#00b894", "#6a4ce2"          # pedidos (verde agua) y repartidores (morado)
ROJO, ROMBO, VERDE_JUSTIFICADO, VIOLETA = "#ec4647", "#333333", "#3f9a5f", "#6a4ce2"
TINTA, TINTA2 = "#191919", "#666666"
C_ATRIBUTO = {"elev": ("#7b2d8e", "Elevación o acceso por carretera"),            # atributos de zona (H-A)
              "dens": ("#2b4a4a", "Nivel socioeconómico o densidad alta"), "sin": ("#9a9a9a", "Sin atributo destacado")}
C_BANDA_NORMAL, C_BANDA_PICO = "#dcefdf", "#fde3cf"   # rango normal y horas pico
C_FIN_DE_SEMANA, C_SIN_DATO = "#f4f4f4", "#f6f6f6"      # fondo de los fines de semana y de las celdas sin nada que reportar
C_HISTOGRAMA, C_MEDIANA_NORMAL = "#6f6f6f", "#1f6b2e"   # barras del histograma del earnings y su mediana normal
C_BANDA_HA, C_BORDE_BANDA_HA, C_DIAGONAL_HA, C_REFERENCIA_HA = "#e6e6e6", "#bdbdbd", "#555555", "#9a9a9a"   # H-A: franja ±10 %, sus bordes, diagonal y líneas del 1×
C_UNION_P3 = "#d9d9d9"                                  # P3: barra que une pedidos y repartidores de una zona
BLANCO = "#ffffff"                                      # relleno de los marcadores vacíos y bordes de separación
MAPA_INEFICIENTE, MAPA_SUBINVERSION = "Oranges", "Purples"   # P4: mapas de color del calendario
# Aspecto del reporte (CSS de reporte_plantilla.html): la pila de fuentes del sistema
# (-apple-system ≈ Helvetica Neue en matplotlib, Segoe UI, Inter, Roboto, sans-serif), su texto, texto suave, rejilla y bordes
FUENTES_SISTEMA = ["Helvetica Neue", "Segoe UI", "Inter", "Roboto", "Arial", "DejaVu Sans"]
C_TEXTO, C_TEXTO_SUAVE, C_REJILLA, C_BORDE_EJE = "#1f2340", "#71758f", "#eef0f6", "#c9cbe0"
PALETA = {*C_TRAMO.values(), *C_NIVEL.values(), C_PED, C_RT, ROJO, ROMBO, VERDE_JUSTIFICADO, VIOLETA, TINTA, TINTA2,
          *(c for c, _ in C_ATRIBUTO.values()), C_BANDA_NORMAL, C_BANDA_PICO, C_FIN_DE_SEMANA, C_SIN_DATO,
          C_HISTOGRAMA, C_MEDIANA_NORMAL, C_BANDA_HA, C_BORDE_BANDA_HA, C_DIAGONAL_HA, C_REFERENCIA_HA, C_UNION_P3, BLANCO,
          C_TEXTO, C_TEXTO_SUAVE, C_REJILLA, C_BORDE_EJE}   # los únicos colores que dibujan las figuras
MAPAS_COLOR = {MAPA_INEFICIENTE, MAPA_SUBINVERSION}
plt.rcParams.update({
    "font.family": "sans-serif", "font.sans-serif": FUENTES_SISTEMA, "text.color": C_TEXTO,
    "font.size": 10, "axes.titlesize": 12, "axes.titleweight": "bold", "axes.titlelocation": "left",
    "axes.spines.top": False, "axes.spines.right": False, "axes.edgecolor": C_BORDE_EJE,
    "axes.labelcolor": C_TEXTO_SUAVE, "xtick.color": C_BORDE_EJE, "ytick.color": C_BORDE_EJE,
    "xtick.labelcolor": C_TEXTO_SUAVE, "ytick.labelcolor": C_TEXTO_SUAVE,
    "axes.grid": True, "grid.color": C_REJILLA, "grid.linewidth": 0.8, "axes.axisbelow": True,
    "legend.frameon": False, "figure.dpi": 110, "savefig.bbox": "tight",
})

# ==================== Estado y utilidades
sys.path.insert(0, str(DIR_MODULO))
import graficas_reporte
from contrato_modulo2.construccion import construir_parametros
from contrato_modulo2.escritura import EscritorJson
from contrato_modulo2.tipos import Estimacion

hallazgos: dict[str, object] = {}
conclusiones: dict[str, str] = {}
datos_fig: dict[str, pd.DataFrame] = {}
figs: dict[str, plt.Figure] = {}

CAMPOS_ESTIMACION = ("valor", "ic", "ic_inferior", "ic_superior", "n", "dias")
SIN_IC = "sin IC"
MARCADOR = re.compile(r"\{([^{}]*)\}")


def registrar(clave, valor):
    """Guarda `valor` en `hallazgos[clave]` (sobrescribe sin error) y lo devuelve."""
    hallazgos[clave] = valor
    return valor


def _lista_en_texto(items, formato):
    textos = [format(i, formato) for i in items]
    if len(textos) <= 1:
        return "".join(textos)
    return ", ".join(textos[:-1]) + " y " + textos[-1]


def formatear(valor, formato):
    """`format` que no deja «-0.00»: un valor que redondea a cero se escribe con el signo del cero positivo."""
    texto = format(valor, formato)
    try:
        if float(texto.rstrip("% ")) == 0:
            texto = format(abs(valor), formato)
    except ValueError:
        pass
    return texto


def _valor_de_marcador(clave, campo, formato):
    if clave not in hallazgos:
        raise KeyError(clave)
    valor = hallazgos[clave]
    if isinstance(valor, Estimacion):
        campo = campo or "valor"
        if campo not in CAMPOS_ESTIMACION:
            raise ValueError(f"Campo desconocido «{campo}» en {{{clave}}}")
        if campo == "ic":
            if valor.ic_inferior is None:
                return SIN_IC
            return f"[{formatear(valor.ic_inferior, formato)}, {formatear(valor.ic_superior, formato)}]"
        extremo = getattr(valor, campo)
        return SIN_IC if extremo is None else formatear(extremo, formato)
    if campo:
        raise ValueError(f"{{{clave}}} no es una Estimacion: no admite el campo «{campo}»")
    if isinstance(valor, (tuple, list)):
        return _lista_en_texto(valor, formato)
    return formatear(valor, formato)


def rellenar(plantilla):
    """Sustituye {clave}, {clave|campo}, {clave:formato} y {clave|campo:formato} con `hallazgos`."""
    def sustituir(m):
        referencia, _, formato = m.group(1).partition(":")
        clave, _, campo = referencia.partition("|")
        return _valor_de_marcador(clave, campo, formato)
    return MARCADOR.sub(sustituir, plantilla)


def conclusion(clave, plantilla):
    """Guarda la plantilla y muestra su texto rellenado."""
    conclusiones[clave] = plantilla
    print("  " + rellenar(plantilla).replace("**", ""))


def figura(clave, datos, fig):
    """Guarda los datos y la figura, y escribe el PNG en DIR_FIGURAS."""
    datos_fig[clave] = datos
    figs[clave] = fig
    DIR_FIGURAS.mkdir(parents=True, exist_ok=True)
    fig.savefig(DIR_FIGURAS / f"{clave}.png")
    return fig


def ic_por_dia(df, col):
    """IC de la media remuestreando días completos; None con menos de MIN_DIAS_IC días."""
    por = df.dropna(subset=[col]).groupby("DATE")[col].agg(["sum", "count"])
    if len(por) < MIN_DIAS_IC:
        return None
    rng = np.random.default_rng(SEMILLA)
    idx = rng.integers(0, len(por), (N_BOOTSTRAP, len(por)))
    medias = por["sum"].to_numpy()[idx].sum(1) / por["count"].to_numpy()[idx].sum(1)
    colas = 100 * (1 - NIVEL_IC) / 2
    inferior, superior = np.percentile(medias, [colas, 100 - colas])
    return (float(inferior), float(superior))


def estimacion_media(df, col):
    """Media de `col` con IC por día, n de valores no nulos y días distintos."""
    validos = df.dropna(subset=[col])
    ic = ic_por_dia(df, col)
    return Estimacion(float(validos[col].mean()), *(ic or (None, None)),
                      n=int(len(validos)), dias=int(validos.DATE.nunique()))


def estimacion_percentil(df, col, percentil):
    """Percentil de `col` con IC remuestreando días completos (None con menos de MIN_DIAS_IC días), n y días."""
    validos = df.dropna(subset=[col])
    valor = float(np.percentile(validos[col], percentil))
    por_dia = [g.to_numpy() for _, g in validos.groupby("DATE")[col]]
    if len(por_dia) < MIN_DIAS_IC:
        return Estimacion(valor, None, None, n=int(len(validos)), dias=len(por_dia))
    rng = np.random.default_rng(SEMILLA)
    idx = rng.integers(0, len(por_dia), (N_BOOTSTRAP, len(por_dia)))
    remuestras = [np.percentile(np.concatenate([por_dia[i] for i in fila]), percentil) for fila in idx]
    colas = 100 * (1 - NIVEL_IC) / 2
    inferior, superior = np.percentile(remuestras, [colas, 100 - colas])
    return Estimacion(valor, float(inferior), float(superior), n=int(len(validos)), dias=len(por_dia))


def ols_agrupada(formula, df):
    """OLS con errores agrupados por fecha, sobre las filas sin NaN de la fórmula."""
    modelo = smf.ols(formula, data=df)
    filas = df.loc[modelo.data.row_labels]
    return smf.ols(formula, data=filas).fit(
        cov_type="cluster", cov_kwds={"groups": pd.factorize(filas.DATE)[0]})


def _identidad(v):
    return v


def estimacion_lineal(modelo, pesos, celda, transformar=_identidad):
    """Combinación lineal de coeficientes con su error; IC normal transformado."""
    w = pd.Series(0.0, index=modelo.params.index)
    for nombre, peso in pesos.items():
        if nombre in w.index:   # los niveles de referencia no están en el modelo: aportan 0
            w[nombre] = peso
    valor = float(w @ modelo.params)
    error = float(np.sqrt(w @ modelo.cov_params() @ w))
    dias, n = int(celda.DATE.nunique()), int(len(celda))
    if dias < MIN_DIAS_IC:
        return Estimacion(float(transformar(valor)), None, None, n=n, dias=dias, significativo=None)
    z = float(stats.norm.ppf(1 - (1 - NIVEL_IC) / 2))
    inferior, superior = float(transformar(valor - z * error)), float(transformar(valor + z * error))
    return Estimacion(float(transformar(valor)), inferior, superior, n=n, dias=dias,
                      significativo=not (inferior <= 0 <= superior))


def _json_seguro(x):
    if is_dataclass(x) and not isinstance(x, type):
        return _json_seguro(asdict(x))
    if isinstance(x, dict):
        return {k if isinstance(k, str) else str(k): _json_seguro(v) for k, v in x.items()}
    if isinstance(x, (tuple, list, set)):
        return [_json_seguro(v) for v in x]
    if isinstance(x, np.generic):
        x = x.item()
    if isinstance(x, float) and not np.isfinite(x):
        return None
    return x


def hallazgos_json():
    """`hallazgos` convertido a datos JSON (Estimacion → dict, numpy → Python, tuplas → listas)."""
    return _json_seguro(hallazgos)


def datos_fig_json(clave):
    """Datos de una figura como dict `orient="split"`, listo para JSON."""
    return json.loads(datos_fig[clave].to_json(orient="split", date_format="iso", double_precision=15))

def registrar_configuracion():
    """Valores de la configuración que el texto puede citar."""
    registrar("cfg.cortes_ratio", CORTES_RATIO)
    registrar("cfg.cortes_lluvia_mm_h", CORTES_LLUVIA)
    registrar("cfg.corte_saturacion", CORTE_SATURACION)
    registrar("cfg.corte_ineficiente", CORTE_INEFICIENTE)
    registrar("cfg.cortes_nivel", CORTES_NIVEL)
    registrar("cfg.hueco_earnings", HUECO_EARNINGS)
    registrar("cfg.ratio_saludable", RATIO_SALUDABLE)
    registrar("cfg.frecuencia_hora_pico", FRECUENCIA_HORA_PICO)
    registrar("cfg.semilla", SEMILLA)
    registrar("cfg.n_bootstrap", N_BOOTSTRAP)
    registrar("cfg.nivel_ic", NIVEL_IC)
    registrar("cfg.min_dias_ic", MIN_DIAS_IC)
    registrar("cfg.min_zona_horas_grupo", MIN_ZONA_HORAS_GRUPO)
    registrar("cfg.n_horas_pico_zona", N_HORAS_PICO_ZONA)
    registrar("cfg.n_secundarias", N_SECUNDARIAS)
    registrar("cfg.dist_max_secundaria_km", DIST_MAX_SECUNDARIA_KM)
    registrar("cfg.resalte_subinversion", RESALTE_SUBINVERSION)
    registrar("cfg.banda_ha", BANDA_HA)
    registrar("cfg.margen_pico_ha", MARGEN_PICO_HA)
    registrar("cfg.k_desfase_max", K_DESFASE_MAX)
    registrar("cfg.min_filas_celda_base", MIN_FILAS_CELDA_BASE)
    registrar("cfg.percentiles_variacion", tuple(PERCENTILES_VARIACION_P3.values()))
    registrar("cfg.min_dias_patron", MIN_DIAS_PATRON_P4)
    registrar("cfg.ventana_inercia_dias", VENTANA_INERCIA_DIAS_P4)
    registrar("cfg.dias_fijos", DIAS_FIJOS_P4)
    registrar("cfg.k_respuesta_tardia", K_RESPUESTA_TARDIA_P4)
    registrar("cfg.corr_min_respuesta_tardia", CORR_MIN_RESPUESTA_TARDIA_P4)
    registrar("cfg.fraccion_dia_entero", FRACCION_DIA_ENTERO_P4)
    registrar("cfg.min_filas_celda_p5", MIN_FILAS_CELDA_P5)

# ==================== Carga
def cargar():
    """Lee el Excel, añade las columnas comunes y estima horas pico y rango normal."""
    global hojas, raw, zinfo, poligonos, d
    hojas = pd.read_excel(RUTA_EXCEL, sheet_name=["RAW_DATA", "ZONE_INFO", "ZONE_POLYGONS"])
    raw, zinfo, poligonos = hojas["RAW_DATA"], hojas["ZONE_INFO"], hojas["ZONE_POLYGONS"]

    d = raw.copy()
    d["ts"] = pd.to_datetime(d.DATE) + pd.to_timedelta(d.HOUR, unit="h")
    d["ratio"] = d.ORDERS / d.CONNECTED_RT.replace(0, np.nan)
    d["tramo"] = pd.Categorical(
        pd.cut(d.PRECIPITATION_MM, [-1, 0, *CORTES_LLUVIA, np.inf], labels=list(TRAMOS)).astype(str),
        categories=TRAMOS, ordered=True)
    d["sat"] = (d.ratio > CORTE_SATURACION) | ((d.CONNECTED_RT == 0) & (d.ORDERS > 0))
    d["dow"] = pd.to_datetime(d.DATE).dt.day_of_week
    d["nivel"] = pd.Categorical(
        pd.cut(d.EARNINGS, [0, *CORTES_NIVEL, np.inf], labels=list(NIVELES)).astype(str),
        categories=NIVELES, ordered=True)
    d["pago_extra"] = d.nivel != "Normal"

    # Horas pico: las horas en que se paga extra con frecuencia
    frecuencia_extra = d.groupby("HOUR").pago_extra.mean()
    horas_pico = tuple(int(h) for h in frecuencia_extra[frecuencia_extra >= FRECUENCIA_HORA_PICO].index)
    d["pico"] = d.HOUR.isin(horas_pico)
    registrar("E0.horas_pico", horas_pico)
    registrar("E0.n_horas_pico", len(horas_pico))
    registrar("E0.max_extra_fuera_de_pico", float(frecuencia_extra[~frecuencia_extra.index.isin(horas_pico)].max()))
    registrar("E0.pago_extra_en_pico", float(d.loc[d.pico, "pago_extra"].mean()))

    # Rango normal estimado con el Excel (plan 1.4): seco, ratio Saludable y fuera de hora pico.
    # No es una constante: todo lo que lo usa toma este valor.
    normal = d[(d.tramo == "Seco") & (d.ratio >= RATIO_SALUDABLE[0]) & (d.ratio <= RATIO_SALUDABLE[1]) & ~d.pico]
    registrar("E0.rango_normal.minimo", float(normal.EARNINGS.min()))
    registrar("E0.rango_normal.mediana", float(normal.EARNINGS.median()))
    registrar("E0.rango_normal.maximo", float(normal.EARNINGS.max()))
    registrar("E0.rango_normal.n", int(len(normal)))
    d["extra"] = np.where(d.pago_extra, (d.EARNINGS - hallazgos["E0.rango_normal.maximo"]) * d.ORDERS, 0.0)

# ==================== etapa0
def etapa0():
    """Etapa 0 · calidad de los datos, lluvia, niveles de pago y figuras de la línea base."""
    # Comprobaciones de calidad: detienen el script con un mensaje que dice qué falla
    def verificar_calidad(raw, zinfo, poligonos):
        numericas = ["HOUR", "CONNECTED_RT", "ORDERS", "EARNINGS", "PRECIPITATION_MM"]
        nulos = raw.isna().sum()
        if nulos.any():
            raise ValueError(f"RAW_DATA tiene nulos: {nulos[nulos > 0].to_dict()}")
        negativos = (raw[numericas] < 0).sum()
        if negativos.any():
            raise ValueError(f"RAW_DATA tiene valores negativos: {negativos[negativos > 0].to_dict()}")

        zonas = set(raw.ZONE)
        for hoja, nombres in (("ZONE_INFO.ZONE", set(zinfo.ZONE)), ("ZONE_POLYGONS.ZONE_NAME", set(poligonos.ZONE_NAME))):
            if nombres != zonas:
                raise ValueError(f"Los nombres de zona de RAW_DATA.ZONE y {hoja} no coinciden: "
                                 f"solo en RAW_DATA {sorted(zonas - nombres)}, solo en {hoja} {sorted(nombres - zonas)}")

        dias = raw.DATE.nunique()
        esperadas = len(zonas) * 24 * dias
        repetidas = int(raw.duplicated(["ZONE", "DATE", "HOUR"]).sum())
        if repetidas or len(raw) != esperadas or not raw.HOUR.between(0, 23).all():
            raise ValueError(f"Faltan o sobran zona-horas: hay {len(raw):,} filas y se esperaban {esperadas:,} "
                             f"({len(zonas)} zonas × 24 horas × {dias} días); repetidas: {repetidas}")

        lluvia_por_ts = raw.groupby(["DATE", "HOUR"]).PRECIPITATION_MM.nunique()
        distintas = lluvia_por_ts[lluvia_por_ts > 1]
        if len(distintas):
            raise ValueError(f"La lluvia (mm/h) difiere entre zonas en {len(distintas)} fechas-horas, p. ej. {distintas.index[0]}")

        inferior, superior = HUECO_EARNINGS
        en_hueco = raw.EARNINGS.gt(inferior) & raw.EARNINGS.lt(superior)
        if en_hueco.any():
            raise ValueError(f"Hay {int(en_hueco.sum())} earnings dentro del hueco ({inferior:g}, {superior:g}): "
                             f"los niveles de pago ya no están separados")


    verificar_calidad(raw, zinfo, poligonos)
    registrar("E0.filas", len(d))
    registrar("E0.zonas", int(raw.ZONE.nunique()))
    registrar("E0.dias", int(raw.DATE.nunique()))
    registrar("E0.horas_sin_repartidores", int((raw.CONNECTED_RT == 0).sum()))
    registrar("E0.lluvia_igual_en_zonas", True)   # verificar_calidad se detuvo si no era cierto

    # Zona-horas y días por tramo de lluvia (1.3, 1.6)
    por_tramo = d.groupby("tramo", observed=True).agg(zona_horas=("ts", "size"), dias=("DATE", "nunique"))
    for tramo, fila in por_tramo.iterrows():
        registrar(f"E0.horas_por_tramo.{tramo.lower()}", int(fila.zona_horas))
        registrar(f"E0.dias_por_tramo.{tramo.lower()}", int(fila.dias))

    conclusion("E0.lluvia", (
        "**Lluvia: la muestra real son días, no zona-horas.** Como la lluvia es la misma en toda la ciudad, las zona-horas de una "
        "misma hora no son independientes. La lluvia ligera suma {E0.horas_por_tramo.ligera:,} zona-horas en "
        "{E0.dias_por_tramo.ligera} días, la moderada {E0.horas_por_tramo.moderada:,} en {E0.dias_por_tramo.moderada} días y la fuerte "
        "{E0.horas_por_tramo.fuerte:,} en solo {E0.dias_por_tramo.fuerte} días, frente a {E0.horas_por_tramo.seco:,} zona-horas secas. "
        "Por eso los intervalos de confianza de las etapas siguientes remuestrean días completos."))

    # Niveles de pago con los cortes de la configuración
    for nivel in NIVELES:
        pagos = d.loc[d.nivel == nivel, "EARNINGS"]
        clave = f"E0.nivel.{nivel.lower()}"
        registrar(f"{clave}.desde", float(pagos.min()))
        registrar(f"{clave}.hasta", float(pagos.max()))
        registrar(f"{clave}.tipico", float(pagos.median()))
        registrar(f"{clave}.n", int(len(pagos)))
    registrar("E0.n_niveles", len(NIVELES))
    registrar("E0.fraccion_normal", hallazgos["E0.nivel.normal.n"] / len(d))

    conclusion("E0.rango_normal", (
        "**Pago normal.** En horas secas, con ratio Saludable (entre {cfg.ratio_saludable:.1f}) y fuera de hora pico, el earnings va de "
        "{E0.rango_normal.minimo:.1f} a {E0.rango_normal.maximo:.1f} MXN, con mediana de {E0.rango_normal.mediana:.1f} MXN "
        "(n = {E0.rango_normal.n:,} zona-horas). Es la base única para las zonas."))
    conclusion("E0.horas_pico", (
        "**Horas pico.** Se confirma que el pago extra se concentra en solo {E0.n_horas_pico} horas del día: {E0.horas_pico:d} h, donde "
        "{E0.pago_extra_en_pico:.0%} de las zona-horas lleva pago extra; en cualquier otra hora, la fracción con pago extra nunca pasa de {E0.max_extra_fuera_de_pico:.0%}."))
    conclusion("E0.niveles", (
        "**Niveles de pago: se confirma que el earnings no es continuo.** Se paga en {E0.n_niveles} niveles separados por un hueco "
        "(no hay pagos entre {cfg.hueco_earnings:g} MXN). Normal: de {E0.nivel.normal.desde:g} a {E0.nivel.normal.hasta:g} MXN, "
        "típico {E0.nivel.normal.tipico:g}, en {E0.nivel.normal.n:,} zona-horas ({E0.fraccion_normal:.0%}). Recargo: de "
        "{E0.nivel.recargo.desde:g} a {E0.nivel.recargo.hasta:g} MXN, típico {E0.nivel.recargo.tipico:g}, en "
        "{E0.nivel.recargo.n:,} zona-horas. Alto: de {E0.nivel.alto.desde:g} a {E0.nivel.alto.hasta:g} MXN, típico "
        "{E0.nivel.alto.tipico:g}, en {E0.nivel.alto.n:,} zona-horas. Pago extra es Recargo o Alto."))

    # Figura 1 · histograma del earnings
    n_total = hallazgos["E0.filas"]
    pct_normal = hallazgos["E0.fraccion_normal"]
    conteos, bordes = np.histogram(d.EARNINGS, bins=N_BINS_HISTOGRAMA)
    datos_hist = pd.DataFrame({"borde_inferior": bordes[:-1], "borde_superior": bordes[1:], "conteo": conteos})

    fig, ax = plt.subplots(figsize=(10, 4.6))
    minimo, mediana, maximo = (hallazgos[f"E0.rango_normal.{k}"] for k in ("minimo", "mediana", "maximo"))
    ax.fill_between([minimo, maximo], 0, 1, transform=ax.get_xaxis_transform(), color=C_BANDA_NORMAL, lw=0, zorder=0,
                    label=f"Rango normal ({minimo:g}–{maximo:g} MXN)")
    ax.hist(d.EARNINGS, bins=bordes, color=C_HISTOGRAMA, zorder=2)
    ax.axvline(mediana, color=C_MEDIANA_NORMAL, lw=2, zorder=3, label=f"Mediana normal: {mediana:g} MXN")
    for nivel in ("recargo", "alto"):
        tipico = hallazgos[f"E0.nivel.{nivel}.tipico"]
        desde, hasta = hallazgos[f"E0.nivel.{nivel}.desde"], hallazgos[f"E0.nivel.{nivel}.hasta"]
        barra = conteos[min(np.searchsorted(bordes, tipico, side="right") - 1, len(conteos) - 1)]
        ax.annotate(f"{nivel.capitalize()}: {desde:g}–{hasta:g} MXN", xy=(tipico, barra), xytext=(tipico, barra + 0.25 * conteos.max()),
                    ha="center", fontsize=9.5, color=TINTA, arrowprops=dict(arrowstyle="-", color=TINTA2, lw=1))
    ax.grid(axis="x", visible=False)
    fig.suptitle(f"{pct_normal:.0%} de las zona-horas paga el earnings normal; el pago extra llega en {hallazgos['E0.n_niveles'] - 1} niveles aparte",
                 x=0.075, y=1.03, ha="left", fontweight="bold", fontsize=12)
    ax.set_title(f"Cada barra cuenta en cuántas zona-horas (una zona en una hora de un día) se pagó ese earnings · "
                 f"N = {n_total:,} zona-horas, {hallazgos['E0.dias']} días",
                 fontsize=9, fontweight="normal", color=TINTA2, loc="left")
    ax.set_xlabel("Earnings pagado por pedido (MXN)"); ax.set_ylabel("Número de zona-horas")
    ax.legend(loc="upper center", bbox_to_anchor=(0.5, -0.14), ncol=2)
    figura("e0_histograma_earnings", datos_hist, fig)

    # Figura 2 · earnings por hora del día, coloreado por nivel de pago
    rng_fig = np.random.default_rng(SEMILLA)
    jitter = rng_fig.uniform(-JITTER_HORA, JITTER_HORA, len(d))
    datos_disp = pd.DataFrame({"hora": d.HOUR.to_numpy(), "earnings": d.EARNINGS.to_numpy(), "nivel": d.nivel.astype(str).to_numpy()})
    hueco = hallazgos["cfg.hueco_earnings"]

    fig, ax = plt.subplots(figsize=(11, 5))
    ax.axhspan(minimo, maximo, color=C_BANDA_NORMAL, zorder=0, label=f"Rango normal ({minimo:g}–{maximo:g} MXN)")
    for i, hora in enumerate(hallazgos["E0.horas_pico"]):
        ax.axvspan(hora - 0.5, hora + 0.5, color=C_BANDA_PICO, zorder=0, label="Horas pico" if i == 0 else None)
    for nivel in NIVELES:
        clave = f"E0.nivel.{nivel.lower()}"
        mascara = (d.nivel == nivel).to_numpy()
        ax.scatter(d.HOUR.to_numpy()[mascara] + jitter[mascara], d.EARNINGS.to_numpy()[mascara],
                   s=5 if nivel == "Normal" else 9, color=C_NIVEL[nivel], alpha=0.25 if nivel == "Normal" else 0.6, lw=0, zorder=2,
                   label=f"{nivel} ({hallazgos[clave + '.desde']:g}–{hallazgos[clave + '.hasta']:g}) · {hallazgos[clave + '.n']:,} zona-horas")
    ax.text(23.4, np.mean(hueco), f"sin pagos entre {hueco[0]:g} y {hueco[1]:g} MXN", ha="right", va="center", fontsize=8.5, color=TINTA2)
    ax.set_xticks(range(24)); ax.set_xlim(-0.6, 23.6); ax.grid(axis="x", visible=False)
    fig.suptitle(f"El earnings se paga en {hallazgos['E0.n_niveles']} niveles separados, y el pago extra se concentra en las horas pico",
                 x=0.075, y=1.03, ha="left", fontweight="bold", fontsize=12)
    ax.set_title(f"Cada punto es una zona-hora; {hallazgos['E0.pago_extra_en_pico']:.0%} de las zona-horas en hora pico lleva pago extra · "
                 f"N = {n_total:,} zona-horas, {hallazgos['E0.dias']} días", fontsize=9, fontweight="normal", color=TINTA2, loc="left")
    ax.set_xlabel("Hora del día"); ax.set_ylabel("Earnings por pedido (MXN)")
    ax.legend(loc="upper center", bbox_to_anchor=(0.5, -0.14), ncol=3, markerscale=2.5)
    figura("e0_dispersion_earnings_hora", datos_disp, fig)

# ==================== p1
def p1():
    """P1 · horas y zonas críticas."""
    # Totales del mes y reparto de las zona-horas saturadas
    saturadas = d[d.sat]
    seca = saturadas.tramo == "Seco"
    registrar("P1.zh_saturadas", int(len(saturadas)))
    registrar("P1.pct_saturadas", len(saturadas) / len(d))
    registrar("P1.pedidos_saturados", int(saturadas.ORDERS.sum()))
    registrar("P1.saturadas_sin_pago_extra", int((~saturadas.pago_extra).sum()))
    registrar("P1.saturadas_en_pico_seco", int((seca & saturadas.pico).sum()))
    registrar("P1.saturadas_seco_fuera_de_pico", int((seca & ~saturadas.pico).sum()))
    registrar("P1.saturadas_con_lluvia", int((~seca).sum()))
    registrar("P1.pct_saturadas_en_hora_pico", float(saturadas.pico.mean()))
    registrar("P1.pct_horas_pico_del_dia", hallazgos["E0.n_horas_pico"] / 24)
    registrar("P1.dias_con_saturacion", int(saturadas.DATE.nunique()))
    registrar("P1.dias_con_saturacion_en_seco", int(saturadas.DATE[seca].nunique()))

    # Saturación en hora pico seca, con y sin pago extra (ciudad), y por zona sin pago extra; IC bootstrap por día
    d["sat_f"] = d.sat.astype(float)
    pico_seca = d[(d.tramo == "Seco") & d.pico]
    registrar("P1.pct_sat_pico_seca_con_pago_extra", estimacion_media(pico_seca[pico_seca.pago_extra], "sat_f"))
    sin_extra = pico_seca[~pico_seca.pago_extra]
    registrar("P1.pct_sat_pico_seca_sin_pago_extra", estimacion_media(sin_extra, "sat_f"))

    for zona, filas in sin_extra.groupby("ZONE"):
        registrar(f"P1.pct_sat_zona.{zona}", estimacion_media(filas, "sat_f"))
        registrar(f"P1.pedidos_saturados_zona.{zona}", int(saturadas.loc[saturadas.ZONE == zona, "ORDERS"].sum()))
    por_zona = {z: hallazgos[f"P1.pct_sat_zona.{z}"] for z in sorted(sin_extra.ZONE.unique())}
    registrar("P1.zona_max", max(por_zona, key=lambda z: por_zona[z].valor))
    registrar("P1.zona_min", min(por_zona, key=lambda z: por_zona[z].valor))
    registrar("P1.zona_max_estimacion", por_zona[hallazgos["P1.zona_max"]])
    registrar("P1.zona_min_estimacion", por_zona[hallazgos["P1.zona_min"]])

    # Lo que el texto cita de «con pago extra»: con 0 saturadas el IC por remuestreo sería un punto, así que se da el conteo
    con_extra = hallazgos["P1.pct_sat_pico_seca_con_pago_extra"]
    registrar("P1.sat_pico_seca_con_pago_extra.saturadas", int(round(con_extra.valor * con_extra.n)))
    registrar("P1.sat_pico_seca_con_pago_extra.n", con_extra.n)
    registrar("P1.sat_pico_seca_con_pago_extra.dias", con_extra.dias)
    if hallazgos["P1.sat_pico_seca_con_pago_extra.saturadas"] == 0:
        detalle_con_extra = (f"0 de {con_extra.n:,} zona-horas en {con_extra.dias} días, sin saturación observada")
    else:
        detalle_con_extra = (f"{con_extra.valor:.0%} de {con_extra.n:,} zona-horas en {con_extra.dias} días "
                             f"(IC {con_extra.ic_inferior:.0%} a {con_extra.ic_superior:.0%})")
    registrar("P1.detalle_con_pago_extra", detalle_con_extra)

    # Pares de zonas cuyos IC no se superponen (la confirmación del plan pide que existan)
    con_ic = [z for z in por_zona if por_zona[z].ic_inferior is not None]
    registrar("P1.pares_zonas_sin_solape", sum(
        por_zona[a].ic_superior < por_zona[b].ic_inferior or por_zona[b].ic_superior < por_zona[a].ic_inferior
        for i, a in enumerate(con_ic) for b in con_ic[i + 1:]))

    # Veredicto de la hipótesis: concentración en las horas pico (más que su peso en el día), repetición
    # en más días que el mínimo para tener IC, y al menos un par de zonas con IC separados
    confirma = (hallazgos["P1.pct_saturadas_en_hora_pico"] > hallazgos["P1.pct_horas_pico_del_dia"]
                and hallazgos["P1.dias_con_saturacion"] >= MIN_DIAS_IC
                and hallazgos["P1.pares_zonas_sin_solape"] > 0)
    registrar("P1.veredicto", "se confirma" if confirma else "se descarta")

    # Figura · saturación por hora (A) y por zona (B)
    GRUPOS_HORA = {"Seco, con pago extra": (d.tramo == "Seco") & d.pago_extra,
                   "Seco, sin pago extra": (d.tramo == "Seco") & ~d.pago_extra,
                   "Con lluvia (cualquier pago)": d.tramo != "Seco"}
    C_GRUPO = {"Seco, con pago extra": C_NIVEL["Recargo"], "Seco, sin pago extra": TINTA,
               "Con lluvia (cualquier pago)": C_TRAMO["Moderada"]}

    filas_a = []
    for grupo, mascara in GRUPOS_HORA.items():
        por_hora = d.sat[mascara].groupby(d.HOUR[mascara]).agg(["mean", "size"])
        for hora, fila in por_hora[por_hora["size"] >= MIN_ZONA_HORAS_GRUPO].iterrows():
            filas_a.append({"panel": "A", "grupo": grupo, "zona": None, "x": int(hora), "pct": 100 * fila["mean"],
                            "lo": np.nan, "hi": np.nan, "pedidos": np.nan})
    orden_zonas = sorted(por_zona, key=lambda z: por_zona[z].valor)
    filas_b = [{"panel": "B", "grupo": None, "zona": z, "x": y, "pct": 100 * por_zona[z].valor,
                "lo": 100 * por_zona[z].ic_inferior, "hi": 100 * por_zona[z].ic_superior,
                "pedidos": hallazgos[f"P1.pedidos_saturados_zona.{z}"]} for y, z in enumerate(orden_zonas)]
    datos_p1 = pd.DataFrame(filas_a + filas_b)

    fig, (axa, axb) = plt.subplots(1, 2, figsize=(15, 6.4), gridspec_kw={"width_ratios": [1.25, 1], "wspace": 0.42})
    for i, hora in enumerate(hallazgos["E0.horas_pico"]):
        axa.axvspan(hora - 0.5, hora + 0.5, color=C_BANDA_PICO, zorder=0, label="Horas pico" if i == 0 else None)
    horas_dia = np.arange(24)
    for grupo in GRUPOS_HORA:
        fila_g = datos_p1[(datos_p1.panel == "A") & (datos_p1.grupo == grupo)].set_index("x").pct
        axa.plot(horas_dia, fila_g.reindex(horas_dia).to_numpy(), marker="o", ms=4, lw=2, color=C_GRUPO[grupo], label=grupo, zorder=3, clip_on=False)
    axa.set_xticks(horas_dia); axa.set_xlim(-0.6, 23.6); axa.set_ylim(bottom=0); axa.grid(axis="x", visible=False)
    axa.set_xlabel("Hora del día")
    axa.set_ylabel(f"% de zona-horas en saturación (ratio > {hallazgos['cfg.corte_saturacion']:g})")
    axa.set_title(f"A · ¿En qué horas? {hallazgos['P1.pct_saturadas_en_hora_pico']:.0%} de las saturaciones cae en hora pico", fontsize=11, pad=TITULO_PAD)
    axa.legend(loc="upper center", bbox_to_anchor=(0.5, -0.14), ncol=2)

    ciudad = 100 * hallazgos["P1.pct_sat_pico_seca_sin_pago_extra"].valor
    axb.axvline(ciudad, color=TINTA2, ls="--", lw=1)
    axb.text(ciudad, 1.0, f" ciudad {ciudad:.0f} %", transform=axb.get_xaxis_transform(), fontsize=8.5, color=TINTA2, va="bottom")
    filas_zona = datos_p1[datos_p1.panel == "B"]
    for _, f in filas_zona.iterrows():
        axb.plot([f.lo, f.hi], [f.x, f.x], color=TINTA2, lw=1.4, zorder=2)
        axb.text(1.02, f.x, f"{int(f.pedidos):,}", transform=axb.get_yaxis_transform(), va="center", ha="left", fontsize=8.5, color=TINTA)
    axb.scatter(filas_zona.pct, filas_zona.x, s=45, color=TINTA, zorder=3)
    axb.text(1.02, 1.0, "pedidos en\nsaturación (mes)", transform=axb.transAxes, ha="left", va="bottom", fontsize=8, color=TINTA2)
    axb.set_yticks(filas_zona.x, filas_zona.zona); axb.set_xlim(left=0); axb.margins(y=0.05); axb.grid(axis="y", visible=False)
    axb.set_xlabel(f"% de saturación en hora pico seca sin pago extra (IC {hallazgos['cfg.nivel_ic']:.0%} por día)")
    axb.set_title(f"B · ¿En qué zonas? De {hallazgos['P1.zona_min_estimacion'].valor:.0%} a {hallazgos['P1.zona_max_estimacion'].valor:.0%} donde no llega el recargo", fontsize=11, pad=TITULO_PAD)

    fig.suptitle(f"{hallazgos['P1.zh_saturadas']:,} zona-horas saturadas ({hallazgos['P1.pct_saturadas']:.1%}) y "
                 f"{hallazgos['P1.pedidos_saturados']:,} pedidos afectados en el mes; {hallazgos['P1.saturadas_sin_pago_extra']:,} de ellas sin pago extra",
                 x=0.03, y=1.07, ha="left", fontweight="bold", fontsize=12)
    fig.text(0.03, 1.02, f"A: % de zona-horas saturadas por hora, en tres grupos; una hora con menos de {MIN_ZONA_HORAS_GRUPO} zona-horas en un grupo no se dibuja. "
             f"B: punto = % de la zona, barra = IC por día · N = {len(d):,} zona-horas, {hallazgos['E0.dias']} días",
             ha="left", fontsize=9, color=TINTA2)
    figura("p1_horas_y_zonas", datos_p1, fig)

    conclusion("P1.total", (
        "**Total del mes.** Hubo {P1.zh_saturadas:,} zona-horas saturadas ({P1.pct_saturadas:.1%} de las {E0.filas:,}) y se hicieron "
        "{P1.pedidos_saturados:,} pedidos dentro de ellas. De las saturadas, {P1.saturadas_sin_pago_extra:,} no tenían pago extra."))
    conclusion("P1.horas", (
        "**Horas: {P1.veredicto} que la saturación se concentra en las horas pico y se repite.** El {P1.pct_saturadas_en_hora_pico:.0%} "
        "de las zona-horas saturadas cae en las {E0.n_horas_pico} horas pico ({E0.horas_pico:d} h), que son solo el "
        "{P1.pct_horas_pico_del_dia:.0%} del día. Hubo saturación en {P1.dias_con_saturacion} de los {E0.dias} días, "
        "en {P1.dias_con_saturacion_en_seco} también en seco: no es cosa de unos pocos días. En seco y fuera de hora pico hubo "
        "{P1.saturadas_seco_fuera_de_pico} zona-horas saturadas, y {P1.saturadas_con_lluvia} ocurrieron con lluvia."))
    conclusion("P1.pago_extra", (
        "**El pago extra y la saturación en hora pico seca.** Con pago extra: {P1.detalle_con_pago_extra}. Sin pago extra se satura el "
        "{P1.pct_sat_pico_seca_sin_pago_extra:.0%} de las zona-horas (IC {P1.pct_sat_pico_seca_sin_pago_extra|ic:.0%}). Esto es solo el "
        "contraste observado; si el incentivo es la causa lo ponen a prueba las etapas de gasto y de pago extra."))
    conclusion("P1.zonas", (
        "**Zonas: {P1.veredicto} que hay zonas con más saturación que otras.** En hora pico seca sin pago extra la saturación va del "
        "{P1.zona_min_estimacion:.0%} en {P1.zona_min} (IC {P1.zona_min_estimacion|ic:.0%}) al {P1.zona_max_estimacion:.0%} en "
        "{P1.zona_max} (IC {P1.zona_max_estimacion|ic:.0%}). Hay {P1.pares_zonas_sin_solape} pares de zonas con intervalos que no se superponen."))

# ==================== ha
def ha():
    """H-A · ratio alto estructural por zona."""
    if set(ATRIBUTOS_HA.index) != set(raw.ZONE):
        raise ValueError(f"La tabla de atributos del H-A no coincide con las zonas de RAW_DATA: "
                         f"solo en la tabla {sorted(set(ATRIBUTOS_HA.index) - set(raw.ZONE))}, solo en RAW_DATA {sorted(set(raw.ZONE) - set(ATRIBUTOS_HA.index))}")

    # Relativos en horas secas: cada zona entre la media de las zonas en la misma fecha-hora; mediana de las horas
    seca = d[d.tramo == "Seco"]
    media_ciudad = seca.groupby("ts")[["ORDERS", "CONNECTED_RT"]].transform("mean")
    if (media_ciudad == 0).any().any():
        raise ValueError("Hay fechas-horas secas sin pedidos o sin repartidores en toda la ciudad: no se puede dividir entre su media")
    seca = seca.assign(ped_rel=seca.ORDERS / media_ciudad.ORDERS, rt_rel=seca.CONNECTED_RT / media_ciudad.CONNECTED_RT)
    relativos = seca.groupby("ZONE")[["ped_rel", "rt_rel"]].median()
    relativos["desviacion"] = relativos.ped_rel / relativos.rt_rel - 1
    zonas_ha = sorted(relativos.index)
    for zona in zonas_ha:
        registrar(f"HA.ped_rel.{zona}", float(relativos.loc[zona, "ped_rel"]))
        registrar(f"HA.rt_rel.{zona}", float(relativos.loc[zona, "rt_rel"]))
        registrar(f"HA.desviacion.{zona}", float(relativos.loc[zona, "desviacion"]))
    ranking = relativos.desviacion.sort_values(ascending=False)       # puesto 1 = ratio más alto frente a la ciudad
    for puesto, zona in enumerate(ranking.index, start=1):
        registrar(f"HA.rango.{zona}", puesto)
    registrar("HA.zona_desviacion_min", str(ranking.index[-1]))
    registrar("HA.zona_desviacion_max", str(ranking.index[0]))
    registrar("HA.desviacion_min", float(ranking.iloc[-1]))
    registrar("HA.desviacion_max", float(ranking.iloc[0]))
    fuera_banda = tuple(str(z) for z in ranking.index if abs(ranking[z]) > BANDA_HA)
    registrar("HA.zonas_fuera_banda", fuera_banda)
    registrar("HA.n_fuera_banda", len(fuera_banda))
    registrar("HA.se_sostiene", bool(len(fuera_banda) > 0))
    rho, p_rho = stats.spearmanr(relativos.ped_rel, relativos.rt_rel)
    registrar("HA.rho_ped_rt", float(rho))
    registrar("HA.p_rho_ped_rt", float(p_rho))
    registrar("HA.relacion_ped_rt", "tienen más repartidores" if rho > 0 and p_rho < 1 - NIVEL_IC else "no muestran una relación clara con sus repartidores")
    registrar("HA.n_zona_horas_secas", int(len(seca)))
    registrar("HA.dias_secos", int(seca.DATE.nunique()))
    registrar("HA.zonas_con_nse", tuple(sorted(ATRIBUTOS_HA.index[ATRIBUTOS_HA.nse])))
    if fuera_banda:
        detalle = f"{len(fuera_banda)} de las {hallazgos['E0.zonas']} zonas quedan fuera de la franja de ±{BANDA_HA:.0%}: " + _lista_en_texto(fuera_banda, "") + "."
    else:
        detalle = f"Ninguna de las {hallazgos['E0.zonas']} zonas queda fuera de la franja de ±{BANDA_HA:.0%}."
    registrar("HA.detalle_fuera_banda", detalle)

    # Comprobación en hora pico seca: Σ pedidos ÷ Σ repartidores de cada zona frente a la misma razón en toda la ciudad
    pico_seca = seca[seca.pico]
    razon_ciudad = pico_seca.ORDERS.sum() / pico_seca.CONNECTED_RT.sum()
    sumas = pico_seca.groupby("ZONE")[["ORDERS", "CONNECTED_RT"]].sum()
    desv_pico = sumas.ORDERS / sumas.CONNECTED_RT / razon_ciudad - 1
    for zona, valor in desv_pico.items():
        registrar(f"HA.desv_pico_seca.{zona}", float(valor))
    zona_pico = str(desv_pico.abs().idxmax())
    registrar("HA.zona_max_desv_pico_seca", zona_pico)
    registrar("HA.max_desv_pico_seca", float(abs(desv_pico[zona_pico])))
    registrar("HA.pico_dentro_margen", bool(hallazgos["HA.max_desv_pico_seca"] <= MARGEN_PICO_HA))
    fuera_de_pico = seca[~seca.pico]      # las horas que dominan la mediana de las 24 horas
    registrar("HA.pct_secas_fuera_pico", float(len(fuera_de_pico) / len(seca)))
    registrar("HA.mediana_pedidos_fuera_pico", float(fuera_de_pico.ORDERS.median()))
    registrar("HA.mediana_repartidores_fuera_pico", float(fuera_de_pico.CONNECTED_RT.median()))
    registrar("HA.n_zona_horas_pico_seco", int(len(pico_seca)))
    registrar("HA.texto_margen", "dentro del margen" if hallazgos["HA.pico_dentro_margen"] else "fuera del margen")
    registrar("HA.lectura_pico", (
        "Cuando más importa, las zonas se parecen entre sí: la diferencia estructural no se sostiene con fuerza en hora pico."
        if hallazgos["HA.pico_dentro_margen"] else
        "La diferencia estructural también aparece en hora pico."))

    # Veredicto de la hipótesis, calculado de los hallazgos: las zonas que nombra encabezan el ranking y mueven el lado esperado
    hipotesis = ATRIBUTOS_HA[ATRIBUTOS_HA.grupo.notna()]
    n_hip = len(hipotesis)
    primeras = set(ranking.index[:n_hip])
    partes, en_cabeza, lado_esperado = [], 0, 0
    for zona, fila in hipotesis.iterrows():
        desv, ped, rt = (hallazgos[f"HA.{k}.{zona}"] for k in ("desviacion", "ped_rel", "rt_rel"))
        lado = MECANISMO_HA[fila.grupo]
        mueve = desv > 0 and ((rt < 1) if lado == "repartidores" else (ped > 1))
        registrar(f"HA.mecanismo_coincide.{zona}", bool(mueve))
        en_cabeza += zona in primeras
        lado_esperado += mueve
        relativo = rt if lado == "repartidores" else ped
        partes.append(f"{zona} (desviación {desv:+.1%}, puesto {hallazgos[f'HA.rango.{zona}']} de {len(ranking)}, {lado} relativos {relativo:.2f}×: "
                      + ("coincide" if mueve else "no coincide") + " con el mecanismo esperado)")
    registrar("HA.zonas_hipotesis", tuple(hipotesis.index))
    registrar("HA.n_zonas_hipotesis", n_hip)
    registrar("HA.hipotesis_en_cabeza", en_cabeza)
    registrar("HA.hipotesis_lado_esperado", lado_esperado)
    confirma = en_cabeza == n_hip and lado_esperado == n_hip
    registrar("HA.veredicto", "se confirma" if confirma else "se descarta")
    registrar("HA.detalle_hipotesis", "Las zonas que nombra la hipótesis: " + "; ".join(partes) + ".")
    registrar("HA.lectura_hipotesis", (
        "Todas encabezan el ranking en seco y mueven el lado esperado."
        if confirma else
        f"Quedan entre las {n_hip} primeras del ranking {en_cabeza} de las {n_hip} y mueven el lado esperado {lado_esperado} de las {n_hip}: "
        "no todas encabezan el ranking ni mueven el lado que el mecanismo predice."))
    registrar("HA.conexion", (
        "Estas zonas parten más cerca del corte de saturación en seco, así que P3 debe comprobar si son más vulnerables a la lluvia."
        if confirma else
        "Este análisis no da base para considerar a esas zonas más cerca del corte de saturación en seco; la vulnerabilidad a la lluvia se estima en P3."))

    # Figura · pedidos relativos vs. repartidores relativos de cada zona (escala log)
    datos_ha = relativos.join(ATRIBUTOS_HA[["categoria", "atributos"]]).rename_axis("zona").reset_index()
    datos_ha["puesto"] = datos_ha.zona.map(lambda z: hallazgos[f"HA.rango.{z}"])
    lim = (float(relativos[["ped_rel", "rt_rel"]].min().min() / HOLGURA_EJES_HA), float(relativos[["ped_rel", "rt_rel"]].max().max() * HOLGURA_EJES_HA))
    xx = np.geomspace(*lim, 50)

    fig, ax = plt.subplots(figsize=(9, 8.5))
    ax.fill_between(xx, xx / (1 + BANDA_HA), xx / (1 - BANDA_HA), color=C_BANDA_HA, lw=0, zorder=0)
    for razon in (1 / (1 + BANDA_HA), 1 / (1 - BANDA_HA)):
        ax.plot(xx, xx * razon, color=C_BORDE_BANDA_HA, lw=0.8, zorder=0)
    ax.plot(xx, xx, color=C_DIAGONAL_HA, ls="--", lw=1, zorder=1)
    ax.text(X_TEXTO_DIAGONAL_HA, X_TEXTO_DIAGONAL_HA * ALTURA_TEXTO_DIAGONAL_HA, f"ratio igual a la ciudad (±{BANDA_HA:.0%})", rotation=45, rotation_mode="anchor", fontsize=8, color=C_DIAGONAL_HA)
    ax.axhline(1, color=C_REFERENCIA_HA, lw=0.8, zorder=1); ax.axvline(1, color=C_REFERENCIA_HA, lw=0.8, zorder=1)
    for zona, fila in relativos.iterrows():
        color = C_ATRIBUTO[ATRIBUTOS_HA.loc[zona, "categoria"]][0]
        ax.plot([fila.ped_rel, fila.ped_rel], [fila.rt_rel, fila.ped_rel], color=color, lw=1.4, ls=":", zorder=2)
        ax.scatter(fila.ped_rel, fila.rt_rel, s=70, color=color, edgecolor=BLANCO, lw=1.2, zorder=3)

    # rótulos: las zonas que caen casi en el mismo punto comparten uno
    usadas, grupos_rotulo = set(), []
    for zona, fila in relativos.sort_values("ped_rel").iterrows():
        if zona in usadas:
            continue
        cerca = [w for w, q in relativos.iterrows() if w not in usadas
                 and abs(np.log10(q.ped_rel / fila.ped_rel)) < TOL_ROTULO_HA and abs(np.log10(q.rt_rel / fila.rt_rel)) < TOL_ROTULO_HA]
        usadas.update(cerca)
        grupos_rotulo.append(cerca)
    for grupo in grupos_rotulo:
        x, y = relativos.loc[grupo, "ped_rel"].mean(), relativos.loc[grupo, "rt_rel"].mean()
        texto = "\n".join((f"{w} ({ATRIBUTOS_HA.loc[w, 'etiqueta']})" if ATRIBUTOS_HA.loc[w, "etiqueta"] else w)
                          + f" · ratio {hallazgos[f'HA.desviacion.{w}']:+.1%}" for w in grupo)
        en_el_centro = abs(np.log10(x)) < CENTRO_ROTULO_HA and abs(np.log10(y)) < CENTRO_ROTULO_HA
        ax.annotate(texto, (x, y), xytext=DESPLAZ_ROTULO_CENTRO_HA if en_el_centro else DESPLAZ_ROTULO_HA, textcoords="offset points",
                    ha="right" if en_el_centro else "left", va="bottom" if en_el_centro else "center", fontsize=8.5, color=TINTA)
    ax.set_xscale("log"); ax.set_yscale("log"); ax.set_xlim(lim); ax.set_ylim(lim)
    for eje in (ax.xaxis, ax.yaxis):
        eje.set_major_locator(mticker.FixedLocator(MARCAS_EJES_HA))
        eje.set_major_formatter(mticker.FixedFormatter([f"{t:g}×" for t in MARCAS_EJES_HA]))
        eje.set_minor_locator(mticker.NullLocator())
    ax.grid(False); ax.set_aspect("equal")
    fig.suptitle(f"H-A: {hallazgos['HA.veredicto']} que las zonas lejanas, de montaña o populares tienen ratios más altos en seco\n"
                 f"(su desviación frente a la ciudad va de {hallazgos['HA.desviacion_min']:+.1%} a {hallazgos['HA.desviacion_max']:+.1%})",
                 x=0.11, y=1.0, ha="left", fontweight="bold", fontsize=12)
    ax.set_title(f"Cada punto es una zona (mediana de las horas secas, misma hora del día); las zonas con más pedidos {hallazgos['HA.relacion_ped_rt']} "
                 f"(ρ de Spearman {hallazgos['HA.rho_ped_rt']:.2f}).\n"
                 "Sobre la diagonal su ratio es igual al de la ciudad; la línea punteada hasta la diagonal es su desviación; "
                 f"franja gris: ±{BANDA_HA:.0%} · N = {hallazgos['HA.n_zona_horas_secas']:,} zona-horas secas, {hallazgos['HA.dias_secos']} días",
                 fontsize=9, fontweight="normal", color=TINTA2, loc="left")
    ax.set_xlabel("Pedidos de la zona (× la ciudad, misma hora, horas secas)")
    ax.set_ylabel("Repartidores de la zona (× la ciudad)")
    ax.legend(handles=[plt.Line2D([], [], marker="o", ls="", color=c, markersize=8, label=t) for c, t in C_ATRIBUTO.values()],
              loc="upper center", bbox_to_anchor=(0.5, LEYENDA_Y_HA), ncol=3)
    figura("ha_pedidos_vs_repartidores", datos_ha, fig)

    conclusion("HA.ranking", (
        "**Ratio en seco por zona.** En horas secas y comparando la misma hora del día, la desviación del ratio de cada zona frente a la "
        "ciudad va de {HA.desviacion_min:+.1%} en {HA.zona_desviacion_min} a {HA.desviacion_max:+.1%} en {HA.zona_desviacion_max}. "
        "{HA.detalle_fuera_banda}"))
    conclusion("HA.hipotesis", (
        "**H-A: {HA.veredicto} que las zonas lejanas, de montaña o de nivel socioeconómico bajo tienen ratios más altos incluso sin lluvia.** "
        "{HA.detalle_hipotesis} {HA.lectura_hipotesis} Precauciones: son solo {E0.zonas} zonas, así que esto es coherencia entre ranking y "
        "atributos, no prueba; y el nivel socioeconómico solo es explícito para {HA.zonas_con_nse}, en el resto no se asume. {HA.conexion}"))
    conclusion("HA.pico", (
        "**Comprobación en hora pico seca.** Las medianas de todas las horas del día las dominan las horas fuera de pico ({HA.pct_secas_fuera_pico:.0%} de las "
        "zona-horas secas, con mediana de {HA.mediana_pedidos_fuera_pico:g} pedidos y {HA.mediana_repartidores_fuera_pico:g} repartidores por zona-hora), "
        "que dicen poco del ratio; por eso se comprueba además en hora pico, sumando pedidos y repartidores de las {E0.n_horas_pico} horas pico ({E0.horas_pico:d} h) sin lluvia, "
        "la zona más alejada del ratio de la ciudad es {HA.zona_max_desv_pico_seca}, a {HA.max_desv_pico_seca:.1%} de él: "
        "{HA.texto_margen} de ±{cfg.margen_pico_ha:.0%}. {HA.lectura_pico}"))


# ==================== p2
def frase_fuera_eje(n):
    """Aviso del subtítulo: los puntos fuera del eje se dibujan en el borde (vacío si no hay)."""
    return f"; {n} puntos fuera del eje se dibujan en el borde" if n else ""


def lado_se_mueve(e, signo):
    """Con IC, este no debe cruzar 0 en el sentido esperado; sin IC (pocos días) solo hay tendencia: el signo de la media."""
    if e.ic_inferior is None:
        return e.valor * signo > 0
    return e.ic_inferior > 0 if signo > 0 else e.ic_superior < 0


def p2():
    """P2 · efecto de la lluvia, mecanismo y desfase."""
    global d
    # Base en seco de cada zona-hora (mediana) y, frente a ella, exceso de ratio y cambio % de pedidos y de repartidores
    base_seca = (d[d.tramo == "Seco"].groupby(["ZONE", "HOUR"])
                 .agg(r0=("ratio", "median"), o0=("ORDERS", "median"), c0=("CONNECTED_RT", "median")))
    d = d.drop(columns=[c for c in ("r0", "o0", "c0", "exceso", "dped", "drt") if c in d.columns]).join(base_seca, on=["ZONE", "HOUR"])
    d["exceso"] = d.ratio - d.r0
    d["dped"] = (d.ORDERS / d.o0.where(d.o0 > 0) - 1) * 100         # base 0 → NaN, nunca infinito
    d["drt"] = (d.CONNECTED_RT / d.c0.where(d.c0 > 0) - 1) * 100

    # Saturación (1.8) traducida al eje del exceso para una hora pico típica con lluvia: la base sale de los datos
    registrar("P2.base_pico_lluvia", float(d.loc[(d.tramo != "Seco") & d.pico, "r0"].median()))
    registrar("P2.umbral_exceso", CORTE_SATURACION - hallazgos["P2.base_pico_lluvia"])

    # Por tramo: muestra del exceso, mediana y % de zona-horas saturadas (con el ratio real)
    for tramo in TRAMOS:
        t = tramo.lower()
        celda = d[d.tramo == tramo]
        validos = celda.dropna(subset=["exceso"])
        registrar(f"P2.n_exceso.{t}", int(len(validos)))
        registrar(f"P2.dias_exceso.{t}", int(validos.DATE.nunique()))
        registrar(f"P2.mediana_exceso.{t}", float(validos.exceso.median()))
        registrar(f"P2.pct_saturadas.{t}", float(celda.sat.mean()))

    # Spearman entre el ratio y los mm/h: dato inicial, no conclusión
    con_ratio = d.dropna(subset=["ratio"])
    rho_p2, p_rho_p2 = stats.spearmanr(con_ratio.ratio, con_ratio.PRECIPITATION_MM)
    registrar("P2.spearman.rho", float(rho_p2))
    registrar("P2.spearman.p", float(p_rho_p2))
    registrar("P2.spearman.n", int(len(con_ratio)))

    # Regresión: coeficiente de cada tramo frente a Seco, errores agrupados por fecha; días = días distintos del tramo
    modelo_p2 = ols_agrupada(FORMULA_P2, d)
    filas_p2 = d.loc[modelo_p2.model.data.row_labels]
    for tramo in TRAMOS[1:]:
        efecto = estimacion_lineal(modelo_p2, {f"C(tramo)[T.{tramo}]": 1.0}, filas_p2[filas_p2.tramo == tramo])
        registrar(f"P2.efecto_lluvia.{tramo.lower()}", efecto)
        registrar(f"P2.concluyente.{tramo.lower()}", efecto.significativo is True)      # IC que no cruza 0

    efectos_p2 = [hallazgos[f"P2.efecto_lluvia.{t.lower()}"] for t in TRAMOS[1:]]
    registrar("P2.dosis_escalonada", all(a.valor < b.valor for a, b in zip(efectos_p2, efectos_p2[1:])))
    registrar("P2.resiste_controles", all(e.ic_inferior is not None and e.ic_inferior > 0 for e in efectos_p2))
    registrar("P2.veredicto", "se confirma" if hallazgos["P2.dosis_escalonada"] and hallazgos["P2.resiste_controles"] else "se descarta")

    # Mecanismo: cambio % de pedidos y de repartidores frente a la misma zona-hora en seco, solo horas con lluvia y pago normal
    mecanismo = d[(d.tramo != "Seco") & (d.nivel == "Normal")]
    for tramo in TRAMOS[1:]:
        celda = mecanismo[mecanismo.tramo == tramo]
        registrar(f"P2.cambio_pedidos_pct.{tramo.lower()}", estimacion_media(celda, "dped"))
        registrar(f"P2.cambio_repartidores_pct.{tramo.lower()}", estimacion_media(celda, "drt"))
    cambios_ped = [hallazgos[f"P2.cambio_pedidos_pct.{t.lower()}"] for t in TRAMOS[1:]]
    cambios_rt = [hallazgos[f"P2.cambio_repartidores_pct.{t.lower()}"] for t in TRAMOS[1:]]
    registrar("P2.pedidos_suben", all(lado_se_mueve(e, 1) for e in cambios_ped))
    registrar("P2.repartidores_bajan", all(lado_se_mueve(e, -1) for e in cambios_rt))
    registrar("P2.mecanismo_ambos_lados", hallazgos["P2.pedidos_suben"] and hallazgos["P2.repartidores_bajan"])
    sin_ic = [t for t, a, b in zip(TRAMOS[1:], cambios_ped, cambios_rt) if a.ic_inferior is None or b.ic_inferior is None]
    registrar("P2.tramos_mecanismo_sin_ic", tuple(t.lower() for t in sin_ic))
    registrar("P2.tramos_mecanismo_con_ic", tuple(t.lower() for t in TRAMOS[1:] if t not in sin_ic))

    # Desfase: exceso en t+1…t+k tras una hora con lluvia, solo en horas que ya están secas (todas las horas t+1…t+k secas)
    # Las horas se buscan por zona y momento: cruza la medianoche pero no salta de zona; las horas que faltan en el dato no cuentan
    desf = d.sort_values(["ZONE", "ts"]).copy()
    desf["llueve"] = (desf.tramo != "Seco").astype(float)
    por_zona_p2 = desf.groupby("ZONE")
    previa, previa_ts = {}, {}
    for k in range(1, K_DESFASE_MAX + 1):
        previa[k] = por_zona_p2.llueve.shift(k)
        previa_ts[k] = por_zona_p2.ts.shift(k)
    existe = {k: previa_ts[k] == desf.ts - pd.Timedelta(hours=k) for k in previa}
    seca_p2 = desf.llueve == 0

    mascara_desfase = {0: ~seca_p2}
    for k in range(1, K_DESFASE_MAX + 1):
        m = seca_p2 & (previa[k] == 1) & existe[k]
        for j in range(1, k):
            m &= (previa[j] == 0) & existe[j]
        mascara_desfase[k] = m
    control = seca_p2.copy()                 # horas secas cuyas k horas previas existen y son secas
    for k in range(1, K_DESFASE_MAX + 1):
        control &= (previa[k] == 0) & existe[k]

    for k, m in mascara_desfase.items():
        registrar(f"P2.desfase.exceso.{k}", estimacion_media(desf[m], "exceso"))
    registrar("P2.desfase.control", estimacion_media(desf[control], "exceso"))
    con_efecto = [k for k in range(1, K_DESFASE_MAX + 1)
                  if hallazgos[f"P2.desfase.exceso.{k}"].ic_inferior is not None and hallazgos[f"P2.desfase.exceso.{k}"].ic_inferior > 0]
    registrar("P2.desfase_recomendado_h", max(con_efecto, default=0))      # mayor k cuyo IC inferior queda sobre 0; 0 si ninguno

    # Lecturas de los hallazgos (los números los pone `rellenar` en cada conclusión)
    n_tramos_p2 = len(TRAMOS) - 1
    n_concluyentes = sum(hallazgos[f"P2.concluyente.{t.lower()}"] for t in TRAMOS[1:])
    partes = ["el efecto sube escalonado de un tramo al siguiente" if hallazgos["P2.dosis_escalonada"]
              else "el efecto no sube de forma escalonada entre los tramos"]
    partes.append(f"su IC queda por encima de 0 en los {n_tramos_p2} tramos, así que resiste descontar hora, zona, día de la semana y nivel de pago"
                  if hallazgos["P2.resiste_controles"] else
                  f"su IC queda por encima de 0 solo en {sum(e.ic_inferior is not None and e.ic_inferior > 0 for e in efectos_p2)} de los {n_tramos_p2} tramos")
    registrar("P2.lectura_dosis", "Dosis-respuesta y controles: " + "; ".join(partes) + ".")
    if hallazgos["P2.mecanismo_ambos_lados"]:
        con_ic_txt = (f"con IC en {_lista_en_texto(hallazgos['P2.tramos_mecanismo_con_ic'], '')}"
                      if hallazgos["P2.tramos_mecanismo_con_ic"] else "sin IC en ningún tramo")
        sin_ic_txt = (f"; en {_lista_en_texto(hallazgos['P2.tramos_mecanismo_sin_ic'], '')} solo hay tendencia (el signo de la media, sin IC)"
                      if hallazgos["P2.tramos_mecanismo_sin_ic"] else "")
        lectura_mec = (f"La lluvia mueve los dos lados a la vez: los pedidos suben y los repartidores bajan en todos los tramos ({con_ic_txt}{sin_ic_txt}).")
    elif hallazgos["P2.pedidos_suben"] or hallazgos["P2.repartidores_bajan"]:
        lado_mueve = "los pedidos" if hallazgos["P2.pedidos_suben"] else "los repartidores"
        lectura_mec = (f"Solo se mueve un lado ({lado_mueve}): no descarta la hipótesis, pero cambia el mecanismo y, con él, la acción.")
    else:
        lectura_mec = "Ninguno de los dos lados se mueve en el sentido esperado en todos los tramos."
    registrar("P2.lectura_mecanismo", lectura_mec)
    registrar("P2.frase_escalera", ", en escalera" if hallazgos["P2.dosis_escalonada"] else ", pero sin subir de forma escalonada entre tramos")
    if not hallazgos["P2.pedidos_suben"] and not hallazgos["P2.repartidores_bajan"]:
        frase_lados = "Ni los pedidos suben ni los repartidores bajan en todos los tramos"
    else:
        frase_lados = ("Pedidos suben y repartidores bajan" if hallazgos["P2.mecanismo_ambos_lados"] else
                       "Solo se mueve un lado (" + ("los pedidos suben" if hallazgos["P2.pedidos_suben"] else "los repartidores bajan") + ")")
    if not hallazgos["P2.tramos_mecanismo_sin_ic"]:
        frase_ic = "con IC en todos los tramos"
    elif hallazgos["P2.tramos_mecanismo_con_ic"]:
        frase_ic = "con IC solo en " + _lista_en_texto(hallazgos["P2.tramos_mecanismo_con_ic"], "")
    else:
        frase_ic = "sin IC en ningún tramo"
    registrar("P2.frase_mecanismo", f"{frase_lados}; {frase_ic}.")
    registrar("P2.detalle_sin_ic", (
        "los tramos " + _lista_en_texto(hallazgos["P2.tramos_mecanismo_sin_ic"], "") + " no llegan a ese mínimo en alguno de los dos lados y se leen como tendencia, sin IC"
        if hallazgos["P2.tramos_mecanismo_sin_ic"] else "todos los tramos tienen IC"))
    k_rec = hallazgos["P2.desfase_recomendado_h"]
    registrar("P2.lectura_desfase", (
        "No hay evidencia de que el efecto dure después de la lluvia: el exceso de las horas siguientes no se separa de cero por arriba."
        if k_rec == 0 else
        f"El exceso sigue por encima de 0 hasta {k_rec} h después de parar la lluvia."))
    registrar("P2.detalle_veredicto", (
        f"{hallazgos['P2.lectura_dosis']} El veredicto cubre la dosis-respuesta y los controles; el mecanismo se informa aparte, con su salvedad de IC: "
        f"{hallazgos['P2.lectura_mecanismo']}"))

    # Figura 1 · dosis-respuesta: exceso por zona-hora, caja con mediana y cuartiles, rombo = efecto de la regresión
    lim_y = LIMITES_EXCESO_P2
    fuera = d.exceso.dropna()
    registrar("P2.puntos_fuera_eje", int(((fuera < lim_y[0]) | (fuera > lim_y[1])).sum()))
    datos_dosis = d[["ZONE", "DATE", "HOUR", "tramo", "exceso"]].copy()
    datos_dosis["tramo"] = datos_dosis.tramo.astype(str)
    datos_dosis["exceso_dibujado"] = datos_dosis.exceso.clip(*lim_y)
    mm_tramo = {"Seco": "0", "Ligera": f"≤ {CORTES_LLUVIA[0]:g}", "Moderada": f"{CORTES_LLUVIA[0]:g}–{CORTES_LLUVIA[1]:g}", "Fuerte": f"> {CORTES_LLUVIA[1]:g}"}
    rng_p2 = np.random.default_rng(SEMILLA)

    fig, ax = plt.subplots(figsize=(10.5, 6.6))
    etiquetas = []
    ax.axhline(0, color=TINTA2, lw=0.8)
    umbral_exc, base_pico = hallazgos["P2.umbral_exceso"], hallazgos["P2.base_pico_lluvia"]
    ax.axhspan(umbral_exc, lim_y[1], color=ROJO, alpha=0.06, zorder=0)
    ax.axhline(umbral_exc, color=ROJO, lw=1.2)
    margen_derecho = ("axes fraction", "data")      # x en fracción del eje, y en datos: los rótulos quedan fuera del eje, a la altura de su línea
    ax.annotate(f"≈ ratio {CORTE_SATURACION:g}\n(saturación en una\nhora pico típica:\nbase en seco {base_pico:.2f}\n{formatear(umbral_exc, '+.2f')} de exceso)",
                xy=(1.0, umbral_exc), xycoords=margen_derecho, xytext=DESPL_ROTULO_UMBRAL_P2, textcoords="offset points",
                color=ROJO, fontsize=8.5, ha="left", va="center", linespacing=1.3, annotation_clip=False)
    ax.annotate("0 = igual\nque en seco", xy=(1.0, 0), xycoords=margen_derecho, xytext=DESPL_ROTULO_CERO_P2, textcoords="offset points",
                color=TINTA2, fontsize=8.5, ha="left", va="top", linespacing=1.3, annotation_clip=False)
    for i, tramo in enumerate(TRAMOS):
        t = tramo.lower()
        x = d.loc[d.tramo == tramo, "exceso"].dropna()
        ax.scatter(i + rng_p2.uniform(-JITTER_P2, JITTER_P2, len(x)), x.clip(*lim_y), s=4 if tramo == "Seco" else 9,
                   color=C_TRAMO[tramo], alpha=0.2 if tramo == "Seco" else 0.6, lw=0, zorder=2, clip_on=False)
        ax.boxplot(x, positions=[i], widths=0.45, showfliers=False, medianprops=dict(color=TINTA, lw=1.5), boxprops=dict(color=TINTA2),
                   whiskerprops=dict(color=TINTA2), capprops=dict(color=TINTA2), zorder=3)
        if tramo == "Seco":
            ax.plot(i, 0, "D", color=ROMBO, ms=6, zorder=4)
            efecto_txt = "referencia (efecto 0)\n "
        else:
            e = hallazgos[f"P2.efecto_lluvia.{t}"]
            if e.ic_inferior is None:
                ax.plot(i + DESPL_ROMBO_P2, e.valor, "D", color=ROMBO, mfc=BLANCO, ms=6, zorder=4)
                efecto_txt = f"efecto {formatear(e.valor, '+.2f')}\n(menos de {MIN_DIAS_IC} días, sin IC)"
            else:
                ax.errorbar(i + DESPL_ROMBO_P2, e.valor, yerr=[[e.valor - e.ic_inferior], [e.ic_superior - e.valor]], fmt="D",
                            color=ROMBO, ms=6, capsize=4, zorder=4)
                efecto_txt = (f"efecto {formatear(e.valor, '+.2f')} [{formatear(e.ic_inferior, '+.2f')}, {formatear(e.ic_superior, '+.2f')}]\n"
                              f"{'concluyente' if hallazgos[f'P2.concluyente.{t}'] else 'no concluyente'}")
        etiquetas.append(f"{tramo}\n{mm_tramo[tramo]} mm/h · N={hallazgos[f'P2.n_exceso.{t}']:,} · {hallazgos[f'P2.dias_exceso.{t}']} días\n"
                         f"mediana del exceso {formatear(hallazgos[f'P2.mediana_exceso.{t}'], '+.2f')}\n"
                         f"{hallazgos[f'P2.pct_saturadas.{t}']:.0%} saturadas (ratio real)\n{efecto_txt}")
    ax.set_xticks(range(len(TRAMOS)), etiquetas, fontsize=8.5, linespacing=1.5)
    ax.set_ylim(*lim_y); ax.set_xlim(*LIMITES_X_DOSIS_P2); ax.grid(axis="x", visible=False)
    ax.set_ylabel("Cuánto sube el ratio (pedidos / repartidor)\nfrente a la misma zona-hora en seco (0 = sin cambio)")
    concluyentes = [t for t in TRAMOS[1:] if hallazgos[f"P2.concluyente.{t.lower()}"]]
    ef_lig, ef_fue = hallazgos["P2.efecto_lluvia.ligera"].valor, hallazgos["P2.efecto_lluvia.fuerte"].valor
    fig.suptitle(f"P2: {hallazgos['P2.veredicto']} que la lluvia sube el ratio frente a la misma zona-hora en seco "
                 f"({formatear(ef_lig, '+.2f')} con lluvia ligera, {formatear(ef_fue, '+.2f')} con fuerte)", x=0.07, y=0.99, ha="left", fontweight="bold", fontsize=12)
    fuera_txt = frase_fuera_eje(hallazgos["P2.puntos_fuera_eje"])
    ax.set_title(f"Cada punto es una zona-hora; caja = mediana y cuartiles; rombo = efecto de la regresión con IC por fecha{fuera_txt}. "
                 f"Efecto concluyente en: {', '.join(t.lower() for t in concluyentes) if concluyentes else 'ninguno'}. "
                 "El % de saturadas usa el ratio real de cada zona-hora",
                 fontsize=9, fontweight="normal", color=TINTA2, loc="left")
    ax.legend(handles=[plt.Line2D([], [], marker="D", ls="", color=ROMBO, ms=6,
                                  label=f"Efecto de la lluvia descontando hora, zona, día y nivel de pago (IC {NIVEL_IC:.0%} por fecha)")],
              loc="upper center", bbox_to_anchor=(0.5, -0.32), ncol=1)
    figura("p2_1_dosis_respuesta", datos_dosis, fig)

    # Figura 2 · mecanismo: cambio % de pedidos y de repartidores por tramo, solo con pago normal
    lim_c = LIMITES_CAMBIO_P2
    filas_mec = []
    fig, ax = plt.subplots(figsize=(10.5, 5.8))
    ax.axhline(0, color=TINTA2, lw=0.8)
    etq = []
    fuera_mec = 0
    for i, tramo in enumerate(TRAMOS[1:]):
        t = tramo.lower()
        celda = mecanismo[mecanismo.tramo == tramo]
        partes_etq = []
        for col, clave, color, desp, nombre in (("dped", "cambio_pedidos_pct", C_PED, -DESPL_NUBES_MEC_P2, "pedidos"),
                                               ("drt", "cambio_repartidores_pct", C_RT, DESPL_NUBES_MEC_P2, "repartidores")):
            s = celda[col].dropna()
            fuera_mec += int(((s < lim_c[0]) | (s > lim_c[1])).sum())
            filas_mec.append(pd.DataFrame({"ZONE": celda.loc[s.index, "ZONE"], "DATE": celda.loc[s.index, "DATE"], "HOUR": celda.loc[s.index, "HOUR"],
                                           "tramo": tramo, "lado": nombre, "cambio_pct": s, "cambio_pct_dibujado": s.clip(*lim_c)}))
            ax.scatter(i + desp + rng_p2.uniform(-JITTER_MEC_P2, JITTER_MEC_P2, len(s)), s.clip(*lim_c), s=8, color=color, alpha=0.3, lw=0, zorder=2, clip_on=False)
            e = hallazgos[f"P2.{clave}.{t}"]
            if e.ic_inferior is None:
                ax.plot(i + desp, e.valor, "D", color=color, mfc=BLANCO, mec=color, mew=2, ms=9, zorder=4)
            else:
                ax.errorbar(i + desp, e.valor, yerr=[[e.valor - e.ic_inferior], [e.ic_superior - e.valor]], fmt="D", color=color, mec=BLANCO,
                            ms=9, capsize=4, lw=2, zorder=4)
            ax.text(i + desp + DESPL_ETIQUETA_MEC_P2, e.valor, f"{formatear(e.valor, '+.0f')} %", va="center", fontsize=9, color=color, fontweight="bold", zorder=5)
            partes_etq.append(f"{nombre} N={e.n:,} · {e.dias} días")
        etq.append(f"{tramo}\n" + "\n".join(partes_etq))
    registrar("P2.puntos_fuera_eje_mecanismo", fuera_mec)
    datos_mec = pd.concat(filas_mec, ignore_index=True)
    ax.set_xticks(range(len(TRAMOS) - 1), etq); ax.set_ylim(*lim_c); ax.grid(axis="x", visible=False)
    ax.set_ylabel("Cambio % frente a la misma zona-hora en seco")
    ped_f, rt_f = hallazgos["P2.cambio_pedidos_pct.fuerte"].valor, hallazgos["P2.cambio_repartidores_pct.fuerte"].valor
    verbo_ped = "los pedidos suben" if hallazgos["P2.pedidos_suben"] else "los pedidos no suben"
    verbo_rt = "los repartidores bajan" if hallazgos["P2.repartidores_bajan"] else "los repartidores no bajan"
    calidad_fuerte = "tendencia sin IC" if "fuerte" in hallazgos["P2.tramos_mecanismo_sin_ic"] else "con IC"
    fig.suptitle(f"P2: con lluvia {verbo_ped} y {verbo_rt} ({formatear(ped_f, '+.0f')} % y {formatear(rt_f, '+.0f')} % con lluvia fuerte, {calidad_fuerte})",
                 x=0.07, y=0.99, ha="left", fontweight="bold", fontsize=12)
    con_ic_fig = _lista_en_texto(hallazgos["P2.tramos_mecanismo_con_ic"], "") or "ningún tramo"
    ax.set_title(f"Solo horas con pago normal: con pago extra, el lado de los repartidores lo mueve el pago y no la lluvia.\n"
                 f"Puntos = zona-horas; rombo = media con IC remuestreando días; rombo vacío = menos de {MIN_DIAS_IC} días, tendencia sin IC. "
                 f"Con IC en: {con_ic_fig}{frase_fuera_eje(fuera_mec)}",
                 fontsize=9, fontweight="normal", color=TINTA2, loc="left")
    ax.legend(handles=[plt.Line2D([], [], marker="D", ls="", color=C_PED, ms=8, label="Pedidos"),
                       plt.Line2D([], [], marker="D", ls="", color=C_RT, ms=8, label="Repartidores conectados")],
              loc="upper center", bbox_to_anchor=(0.5, -0.17), ncol=2)
    figura("p2_2_mecanismo", datos_mec, fig)

    # Figura 3 · desfase: exceso en la hora con lluvia y 1…k h después, con la media unida por una línea y el control
    puntos_k = {k: desf.loc[m, "exceso"].dropna() for k, m in mascara_desfase.items()}
    datos_desfase = pd.concat([pd.DataFrame({"k": k, "ZONE": desf.loc[s.index, "ZONE"], "ts": desf.loc[s.index, "ts"], "exceso": s})
                               for k, s in puntos_k.items()], ignore_index=True)
    paso = PASO_EJE_DESFASE_P2
    techo = np.ceil(max(s.max() for s in puntos_k.values()) / paso) * paso + paso
    suelo = np.floor(min(s.min() for s in puntos_k.values()) / paso) * paso - paso
    fig, ax = plt.subplots(figsize=(9, 5.2))
    medias = []
    for k, s in puntos_k.items():
        e = hallazgos[f"P2.desfase.exceso.{k}"]
        color = C_TRAMO["Moderada"] if k == 0 else C_TRAMO["Seco"]
        ax.scatter(k + rng_p2.uniform(-JITTER_DESFASE_P2, JITTER_DESFASE_P2, len(s)), s, s=8, color=color, alpha=0.4, lw=0)
        if e.ic_inferior is None:
            ax.plot(k + DESPL_ROMBO_P2, e.valor, "D", color=ROMBO, mfc=BLANCO, ms=6, zorder=4)
        else:
            ax.errorbar(k + DESPL_ROMBO_P2, e.valor, yerr=[[e.valor - e.ic_inferior], [e.ic_superior - e.valor]], fmt="D", color=ROMBO, ms=6, capsize=4, zorder=4)
        ax.text(k, techo - 0.05, f"media {formatear(e.valor, '+.2f')}\nN={e.n:,}", ha="center", va="top", fontsize=8, color=TINTA)
        medias.append(e.valor)
    ax.plot(np.arange(len(medias)) + DESPL_ROMBO_P2, medias, color=ROMBO, lw=1.5, zorder=3)
    ctrl = hallazgos["P2.desfase.control"]
    ax.axhline(ctrl.valor, color=TINTA2, ls="--", lw=1, label=f"Control: horas secas sin lluvia previa ({formatear(ctrl.valor, '+.2f')}, N={ctrl.n:,})")
    ax.set_xticks(range(K_DESFASE_MAX + 1), ["Hora con lluvia\n(cualquier tramo)", *(f"{k} h después" for k in range(1, K_DESFASE_MAX + 1))])
    ax.set_ylim(suelo, techo); ax.grid(axis="x", visible=False)
    ax.set_ylabel("Exceso de ratio (pedidos / repartidor)\nvs. su base en seco")
    e0, e1 = hallazgos["P2.desfase.exceso.0"], hallazgos["P2.desfase.exceso.1"]
    if k_rec == 0:
        titulo_desfase = f"P2: el efecto termina cuando para la lluvia (exceso {formatear(e0.valor, '+.2f')} con lluvia y {formatear(e1.valor, '+.2f')} una hora después)"
    else:
        titulo_desfase = f"P2: el exceso sigue por encima de 0 hasta {k_rec} h después de la lluvia ({formatear(e0.valor, '+.2f')} con lluvia, {formatear(e1.valor, '+.2f')} una hora después)"
    fig.suptitle(titulo_desfase, x=0.07, y=0.99, ha="left", fontweight="bold", fontsize=12)
    ax.set_title(f"Cada punto es una zona-hora; rombo = media con IC por día, unidas por una línea; {e0.dias} días con lluvia · "
                 f"solo horas que ya están secas, tras una hora de lluvia", fontsize=9, fontweight="normal", color=TINTA2, loc="left")
    ax.legend(loc="upper center", bbox_to_anchor=(0.5, -0.14), ncol=1)
    figura("p2_4_desfase", datos_desfase, fig)

    conclusion("P2.dosis", (
        "**Dosis-respuesta y controles.** Frente a la misma zona-hora en seco, el ratio sube {P2.efecto_lluvia.ligera:+.2f} con lluvia ligera "
        "(IC {P2.efecto_lluvia.ligera|ic:+.2f}), {P2.efecto_lluvia.moderada:+.2f} con moderada (IC {P2.efecto_lluvia.moderada|ic:+.2f}) y "
        "{P2.efecto_lluvia.fuerte:+.2f} con fuerte (IC {P2.efecto_lluvia.fuerte|ic:+.2f}), descontando nivel de pago, hora, zona y día de la semana, "
        "con errores agrupados por fecha. {P2.lectura_dosis} La mediana del exceso con lluvia fuerte es {P2.mediana_exceso.fuerte:+.2f} y el "
        "{P2.pct_saturadas.fuerte:.0%} de sus zona-horas está saturado (con lluvia ligera, {P2.pct_saturadas.ligera:.0%}; en seco, "
        "{P2.pct_saturadas.seco:.0%}). En una hora pico típica con lluvia la base en seco ya es {P2.base_pico_lluvia:.2f}, así que la saturación "
        "({cfg.corte_saturacion:g}) llega con un exceso de {P2.umbral_exceso:+.2f}. Precaución: la lluvia es la misma en toda la ciudad, así que la "
        "muestra real son días: {E0.dias_por_tramo.ligera} con lluvia ligera, {E0.dias_por_tramo.moderada} con moderada y solo "
        "{E0.dias_por_tramo.fuerte} con fuerte."))
    conclusion("P2.mecanismo", (
        "**Mecanismo (solo horas con pago normal).** {P2.lectura_mecanismo} Frente a la misma zona-hora en seco, con lluvia ligera los pedidos cambian "
        "{P2.cambio_pedidos_pct.ligera:+.0f} % y los repartidores {P2.cambio_repartidores_pct.ligera:+.0f} %; con moderada, "
        "{P2.cambio_pedidos_pct.moderada:+.0f} % y {P2.cambio_repartidores_pct.moderada:+.0f} %; con fuerte, {P2.cambio_pedidos_pct.fuerte:+.0f} % y "
        "{P2.cambio_repartidores_pct.fuerte:+.0f} %. Con menos de {cfg.min_dias_ic} días no se calcula IC: {P2.detalle_sin_ic}."))
    conclusion("P2.desfase", (
        "**Desfase.** En la hora con lluvia el exceso medio es {P2.desfase.exceso.0:+.2f} (IC {P2.desfase.exceso.0|ic:+.2f}). Una hora después de "
        "parar, {P2.desfase.exceso.1:+.2f} (IC {P2.desfase.exceso.1|ic:+.2f}); dos horas después, {P2.desfase.exceso.2:+.2f} "
        "(IC {P2.desfase.exceso.2|ic:+.2f}); tres, {P2.desfase.exceso.3:+.2f} (IC {P2.desfase.exceso.3|ic:+.2f}). Las horas secas sin lluvia "
        "previa dan {P2.desfase.control:+.2f}. {P2.lectura_desfase} Desfase recomendado para el módulo siguiente: {P2.desfase_recomendado_h} h."))
    conclusion("P2.spearman", (
        "**Dato inicial: Spearman.** Entre el ratio y los mm/h de las {P2.spearman.n:,} zona-horas con ratio, ρ = {P2.spearman.rho:.2f} "
        "(p = {P2.spearman.p:.1e}). Es un dato inicial, no es una conclusión: no separa la lluvia de la hora pico ni de la zona, que sí controla la regresión."))
    conclusion("P2.hipotesis", (
        "**Lluvia y mecanismo: {P2.veredicto} que la variable externa es la precipitación.** {P2.detalle_veredicto} Las dos señales que la cambiarían son que el efecto "
        "desapareciera al controlar la hora, y que solo se moviera un lado; la primera se evalúa en la regresión y la segunda en el mecanismo."))

# ==================== p3
def p3():
    """P3 · zonas vulnerables y ratio esperado."""
    # Sensibilidad: aumento con lluvia moderada o fuerte y diferencia frente a la mediana de las otras zonas, a la misma fecha-hora
    ZONAS_P3 = tuple(sorted(raw.ZONE.unique()))
    registrar("P3.zonas", ZONAS_P3)
    registrar("P3.n_otras_zonas", len(ZONAS_P3) - 1)
    lluvia_mf = d[d.tramo.isin(TRAMOS[2:])].dropna(subset=["exceso"])
    exceso_por_ts = lluvia_mf.pivot(index="ts", columns="ZONE", values="exceso")
    mediana_otras = pd.DataFrame({z: exceso_por_ts.drop(columns=z).median(axis=1) for z in ZONAS_P3})   # sin la propia zona
    lluvia_mf = lluvia_mf.assign(resto=[mediana_otras.at[t, z] for t, z in zip(lluvia_mf.ts, lluvia_mf.ZONE)])
    lluvia_mf = lluvia_mf.assign(dif=lluvia_mf.exceso - lluvia_mf.resto).dropna(subset=["dif"])
    registrar("P3.dias_lluvia", int(lluvia_mf.DATE.nunique()))
    registrar("P3.n_zona_horas_lluvia", int(len(lluvia_mf)))
    registrar("P3.ciudad.ratio_seco", float(lluvia_mf.r0.mean()))
    registrar("P3.ciudad.ratio_lluvia", float(lluvia_mf.ratio.mean()))
    registrar("P3.ciudad.aumento", float(lluvia_mf.exceso.mean()))

    for zona, celda in lluvia_mf.groupby("ZONE"):
        registrar(f"P3.aumento.{zona}", estimacion_media(celda, "exceso"))
        dif = registrar(f"P3.diferencia_vs_resto.{zona}", estimacion_media(celda, "dif"))
        registrar(f"P3.grupo.{zona}", "mas_sensible" if dif.ic_inferior is not None and dif.ic_inferior > 0 else "como_el_resto")
        registrar(f"P3.ratio_seco.{zona}", float(celda.r0.mean()))
        registrar(f"P3.ratio_lluvia.{zona}", float(celda.ratio.mean()))
        # vulnerable: el nivel en seco más el aumento alcanza el corte de saturación
        registrar(f"P3.vulnerable.{zona}", bool(hallazgos[f"P3.ratio_seco.{zona}"] + hallazgos[f"P3.aumento.{zona}"].valor >= CORTE_SATURACION))

    por_sensibilidad = sorted(ZONAS_P3, key=lambda z: hallazgos[f"P3.diferencia_vs_resto.{z}"].valor, reverse=True)   # la más sensible primero
    sensibles = tuple(z for z in por_sensibilidad if hallazgos[f"P3.grupo.{z}"] == "mas_sensible")
    vulnerables = tuple(z for z in por_sensibilidad if hallazgos[f"P3.vulnerable.{z}"])
    registrar("P3.zonas_sensibles", sensibles)
    registrar("P3.n_sensibles", len(sensibles))
    registrar("P3.zonas_vulnerables", vulnerables)
    registrar("P3.n_vulnerables", len(vulnerables))

    # Veredictos y lecturas de la sensibilidad y la vulnerabilidad, calculados de los hallazgos
    resto_zonas = tuple(z for z in ZONAS_P3 if z not in sensibles)
    elevadas = tuple(z for z in sensibles if ATRIBUTOS_HA.loc[z, "categoria"] == "elev")
    no_elevadas = tuple(z for z in sensibles if z not in elevadas)
    alta_densidad = tuple(z for z in ZONAS_P3 if ATRIBUTOS_HA.loc[z, "categoria"] == "dens")
    registrar("P3.sensibles_elevadas", elevadas)
    registrar("P3.veredicto_desigual", "se confirma" if sensibles else "se descarta")
    registrar("P3.veredicto_atributos", "se confirma" if sensibles and not no_elevadas else "se descarta")


    def detalle_zona(zona):
        dif = hallazgos[f"P3.diferencia_vs_resto.{zona}"]
        return f"{zona} ({formatear(dif.valor, '+.2f')}, IC {formatear(dif.ic_inferior, '+.2f')} a {formatear(dif.ic_superior, '+.2f')})"


    if sensibles:
        registrar("P3.detalle_sensibles", "; ".join(detalle_zona(z) for z in sensibles))
        registrar("P3.lectura_sensibles", (
            f"Las zonas más sensibles, con la diferencia frente a la mediana del resto y su IC por encima de 0, son {hallazgos['P3.detalle_sensibles']}. "
            f"Las otras {len(resto_zonas)} zonas no tienen el IC por encima de 0 y se reportan como «como el resto»."))
    else:
        registrar("P3.detalle_sensibles", "")
        registrar("P3.lectura_sensibles", "Ninguna zona tiene la diferencia frente a la mediana del resto con el IC por encima de 0: las zonas responden parecido a la lluvia.")

    if not sensibles:
        lectura_atributos = "Sin zonas más sensibles no hay ranking que contrastar con los atributos de zona."
    elif not no_elevadas:
        lectura_atributos = (f"Coincide con los atributos de zona: {_lista_en_texto(sensibles, '')} son de elevación o de acceso por carretera, "
                             "como anticipa la hipótesis.")
    else:
        lectura_atributos = (f"No todas encajan con los atributos de zona: {_lista_en_texto(no_elevadas, '')} no son de elevación ni de acceso por carretera.")
    densas_sensibles = tuple(z for z in alta_densidad if z in sensibles)
    lectura_densidad = (f"Entre las más sensibles hay zonas de alta densidad ({_lista_en_texto(densas_sensibles, '')})." if densas_sensibles else
                        f"Ninguna de las zonas de alta densidad ({_lista_en_texto(alta_densidad, '')}), la alternativa que vigila el plan, está entre las más sensibles.")
    registrar("P3.lectura_atributos", f"{lectura_atributos} {lectura_densidad}")

    sensibles_no_vulnerables = tuple(z for z in sensibles if z not in vulnerables)
    vulnerables_no_sensibles = tuple(z for z in vulnerables if z not in sensibles)
    if vulnerables:
        lectura_vuln = (f"{len(vulnerables)} de las {len(ZONAS_P3)} zonas llegan a {CORTE_SATURACION:g} con lluvia moderada o fuerte "
                        f"(nivel en seco más aumento): {_lista_en_texto(vulnerables, '')}.")
    else:
        lectura_vuln = f"Ninguna zona llega a {CORTE_SATURACION:g} con lluvia moderada o fuerte (nivel en seco más aumento)."
    # ¿arranca más cerca del corte? nivel en seco de la zona frente a la mediana del nivel en seco de las demás zonas (mismas horas)
    for zona in ZONAS_P3:
        mediana_otras_seco = float(np.median([hallazgos[f"P3.ratio_seco.{o}"] for o in ZONAS_P3 if o != zona]))
        registrar(f"P3.arranca_mas_cerca.{zona}", bool(hallazgos[f"P3.ratio_seco.{zona}"] > mediana_otras_seco))
    mas_cerca = tuple(z for z in vulnerables_no_sensibles if hallazgos[f"P3.arranca_mas_cerca.{z}"])
    no_mas_cerca = tuple(z for z in vulnerables_no_sensibles if z not in mas_cerca)
    registrar("P3.vulnerables_no_sensibles", vulnerables_no_sensibles)
    registrar("P3.vulnerables_arrancan_mas_cerca", mas_cerca)
    if vulnerables_no_sensibles:
        lectura_vuln += f" {_lista_en_texto(vulnerables_no_sensibles, '')} no está{'n' if len(vulnerables_no_sensibles) > 1 else ''} entre las más sensibles."
    if mas_cerca:
        lectura_vuln += (f" {_lista_en_texto(mas_cerca, '')} arranca{'n' if len(mas_cerca) > 1 else ''} más cerca del corte: su nivel en seco "
                         "supera la mediana del de las demás zonas.")
    if no_mas_cerca:
        lectura_vuln += (f" {_lista_en_texto(no_mas_cerca, '')} no arranca{'n' if len(no_mas_cerca) > 1 else ''} más cerca del corte que las demás en seco.")
    if sensibles_no_vulnerables:
        lectura_vuln += (f" {_lista_en_texto(sensibles_no_vulnerables, '')} reaccion{'an' if len(sensibles_no_vulnerables) > 1 else 'a'} más que el resto "
                         "sin llegar al corte: ser más sensible no basta para ser vulnerable.")
    registrar("P3.lectura_vulnerables", lectura_vuln)

    # Muestra de días y ancho de los IC de la diferencia, para que el texto los cite en vez de adjetivarlos
    anchos = [hallazgos[f"P3.diferencia_vs_resto.{z}"].ic_superior - hallazgos[f"P3.diferencia_vs_resto.{z}"].ic_inferior
              for z in ZONAS_P3 if hallazgos[f"P3.diferencia_vs_resto.{z}"].ic_inferior is not None]
    registrar("P3.ancho_ic_diferencia", float(np.mean(anchos)) if anchos else float("nan"))
    if hallazgos["P3.dias_lluvia"] < MIN_DIAS_IC:
        lectura_muestra = f"no alcanza el mínimo de {MIN_DIAS_IC} días para calcular un IC por zona"
    else:
        lectura_muestra = f"supera el mínimo de {MIN_DIAS_IC} días para el IC, pero son los mismos días en todas las zonas"
    registrar("P3.lectura_muestra", lectura_muestra)

    # Por qué: cambio % de pedidos y de repartidores por zona, con lluvia moderada o fuerte y pago normal; IC por día
    por_que = d[d.tramo.isin(TRAMOS[2:]) & (d.nivel == "Normal")]
    for zona, celda in por_que.groupby("ZONE"):
        registrar(f"P3.cambio_pedidos_pct.{zona}", estimacion_media(celda, "dped"))
        registrar(f"P3.cambio_repartidores_pct.{zona}", estimacion_media(celda, "drt"))
    registrar("P3.por_que.dias", int(por_que.DATE.nunique()))
    registrar("P3.por_que.n", int(len(por_que)))
    sin_ic_pq = tuple(z for z in ZONAS_P3 if hallazgos[f"P3.cambio_pedidos_pct.{z}"].ic_inferior is None or hallazgos[f"P3.cambio_repartidores_pct.{z}"].ic_inferior is None)
    registrar("P3.por_que.zonas_sin_ic", sin_ic_pq)
    if len(sin_ic_pq) == len(ZONAS_P3):
        nota_ic_pq = f"tendencia sin IC: cada zona tiene menos de {MIN_DIAS_IC} días de lluvia moderada o fuerte con pago normal"
    elif sin_ic_pq:
        nota_ic_pq = f"IC por día; {_lista_en_texto(sin_ic_pq, '')} con menos de {MIN_DIAS_IC} días, solo tendencia sin IC"
    else:
        nota_ic_pq = "IC remuestreando días"
    registrar("P3.por_que.nota_ic", nota_ic_pq)


    def media_de_zonas(clave, zonas):
        return float(np.mean([hallazgos[f"P3.{clave}.{z}"].valor for z in zonas]))


    if sensibles and resto_zonas:
        for lado, clave in (("repartidores", "cambio_repartidores_pct"), ("pedidos", "cambio_pedidos_pct")):
            registrar(f"P3.{clave}_sensibles", media_de_zonas(clave, sensibles))
            registrar(f"P3.{clave}_resto", media_de_zonas(clave, resto_zonas))
            registrar(f"P3.brecha_{lado}_pp", hallazgos[f"P3.{clave}_sensibles"] - hallazgos[f"P3.{clave}_resto"])
        registrar("P3.lado_que_separa", "repartidores" if abs(hallazgos["P3.brecha_repartidores_pp"]) > abs(hallazgos["P3.brecha_pedidos_pp"]) else "pedidos")
        lado = hallazgos["P3.lado_que_separa"]
        otro_lado = "pedidos" if lado == "repartidores" else "repartidores"
        registrar("P3.lectura_por_que", (
            f"Con lluvia moderada o fuerte y pago normal, las zonas más sensibles pierden en promedio "
            f"{formatear(hallazgos['P3.cambio_repartidores_pct_sensibles'], '+.0f')} % de repartidores frente a "
            f"{formatear(hallazgos['P3.cambio_repartidores_pct_resto'], '+.0f')} % en el resto, y sus pedidos cambian "
            f"{formatear(hallazgos['P3.cambio_pedidos_pct_sensibles'], '+.0f')} % frente a {formatear(hallazgos['P3.cambio_pedidos_pct_resto'], '+.0f')} %. "
            f"El lado que más las separa es el de los {lado} ({formatear(hallazgos[f'P3.brecha_{lado}_pp'], '+.0f')} puntos porcentuales; "
            f"en el otro, el de los {otro_lado}, {formatear(hallazgos[f'P3.brecha_{otro_lado}_pp'], '+.0f')}). "
            f"Aviso: {hallazgos['P3.por_que.nota_ic']} ({hallazgos['P3.por_que.dias']} días en total)."))
        registrar("P3.titulo_por_que", (
            f"P3: las zonas más sensibles se separan por los {lado}: {formatear(hallazgos['P3.cambio_repartidores_pct_sensibles'], '+.0f')} % frente a "
            f"{formatear(hallazgos['P3.cambio_repartidores_pct_resto'], '+.0f')} % de repartidores "
            f"(pedidos {formatear(hallazgos['P3.cambio_pedidos_pct_sensibles'], '+.0f')} % frente a {formatear(hallazgos['P3.cambio_pedidos_pct_resto'], '+.0f')} %)"))
    else:
        registrar("P3.lectura_por_que", "Sin un grupo más sensible no hay un lado que lo separe del resto.")
        registrar("P3.titulo_por_que", "P3: sin zonas más sensibles, ningún lado separa a unas zonas de otras")

    # Umbral de quiebre: ratio ~ mm/h + mm/h × hora pico + hora, solo con horas de pago normal (como el ratio esperado), errores agrupados
    # por fecha. Da la base por hora y dos pendientes (fuera de hora pico y en hora pico); umbral = mm/h en que la base de las horas pico
    # de la zona llega al corte con la pendiente de hora pico
    MAXIMO_MM_H = float(d.PRECIPITATION_MM.max())
    registrar("P3.max_mm_h", MAXIMO_MM_H)
    Z_IC = float(stats.norm.ppf(1 - (1 - NIVEL_IC) / 2))
    MOTIVO_PENDIENTE = "la pendiente de hora pico no tiene el IC por encima de 0"
    MOTIVO_YA_SATURADA = "en hora pico ya pasa el corte sin lluvia"
    MOTIVO_CERCA_CORTE = "en hora pico ya está tan cerca del corte sin lluvia que el IC del umbral baja de 0 (cualquier llovizna la satura)"
    MOTIVO_MAS_LLUVIA = "el umbral o su IC pasan de la lluvia máxima observada"
    MOTIVO_HORAS = "faltan horas del día en la zona"
    SIN_QUIEBRE = {"base": None, "horas_pico": None, "pendiente_pico": None, "pendiente_fuera_pico": None,
                   "diferencia_pico": None, "lluvia_satura_pico": None, "umbral": None}


    def umbral_quiebre(filas):
        """Ajusta ratio ~ mm/h + mm/h × pico + hora y devuelve la base por hora, las horas pico, las pendientes en hora pico y fuera
        de ella, su diferencia, la lluvia que satura en hora pico (estimación puntual), el umbral (o None si no es estimable) y el motivo."""
        usadas = filas.dropna(subset=["ratio"])
        if set(usadas.HOUR) != set(range(24)):
            return {**SIN_QUIEBRE, "motivo": MOTIVO_HORAS}
        horas_pico = tuple(sorted(int(h) for h in usadas[usadas.tramo == "Seco"].groupby("HOUR").ORDERS.mean().nlargest(N_HORAS_PICO_ZONA).index))
        usadas = usadas.assign(**{COLUMNA_PICO_P3: usadas.HOUR.isin(horas_pico).astype(int)})
        modelo = ols_agrupada(FORMULA_QUIEBRE_P3, usadas)
        p = modelo.params
        base = {h: float(p["Intercept"] + p.get(f"C(HOUR)[T.{h}]", 0.0)) for h in range(24)}
        fuera = estimacion_lineal(modelo, {TERMINO_LLUVIA_P3: 1.0}, usadas)
        pico = estimacion_lineal(modelo, {TERMINO_LLUVIA_P3: 1.0, TERMINO_LLUVIA_PICO_P3: 1.0}, usadas)
        diferencia = estimacion_lineal(modelo, {TERMINO_LLUVIA_PICO_P3: 1.0}, usadas)
        pesos = pd.Series(0.0, index=p.index)
        pesos["Intercept"] = 1.0
        for h in horas_pico:
            if f"C(HOUR)[T.{h}]" in pesos.index:
                pesos[f"C(HOUR)[T.{h}]"] += 1 / len(horas_pico)
        brecha = CORTE_SATURACION - float(pesos @ p)
        salida = {"base": base, "horas_pico": horas_pico, "pendiente_pico": pico, "pendiente_fuera_pico": fuera,
                  "diferencia_pico": diferencia, "lluvia_satura_pico": float(brecha / pico.valor) if pico.valor > 0 else None, "umbral": None}
        if pico.ic_inferior is None or pico.ic_inferior <= 0:
            return {**salida, "motivo": MOTIVO_PENDIENTE}
        umbral = brecha / pico.valor
        gradiente = -pesos / pico.valor                                            # método delta: ∂u/∂(base) y ∂u/∂(pendiente de pico)
        gradiente[TERMINO_LLUVIA_P3] = gradiente[TERMINO_LLUVIA_PICO_P3] = -brecha / pico.valor ** 2
        covarianza = modelo.cov_params()
        g = gradiente.reindex(covarianza.index).to_numpy()
        error = float(np.sqrt(g @ covarianza.to_numpy() @ g))
        inferior, superior = umbral - Z_IC * error, umbral + Z_IC * error
        if brecha <= 0:
            return {**salida, "motivo": MOTIVO_YA_SATURADA}
        if inferior < 0:
            return {**salida, "motivo": MOTIVO_CERCA_CORTE}
        if superior > MAXIMO_MM_H:
            return {**salida, "motivo": MOTIVO_MAS_LLUVIA}
        return {**salida, "motivo": None,
                "umbral": Estimacion(float(umbral), float(inferior), float(superior), n=pico.n, dias=pico.dias, significativo=None)}


    quiebres = {zona: umbral_quiebre(filas) for zona, filas in d[d.nivel == NIVEL_FUNCION_RATIO_P3].groupby("ZONE")}
    for zona, q in quiebres.items():
        registrar(f"P3.base_por_hora.{zona}", q["base"])
        registrar(f"P3.horas_pico.{zona}", q["horas_pico"])
        registrar(f"P3.pendiente_pico_mm_h.{zona}", q["pendiente_pico"])
        registrar(f"P3.pendiente_fuera_pico_mm_h.{zona}", q["pendiente_fuera_pico"])
        registrar(f"P3.diferencia_pico_mm_h.{zona}", q["diferencia_pico"])
        registrar(f"P3.lluvia_satura_pico.{zona}", q["lluvia_satura_pico"])
        registrar(f"P3.umbral_mm_h.{zona}", q["umbral"])
    sin_umbral = tuple(z for z in ZONAS_P3 if quiebres[z]["umbral"] is None)
    registrar("P3.zonas_sin_umbral", sin_umbral)
    registrar("P3.n_umbral_estimable", len(ZONAS_P3) - len(sin_umbral))

    # Lluvia en hora pico frente a fuera de ella: en qué zonas la diferencia de pendientes tiene el IC entero por encima (o por debajo) de 0
    con_pendientes = [z for z in ZONAS_P3 if quiebres[z]["diferencia_pico"] is not None]
    pega_mas_pico = tuple(z for z in con_pendientes if (quiebres[z]["diferencia_pico"].ic_inferior or 0) > 0)
    pega_mas_fuera = tuple(z for z in con_pendientes if quiebres[z]["diferencia_pico"].ic_superior is not None
                           and quiebres[z]["diferencia_pico"].ic_superior < 0)
    registrar("P3.zonas_pega_mas_en_pico", pega_mas_pico)
    registrar("P3.n_pega_mas_en_pico", len(pega_mas_pico))
    registrar("P3.zonas_pega_mas_fuera_pico", pega_mas_fuera)
    registrar("P3.n_pega_mas_fuera_pico", len(pega_mas_fuera))
    registrar("P3.mediana_pendiente_pico", float(np.median([quiebres[z]["pendiente_pico"].valor for z in con_pendientes])))
    registrar("P3.mediana_pendiente_fuera_pico", float(np.median([quiebres[z]["pendiente_fuera_pico"].valor for z in con_pendientes])))
    lluvia_satura = {z: quiebres[z]["lluvia_satura_pico"] for z in con_pendientes if quiebres[z]["lluvia_satura_pico"] is not None}
    ya_saturadas = tuple(z for z, v in lluvia_satura.items() if v <= 0)
    por_saturar = {z: v for z, v in lluvia_satura.items() if v > 0}
    registrar("P3.zonas_ya_saturadas_pico", ya_saturadas)
    registrar("P3.lluvia_satura_pico.minimo", min(por_saturar.values()))
    registrar("P3.lluvia_satura_pico.zona_minimo", min(por_saturar, key=por_saturar.get))
    registrar("P3.lluvia_satura_pico.maximo", max(por_saturar.values()))
    registrar("P3.lluvia_satura_pico.zona_maximo", max(por_saturar, key=por_saturar.get))
    if pega_mas_fuera:
        lectura_pico = (f"En {_lista_en_texto(pega_mas_fuera, '')} la lluvia sube más el ratio fuera de hora pico; en el resto no hay una "
                        "diferencia clara en ese sentido.")
    else:
        lectura_pico = "En ninguna zona la lluvia sube más el ratio fuera de hora pico que en ella."
    registrar("P3.lectura_pico", lectura_pico)
    registrar("P3.lectura_ya_saturadas", (
        f" {_lista_en_texto(ya_saturadas, '')} ya pasa{'n' if len(ya_saturadas) > 1 else ''} el corte en hora pico sin lluvia." if ya_saturadas else ""))

    # Umbral con todas las zonas juntas
    quiebre_unico = umbral_quiebre(d[d.nivel == NIVEL_FUNCION_RATIO_P3])
    registrar("P3.umbral_unico_mm_h", quiebre_unico["umbral"])
    if not sin_umbral:
        tipo_umbral = "por_zona"
    elif not sensibles and quiebre_unico["umbral"] is not None:
        tipo_umbral = "unico"
    else:
        tipo_umbral = "grupo_sensibilidad"
    registrar("P3.tipo_umbral", tipo_umbral)

    motivos = pd.Series({z: quiebres[z]["motivo"] for z in sin_umbral}, dtype=object).value_counts()
    registrar("P3.detalle_motivos", (
        "; ".join(f"{n} {'zona' if n == 1 else 'zonas'}: {motivo}" for motivo, n in motivos.items()) + "." if len(motivos) else "Todas las zonas lo tienen estimable."))
    # El umbral resume solo la hora pico; para cualquier hora el módulo siguiente proyecta con la función de la zona
    PROYECCION = ("Para cualquier hora, el módulo siguiente proyecta el ratio con la función de la zona: la base de esa hora más la "
                  "pendiente de hora pico o la de fuera de hora pico por los mm/h pronosticados.")
    if tipo_umbral == "por_zona":
        lectura_umbral = f"El umbral por zona resume la hora pico. {PROYECCION}"
    elif tipo_umbral == "unico":
        unico = hallazgos["P3.umbral_unico_mm_h"]
        lectura_umbral = (f"Ninguna zona sale más sensible y el umbral con todas las zonas es estimable: un umbral único de {unico.valor:.1f} mm/h "
                          f"(IC {unico.ic_inferior:.1f} a {unico.ic_superior:.1f}) para la hora pico. {PROYECCION}")
    else:
        lectura_umbral = (f"Que el umbral no sea estimable no quiere decir que no llueva: la lluvia es la misma en todas las zonas, pero en hora "
                          f"pico casi todas arrancan al borde del corte. {PROYECCION}")
    registrar("P3.lectura_umbral", lectura_umbral)

    # Variación de la proyección: cuánto se aparta el ratio real del que proyecta la función de su zona (base de la hora más la pendiente
    # de esa hora por los mm/h), en % del proyectado, en situación de alerta: llueve y la proyección llega al corte. Solo pago normal, como
    # la función. El módulo siguiente apunta a corte ÷ (1 + variación) para que la zona quede bajo el corte con esa confianza
    con_funcion = d[(d.nivel == NIVEL_FUNCION_RATIO_P3) & d.ZONE.isin(con_pendientes)].dropna(subset=["ratio"])
    pendiente_hora = [quiebres[z]["pendiente_pico" if h in quiebres[z]["horas_pico"] else "pendiente_fuera_pico"].valor
                      for z, h in zip(con_funcion.ZONE, con_funcion.HOUR)]
    base_hora = [quiebres[z]["base"][int(h)] for z, h in zip(con_funcion.ZONE, con_funcion.HOUR)]
    con_funcion = con_funcion.assign(proyectado=np.array(base_hora) + np.array(pendiente_hora) * con_funcion.PRECIPITATION_MM)
    con_funcion = con_funcion.assign(variacion=PORCENTAJE * (con_funcion.ratio / con_funcion.proyectado - 1))
    en_alerta = con_funcion[(con_funcion.PRECIPITATION_MM > 0) & (con_funcion.proyectado >= CORTE_SATURACION)]
    registrar("P3.alerta.n", int(len(en_alerta)))
    registrar("P3.alerta.dias", int(en_alerta.DATE.nunique()))
    registrar("P3.alerta.mediana_variacion_pct", float(en_alerta.variacion.median()))
    for etiqueta, percentil in PERCENTILES_VARIACION_P3.items():
        variacion = registrar(f"P3.variacion_proyeccion_pct.{etiqueta}", estimacion_percentil(en_alerta, "variacion", percentil))
        registrar(f"P3.de_cada_diez.{etiqueta}", percentil // 10)
        registrar(f"P3.objetivo_ratio.{etiqueta}", CORTE_SATURACION / (1 + variacion.valor / PORCENTAJE))

    # Ratio esperado por zona, hora y tramo: mediana en seco con pago normal de la zona-hora + efecto de la lluvia del tramo
    # (+ diferencia frente al resto si la zona es más sensible y el tramo es moderada o fuerte)
    celdas_base = (d[(d.tramo == "Seco") & (d.nivel == "Normal")].dropna(subset=["ratio"]).groupby(["ZONE", "HOUR"])
                   .agg(mediana=("ratio", "median"), n=("ratio", "size"), dias=("DATE", "nunique"))
                   .reindex(pd.MultiIndex.from_product([ZONAS_P3, range(24)], names=["ZONE", "HOUR"])))
    pocas_filas = celdas_base[celdas_base.n.isna() | (celdas_base.n < MIN_FILAS_CELDA_BASE)]
    if len(pocas_filas):
        raise ValueError(f"{len(pocas_filas)} celdas base (zona, hora en seco con pago normal) tienen menos de {MIN_FILAS_CELDA_BASE} filas: "
                         f"{[(z, int(h)) for z, h in pocas_filas.index]}")
    efecto_tramo = {t.lower(): 0.0 if t == "Seco" else hallazgos[f"P2.efecto_lluvia.{t.lower()}"].valor for t in TRAMOS}
    for zona in ZONAS_P3:
        suma_sensible = hallazgos[f"P3.diferencia_vs_resto.{zona}"].valor if hallazgos[f"P3.grupo.{zona}"] == "mas_sensible" else 0.0
        registrar(f"P3.ratio_esperado.{zona}", {
            (hora, tramo.lower()): Estimacion(
                float(celdas_base.at[(zona, hora), "mediana"] + efecto_tramo[tramo.lower()] + (suma_sensible if tramo in TRAMOS[2:] else 0.0)),
                None, None, n=int(celdas_base.at[(zona, hora), "n"]), dias=int(celdas_base.at[(zona, hora), "dias"]))
            for hora in range(24) for tramo in TRAMOS})
    registrar("P3.n_horas", 24)
    registrar("P3.n_tramos", len(TRAMOS))
    registrar("P3.n_celdas_ratio_esperado", len(ZONAS_P3) * 24 * len(TRAMOS))
    registrar("P3.base_n_min", int(celdas_base.n.min()))
    registrar("P3.base_n_max", int(celdas_base.n.max()))

    # Zonas secundarias: las N_SECUNDARIAS más cercanas del mismo grupo y a ≤ DIST_MAX_SECUNDARIA_KM (haversine entre centroides)
    centroides = zinfo.set_index("ZONE")[["LATITUDE_CENTER", "LONGITUDE_CENTER"]]


    def distancia_km(a, b):
        lat1, lon1, lat2, lon2 = np.radians([*centroides.loc[a], *centroides.loc[b]])
        h = np.sin((lat2 - lat1) / 2) ** 2 + np.cos(lat1) * np.cos(lat2) * np.sin((lon2 - lon1) / 2) ** 2
        return float(2 * RADIO_TIERRA_KM * np.arcsin(np.sqrt(h)))


    for zona in ZONAS_P3:
        mismo_grupo = [o for o in ZONAS_P3 if o != zona and hallazgos[f"P3.grupo.{o}"] == hallazgos[f"P3.grupo.{zona}"]]
        cercanas = sorted((distancia_km(zona, o), o) for o in mismo_grupo)
        registrar(f"P3.zonas_secundarias.{zona}", tuple(o for dist, o in cercanas if dist <= DIST_MAX_SECUNDARIA_KM)[:N_SECUNDARIAS])
    sin_secundarias = tuple(z for z in ZONAS_P3 if not hallazgos[f"P3.zonas_secundarias.{z}"])
    registrar("P3.zonas_sin_secundarias", sin_secundarias)
    registrar("P3.lectura_secundarias", (
        f"{_lista_en_texto(sin_secundarias, '')} no tiene{'n' if len(sin_secundarias) > 1 else ''} ninguna dentro del radio." if sin_secundarias
        else "Todas las zonas tienen al menos una dentro del radio."))

    # Figura 1 · sensibilidad y vulnerabilidad: una flecha por zona, del ratio en seco (círculo) al ratio con lluvia (punta)
    C_GRUPO_P3 = {"mas_sensible": C_TRAMO["Fuerte"], "como_el_resto": C_TRAMO["Seco"]}
    ETIQUETA_GRUPO_P3 = {"mas_sensible": "Más sensible que el resto", "como_el_resto": "Como el resto"}
    orden_p3 = sorted(ZONAS_P3, key=lambda z: hallazgos[f"P3.diferencia_vs_resto.{z}"].valor)       # la más sensible, arriba
    filas_p3 = [{"y": 0, "zona": "Ciudad", "grupo": "ciudad", "ratio_seco": hallazgos["P3.ciudad.ratio_seco"],
                 "ratio_lluvia": hallazgos["P3.ciudad.ratio_lluvia"], "aumento": hallazgos["P3.ciudad.aumento"],
                 "diferencia": np.nan, "dif_inferior": np.nan, "dif_superior": np.nan}]
    for y, zona in enumerate(orden_p3, start=1):
        dif = hallazgos[f"P3.diferencia_vs_resto.{zona}"]
        filas_p3.append({"y": y, "zona": zona, "grupo": hallazgos[f"P3.grupo.{zona}"], "ratio_seco": hallazgos[f"P3.ratio_seco.{zona}"],
                         "ratio_lluvia": hallazgos[f"P3.ratio_lluvia.{zona}"], "aumento": hallazgos[f"P3.aumento.{zona}"].valor,
                         "diferencia": dif.valor, "dif_inferior": dif.ic_inferior if dif.ic_inferior is not None else np.nan,
                         "dif_superior": dif.ic_superior if dif.ic_superior is not None else np.nan})
    datos_p3 = pd.DataFrame(filas_p3)
    fuera_p3 = datos_p3[~datos_p3.ratio_seco.between(*LIMITES_X_P3) | ~datos_p3.ratio_lluvia.between(*LIMITES_X_P3)]
    if len(fuera_p3):
        raise ValueError(f"Hay ratios fuera del eje de la figura {LIMITES_X_P3}: {fuera_p3.zona.tolist()}; amplía LIMITES_X_P3")

    fig, ax = plt.subplots(figsize=(10.5, 7.2))
    ax.axvspan(CORTE_SATURACION, LIMITES_X_P3[1], color=ROJO, alpha=0.06, zorder=0)
    ax.axvline(CORTE_SATURACION, color=ROJO, lw=1.2, zorder=1)
    for f in datos_p3.itertuples():
        destacada = f.grupo != "como_el_resto"
        color = TINTA if f.grupo == "ciudad" else C_GRUPO_P3[f.grupo]
        peso = "bold" if destacada else "normal"
        ax.annotate("", (f.ratio_lluvia, f.y), (f.ratio_seco, f.y), zorder=2,
                    arrowprops=dict(arrowstyle="-|>", color=color, lw=2.2 if destacada else 1.6, mutation_scale=14, shrinkA=4, shrinkB=0))
        ax.scatter(f.ratio_seco, f.y, s=40, color=BLANCO, edgecolor=TINTA2, lw=1.4, zorder=3)
        if f.grupo == "ciudad":
            texto_dif = "—"
        elif np.isnan(f.dif_inferior):
            texto_dif = f"{formatear(f.diferencia, '+.2f')}  ({SIN_IC})"
        else:
            texto_dif = f"{formatear(f.diferencia, '+.2f')}  [{formatear(f.dif_inferior, '+.2f')}, {formatear(f.dif_superior, '+.2f')}]"
        ax.text(X_TEXTO_P3, f.y, formatear(f.aumento, "+.2f"), va="center", ha="right", fontsize=8.5, color=TINTA, fontweight=peso)
        ax.text(X_TEXTO_P3 + DESPL_COLUMNA_P3, f.y, texto_dif, va="center", fontsize=8.5, color=TINTA, fontweight=peso)
    n_filas_p3 = len(datos_p3)
    ax.axhline(0.5, color=TINTA2, lw=0.6)
    ax.set_yticks(datos_p3.y, datos_p3.zona)
    ax.get_yticklabels()[0].set_fontweight("bold")
    ax.set_xlim(*LIMITES_X_P3); ax.set_ylim(-0.6, n_filas_p3 + 0.1); ax.grid(axis="y", visible=False)
    ax.text(X_TEXTO_P3, n_filas_p3 - 0.45, "Aumento", ha="right", fontsize=8.5, color=TINTA2, va="bottom")
    ax.text(X_TEXTO_P3 + DESPL_COLUMNA_P3, n_filas_p3 - 0.45, f"vs. mediana de las otras zonas  [IC {NIVEL_IC:.0%}]", fontsize=8.5, color=TINTA2, va="bottom")
    ax.set_xlabel("Ratio pedidos / repartidor (media de las mismas horas)")
    if sensibles:
        titulo_sens = (f"P3: {hallazgos['P3.veredicto_desigual']} que las zonas no responden igual: "
                       f"{_lista_en_texto(sensibles, '')} reaccionan a la lluvia más que el resto")
    else:
        titulo_sens = f"P3: {hallazgos['P3.veredicto_desigual']} que las zonas no responden igual: ninguna reacciona más que el resto"
    fig.suptitle(titulo_sens, x=0.03, y=0.995, ha="left", fontweight="bold", fontsize=12)
    ax.set_title(f"Mismas horas de lluvia moderada o fuerte en las {len(ZONAS_P3)} zonas. Círculo = la zona en seco a esas horas; punta = con lluvia; "
                 f"solo se marca el grupo con IC por encima de 0.\nN = {hallazgos['P3.n_zona_horas_lluvia']:,} zona-horas, {hallazgos['P3.dias_lluvia']} días; "
                 f"IC remuestreando días",
                 fontsize=9, fontweight="normal", color=TINTA2, loc="left", pad=14)
    ax.legend(handles=[plt.Line2D([], [], color=c, lw=2.2, marker=">", markersize=7, label=ETIQUETA_GRUPO_P3[g]) for g, c in C_GRUPO_P3.items()]
                       + [plt.Line2D([], [], color=ROJO, lw=1.2, label=f"Saturación ({CORTE_SATURACION:g})")],
              loc="upper center", bbox_to_anchor=(0.5, -0.1), ncol=3)
    fig.subplots_adjust(**MARGENES_FIG_P3)
    figura("p3_sensibilidad_zonas", datos_p3, fig)

    # Figura 2 · por qué: cambio % de pedidos y de repartidores por zona, unidos por una barra gris
    orden_pq = sorted(ZONAS_P3, key=lambda z: hallazgos[f"P3.cambio_repartidores_pct.{z}"].valor, reverse=True)   # y = 0 abajo: la que menos pierde
    etiqueta_zona = {z: f"{z} ({ATRIBUTOS_HA.loc[z, 'etiqueta']})" if ATRIBUTOS_HA.loc[z, "etiqueta"] else z for z in ZONAS_P3}
    filas_pq = []
    fig, ax = plt.subplots(figsize=(10, 6.8))
    ax.axvline(0, color=TINTA2, lw=0.8)
    for y, zona in enumerate(orden_pq):
        ped, rt = hallazgos[f"P3.cambio_pedidos_pct.{zona}"], hallazgos[f"P3.cambio_repartidores_pct.{zona}"]
        ax.plot([rt.valor, ped.valor], [y, y], color=C_UNION_P3, lw=2, zorder=1)
        for e, color in ((ped, C_PED), (rt, C_RT)):
            if e.ic_inferior is None:
                ax.plot(e.valor, y, "o", color=color, mfc=BLANCO, ms=7, zorder=3)
            else:
                ax.errorbar(e.valor, y, xerr=[[e.valor - e.ic_inferior], [e.ic_superior - e.valor]], fmt="o", color=color, ms=7, capsize=2, lw=1, zorder=3)
        filas_pq.append({"y": y, "zona": zona, "etiqueta": etiqueta_zona[zona], "grupo": hallazgos[f"P3.grupo.{zona}"],
                         "pedidos_pct": ped.valor, "pedidos_inferior": ped.ic_inferior, "pedidos_superior": ped.ic_superior, "pedidos_dias": ped.dias,
                         "repartidores_pct": rt.valor, "repartidores_inferior": rt.ic_inferior, "repartidores_superior": rt.ic_superior,
                         "repartidores_dias": rt.dias})
    ax.set_yticks(range(len(orden_pq)), [etiqueta_zona[z] for z in orden_pq])
    for marca, zona in zip(ax.get_yticklabels(), orden_pq):
        if zona in sensibles:
            marca.set_fontweight("bold"); marca.set_color(C_TRAMO["Fuerte"])
    ax.grid(axis="y", visible=False)
    ax.set_xlabel("Cambio % frente a la misma zona-hora en seco")
    fig.suptitle(hallazgos["P3.titulo_por_que"], x=0.03, y=1.0, ha="left", fontweight="bold", fontsize=12)
    ax.set_title(f"Lluvia moderada o fuerte con pago normal: N = {hallazgos['P3.por_que.n']:,} zona-horas, {hallazgos['P3.por_que.dias']} días; {hallazgos['P3.por_que.nota_ic']}.\n"
                 f"Punto vacío = sin IC (menos de {MIN_DIAS_IC} días); con IC, la barra es el IC remuestreando días. En negrita azul, las zonas más sensibles de la gráfica anterior.",
                 fontsize=9, fontweight="normal", color=TINTA2, loc="left", pad=TITULO_PAD_P3)
    ax.legend(handles=[plt.Line2D([], [], marker="o", ls="", color=C_PED, label="Pedidos"),
                       plt.Line2D([], [], marker="o", ls="", color=C_RT, label="Repartidores conectados")],
              loc="upper center", bbox_to_anchor=(0.4, -0.09), ncol=2)
    figura("p3_por_que_zonas", pd.DataFrame(filas_pq), fig)

    # Figura 3 · lluvia en hora pico frente a fuera de ella: dos pendientes por zona con su IC y, a la derecha, la lluvia que satura en hora pico
    en_pico_zona = pd.Series(False, index=d.index)
    for zona in con_pendientes:
        en_pico_zona |= (d.ZONE == zona) & d.HOUR.isin(quiebres[zona]["horas_pico"])
    registrar("P3.dias_lluvia_pico", int(d[en_pico_zona & (d.nivel == NIVEL_FUNCION_RATIO_P3) & (d.PRECIPITATION_MM > 0)].DATE.nunique()))
    registrar("P3.horas_pico_texto", _lista_en_texto(sorted({h for z in con_pendientes for h in quiebres[z]["horas_pico"]}), "d"))
    filas_pico = []
    for zona in con_pendientes:
        q = quiebres[zona]
        filas_pico.append({"zona": zona, "fuera": q["pendiente_fuera_pico"].valor, "fuera_inferior": q["pendiente_fuera_pico"].ic_inferior,
                           "fuera_superior": q["pendiente_fuera_pico"].ic_superior, "pico": q["pendiente_pico"].valor,
                           "pico_inferior": q["pendiente_pico"].ic_inferior, "pico_superior": q["pendiente_pico"].ic_superior,
                           "pega_mas_pico": zona in pega_mas_pico, "lluvia_satura_pico": q["lluvia_satura_pico"]})
    datos_pico = pd.DataFrame(filas_pico).sort_values("pico", kind="stable").reset_index(drop=True)   # y = 0 abajo: la que menos sube en pico
    datos_pico.insert(0, "y", range(len(datos_pico)))
    datos_pico["texto_satura"] = [YA_SATURADA_P3 if v is None or v <= 0 else f"{formatear(v, '.2f')} mm/h" for v in datos_pico.lluvia_satura_pico]

    fig, ax = plt.subplots(figsize=(10.5, 7.2))
    for f in datos_pico.itertuples():
        ax.plot([f.fuera, f.pico], [f.y, f.y], color=C_UNION_P3, lw=2, zorder=1)
        for valor, inferior, superior, color, desplazamiento in ((f.fuera, f.fuera_inferior, f.fuera_superior, C_TRAMO["Seco"], -DESPL_PUNTOS_PICO_P3),
                                                                 (f.pico, f.pico_inferior, f.pico_superior, C_TRAMO["Fuerte"], DESPL_PUNTOS_PICO_P3)):
            ax.errorbar(valor, f.y + desplazamiento, xerr=[[valor - inferior], [superior - valor]], fmt="o", color=color, ms=7, capsize=2, lw=1, zorder=3)
        ax.text(X_TEXTO_PICO_P3, f.y, f.texto_satura, transform=ax.get_yaxis_transform(), va="center", fontsize=8.5, color=TINTA,
                fontweight="bold" if f.pega_mas_pico else "normal")
    ax.text(X_TEXTO_PICO_P3, len(datos_pico) - 0.45, f"Lluvia que lleva la hora pico a {CORTE_SATURACION:g}", transform=ax.get_yaxis_transform(),
            fontsize=8.5, color=TINTA2, va="bottom")
    ax.axvline(0, color=TINTA2, lw=0.8)
    ax.set_yticks(datos_pico.y, datos_pico.zona)
    for marca, destacada in zip(ax.get_yticklabels(), datos_pico.pega_mas_pico):
        if destacada:
            marca.set_fontweight("bold")
    extremos = datos_pico[["fuera_inferior", "pico_inferior", "fuera_superior", "pico_superior"]].to_numpy(dtype=float)
    ax.set_xlim(min(0.0, float(np.nanmin(extremos))) - MARGEN_X_PICO_P3, float(np.nanmax(extremos)) + MARGEN_X_PICO_P3)
    ax.set_ylim(-0.6, len(datos_pico) + 0.1); ax.grid(axis="y", visible=False)
    ax.set_xlabel("Subida del ratio pedidos / repartidor por cada mm/h de lluvia")
    fig.suptitle(f"P3: en {hallazgos['P3.n_pega_mas_en_pico']} de {len(con_pendientes)} zonas la lluvia sube más el ratio en hora pico que fuera de ella",
                 x=0.03, y=1.0, ha="left", fontweight="bold", fontsize=12)
    ax.set_title(f"Regresión por zona del ratio sobre los mm/h con la hora y la interacción lluvia × hora pico, solo pago normal; IC {NIVEL_IC:.0%} "
                 f"agrupando por día.\nEn negrita, las zonas cuya diferencia pico − fuera de pico tiene el IC por encima de 0. Horas pico: "
                 f"{hallazgos['P3.horas_pico_texto']} h ({hallazgos['P3.dias_lluvia_pico']} días con lluvia en esas horas).",
                 fontsize=9, fontweight="normal", color=TINTA2, loc="left", pad=TITULO_PAD_P3)
    ax.legend(handles=[plt.Line2D([], [], marker="o", ls="", color=C_TRAMO["Seco"], label="Fuera de hora pico"),
                       plt.Line2D([], [], marker="o", ls="", color=C_TRAMO["Fuerte"], label="Hora pico")],
              loc="upper center", bbox_to_anchor=(0.45, -0.09), ncol=2)
    figura("p3_pico_vs_fuera_pico", datos_pico, fig)

    # Figura 4 · variación de la proyección en situación de alerta: histograma de las zona-horas y, encima, cada percentil con su IC y el
    # ratio al que apuntar
    C_PERCENTIL_P3 = {"p80": C_TRAMO["Moderada"], "p90": C_TRAMO["Fuerte"]}
    bordes = np.arange(np.floor(en_alerta.variacion.min() / ANCHO_BIN_VARIACION_P3) * ANCHO_BIN_VARIACION_P3,
                       np.ceil(en_alerta.variacion.max() / ANCHO_BIN_VARIACION_P3) * ANCHO_BIN_VARIACION_P3 + ANCHO_BIN_VARIACION_P3,
                       ANCHO_BIN_VARIACION_P3)
    conteos, _ = np.histogram(en_alerta.variacion, bins=bordes)
    datos_variacion = pd.DataFrame({"desde": bordes[:-1], "hasta": bordes[1:], "zona_horas": conteos})
    fig, ax = plt.subplots(figsize=(10.5, 5.8))
    ax.bar(datos_variacion.desde, datos_variacion.zona_horas, width=ANCHO_BIN_VARIACION_P3, align="edge", color=C_TRAMO["Seco"],
           edgecolor=BLANCO, label="Zona-horas en situación de alerta")
    techo = float(conteos.max())
    for etiqueta in PERCENTILES_VARIACION_P3:
        v, color = hallazgos[f"P3.variacion_proyeccion_pct.{etiqueta}"], C_PERCENTIL_P3[etiqueta]
        altura = techo * ALTURA_IC_VARIACION_P3[etiqueta]
        texto = f"{hallazgos[f'P3.de_cada_diez.{etiqueta}']} de cada 10 horas"
        con_ic = v.ic_inferior is not None
        ax.plot([v.valor, v.valor], [0, altura], color=color, lw=1.8)
        ax.errorbar(v.valor, altura, xerr=[[v.valor - v.ic_inferior], [v.ic_superior - v.valor]] if con_ic else None, fmt="o", color=color,
                    ms=7, capsize=3, lw=1.5, label=texto)
        ic_texto = f"IC [{formatear(v.ic_inferior, '+.0f')}, {formatear(v.ic_superior, '+.0f')}]" if con_ic else SIN_IC
        ax.text((v.ic_superior if con_ic else v.valor) + SEPARACION_TEXTO_VARIACION_P3, altura,
                f"{texto}: hasta {formatear(v.valor, '+.0f')} % ({ic_texto}); apuntar a {hallazgos[f'P3.objetivo_ratio.{etiqueta}']:.2f}",
                color=color, fontsize=9, va="center")
    ax.axvline(0, color=TINTA2, lw=0.8)
    ax.set_ylim(0, techo * TECHO_Y_VARIACION_P3)
    ax.grid(axis="x", visible=False)
    ax.set_xlabel("Ratio real frente al proyectado por la función de la zona (%)")
    ax.set_ylabel("Zona-horas")
    fig.suptitle(f"P3: en situación de alerta el ratio real queda hasta {formatear(hallazgos['P3.variacion_proyeccion_pct.p80'].valor, '+.0f')} % "
                 f"sobre el proyectado en {hallazgos['P3.de_cada_diez.p80']} de cada 10 horas", x=0.03, y=1.0, ha="left", fontweight="bold", fontsize=12)
    ax.set_title(f"Zona-horas con pago normal, lluvia y ratio proyectado ≥ {CORTE_SATURACION:g}: {hallazgos['P3.alerta.n']} en "
                 f"{hallazgos['P3.alerta.dias']} días (mediana {formatear(hallazgos['P3.alerta.mediana_variacion_pct'], '+.0f')} %). "
                 f"IC {NIVEL_IC:.0%} remuestreando días.\nRatio al que apuntar = {CORTE_SATURACION:g} ÷ (1 + variación): con ese ratio proyectado "
                 f"la zona queda bajo {CORTE_SATURACION:g} con esa confianza.", fontsize=9, fontweight="normal", color=TINTA2, loc="left",
                 pad=TITULO_PAD_P3)
    fig.subplots_adjust(top=TOPE_EJES_VARIACION_P3)
    ax.legend(loc="upper center", bbox_to_anchor=(0.45, -0.12), ncol=3)
    figura("p3_variacion_proyeccion", datos_variacion, fig)

    conclusion("P3.hipotesis", (
        "**Zonas vulnerables: {P3.veredicto_desigual} que las zonas no responden igual a la lluvia, y {P3.veredicto_atributos} que las más sensibles son las de "
        "elevación o acceso limitado.** {P3.lectura_sensibles} {P3.lectura_atributos}"))
    conclusion("P3.sensibilidad", (
        "**Sensibilidad.** Con lluvia moderada o fuerte ({P3.dias_lluvia} días, {P3.n_zona_horas_lluvia:,} zona-horas, las mismas horas en las {E0.zonas} zonas) "
        "el ratio de la ciudad sube {P3.ciudad.aumento:+.2f}, de {P3.ciudad.ratio_seco:.2f} a {P3.ciudad.ratio_lluvia:.2f}. La diferencia de cada zona se mide frente a la "
        "mediana del aumento de las otras {P3.n_otras_zonas} zonas en la misma fecha-hora, no frente a su media, que se movería con las propias zonas "
        "sensibles. {P3.lectura_sensibles} Precaución: la lluvia moderada o fuerte ocurre en {P3.dias_lluvia} días, iguales para todas las zonas, y esa muestra "
        "{P3.lectura_muestra}; los intervalos remuestrean días y el ancho medio del IC de la diferencia es {P3.ancho_ic_diferencia:.2f}."))
    conclusion("P3.vulnerabilidad", (
        "**Vulnerabilidad (nivel en seco más aumento).** {P3.lectura_vulnerables}"))
    conclusion("P3.por_que", (
        "**Por qué.** {P3.lectura_por_que}"))
    conclusion("P3.pico", (
        "**Hora pico.** La lluvia no pega igual a todas horas: en {P3.n_pega_mas_en_pico} de las {E0.zonas} zonas cada mm/h sube más el ratio en hora pico "
        "que fuera de ella (mediana de las zonas {P3.mediana_pendiente_pico:+.2f} frente a {P3.mediana_pendiente_fuera_pico:+.2f} por mm/h). "
        "{P3.lectura_pico} Como en hora pico las zonas ya arrancan cerca del corte, basta una llovizna para saturarlas: de "
        "{P3.lluvia_satura_pico.minimo:.2f} mm/h ({P3.lluvia_satura_pico.zona_minimo}) a {P3.lluvia_satura_pico.maximo:.2f} mm/h "
        "({P3.lluvia_satura_pico.zona_maximo}).{P3.lectura_ya_saturadas} Precaución: la lluvia en hora pico ocurre en {P3.dias_lluvia_pico} días."))
    conclusion("P3.umbral", (
        "**Umbral de quiebre.** El umbral de una zona son los mm/h a los que la base de sus {cfg.n_horas_pico_zona} horas con más pedidos en seco llega a "
        "{cfg.corte_saturacion:g} con la pendiente de hora pico, según la regresión del ratio sobre los mm/h y la lluvia en hora pico controlando la hora, "
        "solo con horas de pago normal (errores agrupados por fecha). Es estimable, con su IC dentro de la lluvia observada, en "
        "{P3.n_umbral_estimable} de las {E0.zonas} zonas; {P3.detalle_motivos} Tipo de umbral para el módulo siguiente: {P3.tipo_umbral}. {P3.lectura_umbral} "
        "La lluvia moderada o fuerte suma {P3.dias_lluvia} días, y esa muestra {P3.lectura_muestra}."))
    conclusion("P3.variacion", (
        "**Variación de la proyección.** La función da el ratio promedio; cada hora real se aparta de él. En situación de alerta (llueve y la "
        "función proyecta {cfg.corte_saturacion:g} o más; {P3.alerta.n} zona-horas con pago normal en {P3.alerta.dias} días) el ratio real quedó "
        "como mucho {P3.variacion_proyeccion_pct.p80:+.0f} % sobre el proyectado en {P3.de_cada_diez.p80} de cada diez horas "
        "(IC {P3.variacion_proyeccion_pct.p80|ic:+.0f}) y {P3.variacion_proyeccion_pct.p90:+.0f} % en {P3.de_cada_diez.p90} de cada diez "
        "(IC {P3.variacion_proyeccion_pct.p90|ic:+.0f}); la mediana, {P3.alerta.mediana_variacion_pct:+.0f} %. Para que la zona quede bajo "
        "{cfg.corte_saturacion:g} con esa confianza, el módulo siguiente apunta al corte dividido entre uno más la variación: un ratio de "
        "{P3.objetivo_ratio.p80:.2f} o de {P3.objetivo_ratio.p90:.2f}. Precaución: son {P3.alerta.dias} días de lluvia y el IC es ancho."))
    conclusion("P3.modulo", (
        "**Para el módulo siguiente.** Ratio esperado por zona, hora y tramo: {P3.n_celdas_ratio_esperado:,} celdas ({E0.zonas} zonas, {P3.n_horas} horas, "
        "{P3.n_tramos} tramos), cada una con la mediana en seco con pago normal de su zona-hora (de {P3.base_n_min} a {P3.base_n_max} filas por celda) "
        "más el efecto de la lluvia del tramo y, en las zonas más sensibles con lluvia moderada o fuerte, su diferencia frente al resto. Zonas "
        "secundarias: hasta {cfg.n_secundarias} por zona, las más cercanas de su mismo grupo y a no más de {cfg.dist_max_secundaria_km:g} km. "
        "{P3.lectura_secundarias}"))

# ==================== p4
def p4():
    """P4 · calibración del earnings en el mes."""
    global d
    # Clase de cada zona-hora (plan 1.5): ratio esperado sin incentivo = mediana en seco con pago normal de la zona-hora + efecto de la lluvia de P2
    CLASES_P4 = {"Ineficiente": "ineficiente", "Justificado": "justificado", "Sub-inversión": "subinversion", "Calibrada": "calibrada"}
    base_sin_incentivo_p4 = d[(d.tramo == "Seco") & (d.nivel == "Normal")].groupby(["ZONE", "HOUR"]).ratio.median().rename("r_sn")
    d = d.drop(columns=[c for c in ("r_sn", "esperado", "clase") if c in d.columns]).join(base_sin_incentivo_p4, on=["ZONE", "HOUR"])
    efecto_p4 = {t: 0.0 if t == "Seco" else hallazgos[f"P2.efecto_lluvia.{t.lower()}"].valor for t in TRAMOS}
    d["esperado"] = d.r_sn + d.tramo.astype(str).map(efecto_p4)
    sin_esperado_p4 = d[d.pago_extra & d.esperado.isna()]
    if len(sin_esperado_p4):
        raise ValueError(f"{len(sin_esperado_p4)} zona-horas con pago extra no tienen ratio esperado porque su zona-hora no tiene filas en seco con pago normal: "
                         f"{sorted({(z, int(h)) for z, h in zip(sin_esperado_p4.ZONE, sin_esperado_p4.HOUR)})}; P4 no puede clasificarlas")
    d["clase"] = np.select([d.pago_extra & (d.esperado <= CORTE_INEFICIENTE), d.pago_extra, d.sat], list(CLASES_P4)[:3], default=list(CLASES_P4)[3])

    ineficiente_p4 = d.clase == "Ineficiente"
    subinversion_p4 = d.clase == "Sub-inversión"
    total_p4 = float(d.extra.sum())
    if total_p4 <= 0:
        raise ValueError("No hay pago extra en el mes: P4 no tiene nada que calibrar")
    registrar("P4.mxn_extra_total", total_p4)
    registrar("P4.mxn_ineficiente", float(d.extra[ineficiente_p4].sum()))
    for nivel in NIVELES[1:]:
        registrar(f"P4.mxn_ineficiente.{nivel.lower()}", float(d.extra[ineficiente_p4 & (d.nivel == nivel)].sum()))
    registrar("P4.mxn_justificado", float(d.extra[d.clase == "Justificado"].sum()))
    registrar("P4.pct_ineficiente", hallazgos["P4.mxn_ineficiente"] / total_p4)
    registrar("P4.pct_justificado", hallazgos["P4.mxn_justificado"] / total_p4)
    registrar("P4.pct_regla_anterior", float(d.extra[d.pago_extra & (d.ratio <= CORTE_INEFICIENTE)].sum()) / total_p4)   # solo para el contraste del texto
    for clase, clave in CLASES_P4.items():
        registrar(f"P4.zh.{clave}", int((d.clase == clase).sum()))
    registrar("P4.zh_subinversion", hallazgos["P4.zh.subinversion"])
    registrar("P4.zh_pago_extra", int(d.pago_extra.sum()))
    registrar("P4.n_zona_horas", int(len(d)))
    inef_mxn_p4 = hallazgos["P4.mxn_ineficiente"]
    registrar("P4.pct_ineficiente_alto", hallazgos["P4.mxn_ineficiente.alto"] / inef_mxn_p4 if inef_mxn_p4 else 0.0)
    registrar("P4.pct_ineficiente_fuera_pico", float(d.extra[ineficiente_p4 & ~d.pico].sum()) / inef_mxn_p4 if inef_mxn_p4 else 0.0)
    registrar("P4.pct_subinversion_en_pico", float(d.pico[subinversion_p4].mean()) if subinversion_p4.any() else 0.0)

    # Días: MXN por clase y origen, zona-horas en sub-inversión y tramo máximo de lluvia; las sumas por día cuadran con el mes
    dia_clave_p4 = pd.to_datetime(d.DATE)
    fechas_p4 = pd.DatetimeIndex(sorted(dia_clave_p4.unique()))


    def suma_por_dia_p4(mascara, valores):
        return valores[mascara].groupby(dia_clave_p4[mascara]).sum().reindex(fechas_p4, fill_value=0.0)


    dia_p4 = pd.DataFrame(index=fechas_p4)
    dia_p4["ineficiente_recargo"] = suma_por_dia_p4(ineficiente_p4 & (d.nivel == "Recargo"), d.extra)
    dia_p4["ineficiente_alto"] = suma_por_dia_p4(ineficiente_p4 & (d.nivel == "Alto"), d.extra)
    dia_p4["justificado"] = suma_por_dia_p4(d.clase == "Justificado", d.extra)
    dia_p4["mxn_ineficiente"] = dia_p4.ineficiente_recargo + dia_p4.ineficiente_alto
    dia_p4["zh_subinversion"] = suma_por_dia_p4(subinversion_p4, subinversion_p4.astype(int)).astype(int)
    dia_p4["tramo_max"] = d.tramo.cat.codes.groupby(dia_clave_p4).max().map(dict(enumerate(TRAMOS))).reindex(fechas_p4)
    dia_p4["dow"] = fechas_p4.day_of_week.to_numpy()
    dia_p4["dia_mes"] = fechas_p4.day.to_numpy()
    dia_p4["fin_de_semana"] = dia_p4.dow.isin(DOW_FIN_DE_SEMANA_P4)
    dia_p4["resaltada"] = dia_p4.zh_subinversion >= RESALTE_SUBINVERSION
    con_inef_p4 = dia_p4.mxn_ineficiente > 0

    meses_p4 = sorted({(f.year, f.month) for f in fechas_p4})
    registrar("P4.mes", " – ".join(f"{MESES_ES[m - 1]} de {a}" for a, m in meses_p4))
    registrar("P4.n_dias", len(fechas_p4))
    registrar("P4.dias_ineficiente", int(con_inef_p4.sum()))
    registrar("P4.fechas_ineficiente", tuple(f.strftime("%Y-%m-%d") for f in dia_p4.index[con_inef_p4]))
    registrar("P4.dias_resaltados", tuple(f.strftime("%Y-%m-%d") for f in dia_p4.index[dia_p4.resaltada]))
    registrar("P4.n_dias_resaltados", int(dia_p4.resaltada.sum()))
    registrar("P4.max_zh_subinversion_dia", int(dia_p4.zh_subinversion.max()))
    registrar("P4.dia_max_subinversion", dia_p4.zh_subinversion.idxmax().strftime("%Y-%m-%d"))


    def lista_dias_p4(fechas):
        # «3, 7 y 14 de marzo de 2024»: sin mes en cada día si todo el mes cabe en uno
        if not len(fechas):
            return "ninguno"
        un_mes = len(meses_p4) == 1
        partes = [str(f.day) if un_mes else f"{f.day} de {MESES_ES[f.month - 1]}" for f in fechas]
        return _lista_en_texto(partes, "") + (f" de {hallazgos['P4.mes']}" if un_mes else "")


    # Horas: MXN ineficiente y zona-horas en sub-inversión por día × hora, sumados de las zonas (base del calendario)
    def matriz_por_dia_hora_p4(mascara, valores):
        suma = valores[mascara].groupby([dia_clave_p4[mascara], d.HOUR[mascara]]).sum().unstack(fill_value=0)
        return suma.reindex(index=fechas_p4, columns=range(HORAS_DIA_P4), fill_value=0)


    mxn_dia_hora_p4 = matriz_por_dia_hora_p4(ineficiente_p4, d.extra).astype(float)
    zh_dia_hora_p4 = matriz_por_dia_hora_p4(subinversion_p4, pd.Series(1, index=d.index)).astype(int)
    horas_activas_p4 = (mxn_dia_hora_p4 > 0).sum(axis=1)[con_inef_p4]
    registrar("P4.horas_ineficiente", tuple(int(h) for h in mxn_dia_hora_p4.columns[(mxn_dia_hora_p4 > 0).any(axis=0)]))
    registrar("P4.horas_por_dia_ineficiente", float(horas_activas_p4.median()) if len(horas_activas_p4) else 0.0)
    registrar("P4.concentracion", ("días enteros" if hallazgos["P4.horas_por_dia_ineficiente"] >= FRACCION_DIA_ENTERO_P4 * HORAS_DIA_P4 else "ciertas horas")
              if len(horas_activas_p4) else "sin gasto ineficiente")

    # Patrones (plan P4): inercia, calendario y respuesta tardía; cada uno con su conteo o correlación y su veredicto
    def veredicto_patron(hay_indicio):
        return "indicio" if hay_indicio else "no se observa"


    # Inercia: día seco con MXN ineficiente y lluvia en alguno de los días previos de la ventana
    llueve_p4 = dia_p4.tramo_max != "Seco"
    inercia_p4 = [f for f in dia_p4.index[con_inef_p4]
                  if not llueve_p4[f] and any(bool(llueve_p4.get(f - pd.Timedelta(days=k), False)) for k in range(1, VENTANA_INERCIA_DIAS_P4 + 1))]
    registrar("P4.patron.inercia", len(inercia_p4))
    registrar("P4.patron.inercia.fechas", tuple(f.strftime("%Y-%m-%d") for f in inercia_p4))
    registrar("P4.patron.inercia.veredicto", veredicto_patron(len(inercia_p4) >= MIN_DIAS_PATRON_P4))

    # Calendario: días con MXN ineficiente en fin de semana o en los días fijos, frente a la proporción de esos días en el mes
    fijo_p4 = dia_p4.dia_mes.isin(DIAS_FIJOS_P4)
    calendario_p4 = fijo_p4 | dia_p4.fin_de_semana
    n_calendario_p4 = int((con_inef_p4 & calendario_p4).sum())
    registrar("P4.patron.calendario", n_calendario_p4)
    registrar("P4.patron.calendario.fines_de_semana", int((con_inef_p4 & dia_p4.fin_de_semana).sum()))
    registrar("P4.patron.calendario.dias_fijos", int((con_inef_p4 & fijo_p4).sum()))
    registrar("P4.patron.calendario.pct_ineficientes", n_calendario_p4 / hallazgos["P4.dias_ineficiente"] if hallazgos["P4.dias_ineficiente"] else 0.0)
    registrar("P4.patron.calendario.pct_base", float(calendario_p4.mean()))
    registrar("P4.patron.calendario.veredicto", veredicto_patron(
        n_calendario_p4 >= MIN_DIAS_PATRON_P4 and hallazgos["P4.patron.calendario.pct_ineficientes"] > hallazgos["P4.patron.calendario.pct_base"]))

    # Respuesta tardía: earnings en t vs. ratio en t−k (k = 0 es la misma hora), ambos frente a la mediana de su zona-hora
    serie_p4 = d[["ZONE", "HOUR", "ts", "EARNINGS", "ratio"]].copy()
    serie_p4["dev_pago"] = serie_p4.EARNINGS - serie_p4.groupby(["ZONE", "HOUR"]).EARNINGS.transform("median")
    serie_p4["dev_ratio"] = serie_p4.ratio - serie_p4.groupby(["ZONE", "HOUR"]).ratio.transform("median")
    n_pares_p4 = {}
    for k in range(K_RESPUESTA_TARDIA_P4 + 1):
        previo = serie_p4[["ZONE", "ts", "dev_ratio"]].assign(ts=serie_p4.ts + pd.Timedelta(hours=k)).rename(columns={"dev_ratio": "previo"})
        pares = serie_p4[["ZONE", "ts", "dev_pago"]].merge(previo, on=["ZONE", "ts"]).dropna()
        registrar(f"P4.patron.respuesta_tardia.corr.{k}", float(pares.dev_pago.corr(pares.previo)))
        n_pares_p4[k] = int(len(pares))
    mejor_k_p4 = max(range(1, K_RESPUESTA_TARDIA_P4 + 1), key=lambda k: hallazgos[f"P4.patron.respuesta_tardia.corr.{k}"])
    registrar("P4.patron.respuesta_tardia", hallazgos[f"P4.patron.respuesta_tardia.corr.{mejor_k_p4}"])
    registrar("P4.patron.respuesta_tardia.k", mejor_k_p4)
    registrar("P4.patron.respuesta_tardia.n", n_pares_p4[mejor_k_p4])
    registrar("P4.patron.respuesta_tardia.corr_misma_hora", hallazgos["P4.patron.respuesta_tardia.corr.0"])
    registrar("P4.patron.respuesta_tardia.veredicto", veredicto_patron(
        hallazgos["P4.patron.respuesta_tardia"] >= CORR_MIN_RESPUESTA_TARDIA_P4
        and hallazgos["P4.patron.respuesta_tardia"] > hallazgos["P4.patron.respuesta_tardia.corr_misma_hora"]))
    patrones_p4 = ("inercia", "calendario", "respuesta_tardia")
    registrar("P4.patrones_con_indicio", tuple(p for p in patrones_p4 if hallazgos[f"P4.patron.{p}.veredicto"] == "indicio"))

    # Veredicto de la hipótesis y lecturas de los hallazgos (los números los pone `rellenar` o salen de los hallazgos)
    def dias_txt_p4(n):
        return f"{n} día" if n == 1 else f"{n} días"


    hay_gasto_p4, hay_subinversion_p4 = hallazgos["P4.dias_ineficiente"] > 0, hallazgos["P4.zh_subinversion"] > 0
    registrar("P4.veredicto", "se confirma" if hay_gasto_p4 or hay_subinversion_p4 else "se descarta")
    registrar("P4.frase_veredicto", f"{hallazgos['P4.veredicto']} que el earnings no {'está' if hay_gasto_p4 or hay_subinversion_p4 else 'esté'} bien calibrado")

    fechas_ineficiente_p4 = dia_p4.index[con_inef_p4]
    registrar("P4.lectura_dias", (
        f"Los días con MXN ineficiente son {lista_dias_p4(fechas_ineficiente_p4)}: "
        + "; ".join(f"el {f.day} ({dia_p4.at[f, 'mxn_ineficiente']:,.0f} MXN)" for f in fechas_ineficiente_p4)
        + f". El {hallazgos['P4.pct_ineficiente_alto']:.0%} del MXN ineficiente es de nivel alto y el {hallazgos['P4.pct_ineficiente_fuera_pico']:.0%} cayó fuera de hora pico."
        if hay_gasto_p4 else "Ningún día tuvo MXN ineficiente."))
    registrar("P4.lectura_subinversion", (
        f"{hallazgos['P4.zh_subinversion']:,} zona-horas estuvieron saturadas sin pago extra, el {hallazgos['P4.pct_subinversion_en_pico']:.0%} de ellas en hora pico. "
        + (f"{dias_txt_p4(hallazgos['P4.n_dias_resaltados'])} llegan a {RESALTE_SUBINVERSION} o más ({lista_dias_p4(dia_p4.index[dia_p4.resaltada])}); "
           f"el máximo es de {hallazgos['P4.max_zh_subinversion_dia']} zona-horas, el {pd.Timestamp(hallazgos['P4.dia_max_subinversion']).day}."
           if hallazgos["P4.n_dias_resaltados"] else f"Ningún día llega a {RESALTE_SUBINVERSION}; el máximo es de {hallazgos['P4.max_zh_subinversion_dia']} zona-horas.")
        if hay_subinversion_p4 else "No hay zona-horas saturadas sin pago extra."))
    registrar("P4.lectura_concentracion", (
        "Sin gasto ineficiente no hay horas que ubicar." if not hay_gasto_p4 else
        f"En los {dias_txt_p4(hallazgos['P4.dias_ineficiente'])} con MXN ineficiente, el gasto ocupa una mediana de {hallazgos['P4.horas_por_dia_ineficiente']:g} "
        f"de las {HORAS_DIA_P4} horas del día, en las horas {_lista_en_texto(hallazgos['P4.horas_ineficiente'], '')}: son {hallazgos['P4.concentracion']}. "
        f"El {hallazgos['P4.pct_subinversion_en_pico']:.0%} de las zona-horas en sub-inversión cae en hora pico."))
    registrar("P4.lectura_inercia", (
        f"Inercia: {hallazgos['P4.patron.inercia.veredicto']}. {dias_txt_p4(hallazgos['P4.patron.inercia'])} con MXN ineficiente fueron secos con lluvia en alguno de "
        f"los {VENTANA_INERCIA_DIAS_P4} días anteriores ({lista_dias_p4(inercia_p4)}); se piden al menos {MIN_DIAS_PATRON_P4} para llamarlo patrón."))
    registrar("P4.lectura_calendario", (
        f"Calendario: {hallazgos['P4.patron.calendario.veredicto']}. De los {dias_txt_p4(hallazgos['P4.dias_ineficiente'])} con MXN ineficiente, "
        f"{hallazgos['P4.patron.calendario']} fueron fin de semana o día {_lista_en_texto(DIAS_FIJOS_P4, '')} "
        f"({hallazgos['P4.patron.calendario.pct_ineficientes']:.0%}), frente al {hallazgos['P4.patron.calendario.pct_base']:.0%} de los días del mes que lo son."))
    registrar("P4.lectura_respuesta_tardia", (
        f"Respuesta tardía: {hallazgos['P4.patron.respuesta_tardia.veredicto']}. La correlación del earnings con el ratio de {hallazgos['P4.patron.respuesta_tardia.k']} h antes "
        f"(el mejor rezago de {K_RESPUESTA_TARDIA_P4}, {hallazgos['P4.patron.respuesta_tardia.n']:,} pares) es {formatear(hallazgos['P4.patron.respuesta_tardia'], '+.2f')}, "
        f"frente a {formatear(hallazgos['P4.patron.respuesta_tardia.corr_misma_hora'], '+.2f')} con el ratio de la misma hora; se pide al menos "
        f"{CORR_MIN_RESPUESTA_TARDIA_P4:g} y que supere a la de la misma hora."))
    registrar("P4.lectura_muestra_patrones", (
        f"La correlación usa {hallazgos['P4.patron.respuesta_tardia.n']:,} pares zona-hora, pero "
        + (f"la lluvia es idéntica en las {hallazgos['E0.zonas']} zonas y " if hallazgos["E0.lluvia_igual_en_zonas"] else "")
        + f"el mes tiene solo {hallazgos['P4.n_dias']} días, así que los pares no son independientes; inercia y calendario son conteos sobre esos {hallazgos['P4.n_dias']} días."))
    con_indicio_p4 = hallazgos["P4.patrones_con_indicio"]
    registrar("P4.lectura_hipotesis", (
        (f"Hay {dias_txt_p4(hallazgos['P4.dias_ineficiente'])} con pago extra donde, sin el incentivo, el ratio esperado ya era ≤ {CORTE_INEFICIENTE:g}: "
         f"{hallazgos['P4.mxn_ineficiente']:,.0f} MXN, el {hallazgos['P4.pct_ineficiente']:.0%} del pago extra del mes. " if hay_gasto_p4 else
         "Ningún día tuvo pago extra donde, sin el incentivo, el ratio esperado ya fuera ≤ " f"{CORTE_INEFICIENTE:g}. ")
        + (f"Además, {hallazgos['P4.zh_subinversion']:,} zona-horas quedaron saturadas sin pago extra. " if hay_subinversion_p4 else "No hubo zona-horas saturadas sin pago extra. ")
        + ("De los tres patrones, solo hay indicio de " + _lista_en_texto([p.replace("_", " ") for p in con_indicio_p4], "") + "." if con_indicio_p4
           else "Ninguno de los tres patrones (inercia, calendario, respuesta tardía) se observa.")))

    # Figura 1 · MXN por día: barras apiladas en una sola escala, franja superior sin eje de valores (tramo máximo de lluvia y zona-horas en sub-inversión)
    ORIGENES_P4 = (("ineficiente_recargo", "Ineficiente · recargo", C_NIVEL["Recargo"]),
                   ("ineficiente_alto", "Ineficiente · nivel alto", C_NIVEL["Alto"]),
                   ("justificado", "Pago extra justificado", VERDE_JUSTIFICADO))
    datos_dia_p4 = pd.DataFrame({"fecha": [f.strftime("%Y-%m-%d") for f in dia_p4.index], "dia_semana": dia_p4.dow.to_numpy(),
                                 **{col: dia_p4[col].to_numpy() for col, _, _ in ORIGENES_P4},
                                 "zh_subinversion": dia_p4.zh_subinversion.to_numpy(), "tramo_max": dia_p4.tramo_max.to_numpy(),
                                 "fin_de_semana": dia_p4.fin_de_semana.to_numpy(), "resaltada": dia_p4.resaltada.to_numpy()})
    x_p4 = np.arange(len(dia_p4))

    fig, (axt, ax) = plt.subplots(2, 1, figsize=TAM_DIA_A_DIA_P4, sharex=True,
                                  gridspec_kw={"height_ratios": PROPORCION_FRANJA_P4, "hspace": ESPACIO_FRANJA_P4})
    for i, fila in enumerate(dia_p4.itertuples()):
        if fila.fin_de_semana:
            for eje in (axt, ax):
                eje.axvspan(i - 0.5, i + 0.5, color=C_FIN_DE_SEMANA, lw=0, zorder=0)
        if fila.tramo_max != "Seco":
            axt.add_patch(Rectangle((i - RECT_LLUVIA_P4[2] / 2, RECT_LLUVIA_P4[0]), RECT_LLUVIA_P4[2], RECT_LLUVIA_P4[1], color=C_TRAMO[fila.tramo_max], lw=0))
        axt.text(i, 0, str(fila.zh_subinversion), ha="center", va="center", fontsize=8,
                 color=VIOLETA if fila.resaltada else TINTA2, fontweight="bold" if fila.resaltada else "normal")
    axt.set_ylim(*LIMITES_FRANJA_P4)
    axt.set_yticks([0, 1], ["Zona-horas saturadas\nsin pago extra", "Lluvia (tramo máx.)"], fontsize=8.5)
    axt.grid(False)
    for borde in axt.spines.values():
        borde.set_visible(False)
    axt.tick_params(length=0)
    fondo_p4 = np.zeros(len(dia_p4))
    for col, etiqueta, color in ORIGENES_P4:
        ax.bar(x_p4, dia_p4[col].to_numpy(), bottom=fondo_p4, color=color, width=ANCHO_BARRA_P4, label=etiqueta, edgecolor=BLANCO, lw=1)
        fondo_p4 = fondo_p4 + dia_p4[col].to_numpy()
    ax.set_xticks(x_p4, [f"{f.day}\n{DIAS_SEMANA_ES[f.day_of_week]}" for f in dia_p4.index], fontsize=8)
    ax.set_xlim(-0.6, len(dia_p4) - 0.4)
    ax.yaxis.set_major_formatter(StrMethodFormatter("{x:,.0f}"))
    ax.grid(axis="x", visible=False)
    ax.set_ylabel(f"MXN pagados sobre el rango normal (> {hallazgos["E0.rango_normal.maximo"]:g})")
    ax.set_xlabel(f"{hallazgos['P4.mes'].capitalize()} · fondo gris = fin de semana")
    ax.legend(handles=[Patch(color=c, label=e) for _, e, c in ORIGENES_P4] + [Patch(color=C_TRAMO[t], label=f"Lluvia {t.lower()}") for t in TRAMOS[1:]],
              loc="upper center", bbox_to_anchor=(0.5, -0.2), ncol=3)
    fig.suptitle(f"P4: {hallazgos['P4.frase_veredicto']}: el {hallazgos['P4.pct_ineficiente']:.0%} del pago extra fue ineficiente y "
                 f"{hallazgos['P4.zh_subinversion']:,} zona-horas saturadas no tuvieron pago extra",
                 x=X_TEXTOS_P4, y=POS_TEXTOS_DIA_P4[0], ha="left", fontweight="bold", fontsize=12)
    fig.text(X_TEXTOS_P4, POS_TEXTOS_DIA_P4[1],
             f"Ineficiente = pago extra donde, sin el incentivo, el ratio esperado ya era ≤ {CORTE_INEFICIENTE:g} (misma zona-hora en seco con pago normal + efecto de la lluvia de P2): "
             f"{hallazgos['P4.mxn_ineficiente']:,.0f} de {hallazgos['P4.mxn_extra_total']:,.0f} MXN. Con la regla anterior (ratio observado) saldría {hallazgos['P4.pct_regla_anterior']:.0%}.\n"
             f"MXN = (EARNINGS − {hallazgos["E0.rango_normal.maximo"]:g}) × pedidos de las {hallazgos['E0.zonas']} zonas · N = {hallazgos['P4.n_zona_horas']:,} zona-horas, {hallazgos['P4.n_dias']} días. "
             f"Franja superior: tramo máximo de lluvia del día y zona-horas saturadas sin pago extra (resaltadas desde {RESALTE_SUBINVERSION}).",
             ha="left", va="top", fontsize=9, color=TINTA2, linespacing=1.5)
    fig.subplots_adjust(**MARGENES_DIA_A_DIA_P4)
    figura("p4_dia_a_dia", datos_dia_p4, fig)

    # Figura 2 · calendario día × hora en dos paneles, con las cantidades sumadas de las zonas (cuadran con las barras y la franja de la figura anterior)
    datos_cal_p4 = pd.DataFrame({"fecha": np.repeat([f.strftime("%Y-%m-%d") for f in fechas_p4], HORAS_DIA_P4), "hora": np.tile(np.arange(HORAS_DIA_P4), len(fechas_p4)),
                                 "mxn_ineficiente": mxn_dia_hora_p4.to_numpy().ravel(), "zh_subinversion": zh_dia_hora_p4.to_numpy().ravel()})
    PANELES_P4 = ((mxn_dia_hora_p4, MAPA_INEFICIENTE, "MXN pagados de más (ineficiente)", "MXN (suma de las zonas)"),
                  (zh_dia_hora_p4, MAPA_SUBINVERSION, "Sub-inversión: saturadas sin pago extra", f"Zona-horas (de {hallazgos['E0.zonas']})"))
    fig, axs = plt.subplots(1, 2, figsize=TAM_CALENDARIO_P4, sharey=True)
    for ax, (matriz, mapa, titulo_panel, etiqueta) in zip(axs, PANELES_P4):
        celdas_p4 = matriz.to_numpy(dtype=float).copy()
        celdas_p4[celdas_p4 == 0] = np.nan                       # nada que reportar: se deja en gris
        imagen_p4 = ax.imshow(celdas_p4, cmap=mapa, aspect="auto", vmin=0)
        ax.set_facecolor(C_SIN_DATO)
        ax.grid(False)
        ax.set_xticks(range(HORAS_DIA_P4), [str(h) for h in range(HORAS_DIA_P4)], fontsize=8)
        ax.set_xlabel("Hora del día")
        ax.set_title(titulo_panel, fontsize=11)
        barra = fig.colorbar(imagen_p4, ax=ax, pad=0.02, shrink=0.8)
        barra.set_label(etiqueta)
        barra.outline.set_visible(False)
    axs[0].set_yticks(range(len(fechas_p4)), [f"{f.day} {DIAS_SEMANA_ES[f.day_of_week]}" for f in fechas_p4], fontsize=7)
    fig.suptitle(f"P4: lo ineficiente se concentra en {hallazgos['P4.concentracion']} (mediana de {hallazgos['P4.horas_por_dia_ineficiente']:g} h por día afectado) "
                 f"y el {hallazgos['P4.pct_subinversion_en_pico']:.0%} de la sub-inversión cae en hora pico",
                 x=X_TEXTOS_P4, y=POS_TEXTOS_CALENDARIO_P4[0], ha="left", fontweight="bold", fontsize=12)
    fig.text(X_TEXTOS_P4, POS_TEXTOS_CALENDARIO_P4[1],
             f"Cantidades sumadas de las {hallazgos['E0.zonas']} zonas por día y hora: coinciden con las barras y la franja de la gráfica por día. Gris = nada que reportar. "
             f"N = {hallazgos['P4.n_zona_horas']:,} zona-horas, {hallazgos['P4.n_dias']} días.",
             ha="left", va="top", fontsize=9, color=TINTA2)
    fig.subplots_adjust(**MARGENES_CALENDARIO_P4)
    figura("p4_calendario_clase", datos_cal_p4, fig)

    conclusion("P4.hipotesis", (
        "**Calibración del earnings: {P4.frase_veredicto}.** {P4.lectura_hipotesis}"))
    conclusion("P4.gasto", (
        "**Gasto ineficiente.** Del pago extra del mes ({P4.mxn_extra_total:,.0f} MXN sobre el rango normal de hasta {E0.rango_normal.maximo:g}), "
        "{P4.mxn_ineficiente:,.0f} MXN ({P4.pct_ineficiente:.0%}) fueron ineficientes ({P4.mxn_ineficiente.recargo:,.0f} de recargo y "
        "{P4.mxn_ineficiente.alto:,.0f} de nivel alto) y {P4.mxn_justificado:,.0f} MXN ({P4.pct_justificado:.0%}) fueron pago extra justificado. "
        "{P4.lectura_dias} Con la regla anterior (ratio observado ≤ {cfg.corte_ineficiente:g} con pago extra) saldría "
        "{P4.pct_regla_anterior:.0%}, frente al {P4.pct_ineficiente:.0%} con el ratio esperado sin incentivo. Precaución: la unidad son los {P4.n_dias} días del mes, y el efecto de la lluvia que entra en el ratio esperado es el valor puntual de la regresión de la lluvia."))
    conclusion("P4.subinversion", (
        "**Sub-inversión.** {P4.lectura_subinversion}"))
    conclusion("P4.concentracion", (
        "**Días u horas.** {P4.lectura_concentracion}"))
    conclusion("P4.patrones", (
        "**Patrones.** {P4.lectura_inercia} {P4.lectura_calendario} {P4.lectura_respuesta_tardia} Ningún patrón lleva IC. {P4.lectura_muestra_patrones}"))

# ==================== p5
VEREDICTOS_P5 = ("se confirma", "tendencia, no concluyente", "se descarta")


def veredicto_interaccion(p, alfa, n_fiables, n_total):
    """Se confirma solo si la prueba rechaza y todas las celdas que identifican la interacción son fiables;
    si rechaza pero alguna no lo es, es una tendencia; si no rechaza, se descarta."""
    if p >= alfa:
        return VEREDICTOS_P5[2]
    return VEREDICTOS_P5[0] if n_fiables == n_total else VEREDICTOS_P5[1]


def p5():
    """P5 · earnings y repartidores."""
    # Regresiones de interacción y agrupada: efecto en % de los repartidores y en unidades del ratio, por nivel y tramo
    p5 = d.copy()
    p5["log_rt"] = np.log(p5.CONNECTED_RT.where(p5.CONNECTED_RT > 0))
    registrar("P5.filas_sin_repartidores", int(p5.log_rt.isna().sum()))
    z_p5 = float(stats.norm.ppf(1 - (1 - NIVEL_IC) / 2))
    EN_PCT = {"log_rt": True, "ratio": False}      # el efecto sobre los repartidores va en %, el del ratio en sus unidades


    def nombre_nivel(nivel):
        return f"C(nivel)[T.{nivel}]"


    def nombre_tramo(tramo):
        return f"C(tramo)[T.{tramo}]"


    def pesos_celda(nivel, tramo, relativo):
        """Coeficientes de la combinación lineal: el nivel frente a Normal en su tramo, o (relativo) la celda frente a seco con pago normal."""
        pesos = {}
        if nivel != NIVELES[0]:
            pesos[nombre_nivel(nivel)] = 1.0
        if relativo and tramo != TRAMOS[0]:
            pesos[nombre_tramo(tramo)] = 1.0
        if nivel != NIVELES[0] and tramo != TRAMOS[0]:
            pesos[f"{nombre_nivel(nivel)}:{nombre_tramo(tramo)}"] = 1.0
        return pesos


    def estimar_p5(modelo, pesos, celda, en_pct):
        """Combinación lineal de coeficientes como Estimacion; en % usa (exp(β) − 1) × 100 y el método delta para el error.
        Sin IC si la celda tiene menos días o filas que el mínimo (o si es la referencia); `significativo` solo con IC."""
        faltan = [n for n in pesos if n not in modelo.params.index]
        if faltan:
            raise KeyError(f"El modelo no tiene los coeficientes {faltan}")
        w = pd.Series(0.0, index=modelo.params.index)
        for nombre, peso in pesos.items():
            w[nombre] = peso
        b, error = float(w @ modelo.params), float(np.sqrt(w @ modelo.cov_params() @ w))
        valor, se = (100 * np.expm1(b), 100 * np.exp(b) * error) if en_pct else (b, error)
        n, dias = int(len(celda)), int(celda.DATE.nunique())
        if not pesos or dias < MIN_DIAS_IC or n < MIN_FILAS_CELDA_P5:
            return Estimacion(float(valor), None, None, n=n, dias=dias, significativo=None)
        inferior, superior = float(valor - z_p5 * se), float(valor + z_p5 * se)
        return Estimacion(float(valor), inferior, superior, n=n, dias=dias, significativo=not (inferior <= 0 <= superior))


    def fiable_p5(celda):
        return celda.DATE.nunique() >= MIN_DIAS_IC and len(celda) >= MIN_FILAS_CELDA_P5


    filas_p5, panel_de = [], {"log_rt": "rt_pct", "ratio": "ratio"}
    for y, panel in panel_de.items():
        datos_y = p5.dropna(subset=[y])
        modelo = ols_agrupada(FORMULA_INTERACCION_P5.format(y=y), datos_y)
        nombres_inter = [n for n in modelo.params.index if ":" in n]
        R = np.zeros((len(nombres_inter), len(modelo.params)))
        for fila, nombre in enumerate(nombres_inter):
            R[fila, list(modelo.params.index).index(nombre)] = 1.0
        prueba = modelo.wald_test(R, use_f=False, scalar=True)
        registrar("P5.lineas_paralelas" + ("" if y == "log_rt" else "_ratio"), float(prueba.pvalue))
        registrar("P5.terminos_interaccion" + ("" if y == "log_rt" else "_ratio"), len(nombres_inter))
        for nivel in NIVELES:
            for tramo in TRAMOS:
                celda = datos_y[(datos_y.nivel == nivel) & (datos_y.tramo == tramo)]
                rel = estimar_p5(modelo, pesos_celda(nivel, tramo, True), celda, EN_PCT[y])
                registrar(f"P5.celda.{panel}.{nivel.lower()}.{tramo.lower()}", rel)
                if y == "log_rt":
                    registrar(f"P5.celda_fiable.{nivel.lower()}.{tramo.lower()}", bool(fiable_p5(celda)))
                filas_p5.append({"panel": panel, "nivel": nivel, "tramo": tramo, "valor": rel.valor, "ic_inferior": rel.ic_inferior,
                                 "ic_superior": rel.ic_superior, "n": rel.n, "dias": rel.dias, "fiable": bool(fiable_p5(celda))})
                if nivel != NIVELES[0]:
                    registrar(f"P5.efecto_{'rt_pct' if y == 'log_rt' else 'ratio'}.{nivel.lower()}.{tramo.lower()}",
                              estimar_p5(modelo, pesos_celda(nivel, tramo, False), celda, EN_PCT[y]))
        if y == "log_rt":
            registrar("P5.n_filas", int(modelo.nobs))
            registrar("P5.n_dias", int(datos_y.DATE.nunique()))
            agrupado = ols_agrupada(FORMULA_AGRUPADA_P5.format(y=y), datos_y)
            for nivel in NIVELES[1:]:
                registrar(f"P5.efecto_rt_pct_agrupado.{nivel.lower()}",
                          estimar_p5(agrupado, {nombre_nivel(nivel): 1.0}, datos_y[datos_y.nivel == nivel], True))
    datos_p5 = pd.DataFrame(filas_p5)
    extra_p5 = [(n, t) for n in NIVELES[1:] for t in TRAMOS]
    registrar("P5.celdas_extra", len(extra_p5))
    registrar("P5.celdas_extra_fiables", sum(hallazgos[f"P5.celda_fiable.{n.lower()}.{t.lower()}"] for n, t in extra_p5))
    registrar("P5.p_texto", "p < " + format(P_MINIMO_TEXTO_P5, "g") if hallazgos["P5.lineas_paralelas"] < P_MINIMO_TEXTO_P5
              else f"p = {hallazgos['P5.lineas_paralelas']:.3f}")
    registrar("P5.p_texto_ratio", "p < " + format(P_MINIMO_TEXTO_P5, "g") if hallazgos["P5.lineas_paralelas_ratio"] < P_MINIMO_TEXTO_P5
              else f"p = {hallazgos['P5.lineas_paralelas_ratio']:.3f}")

    # Orden en el tiempo (pago en t, repartidores en t+1) y recargo en hora pico seca por zona
    p5["ts"] = pd.to_datetime(p5.DATE) + pd.to_timedelta(p5.HOUR, unit="h")
    siguiente = (p5[["ZONE", "ts", "log_rt", "nivel"]].assign(ts=p5.ts - pd.Timedelta(hours=1))
                 .rename(columns={"log_rt": "log_rt_sig", "nivel": "nivel_sig"}))
    pares = p5.merge(siguiente, on=["ZONE", "ts"]).dropna(subset=["log_rt", "log_rt_sig"])
    pares["extra"] = (pares.nivel != NIVELES[0]).astype(int)
    con_extra_p5 = pares[pares.extra == 1]
    for y, clave in (("log_rt_sig", "P5.desfase_t1"), ("log_rt", "P5.desfase_t0")):
        registrar(clave, estimar_p5(ols_agrupada(f"{y} ~ extra + C(tramo) + C(HOUR) + C(ZONE)", pares), {"extra": 1.0}, con_extra_p5, True))
    registrar("P5.desfase_pares", int(len(pares)))
    registrar("P5.desfase_persistencia", float((con_extra_p5.nivel_sig != NIVELES[0]).mean()))

    pico_seco = p5[(p5.tramo == "Seco") & p5.pico]
    base_normal = pico_seco[pico_seco.nivel == NIVELES[0]].groupby(["ZONE", "HOUR"]).CONNECTED_RT.mean().rename("base")
    con_base = pico_seco[pico_seco.nivel == NIVELES[1]].join(base_normal, on=["ZONE", "HOUR"]).dropna(subset=["base"])
    recargo_zona = con_base.groupby("ZONE").apply(lambda g: float(g.CONNECTED_RT.sum() / g.base.sum() - 1) * 100, include_groups=False)
    registrar("P5.recargo_pct_zona_min", float(recargo_zona.min()))
    registrar("P5.recargo_pct_zona_max", float(recargo_zona.max()))
    registrar("P5.recargo_pct_zona_min_zona", str(recargo_zona.idxmin()))
    registrar("P5.recargo_pct_zona_max_zona", str(recargo_zona.idxmax()))
    registrar("P5.n_zonas_recargo", int(len(recargo_zona)))

    # Veredicto de la hipótesis y lecturas de los hallazgos (los números los pone `rellenar` o salen de los hallazgos)
    alfa_p5 = 1 - NIVEL_IC
    registrar("P5.alfa", alfa_p5)
    celdas_inter_p5 = [(n, t) for n in NIVELES[1:] for t in TRAMOS[1:]]    # las celdas nivel × tramo con lluvia son las que identifican las interacciones
    registrar("P5.celdas_interaccion", len(celdas_inter_p5))
    registrar("P5.celdas_interaccion_fiables", sum(hallazgos[f"P5.celda_fiable.{n.lower()}.{t.lower()}"] for n, t in celdas_inter_p5))
    registrar("P5.dias_max_celda_interaccion", max(hallazgos[f"P5.efecto_rt_pct.{n.lower()}.{t.lower()}"].dias for n, t in celdas_inter_p5))
    registrar("P5.veredicto", veredicto_interaccion(hallazgos["P5.lineas_paralelas"], alfa_p5, hallazgos["P5.celdas_interaccion_fiables"], hallazgos["P5.celdas_interaccion"]))
    rechaza_p5 = hallazgos["P5.lineas_paralelas"] < alfa_p5
    registrar("P5.frase_veredicto", {
        VEREDICTOS_P5[0]: "se confirma que el efecto del pago depende de la lluvia",
        VEREDICTOS_P5[1]: "tendencia, no concluyente, a que el efecto del pago dependa de la lluvia",
        VEREDICTOS_P5[2]: "se descarta que el efecto del pago dependa de la lluvia"}[hallazgos["P5.veredicto"]])
    registrar("P5.frase_paralelas", "las líneas no son paralelas" if rechaza_p5 else "las líneas son paralelas")


    def dias_txt_p5(n):
        return f"{n} día" if n == 1 else f"{n} días"


    def texto_efecto_p5(e, formato="+.0f", unidad=" %"):
        """Valor de una Estimacion con su IC, o con los días de su celda si no lo tiene."""
        valor = f"{formatear(e.valor, formato)}{unidad}"
        if e.ic_inferior is None:
            return f"{valor} (sin IC: {dias_txt_p5(e.dias)}, {e.n:,} filas)"
        return f"{valor} [{formatear(e.ic_inferior, formato)}, {formatear(e.ic_superior, formato)}]"


    registrar("P5.lectura_hipotesis", (
        f"La prueba conjunta de las {hallazgos['P5.terminos_interaccion']} interacciones ({hallazgos['P5.p_texto']}, errores agrupados por fecha) "
        + ("rechaza" if rechaza_p5 else "no rechaza")
        + " que el efecto del pago sea el mismo en todos los tramos de lluvia: "
        + f"{hallazgos['P5.frase_paralelas']}. "
        + (f"Pero esas interacciones salen de celdas con lluvia que tienen como máximo {dias_txt_p5(hallazgos['P5.dias_max_celda_interaccion'])}: "
           f"solo {hallazgos['P5.celdas_interaccion_fiables']} de las {hallazgos['P5.celdas_interaccion']} llegan a {MIN_DIAS_IC} días y {MIN_FILAS_CELDA_P5} filas, "
           f"y con {hallazgos['P5.n_dias']} grupos la prueba asintótica puede rechazar de más; por eso es una tendencia y no una conclusión. "
           if hallazgos["P5.veredicto"] == VEREDICTOS_P5[1] else "")
        + f"En el ratio, la misma prueba da {hallazgos['P5.p_texto_ratio']}."))
    tramos_txt_p5 = {n: "; ".join(f"{t.lower()}: {texto_efecto_p5(hallazgos[f'P5.efecto_rt_pct.{n.lower()}.{t.lower()}'])}" for t in TRAMOS) for n in NIVELES[1:]}
    registrar("P5.lectura_recargo_por_tramo", tramos_txt_p5["Recargo"])
    registrar("P5.lectura_alto_por_tramo", tramos_txt_p5["Alto"])
    registrar("P5.lectura_ratio", (
        f"En el ratio, en seco el recargo lo cambia {texto_efecto_p5(hallazgos['P5.efecto_ratio.recargo.seco'], '+.2f', '')} "
        f"y el nivel alto {texto_efecto_p5(hallazgos['P5.efecto_ratio.alto.seco'], '+.2f', '')}."))

    fuerte_p5 = {n: (hallazgos[f"P5.efecto_rt_pct.{n.lower()}.fuerte"], hallazgos[f"P5.efecto_rt_pct.{n.lower()}.seco"]) for n in NIVELES[1:]}
    rel_fuerte_p5 = {n: (hallazgos[f"P5.celda.rt_pct.{n.lower()}.fuerte"], hallazgos[f"P5.celda.rt_pct.{n.lower()}.seco"]) for n in NIVELES[1:]}
    se_debilita = all(f.valor < s.valor for f, s in fuerte_p5.values())
    se_refuerza = all(f.valor > s.valor for f, s in fuerte_p5.values())
    mas_que_seco = all(f.valor > s.valor for f, s in rel_fuerte_p5.values())
    menos_que_seco = all(f.valor < s.valor for f, s in rel_fuerte_p5.values())
    registrar("P5.debilita_con_lluvia_fuerte", bool(se_debilita))
    fm_p5 = lambda e: formatear(e.valor, "+.0f")
    registrar("P5.lectura_fuerte", (
        "Frente al pago normal con la misma lluvia, "
        + ("con lluvia fuerte el efecto se debilita en ambos niveles, como esperaba la hipótesis" if se_debilita else
           "con lluvia fuerte el efecto no se debilita: es mayor que en seco en ambos niveles" if se_refuerza else
           "con lluvia fuerte el efecto no se debilita en los dos niveles a la vez")
        + f" (recargo {fm_p5(fuerte_p5['Recargo'][0])} % frente a {fm_p5(fuerte_p5['Recargo'][1])} % en seco; "
          f"nivel alto {fm_p5(fuerte_p5['Alto'][0])} % frente a {fm_p5(fuerte_p5['Alto'][1])} %). "
          f"Frente a seco con pago normal (la figura), con lluvia fuerte el recargo llega a {fm_p5(rel_fuerte_p5['Recargo'][0])} % y el nivel alto a "
          f"{fm_p5(rel_fuerte_p5['Alto'][0])} %, "
        + ("más" if mas_que_seco else "menos" if menos_que_seco else "ni más ni menos en los dos niveles")
        + f" que en seco ({fm_p5(rel_fuerte_p5['Recargo'][1])} % y {fm_p5(rel_fuerte_p5['Alto'][1])} %), porque con pago normal la lluvia fuerte ya resta "
          f"{formatear(abs(hallazgos['P5.celda.rt_pct.normal.fuerte'].valor), '.0f')} % de repartidores. "
          f"Las celdas de lluvia fuerte son de {dias_txt_p5(fuerte_p5['Recargo'][0].dias)} (recargo) y {dias_txt_p5(fuerte_p5['Alto'][0].dias)} (nivel alto), "
          f"{'con' if all(f.ic_inferior is not None for f, _ in fuerte_p5.values()) else 'sin'} IC."))
    recargo_seco_p5, alto_seco_p5 = hallazgos["P5.efecto_rt_pct.recargo.seco"], hallazgos["P5.efecto_rt_pct.alto.seco"]
    paso_p5 = alto_seco_p5.valor - recargo_seco_p5.valor
    registrar("P5.paso_alto_sobre_recargo_seco", float(paso_p5))
    registrar("P5.rendimientos_decrecientes", bool(paso_p5 <= 0))
    registrar("P5.lectura_rendimientos", (
        (f"En seco, el nivel alto suma {formatear(paso_p5, '+.0f')} puntos porcentuales de repartidores sobre el recargo "
         "(que ya suma " + formatear(recargo_seco_p5.valor, '+.0f') + " % sobre el pago normal): no se observa, en el valor estimado, que pagar más deje de atraer repartidores"
         if paso_p5 > 0 else
         f"En seco, el nivel alto no suma repartidores sobre el recargo ({formatear(paso_p5, '+.0f')} puntos porcentuales): pagar más ya no atrae a más gente")
        + f", con la celda de nivel alto en seco de {dias_txt_p5(alto_seco_p5.dias)}{' y sin IC' if alto_seco_p5.ic_inferior is None else ''}."))

    t1_p5, t0_p5 = hallazgos["P5.desfase_t1"], hallazgos["P5.desfase_t0"]
    registrar("P5.lectura_desfase", (
        ("Al pago extra de una hora le sigue más repartidores en la hora siguiente (su IC queda por encima de 0)" if t1_p5.significativo and t1_p5.valor > 0 else
         "Al pago extra de una hora no le sigue más repartidores en la hora siguiente (su IC incluye 0 o queda por debajo)")
        + f", con un efecto {'menor' if t1_p5.valor < t0_p5.valor else 'no menor'} que en la misma hora."))
    registrar("P5.lectura_zonas", (
        f"Entre la zona con menos ({hallazgos['P5.recargo_pct_zona_min_zona']}) y la que más ({hallazgos['P5.recargo_pct_zona_max_zona']}) "
        f"hay {hallazgos['P5.recargo_pct_zona_max'] - hallazgos['P5.recargo_pct_zona_min']:.0f} puntos porcentuales de distancia."))
    registrar("P5.lectura_precaucion", (
        "Las zonas comparten la misma lluvia en cada hora"
        if hallazgos["E0.lluvia_igual_en_zonas"] else "La lluvia varía entre zonas en una misma hora")
        + f"; los días de lluvia ligera, moderada y fuerte son {hallazgos['E0.dias_por_tramo.ligera']}, {hallazgos['E0.dias_por_tramo.moderada']} y "
          f"{hallazgos['E0.dias_por_tramo.fuerte']}, y las celdas de pago extra con lluvia se apoyan en pocos de ellos, que también alimentan la prueba conjunta."
    )

    # Figura · interacción nivel de pago × tramo de lluvia: una línea por tramo, dos paneles (repartidores en % y ratio), frente a seco con pago normal
    PANELES_P5 = (("rt_pct", "Repartidores conectados", "Cambio % de repartidores"), ("ratio", "Ratio pedidos / repartidor", "Cambio del ratio (pedidos / repartidor)"))
    fig, ejes = plt.subplots(1, 2, figsize=TAM_P5)
    etiquetas_nivel = [f"{n}\n({hallazgos[f'E0.nivel.{n.lower()}.desde']:.0f}–{hallazgos[f'E0.nivel.{n.lower()}.hasta']:.0f} MXN)" for n in NIVELES]
    for ax, (panel, titulo, etiqueta) in zip(ejes, PANELES_P5):
        for k, tramo in enumerate(TRAMOS):
            x = np.arange(len(NIVELES)) + (k - (len(TRAMOS) - 1) / 2) * DESPL_X_TRAMO_P5
            celdas_p5 = [hallazgos[f"P5.celda.{panel}.{n.lower()}.{tramo.lower()}"] for n in NIVELES]
            linea, = ax.plot(x, [e.valor for e in celdas_p5], color=C_TRAMO[tramo], lw=GROSOR_LINEA_P5, zorder=3)
            linea.set_gid(f"linea|{tramo}")
            for xi, nivel, e in zip(x, NIVELES, celdas_p5):
                fiable = hallazgos[f"P5.celda_fiable.{nivel.lower()}.{tramo.lower()}"]
                yerr = [[e.valor - e.ic_inferior], [e.ic_superior - e.valor]] if e.ic_inferior is not None else None
                contenedor = ax.errorbar(xi, e.valor, yerr=yerr, fmt="o", ms=MARCADOR_P5["ms"], color=C_TRAMO[tramo],
                                         mfc=C_TRAMO[tramo] if fiable else BLANCO, mew=MARCADOR_P5["mew"],
                                         capsize=MARCADOR_P5["capsize"], lw=MARCADOR_P5["lw"], zorder=4)
                contenedor[0].set_gid(f"celda|{tramo}|{nivel}")
                if yerr is not None:
                    contenedor[2][0].set_gid(f"barra|{tramo}|{nivel}")
        ax.axhline(0, color=TINTA2, lw=0.8)
        ax.set_xticks(range(len(NIVELES)), etiquetas_nivel)
        ax.set_xlim(-0.5, len(NIVELES) - 0.5)
        ax.grid(axis="x", visible=False)
        ax.set_title(titulo)
        ax.set_ylabel(f"{etiqueta}\nfrente a seco con pago normal")
    ejes[0].yaxis.set_major_formatter(FuncFormatter(lambda v, _: f"{formatear(v, '+.0f')} %"))
    leyenda_p5 = [plt.Line2D([], [], color=C_TRAMO[t], lw=GROSOR_LINEA_P5, marker="o", ms=MARCADOR_P5["ms"], label=t) for t in TRAMOS]
    leyenda_p5.append(plt.Line2D([], [], marker="o", ls="", color=TINTA2, mfc=BLANCO, mew=MARCADOR_P5["mew"], ms=MARCADOR_P5["ms"],
                                 label=f"Menos de {MIN_DIAS_IC} días o {MIN_FILAS_CELDA_P5} filas: tendencia, sin IC"))
    fig.legend(handles=leyenda_p5, loc="lower center", bbox_to_anchor=POS_LEYENDA_P5, ncol=len(leyenda_p5))
    fig.suptitle(f"P5: {hallazgos['P5.frase_veredicto']} ({hallazgos['P5.p_texto']}; "
                 f"{hallazgos['P5.celdas_interaccion_fiables']} de {hallazgos['P5.celdas_interaccion']} celdas de interacción fiables)",
                 x=X_TEXTOS_P5, y=POS_TEXTOS_P5[0], ha="left", fontweight="bold", fontsize=12)
    fig.text(X_TEXTOS_P5, POS_TEXTOS_P5[1],
             "Cada punto es una celda nivel de pago × tramo de lluvia frente a seco con pago normal (modelo nivel × tramo + hora + zona).\n"
             f"IC {NIVEL_IC:.0%} con errores agrupados por fecha; si las líneas no son paralelas, el efecto del pago depende de la lluvia.\n"
             f"Marcador vacío = menos de {MIN_DIAS_IC} días o {MIN_FILAS_CELDA_P5} filas, tendencia sin IC ({hallazgos['P5.celdas_extra'] - hallazgos['P5.celdas_extra_fiables']} de las "
             f"{hallazgos['P5.celdas_extra']} celdas con pago extra). N = {hallazgos['P5.n_filas']:,} zona-horas, {hallazgos['P5.n_dias']} días.",
             ha="left", va="top", fontsize=9, color=TINTA2, linespacing=1.5)
    fig.subplots_adjust(**MARGENES_P5)
    figura("p5_interaccion_pago_lluvia", datos_p5, fig)

    conclusion("P5.hipotesis", (
        "**Earnings y repartidores: {P5.frase_veredicto}.** {P5.lectura_hipotesis} {P5.lectura_fuerte} {P5.lectura_rendimientos}"))
    conclusion("P5.efecto", (
        "**Efecto del pago.** Frente al pago normal de la misma zona y hora, en promedio el recargo suma {P5.efecto_rt_pct_agrupado.recargo:+.0f} % de repartidores "
        "(IC {P5.efecto_rt_pct_agrupado.recargo|ic:+.0f}) y el nivel alto {P5.efecto_rt_pct_agrupado.alto:+.0f} % (IC {P5.efecto_rt_pct_agrupado.alto|ic:+.0f}), "
        "según el modelo sin interacción. Por tramo de lluvia, el recargo suma → {P5.lectura_recargo_por_tramo}; el nivel alto suma → {P5.lectura_alto_por_tramo}. {P5.lectura_ratio}"))
    conclusion("P5.desfase", (
        "**Orden en el tiempo.** Con el pago de una hora y los repartidores de la hora siguiente ({P5.desfase_pares:,} pares zona-hora), tener pago extra se asocia con "
        "{P5.desfase_t1:+.0f} % de repartidores en la hora siguiente (IC {P5.desfase_t1|ic:+.0f}), frente a {P5.desfase_t0:+.0f} % en la misma hora. {P5.lectura_desfase} "
        "El pago extra de una hora sigue en la siguiente en el {P5.desfase_persistencia:.0%} de los casos, así que este contraste acota la causalidad inversa pero no la separa del todo."))
    conclusion("P5.zonas", (
        "**Por zona.** En hora pico seca ({E0.horas_pico}), las zona-horas con recargo tienen entre {P5.recargo_pct_zona_min:+.0f} % ({P5.recargo_pct_zona_min_zona}) y "
        "{P5.recargo_pct_zona_max:+.0f} % ({P5.recargo_pct_zona_max_zona}) más repartidores que las de pago normal de su misma zona y hora, en las {P5.n_zonas_recargo} zonas. "
        "{P5.lectura_zonas}"))
    conclusion("P5.precaucion", (
        "**Precauciones.** Las celdas con pago extra con al menos {cfg.min_dias_ic} días y {cfg.min_filas_celda_p5} filas son {P5.celdas_extra_fiables} de las {P5.celdas_extra}; "
        "el resto se lee como tendencia, sin IC ni `significativo`. {P5.lectura_precaucion} El modelo compara zona-horas con y sin pago extra dentro de la misma hora y zona, "
        "pero el pago se fija mirando la demanda; con {P5.n_dias} días, los errores agrupados por fecha son el único respaldo de los IC y de la prueba de las líneas paralelas."))

# ==================== Reporte
# reporte.html: la maqueta y su estilo viven en reporte_plantilla.html y las gráficas SVG en graficas_reporte.py; aquí se registran
# en `hallazgos` los valores que solo muestra el reporte y se arman las gráficas y las filas de tablas.
RUTA_PLANTILLA_REPORTE = DIR_MODULO / "reporte_plantilla.html"
RUTA_REPORTE = DIR_MODULO / "reporte.html"
N_ZONAS_DESTACADAS = 3                     # zonas con más saturación en hora pico seca que se nombran y se resaltan
MXN_POR_MIL = 1000
FIGURAS_APOYO = ("p2_2_mecanismo", "p3_por_que_zonas", "p5_interaccion_pago_lluvia")   # las que el anexo muestra completas
TAM_GRAFICA_PAGO, DPI_GRAFICA_PAGO = (11, 4), 130
C_FONDO_GRAFICA = "#fafbfe"                # fondo de las tarjetas de gráfica en el CSS del reporte


class PlantillaReporte(Template):
    """`$bloque` = HTML armado por el script; `${clave|campo:formato}` = valor de `hallazgos` con la sintaxis de `rellenar`."""
    braceidpattern = r"[^{}$]+"


class _ValoresReporte(dict):
    """Bloques armados; cualquier otro marcador se rellena desde `hallazgos` y se escapa para HTML."""
    def __missing__(self, marcador):
        return html.escape(rellenar("{" + marcador + "}"))


def registrar_tablas_reporte():
    """Tablas de definiciones del anexo: categorías del ratio y tramos de lluvia."""
    # Categorías del ratio: cortes de la configuración y zona-horas y pedidos del mes en cada una.
    # Saludable incluye sus dos extremos; Saturación es la misma de todo el análisis (`d.sat`)
    categoria = np.select([d.sat, d.ratio > RATIO_SALUDABLE[1], d.ratio >= RATIO_SALUDABLE[0], d.ratio >= CORTES_RATIO[0], d.ratio < CORTES_RATIO[0]],
                          list(CATEGORIAS_RATIO)[::-1], default="")
    for nombre, desde, hasta in zip(CATEGORIAS_RATIO, (None, *CORTES_RATIO), (*CORTES_RATIO, None)):
        clave = "reporte.ratio." + re.sub(r"[ -]", "_", nombre.lower()).replace("ó", "o")
        en_categoria = categoria == nombre
        for extremo, valor in (("desde", desde), ("hasta", hasta)):
            if valor is not None:                       # la primera categoría no tiene «desde» y la última no tiene «hasta»
                registrar(f"{clave}.{extremo}", valor)
        registrar(f"{clave}.zona_horas", int(en_categoria.sum()))
        registrar(f"{clave}.pct_zona_horas", float(en_categoria.mean()))
        registrar(f"{clave}.pedidos", int(d.ORDERS[en_categoria].sum()))
        registrar(f"{clave}.pct_pedidos", float(d.ORDERS[en_categoria].sum() / d.ORDERS.sum()))

    # Tabla de tramos de lluvia: cortes, zona-horas, horas de reloj (fecha-hora), días y fracción saturada
    for tramo, desde, hasta in zip(TRAMOS, (0.0, 0.0, *CORTES_LLUVIA), (0.0, *CORTES_LLUVIA, None)):
        clave, filas = f"reporte.lluvia.{tramo.lower()}", d[d.tramo == tramo]
        for extremo, valor in (("desde", desde), ("hasta", hasta)):
            if valor is not None:                       # Fuerte no tiene «hasta»
                registrar(f"{clave}.{extremo}", valor)
        registrar(f"{clave}.zona_horas", int(len(filas)))
        registrar(f"{clave}.horas", int(filas.ts.nunique()))
        registrar(f"{clave}.dias", int(filas.DATE.nunique()))
        registrar(f"{clave}.pct_saturadas", float(filas.sat.mean()))


def registrar_reporte():
    """Valores que solo muestra el reporte, calculados con `d` y con los hallazgos de las etapas."""
    registrar_tablas_reporte()
    registrar("reporte.tipo_umbral", hallazgos["P3.tipo_umbral"].replace("_", " "))

    # Horas en palabras: franjas pico y franjas con pago ineficiente
    pico = graficas_reporte.rachas(hallazgos["E0.horas_pico"])
    registrar("reporte.franjas_pico", tuple(f"{a}–{b} h" for a, b in pico))
    registrar("reporte.inicios_pico", tuple(a for a, _ in pico))
    registrar("reporte.franjas_ineficiente",
              tuple(f"entre las {a} y {b} h" if a != b else f"a las {a} h" for a, b in graficas_reporte.rachas(hallazgos["P4.horas_ineficiente"])))
    registrar("reporte.dias_peores", tuple(date.fromisoformat(f).day for f in hallazgos["P4.dias_resaltados"]))

    # Zonas: las que más se saturan sin lluvia ni pago extra, y las sensibles a la lluvia (la última es la de menor margen)
    sin_extra = d[d.pico & (d.tramo == "Seco") & ~d.pago_extra]
    por_zona = sin_extra.groupby("ZONE").sat.mean().sort_values(ascending=False, kind="stable")
    registrar("reporte.sat_por_zona", tuple((zona, float(v)) for zona, v in por_zona.items()))
    registrar("reporte.n_zonas_destacadas", N_ZONAS_DESTACADAS)
    registrar("reporte.zonas_mas_saturadas", tuple(graficas_reporte.nombre_corto(z) for z in por_zona.index[:N_ZONAS_DESTACADAS]))
    *claras, justa = hallazgos["P3.zonas_sensibles"]
    registrar("reporte.zonas_claras", tuple(claras))
    registrar("reporte.zona_justa", justa)
    for extremo in ("max", "min"):
        registrar(f"reporte.zona_{extremo}", graficas_reporte.nombre_corto(hallazgos[f"P1.zona_{extremo}"]))

    # Caídas de repartidores en positivo, para escribir «bajan X %»
    for clave, cambio in (("fuerte", hallazgos["P2.cambio_repartidores_pct.fuerte"].valor),
                          ("sensibles", hallazgos["P3.cambio_repartidores_pct_sensibles"]), ("resto", hallazgos["P3.cambio_repartidores_pct_resto"])):
        registrar(f"reporte.caida_repartidores.{clave}", -cambio)

    # Saturación en hora pico con y sin pago extra, en seco y con lluvia, y la zona menos afectada cuando llueve
    for tiempo, filas in (("seco", d[d.pico & (d.tramo == "Seco")]), ("lluvia", d[d.pico & (d.tramo != "Seco")])):
        for pago, con_extra in (("normal", False), ("extra", True)):
            registrar(f"reporte.sat_pico.{tiempo}.{pago}", float(filas.sat[filas.pago_extra == con_extra].mean()))
    lluvia_sin_extra = d[d.pico & (d.tramo != "Seco") & ~d.pago_extra]
    registrar("reporte.sat_pico_lluvia_zona_min", float(lluvia_sin_extra.groupby("ZONE").sat.mean().min()))

    # Por hora del día: % saturado de cada grupo (con al menos MIN_ZONA_HORAS_GRUPO zona-horas), pago que sobra y pago que falta
    for grupo, filas in (("lluvia", d[d.tramo != "Seco"]), ("normal", d[(d.tramo == "Seco") & ~d.pago_extra]),
                         ("extra", d[(d.tramo == "Seco") & d.pago_extra])):
        por_hora = filas.groupby("HOUR").sat.agg(["mean", "size"])
        registrar(f"reporte.sat_por_hora.{grupo}",
                  {int(h): float(v) for h, v in por_hora["mean"][por_hora["size"] >= MIN_ZONA_HORAS_GRUPO].items()})

    def suma_por_hora(valores):
        return valores.groupby(d.HOUR).sum().reindex(graficas_reporte.HORAS, fill_value=0)

    registrar("reporte.miles_ineficientes_por_hora", tuple(float(v) / MXN_POR_MIL for v in suma_por_hora(d.extra.where(d.clase == "Ineficiente", 0.0))))
    registrar("reporte.sin_extra_por_hora", tuple(int(v) for v in suma_por_hora(d.sat & ~d.pago_extra)))


def imagen(datos, alt):
    """PNG incrustado en base64."""
    return f'<img src="data:image/png;base64,{base64.b64encode(datos).decode("ascii")}" alt="{alt}">'


def grafica_pago_por_hora():
    """Versión simple de la dispersión de la Etapa 0: pago de cada zona-hora según la hora del día."""
    fig, ax = plt.subplots(figsize=TAM_GRAFICA_PAGO)
    minimo, maximo = hallazgos["E0.rango_normal.minimo"], hallazgos["E0.rango_normal.maximo"]
    ax.axhspan(minimo, maximo, color=C_BANDA_NORMAL, zorder=0, label=f"Pago normal ({minimo:g}–{maximo:g} MXN)")
    for i, hora in enumerate(hallazgos["E0.horas_pico"]):
        ax.axvspan(hora - 0.5, hora + 0.5, color=C_BANDA_PICO, zorder=0, label="Horas pico" if i == 0 else None)
    horas = d.HOUR + np.random.default_rng(SEMILLA).uniform(-JITTER_HORA, JITTER_HORA, len(d))
    for nivel, rotulo in (("Normal", None), ("Recargo", "Recargo"), ("Alto", "Nivel alto")):
        filas, clave = d.nivel == nivel, f"E0.nivel.{nivel.lower()}"
        ax.scatter(horas[filas], d.EARNINGS[filas], s=9 if rotulo else 5, color=C_NIVEL[nivel], alpha=0.6 if rotulo else 0.25, lw=0, zorder=2,
                   label=rotulo and f"{rotulo} ({hallazgos[clave + '.desde']:g}–{hallazgos[clave + '.hasta']:g} MXN)")
    ax.set_xticks(graficas_reporte.HORAS); ax.set_xlim(-0.6, 23.6); ax.grid(visible=False)
    ax.set_xlabel("Hora del día"); ax.set_ylabel("Pago por pedido (MXN)")
    ax.legend(loc="upper center", bbox_to_anchor=(0.5, -0.16), ncol=4, markerscale=2.5)
    salida = io.BytesIO()
    fig.savefig(salida, format="png", dpi=DPI_GRAFICA_PAGO, facecolor=C_FONDO_GRAFICA)
    plt.close(fig)
    return imagen(salida.getvalue(), "Pago por pedido según la hora del día")


def filas_dias_ineficiente():
    """Filas de la tabla de días con gasto ineficiente: día, horas y MXN pagados de más."""
    filas = []
    for fecha, del_dia in d[(d.clase == "Ineficiente") & (d.extra > 0)].groupby("DATE"):
        dia = date.fromisoformat(str(fecha)[:10])
        horas = _lista_en_texto(sorted(int(h) for h in del_dia.HOUR.unique()), "d")
        filas.append(f'<tr><td>{dia.day} de {MESES_ES[dia.month - 1]}</td><td>{horas} h</td><td class="n">{del_dia.extra.sum():,.0f} MXN</td></tr>')
    return "\n".join(filas)


def filas_ic_zonas():
    """Filas de la tabla de intervalos con la diferencia de cada zona sensible frente al resto."""
    return "\n".join(
        f"<tr><td>{html.escape(graficas_reporte.nombre_corto(zona))} frente al resto</td>"
        + rellenar("<td>{P3.diferencia_vs_resto.%s:+.2f}</td><td>{P3.diferencia_vs_resto.%s|ic_inferior:+.2f} a "
                   "{P3.diferencia_vs_resto.%s|ic_superior:+.2f}</td><td>{P3.diferencia_vs_resto.%s|dias} días</td></tr>" % ((zona,) * 4))
        for zona in hallazgos["P3.zonas_sensibles"])


def bloques_reporte():
    """HTML de los marcadores `$bloque` de la plantilla."""
    ligera, moderada = CORTES_LLUVIA
    rangos = (f"hasta {ligera:g} mm/h", f"{ligera:g} a {moderada:g} mm/h", f"más de {moderada:g} mm/h")
    aumentos = [hallazgos[f"P2.efecto_lluvia.{t.lower()}"].valor for t in TRAMOS[1:]]
    zonas = sorted(hallazgos["P3.zonas"], key=lambda z: -hallazgos[f"P3.aumento.{z}"].valor)
    return {
        "grafica_pago": grafica_pago_por_hora(),
        "grafica_saturacion": graficas_reporte.saturacion_por_hora_y_zona(
            {g: hallazgos[f"reporte.sat_por_hora.{g}"] for g in ("lluvia", "normal", "extra")},
            hallazgos["reporte.sat_por_zona"], hallazgos["E0.horas_pico"], N_ZONAS_DESTACADAS),
        "grafica_lluvia": graficas_reporte.efecto_de_la_lluvia(list(zip(TRAMOS[1:], rangos, aumentos))),
        "grafica_zonas": graficas_reporte.ratio_por_zona(
            [(z, hallazgos[f"P3.ratio_seco.{z}"], hallazgos[f"P3.ratio_lluvia.{z}"]) for z in zonas],
            CORTE_SATURACION, hallazgos["P3.zonas_sensibles"]),
        "grafica_pago_por_hora": graficas_reporte.pago_por_hora(hallazgos["reporte.miles_ineficientes_por_hora"], hallazgos["reporte.sin_extra_por_hora"]),
        "grafica_pago_y_saturacion": graficas_reporte.saturacion_con_y_sin_pago_extra(
            [(rotulo, hallazgos[f"reporte.sat_pico.{t}.normal"], hallazgos[f"reporte.sat_pico.{t}.extra"])
             for t, rotulo in (("seco", "Sin lluvia"), ("lluvia", "Con lluvia"))]),
        "filas_dias_ineficiente": filas_dias_ineficiente(),
        "filas_ic_zonas": filas_ic_zonas(),
        "figuras_apoyo": "\n".join(f'<figure class="fig">{imagen((DIR_FIGURAS / f"{f}.png").read_bytes(), f)}</figure>' for f in FIGURAS_APOYO),
    }


def escribir_reporte():
    """Rellena reporte_plantilla.html con `hallazgos` y las gráficas, y escribe reporte.html."""
    registrar_reporte()
    plantilla = PlantillaReporte(RUTA_PLANTILLA_REPORTE.read_text(encoding="utf-8"))
    RUTA_REPORTE.write_text(plantilla.substitute(_ValoresReporte(bloques_reporte())), encoding="utf-8")
    return RUTA_REPORTE


# ==================== cierre
def ruta_para_consola(ruta):
    """Ruta relativa a la raíz; en una terminal, con enlace OSC 8 para abrirla con un clic."""
    texto = ruta.relative_to(RAIZ).as_posix()
    if not sys.stdout.isatty():
        return texto   # redirigida a un archivo o a otro programa: sin códigos de escape
    return f"\033]8;;{ruta.as_uri()}\033\\{texto}\033]8;;\033\\"


def cierre():
    """Cierre · parámetros del Módulo 2 y reporte."""
    global ruta_json, ruta_reporte
    ruta_json = EscritorJson().escribir(construir_parametros(hallazgos))
    registrar("cierre.archivo_json", ruta_json.relative_to(DIR_MODULO).as_posix())
    ruta_reporte = escribir_reporte()

    print("\nArchivos escritos:")
    for ruta in (ruta_json, ruta_reporte, DIR_FIGURAS):
        print(f"- {ruta_para_consola(ruta)}")


ETAPAS = {"etapa0": etapa0, "p1": p1, "ha": ha, "p2": p2, "p3": p3, "p4": p4, "p5": p5}
# Etapas que cada una necesita antes: usa sus hallazgos o las columnas que añaden a `d`
# (etapa0: E0.dias, E0.zonas, E0.lluvia_igual_en_zonas…; p2: P2.efecto_lluvia y las columnas exceso, dped y drt)
PREVIAS_ETAPAS = {"etapa0": (), "p1": ("etapa0",), "ha": ("etapa0",), "p2": ("etapa0",),
                  "p3": ("etapa0", "p2"), "p4": ("etapa0", "p2"), "p5": ("etapa0",)}
VAR_ETAPAS = "RAPPI_ETAPAS"


def con_previas(etapa):
    """La etapa y todas las que necesita antes (también las previas de sus previas)."""
    return {etapa}.union(*(con_previas(previa) for previa in PREVIAS_ETAPAS[etapa]))


def etapas_pedidas(texto):
    """Etapas de `texto` (separadas por comas) y sus previas, en el orden del análisis; None si no pide ninguna."""
    pedidas = [e.strip() for e in (texto or "").split(",") if e.strip()]
    if not pedidas:
        return None
    desconocidas = [e for e in pedidas if e not in ETAPAS]
    if desconocidas:
        raise ValueError(f"Etapa desconocida: {', '.join(desconocidas)}. Válidas: {', '.join(ETAPAS)}")
    necesarias = set().union(*(con_previas(e) for e in pedidas))
    return [e for e in ETAPAS if e in necesarias]


def ejecutar(etapas=None):
    """Corre la base y las etapas (todas si `etapas` es None). Solo la ejecución completa escribe salidas."""
    for estado in (hallazgos, conclusiones, datos_fig):
        estado.clear()
    plt.close("all")
    figs.clear()
    registrar_configuracion()
    cargar()
    elegidas = list(ETAPAS) if etapas is None else etapas
    for nombre in elegidas:
        inicio = time.perf_counter()
        print(f"\n== {nombre} ==")
        ETAPAS[nombre]()
        print(f"   ({time.perf_counter() - inicio:.1f} s)")
    if etapas is None:
        cierre()


def main(argv=None):
    parser = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    parser.add_argument("--etapas", default=os.environ.get(VAR_ETAPAS, ""),
                        help="etapas separadas por comas: " + ", ".join(ETAPAS))
    args = parser.parse_args(argv)
    try:
        ejecutar(etapas_pedidas(args.etapas))
    except ValueError as error:
        print(f"Error: {error}", file=sys.stderr)
        return 1
    except FileNotFoundError as error:
        if error.filename is None or Path(error.filename) != RUTA_EXCEL:
            raise   # otro archivo que falta es un defecto del repositorio: se deja su traceback
        print(f"Error: no se encuentra el Excel: {RUTA_EXCEL}", file=sys.stderr)
        return 1
    return 0


if __name__ == "__main__":
    sys.exit(main())
