# Diseño — Módulo 1: Diagnóstico Operacional (script + reporte HTML)

Fecha: 2026-12-13 · Fuente de verdad de las decisiones de análisis: `plan_analisis.md`
(raíz del proyecto). Este documento define **cómo se construye**; el **qué se analiza**
ya está aprobado en ese plan y no se cambia sin consultar a la persona.

## 1. Intención

Hoy los operadores de Rappi gestionan el balance entre pedidos y repartidores de forma
reactiva. El Módulo 1 es el **diagnóstico operacional**: un análisis de los datos
históricos que identifica los **patrones** que hay detrás de ese desbalance (cuándo,
dónde y por qué se satura la operación, y si el earnings responde a la necesidad).
## 2. Objetivos, no-objetivos y anti-objetivos

**Entregables del caso** (enunciado de Rappi) y cómo se cumplen:

| Entregable | Archivo |
|---|---|
| Script reproducible con el análisis completo (Python) | `modulo1_diagnostico/diagnostico.py` |
| Visualizaciones para cada hallazgo, con el gráfico correcto para cada tipo de pregunta | `figuras/*.png` (12), dentro de `reporte.html` |
| Resumen de hallazgos en máximo 1 página: patrones + impacto cuantificado | Primera página de `reporte.html` (y `resumen_hallazgos.md`) |

**El reporte** *(decidido por la persona)*: un solo archivo `reporte.html` estático y
autocontenido, con aspecto de dashboard (barra lateral oscura, tarjetas de KPI,
una tarjeta por hallazgo). Se abre con doble clic, sin servidor, y desde el navegador se
guarda como PDF ("Imprimir → Guardar como PDF"). No es interactivo.

**Objetivos**
- Responder P1–P5 y H-A con las definiciones del Paso 1 del plan, en el orden del
  Paso 3 (Etapa 0 → P1 → H-A → P2 → P3 → P4 → P5 → cierre).
- Cada hallazgo con **frecuencia + impacto** y con sus **controles** de confusoras.
- Exportar los valores del Paso 4 del plan en `parametros_modulo2.json`, validado contra
  un esquema que el Módulo 2 también puede usar.
- **Lo que se dice está respaldado por los datos** *(decidido por la persona)*: ningún
  número del texto, del reporte o de un KPI se escribe a mano; cada gráfico muestra lo
  mismo que dice el texto y coincide con el Excel (sección 8).
- Reproducible con dos comandos: `uv sync` y
  `uv run python modulo1_diagnostico/diagnostico.py`.

**No-objetivos**
- Código del Módulo 2 o 3. El único contrato con el Módulo 2 es
  `parametros_modulo2.json` *(decidido por la persona)* y su esquema.
- Machine Learning: el diagnóstico usa estadística descriptiva y regresiones simples
  para medir el efecto de la lluvia y del pago con sus intervalos de confianza; predecir
  queda para el módulo siguiente.
- Decidir lo que el plan deja al Módulo 2: ratio objetivo (1.2 vs. 1.8), mapeo de las
  5 categorías a los 4 niveles de riesgo, deduplicación de alertas.
- Interactividad, filtros, servidor o app web.

**Anti-objetivos** (fallaría aunque "funcione")
- Números sin contexto o correlaciones presentadas como causa.
- Cortes elegidos para forzar un resultado.
- Un número escrito a mano en el texto, el reporte o un KPI, o un gráfico que dibuja
  otra cosa (otra columna, otro filtro, otro tramo) que lo que afirma la conclusión.
- Parámetros del análisis fuera del bloque de configuración del script.
- Un script que no corre limpio en un entorno nuevo o que depende de la carpeta desde la
  que se lanza; un reporte que necesita internet o archivos externos para verse.

## 3. Restricciones

- Python 3.15 con `uv` (`pyproject.toml` + `uv.lock` en la raíz, `.venv`).
- **Sin dependencias nuevas**: el HTML se arma con la biblioteca estándar
  (`string.Template`, `base64`); las figuras siguen en matplotlib.
- Skill `quality-rules` **completa solo en el contrato con el Módulo 2**
  (`contrato_modulo2/`) *(decidido por la persona)*. El análisis y el reporte se
  garantizan con la validación de afirmaciones (sección 8).
- Idioma: español (código, reporte y documentos).

## 4. Enfoques considerados

| Enfoque | A favor | En contra |
|---|---|---|
| **A. Script único + reporte HTML estático tipo dashboard** *(elegido por la persona)* | Rápido; un comando lo genera todo; el reporte se abre con doble clic y se exporta a PDF; reutiliza figuras y pruebas | No es interactivo |
| B. Script + app Streamlit + Plotly + PDF con ReportLab | Filtros e interacción | Más dependencias, hay que lanzar un servidor, rehacer las 12 figuras y sus pruebas |
| C. Solo script con salidas sueltas (PNG + Markdown) | Mínimo código | Presentación pobre para la entrega |

El JSON sigue siendo la excepción: su código vive en `contrato_modulo2/` y sigue
`quality-rules` *(decidido por la persona)*.

## 5. Arquitectura

```
modulo1_diagnostico/
├── diagnostico.py               # todo el análisis + generación del reporte
├── reporte_plantilla.html       # maqueta del dashboard con marcadores $id (sin números)
├── resumen_plantilla.md         # texto del resumen con marcadores {id} (sin números)
├── contrato_modulo2/            # sin cambios (sigue quality-rules)
├── tests/ (contrato/, afirmaciones/)
├── figuras/                     # 12 PNG, uno por hallazgo
├── salidas/parametros_modulo2.json
├── resumen_hallazgos.md
└── reporte.html                 # el reporte (autocontenido: CSS e imágenes dentro)
```

**Cómo se ejecuta**

```bash
uv sync
uv run python modulo1_diagnostico/diagnostico.py                 # todo
uv run python modulo1_diagnostico/diagnostico.py --etapas p1,p2  # solo esas etapas (para iterar)
```

- Funciona desde cualquier carpeta (rutas desde la ubicación del archivo; raíz = carpeta
  con `pyproject.toml`). El Excel se puede cambiar con `RAPPI_EXCEL`.
- `--etapas` (o `RAPPI_ETAPAS`): corre siempre la base y luego las etapas pedidas en el
  orden del análisis; una etapa desconocida falla con la lista de válidas; la ejecución
  parcial no escribe resumen, reporte ni JSON.
- En consola: una línea por etapa con su tiempo y sus conclusiones rellenadas; al final,
  las rutas escritas. Matplotlib con backend `Agg`.
- Si falla una comprobación de calidad de la Etapa 0, termina con código ≠ 0 y un mensaje
  que dice qué falló.

**Organización de `diagnostico.py`** (de arriba abajo):
1. **Configuración**: único lugar con parámetros (rutas, cortes, tramos, niveles de pago,
   semilla, bootstrap, horas pico, umbrales de IC, paleta).
   **El rango normal de earnings no es un parámetro**: se estima con el Excel en la
   Etapa 0 (mínimo, mediana y máximo en horas secas, Saludables y fuera de pico, plan 1.4)
   y se registra en `hallazgos`. El MXN extra, el gasto ineficiente y el "de X" del Módulo 2
   usan ese valor calculado; no hay ninguna constante con 49.0, 52.6 ni 60.0.
2. **Estado** a nivel de módulo: `hallazgos` (`id → valor`, con `n` e IC; única fuente
   de los números), `conclusiones` (`id → plantilla`), `datos_fig`, `figs`, y los datos
   cargados `raw` y `d`.
3. **Utilidades**: `registrar`, `rellenar`, `conclusion` (guarda e imprime), `figura`
   (guarda tabla y figura, escribe el PNG), inferencia (`ic_por_dia`,
   `estimacion_media`, `ols_agrupada`, `estimacion_lineal`) y `hallazgos_json`.
4. **Carga** del Excel.
5. **Una función por etapa**: `etapa0()`, `p1()`, `ha()`, `p2()`, `p3()`, `p4()`,
   `p5()`. Lo que una etapa posterior necesita de otra se lee de `hallazgos` o se pasa por
   el diccionario `intermedios`, nunca por variables globales sueltas.
6. **`cierre()`**: JSON con `contrato_modulo2`, `resumen_hallazgos.md` desde su
   plantilla y `reporte.html` (sección 6, "Reporte").
7. **`ejecutar(etapas=None)`** resetea el estado y corre todo; **`main()`** lee los
   argumentos.

**Dependencias:** pandas, openpyxl, numpy, scipy, statsmodels, matplotlib, seaborn,
`jsonschema`. Desarrollo: pytest, `pip-audit`.

## 6. Qué produce cada etapa (métodos concretos)

Cada etapa = función del script (pregunta, hipótesis del plan, método, tabla +
gráfico, conclusión cuantificada, ¿se confirma o descarta?) → sus valores registrados en
`hallazgos` → sus pruebas de afirmaciones (sección 8) pasan → se muestra a la persona →
aprobación.

**Etapa 0 — Calidad y línea base.** 10,080 filas = 14 × 24 × 30 sin huecos ni
duplicados; nombres de zona iguales en las 3 hojas (`ZONE` vs. `ZONE_NAME`); nulos y
negativos; nº de horas con 0 repartidores (**ninguna** → la regla 1.2 queda documentada
sin efecto); horas **y días** por tramo de lluvia (1.3, 1.6); comprobación de que la
lluvia es **idéntica en las 14 zonas** en cada fecha-hora (1.6); distribución del
earnings, **rango normal** (49.0 – 52.6 – 60.0 MXN) y **niveles de pago** Normal / Recargo /
Alto con sus cortes en los huecos de los datos (1.4, sección 9 punto 1).
Gráficos: histograma del earnings y dispersión earnings × hora del día coloreada por nivel.

**P1.** Total del mes: zona-horas saturadas (número y %) y pedidos afectados. Por hora
del día: % de zona-horas en Saturación en tres grupos (seco con pago extra, seco sin pago
extra, con lluvia); una hora con menos de 20 zona-horas en un grupo no se dibuja. Por
zona: % de saturación en hora pico seca sin pago extra, con IC por día, y pedidos en
saturación del mes. Sin mapa zona × hora: con ~30 días por celda las diferencias entre
zonas eran ruido (plan, P1). Gráfico: dos paneles, A por hora y B por zona.

**H-A.** Por zona, en horas secas y comparando la misma hora del día: pedidos relativos
(zona ÷ ciudad) y repartidores relativos, resumidos con la mediana de las horas.
**Un solo método:** la desviación del ratio de la zona es
`pedidos relativos ÷ repartidores relativos − 1`, la misma cantidad que se dibuja como
distancia vertical a la diagonal (se descarta el índice "mediana del ratio de la zona ÷
ratio de la ciudad", que daba otro número). Ranking cruzado con atributos de 1.7.
Comprobación en hora pico seca (Σ pedidos ÷ Σ repartidores): todas las zonas a ±5 % de la
ciudad. Gráfico: dispersión log-log pedidos relativos vs. repartidores relativos, diagonal
con franja de ±10 %, color por atributo y etiqueta con la desviación.

**P2.** Exceso de ratio de cada hora con lluvia frente a la mediana en seco de su misma
zona × hora. Regresión OLS `ratio ~ C(tramo) + C(nivel_pago) + C(hora) + C(zona) +
C(día_semana)` con errores agrupados por fecha: su coeficiente por tramo es el efecto de
la lluvia que se reporta y se exporta. Mecanismo: cambio % de pedidos y de repartidores
frente a la misma zona-hora en seco, **solo en horas con pago normal**. Desfase: exceso de
ratio en *t+1…t+3* tras una hora de lluvia, solo en horas que ya están secas. Spearman
como dato inicial.

Reglas de cálculo:
- **Desfase:** para k ≥ 1 se exige que *todas* las horas t+1…t+k sean secas (no solo t+k), para medir
  persistencia tras parar la lluvia. El control "sin lluvia previa" son horas secas cuyas 3 horas
  previas existen en el dato y son secas (las horas sin 3 previas, p. ej. al inicio del mes, se excluyen).
  Las horas se buscan por zona y momento: cruza la medianoche pero no salta de zona.
- **Cambio %:** si la base en seco es 0, el cambio % es NaN (nunca inf).
- **IC (todo el análisis):** la lluvia es la misma en toda la ciudad, así que la muestra real son
  **días**. Los IC de medias se calculan con **bootstrap por día** (se remuestrean días completos;
  2,000 remuestreos, semilla fija, 95 %) y los de regresiones con errores **agrupados por fecha**. La
  fiabilidad se juzga por el número de días distintos, no por el de filas: con menos de 5 días se
  muestra el valor como tendencia, sin IC.
- **N:** cada media cuenta sus observaciones válidas y sus días distintos; la regresión descarta filas
  con NaN en cualquier columna de la fórmula.
- **Dosis-respuesta:** por tramo, mediana del exceso, % de zona-horas en saturación con el ratio real
  (cuenta horas con pedidos y 0 repartidores) y efecto de la regresión con IC y "concluyente / no
  concluyente" (IC que no cruza 0).
- **Umbral de saturación en el eje del exceso:** 1.8 traducido a exceso para una hora pico típica
  con lluvia (base en seco ≈ 1.27, umbral ≈ +0.53); los dos valores salen de los datos.

Gráficos:
1. **Dosis-respuesta:** eje y = exceso. Puntos por zona-hora con jitter, caja con mediana y cuartiles, y
   rombo = efecto de la regresión con IC por fecha. Bajo cada tramo: mm/h, N, días, mediana del exceso,
   % saturadas y efecto con IC. Línea roja del umbral traducido. Los puntos fuera del eje se dibujan en
   el borde y se cuentan en el subtítulo. Sustituye a la gráfica aparte de la regresión.
2. **Mecanismo:** por tramo, dos nubes de puntos (cambio % de pedidos y de repartidores, solo pago
   normal), cada una con su media e IC por día; N y días bajo cada tramo.
3. **Desfase:** exceso en la hora con lluvia y en k = 1…3, puntos con la media unida por línea y la
   línea de control.

**P3.** Con lluvia moderada o fuerte (7 días, mismas horas en las 14 zonas): ratio en seco
de cada zona a esas mismas horas y ratio con lluvia; aumento = diferencia. Sensibilidad =
aumento de la zona − **mediana del aumento de las otras 13 zonas** a la misma hora, con IC
por día. Solo se marca el grupo **más sensible** (IC por encima de 0); el resto es "como
el resto" (con la mediana, una zona no sale "resistente" por restar a las sensibles).
Vulnerabilidad = nivel en seco + aumento frente a 1.8. Por qué: cambio % de pedidos y de
repartidores por zona (moderada/fuerte, pago normal), con IC por día. Umbral de quiebre
por zona (decisión 2), con su salida de respaldo. Zonas secundarias: zonas cercanas
(distancia entre centroides de ZONE_INFO) con sensibilidad parecida. Gráficos:
1. **Sensibilidad y vulnerabilidad en una sola gráfica:** una flecha por zona, del ratio en seco
   (círculo) al ratio con lluvia (punta), ordenadas por sensibilidad, con la fila "Ciudad" abajo, la
   línea de 1.8 y, a la derecha, el aumento y la diferencia frente al resto con su IC. Sustituye al
   forest plot por tramo y a la dispersión nivel seco vs. aumento.
2. **Por qué:** por zona, cambio % de pedidos y de repartidores con IC, unidos por una barra gris; las
   zonas más sensibles en negrita y con su atributo de 1.7 en la etiqueta.

**P4.** Clase de cada zona-hora con la regla de 1.5 del plan: **ineficiente** = pago extra
(nivel Recargo o Alto) y ratio **esperado sin incentivo** ≤ 1.2, donde el esperado = mediana
del ratio en seco con pago normal de la misma zona-hora + efecto de la lluvia del tramo
(coeficiente de P2); **justificado** = pago extra con esperado > 1.2; **sub-inversión** =
pago normal y ratio observado > 1.8; **calibrada**, el resto. MXN extra =
`(EARNINGS − 60.0) × ORDERS` en horas con pago extra, separado por nivel. Totales del mes y
% ineficiente. Los días no reciben una clase propia: se describen sumando las zona-horas
(MXN por clase y zona-horas en sub-inversión). Patrones: inercia (pago extra en días secos
tras días de lluvia), calendario (día de semana, 1/15/30), respuesta tardía (earnings en
*t* vs. ratio en *t−1…t−3*). Gráficos:
1. **MXN por día:** barras apiladas en una sola escala (ineficiente · recargo, ineficiente · nivel
   alto, pago extra justificado), con una franja superior sin eje de valores: tramo de lluvia máximo
   del día y número de zona-horas en sub-inversión (resaltado desde 30). Día de la semana bajo cada
   fecha y fines de semana con fondo gris. Sin doble eje: sustituye a la serie diaria
   (earnings, ratio, lluvia), y el ratio del día no se dibuja porque al promediar esconde la
   saturación horaria.
2. **Calendario día × hora** en dos paneles con **cantidades sumadas** de las 14 zonas: MXN
   ineficientes y zona-horas en sub-inversión (cuadran con las barras por día).

**P5.** Efecto de los **niveles de pago** (Normal / Recargo / Alto, 1.4) en vez de una
pendiente por MXN. Regresiones `log(repartidores) ~ C(nivel_pago) * C(tramo) + C(hora) +
C(zona)` y la misma para el ratio, con errores agrupados por fecha; el efecto sobre los
repartidores se reporta en % (se traslada entre zonas de distinto tamaño). Earnings en *t*
vs. repartidores en *t+1* contra la causalidad inversa. Entrega: % de repartidores extra
por nivel de pago y tramo de lluvia, con IC. Gráfico único de interacción: una línea por
tramo sobre los tres niveles, en dos paneles (repartidores en % y ratio), frente a seco con
pago normal; las celdas con menos de 5 días van con marcador vacío y sin IC. Se descartan
la pendiente por tramo y la curva por tramo de earnings.

**Paleta y estilo comunes** *(decididos con la persona en el prototipo)*:
- **Lluvia:** azules de claro a oscuro (Ligera → Fuerte); Seco en gris.
- **Niveles de pago** (Etapa 0 y P4, mismos colores): Normal gris, Recargo naranja, Alto azul.
  En P4, pago extra justificado en verde y sub-inversión en morado.
- **Pedidos** verde agua y **repartidores** morado (P2 mecanismo y P3 por qué).
- **Saturación:** rojo solo para la línea de 1.8 y su zona tenue. Efecto o media con IC: rombo gris
  oscuro, o del color de su serie cuando hay dos (P2 mecanismo). Atributos de zona (H-A): elevación o acceso por carretera morado, nivel socioeconómico o
  densidad alta verde oscuro, sin atributo gris.
- **Escala de un solo tono** para cantidades en calendarios (naranja para MXN, morado para
  sub-inversión).
- **Texto:** el título dice la conclusión; un subtítulo gris dice cómo leer la gráfica y la muestra
  (N, días). Leyenda abajo y sin marco. Los números de los títulos y etiquetas salen de `hallazgos`
  (nivel 1 de 8.1).

**Figuras finales** (12; el `id` es el de `figs` y del PNG):

| id | Pregunta | Qué muestra |
|---|---|---|
| `e0_histograma_earnings` | Etapa 0 | Distribución del earnings con el rango normal y los niveles Recargo y Alto |
| `e0_dispersion_earnings_hora` | Etapa 0 | Earnings por hora del día, coloreado por nivel, con horas pico |
| `p1_horas_y_zonas` | P1 | A: % de saturación por hora en 3 grupos · B: % por zona en hora pico seca sin pago extra |
| `ha_pedidos_vs_repartidores` | H-A | Pedidos vs. repartidores relativos y desviación del ratio por zona |
| `p2_1_dosis_respuesta` | P2 | Exceso de ratio por tramo con efecto de la regresión |
| `p2_2_mecanismo` | P2 | Cambio % de pedidos y repartidores por tramo (pago normal) |
| `p2_4_desfase` | P2 | Exceso en la hora con lluvia y 1–3 h después |
| `p3_sensibilidad_zonas` | P3 | Flechas seco → lluvia por zona, sensibilidad frente al resto |
| `p3_por_que_zonas` | P3 | Cambio % de pedidos y repartidores por zona |
| `p4_dia_a_dia` | P4 | MXN extra por día por clase, con lluvia y sub-inversión |
| `p4_calendario_clase` | P4 | MXN ineficientes y sub-inversión por día × hora |
| `p5_interaccion_pago_lluvia` | P5 | Efecto de cada nivel de pago por tramo, repartidores y ratio |

**Resumen.** `resumen_hallazgos.md`: un bloque por pregunta (patrón + impacto
cuantificado), limitaciones y los valores entregados al Módulo 2.

**Por qué cada tipo de gráfico** (gráfico correcto para cada tipo de pregunta):

| Tipo de pregunta | Gráfico | Figuras |
|---|---|---|
| ¿Cómo se distribuye una variable? | Histograma con cortes marcados | `e0_histograma_earnings` |
| ¿Cómo cambia una variable con otra? | Dispersión coloreada por grupo | `e0_dispersion_earnings_hora` |
| ¿Cuándo y dónde? (comparar categorías) | Líneas por hora y puntos por zona ordenados, con IC | `p1_horas_y_zonas` |
| ¿Las zonas difieren de forma estructural? | Dispersión log-log con diagonal de ratio constante | `ha_pedidos_vs_repartidores` |
| ¿Cuánto efecto según la intensidad? | Cajas por tramo con el efecto de la regresión y su IC | `p2_1_dosis_respuesta` |
| ¿Por qué ocurre? (dos causas) | Barras agrupadas pedidos vs. repartidores | `p2_2_mecanismo`, `p3_por_que_zonas` |
| ¿Dura en el tiempo? | Línea por horas de desfase con IC y banda de cero | `p2_4_desfase` |
| ¿Qué zonas cambian más? (antes → después) | Flechas seco → lluvia por zona, ordenadas | `p3_sensibilidad_zonas` |
| ¿Cómo evoluciona en el mes? | Serie diaria por clase de gasto | `p4_dia_a_dia` |
| ¿Hay patrón día × hora? | Mapa de calor calendario | `p4_calendario_clase` |
| ¿El efecto de A depende de B? | Gráfico de interacción: una línea por tramo | `p5_interaccion_pago_lluvia` |

**Reporte (`reporte.html`)**, maqueta tipo dashboard:
- **Barra lateral oscura** con el índice (anclas): Resumen · Saturación (P1) ·
  Estructura (H-A) · Lluvia (P2) · Zonas (P3) · Earnings (P4) · Pago (P5) · Datos para
  el Módulo 2.
- **Cabecera**: "Diagnóstico operacional", subtítulo con zonas, días y zona-horas, y la
  fecha de generación.
- **Franja "Línea base"** (contexto, no KPI; estilo neutro, sin mini-serie): datos
  analizados (zona-horas, zonas, días y mes), horas pico (barra de 24 h con las pico
  resaltadas) y pago normal estimado del Excel (barra de rango con mínimo, máximo y
  mediana). El bloque "Datos" del resumen no se repite en el reporte.
- **Fila de 4 tarjetas KPI** ("Indicadores del problema"), cada una con valor, una etiqueta de contexto y una
  mini-serie diaria (SVG generado desde los datos):
  1. Zona-horas saturadas (n y % del mes) · serie: saturadas por día.
  2. % de la saturación en hora pico · serie: % pico por día.
  3. MXN de pago extra ineficiente (y % del pago extra) · serie: MXN ineficientes por día.
  4. Efecto de la lluvia fuerte en el ratio (con IC) · serie: mm/h máximos por día.
- **Resumen de 1 página**: un bloque por pregunta (patrón + impacto cuantificado:
  zona-horas, pedidos y MXN afectados), igual que `resumen_hallazgos.md`. Es lo que cabe
  en la primera página al imprimir.
- **Una tarjeta por hallazgo**: la pregunta como título, etiqueta "Se confirma / Se
  descarta / Tendencia", la figura y la conclusión rellenada.
- **Limitaciones** y **tabla de valores para el Módulo 2**.
- Estilo: fondo claro, tarjetas blancas con borde redondeado y sombra suave, tipografía
  del sistema, acento morado; las figuras usan un estilo de matplotlib a juego (sin marco
  superior/derecho, rejilla suave) manteniendo la paleta de datos de la sección 6.
- **Impresión**: hoja de estilos `@media print` que oculta la barra lateral, pone el
  resumen en la página 1 y evita cortar una tarjeta entre páginas.
- Autocontenido: CSS en línea, figuras como PNG en base64; sin internet ni archivos
  externos. Los números entran solo por marcadores de `reporte_plantilla.html` rellenados
  desde `hallazgos`.

## 7. Contrato con el Módulo 2 (`parametros_modulo2.json`)

Cortes de las categorías del ratio (1.1) · tramos de lluvia (1.3) · rango normal de
earnings (mínimo, mediana, máximo; sección 9 punto 1) · horas pico y **niveles de pago**
(Normal / Recargo / Alto: cortes y earnings típico de cada uno; sección 9 punto 1) · umbral
de mm/hr por zona o único (P3) y, si no es estimable, el **grupo de sensibilidad** por zona
(más sensible / como el resto) · zonas vulnerables con umbral más bajo (H-A + P3) · desfase
recomendado (P2) · ratio esperado por zona × hora × tramo (P2 + P3) · **% de repartidores
extra por nivel de pago y tramo de lluvia** (P5) · zonas secundarias por zona (P3 + 1.7).
Cada valor lleva su IC, su tamaño de muestra y su número de días distintos.

**Forma del contrato** (código en `contrato_modulo2/`, con `quality-rules`):
- Cada valor estimado es una `Estimacion` inmutable: `valor`, `ic_inferior`,
  `ic_superior`, `n`, `dias` y, donde aplica (P5), `significativo`. Un IC que no se pudo
  calcular (menos de 5 días) va como `null` con su `n` y sus `dias`; nunca `NaN` ni `inf`.
- Los conceptos del dominio tienen tipo propio (zona, tramo de lluvia, categoría del
  ratio, MXN, mm/hr), no cadenas ni números sueltos.
- El JSON lleva `version_esquema` y se valida contra `esquema_parametros_modulo2.json`
  (`additionalProperties: false`, campos obligatorios, rangos) **antes** de escribirse:
  si no valida, no se escribe.
- `construccion` es pura (recibe `hallazgos`, devuelve `ParametrosModulo2`); solo
  `EscritorJson` toca disco, y siempre en la ruta de salida de sus constantes.

## 8. Pruebas

Dos grupos. `uv run pytest` (rápidas: contrato) y `uv run pytest -m e2e` (afirmaciones:
ejecutan el análisis sobre el Excel real).

### 8.1 Afirmaciones del script

Una fixture de sesión `diag` importa `diagnostico.py`, llama a `ejecutar()` una vez (o
solo las etapas de `RAPPI_ETAPAS`) y ofrece `diag.value(expr)`: evalúa `expr` en el
espacio de nombres del módulo y devuelve el resultado pasado por JSON. Las ayudas para
leer figuras (`lectura_figuras.py`) se cargan en ese espacio. Tres niveles:

1. **El texto no inventa números**: las plantillas de conclusiones,
   `resumen_plantilla.md` y `reporte_plantilla.html` no contienen cifras escritas, solo
   marcadores, y todo marcador existe en `hallazgos`.
2. **El gráfico muestra lo que dice el texto** (las 12 figuras): lo dibujado (barras,
   puntos, líneas, celdas del mapa de calor, umbrales) coincide con `datos_fig[<id>]`, y
   los valores que cita la conclusión coinciden con la tabla.
3. **El número es correcto respecto al Excel** (lo que llega al resumen, al reporte y al
   JSON): `recalculo.py` lo recalcula con pandas directo, sin importar el script, con
   tolerancia definida en las pruebas; con bootstrap, valor puntual + IC que lo contiene.

### 8.1.1 Calidad de las gráficas contra el Excel *(pedido por la persona)*

Cada una de las 12 figuras tiene un bloque «figura ↔ Excel» que compara **lo dibujado
directamente con el Excel** recalculado en `recalculo.py` (sin pasar por `datos_fig`).
Así un error en la tabla intermedia no se esconde detrás de una figura que "coincide con
su tabla". Por figura:

| Qué | Cómo |
|---|---|
| **Valores** | Cada barra, punto, línea, caja (mediana y cuartiles), celda del mapa de calor e IC dibujado coincide con el recálculo |
| **Cobertura** | Se dibujan exactamente las categorías que deben (14 zonas, horas, 4 tramos, niveles de pago, 30 días); las omitidas por la regla de mínimos son justo las que marca el recálculo |
| **Orden** | Si la figura ordena (zonas por % o por sensibilidad), el orden dibujado es el del recálculo |
| **Filtro correcto** | La serie usa el subconjunto que dice su título (seco / lluvia, pago normal, hora pico) |
| **Umbrales y marcas** | Líneas de corte (1.8, rango normal, niveles de pago, cero) donde dicen el Excel o la configuración |
| **Lo que cita el texto** | Cada número de la conclusión que se ve en la figura es el dibujado |

**Rango normal estimado:** una prueba comprueba que el rango (mínimo, mediana, máximo y n)
sale del Excel con la definición del plan 1.4, que el MXN extra usa el máximo calculado,
y que con un Excel modificado (pagos normales más altos) el rango y el MXN extra cambian
en consecuencia: así se garantiza que no queda fijo en el código.

**Calidad de presentación** (prueba común a las 12): título; ejes con nombre y unidad
(%, MXN, mm/h, pedidos/repartidor); leyenda cuando hay más de una serie; colores solo de
la paleta, con el mismo color para el mismo tramo o nivel en todas las figuras; sin
series vacías ni `NaN` dibujados; ejes de porcentaje entre 0 y 100.

### 8.1.2 Reporte
- `reporte.html` existe, es autocontenido (sin `http://`, `https://` ni rutas a archivos
  externos) y trae las 12 figuras, idénticas byte a byte a los PNG de `figuras/`.
- **Línea base y KPI contra el Excel**: los valores de la franja (incluidas las horas pico
  resaltadas y la posición del rango) y el valor de cada tarjeta y cada punto de su mini-serie
  coinciden con el recálculo directo.
- Sin marcadores sin rellenar; cada número visible sale de `hallazgos` (se comprueba que
  cada cifra del HTML aparece en el texto rellenado de algún marcador).
- Un bloque y una tarjeta por pregunta (P1, H-A, P2, P3, P4, P5), limitaciones y tabla del
  Módulo 2; la etiqueta de cada tarjeta coincide con el veredicto calculado.
- El resumen cabe en una página (límite de líneas y caracteres) y la hoja de impresión
  existe.

Además: **humo** (12 PNG, resumen, reporte y JSON); **reproducible** (el script en un
proceso nuevo, desde otra carpeta, deja un JSON idéntico byte a byte); **ejecución
parcial** con `--etapas`.

### 8.2 Contrato con el Módulo 2 (`quality-rules` completa)
Sin cambios: TDD de `tipos`, `construccion` y `escritura` con escritor en memoria;
casos frontera (IC sin calcular, celdas sin datos, P5 no significativo, umbral no
estimable, valores en los cortes, `hallazgos` incompleto); seguridad (nada se escribe
sin validar, sin `NaN`/`inf`, claves desconocidas rechazadas, ruta fija en `salidas/`,
`pip-audit`); E2E: el JSON real valida y coincide con el recálculo.

## 9. Decisiones tomadas con la persona

1. **Rango normal de earnings y niveles de pago** *(decidido por la persona; la Etapa 0
   reemplazó la "base única + margen +10 %" y el prototipo de gráficas reemplazó la
   etiqueta por hora)*. El earnings no es continuo: se paga en tres niveles separados por
   huecos (no hay pagos entre 61 y 66 MXN).
   - **Rango normal:** mínimo, mediana y máximo del earnings en condiciones normales =
     horas **secas, con ratio Saludable y fuera de las horas pico** (Etapa 0: 49.0 –
     52.6 – 60.0 MXN, n = 1,546). Se excluyen las horas pico (12–14 h y 19–21 h; con ellas
     la mediana subía a 55.7). La base es única para las 14 zonas.
   - **Niveles de pago** (cortes en los huecos de los datos): **Normal** 49–61, **Recargo**
     67–79 (~la mitad de las horas pico, en las 14 zonas) y **Alto** 80–97 (en bloques de
     las 14 zonas, dentro y fuera de hora pico). Cada zona-hora se etiqueta **por su nivel,
     no por la hora** en que ocurre: así un mismo pago de 85 MXN no se llama "recargo" en
     hora pico y "otro incentivo" fuera de ella, y las categorías y colores son los mismos
     en Etapa 0, P4 y P5. Reemplaza a la etiqueta "recargo de hora pico / otro incentivo".
   - **Pago extra** = nivel Recargo o Alto. Los pocos pagos de 60.1–60.9 MXN quedan en
     Normal (ruido del corte). **MXN extra** = `(EARNINGS − 60.0) × ORDERS` en horas con
     pago extra.
   - **Gasto ineficiente:** pago extra cuyo ratio **esperado sin incentivo** (mediana en
     seco con pago normal de la misma zona-hora + efecto de la lluvia de P2) ya era ≤ 1.2.
     Se compara con el esperado y no con el observado porque el observado ya incluye el
     efecto del incentivo: con la regla anterior (ratio observado ≤ 1.2) un recargo que
     evitó la saturación contaba como desperdicio y salía un 71 % ineficiente; con el
     esperado sale un 6 % (plan, 1.5). **Sub-inversión:** nivel Normal con ratio observado
     > 1.8.
   - **Módulo 2** recibe el rango completo (mínimo, mediana, máximo) y los niveles con su
     earnings típico; la recomendación pasa a ser "de pago normal (52.6) a Recargo (~73) o
     a Alto (~85–93)" según el % de repartidores extra de P5.
   - **Tramos de lluvia:** se mantienen los 4 tramos, sin unir (decidido por la persona).
   - **P5 usa los niveles como variable.** Como el recargo solo aparece en la mitad de las
     horas pico, permite comparar horas pico con y sin recargo en la misma zona, hora y
     tramo de lluvia, lo que ayuda contra la causalidad inversa.
2. **Umbral de quiebre por zona** *(propuesta aceptada por defecto)*. Por zona, regresión
   del ratio sobre los mm/hr, controlando la hora. El umbral es el mm/hr en que el ratio
   esperado cruza 1.8 en las horas pico de esa zona. Se exporta también la función
   completa (base por hora + pendiente), para que el Módulo 2 proyecte el ratio con
   cualquier hora y lluvia. **Respaldo** (plan, P3): con solo 7 días de lluvia moderada o
   fuerte el umbral puede no ser estimable por zona; si su IC es demasiado ancho se reporta
   como no concluyente y el Módulo 2 usa el grupo de sensibilidad de P3.
3. **Denominador del "% del gasto en incentivos" (P4)** *(propuesta aceptada por
   defecto)*. Es el MXN extra de todas las horas con pago extra:
   `Σ (EARNINGS − 60.0) × ORDERS` en nivel Recargo o Alto.
4. **IC por día** *(decidido con la persona en el prototipo)*. La lluvia es idéntica en las
   14 zonas en cada hora, así que las zona-horas de una misma hora no son independientes:
   bootstrap por día y errores agrupados por fecha en todo el análisis (regla de IC de la
   sección 6). Una celda con muchas filas y pocos días no es fiable.
5. **Gráficas** *(decididas con la persona en el prototipo, 2026-12-13)*: las 12 figuras,
   la paleta y el estilo de la sección 6. Una sola gráfica por pregunta donde basta (P3
   sensibilidad, P4 por día, P5), sin doble eje, y la forma elegida según la pregunta, no
   por costumbre.

## 9.1 Decisiones del constructor (tomadas tras la revisión; corregibles)

- **Días en P4:** los días no reciben una clase propia; se describen sumando sus
  zona-horas (MXN por clase y zona-horas en sub-inversión), para que barras y calendario
  cuadren. Reemplaza a la clase de día por agregados de 1.6, que con la nueva regla de
  ineficiente (por zona-hora, con ratio esperado) ya no tiene una traducción directa.
- **Tramos con pocos días:** los tramos exportados al Módulo 2 quedan como en 1.3 y no se
  unen. Por zona o por celda se reporta N y días; con menos de 5 días, valor sin IC.
- **"Horas pico" de una zona** (umbral de quiebre): las 6 horas con más pedidos de
  la zona en seco, calculadas desde los datos (no quemadas).
- **Si P5 no logra estimar el efecto:** el JSON lleva siempre valor puntual, IC, N, días y
  una marca `significativo`. Si por tramo no es significativo, se añade la estimación
  agrupada entre tramos. El Módulo 2 decide qué usar.
- **Rótulos del histograma de Etapa 0:** se nombran con los niveles (Recargo, Alto) en vez
  de "Recargo de hora pico" y "Otros incentivos" del prototipo, para seguir la decisión 1.

## 10. Lo que queda al constructor

Nombres internos de funciones y `id` de `hallazgos`; estilo fino de las figuras y del
reporte dentro de la paleta; cómo leer los datos dibujados de cada figura; tolerancias de
las pruebas de nivel 3; tamaño del bootstrap. Las conclusiones se redactan **después** de
ver cada resultado, como plantillas con marcadores.

## 11. Criterios de aceptación

- En un clon limpio: `uv sync`, luego `uv run python modulo1_diagnostico/diagnostico.py`
  termina con código 0 y produce 12 PNG, `resumen_hallazgos.md`, `reporte.html` y
  `salidas/parametros_modulo2.json` válido.
- `reporte.html` se abre con doble clic sin internet y se ve como un dashboard; al
  imprimir a PDF, la página 1 es el resumen.
- `uv run pytest` y `uv run pytest -m e2e` pasan.
- Los hallazgos, el JSON y el texto del resumen coinciden con los valores ya validados
  del análisis (mismos números, mismas conclusiones).

