# Plan de análisis — Módulo 1 (Diagnóstico Operacional)

---

## Paso 1 — Definiciones operativas

### 1.1 Ratio operacional y categorías ✅

`Ratio = ORDERS / CONNECTED_RT` (por fila: zona-hora)

| Rango del ratio | Categoría | Origen |
|---|---|---|
| < 0.5 | Sobre-oferta | Definido en el caso |
| 0.5 – 0.9 | Holgura | Decisión propia (hueco del caso) |
| 0.9 – 1.2 | Saludable | Definido en el caso |
| 1.2 – 1.8 | Zona de riesgo | Decisión propia (hueco del caso) |
| > 1.8 | Saturación | Definido en el caso |

**Por qué:** el caso deja sin nombre los rangos 0.5–0.9 y 1.2–1.8. Nombrarlos permite
clasificar todas las horas y, más adelante, usar la "zona de riesgo" como nivel de alerta
previo a la saturación.

### 1.2 Horas con 0 repartidores conectados ✅

Si `CONNECTED_RT = 0` y hay pedidos, la hora se trata como **saturación total**
(se cuenta como saturación, no se excluye).

**Por qué:** es un dato real de la operación: hubo demanda y nadie para atenderla,
el peor caso posible. Excluirla escondería los momentos más críticos.

Tratamiento:

| Aspecto | Tratamiento |
|---|---|
| Categoría | Saturación |
| Valor del ratio | Indefinido (división entre cero): queda **sin número** y **fuera de los promedios** del ratio |
| Impacto | Se mide con los pedidos de esa hora (2/0 y 20/0 se reportan como 2 y 20 pedidos sin repartidor) |

**Por qué:** 2/0 y 20/0 son igual de saturación (no hay capacidad), pero no hacen el mismo
daño. El ratio mide balance, no tamaño del problema, así que el impacto se mide aparte
con el volumen de pedidos afectados.

Descartado:
- `ORDERS / (CONNECTED_RT + 1)`: cambiaría el ratio de todas las filas y dejaría de
  coincidir con los umbrales del caso.
- Asumir 1 repartidor: valor inventado, difícil de defender.

> Verificado con los datos: no hay ninguna hora con `CONNECTED_RT = 0`. La regla queda
> documentada sin efecto.

### 1.2.1 Ratio vs. impacto (aplica a todas las horas) ✅

El ratio mide el **balance** entre pedidos y repartidores, no el **tamaño** del problema:
4 pedidos / 2 repartidores y 200 / 100 dan el mismo ratio (2.0), pero el segundo afecta
a muchos más clientes. Por eso cada hallazgo de saturación se reporta con dos medidas:

- **Frecuencia:** cuántas horas cayeron en cada categoría.
- **Impacto:** cuántos pedidos ocurrieron en esas horas.

Si `CONNECTED_RT = 0` **y** `ORDERS = 0`, la hora se trata como **sin actividad**
(no es saturación).

**Por qué:** no hubo demanda ni oferta; contarla como saturación inflaría los niveles
críticos con horas en las que no se perdió ningún pedido.

### 1.3 Qué cuenta como lluvia ✅

Tramos de intensidad para agrupar las horas por `PRECIPITATION_MM` (mm/hr):

| Tramo | mm/hr |
|---|---|
| Seco | 0 |
| Ligera | > 0 y ≤ 2.5 |
| Moderada | > 2.5 y ≤ 7.6 |
| Fuerte | > 7.6 |

**Fuente:** American Meteorological Society, *Glossary of Meteorology*, entrada "rain"
(https://glossary.ametsoc.org/wiki/Rain): light = traza a 0.25 cm/h; moderate = 0.26 a
0.76 cm/h; heavy = más de 0.76 cm/h. El tramo "Seco" (0 mm/hr) es propio.

**Por qué:**
- Es un estándar externo: los cortes no se eligieron para forzar un resultado.
- Está en mm/hr, la misma unidad del dataset y de Open-Meteo (sirve tal cual para el Módulo 2).
- 4 tramos bastan para ver dosis-respuesta (más lluvia → ¿más saturación?) sin
  fragmentar demasiado los datos.

**Importante:** estos tramos son para **describir y agrupar**. No son el umbral de alerta:
el umbral de mm/hr que dispara alertas por zona sale del análisis (P2 y P3).

**Decisión: se mantienen los 4 tramos, sin unir.** Al revisar los datos, ningún tramo
queda tan corto como para unirlo: la lluvia fuerte tiene 126 horas en total, aunque solo
en 5 de los 30 días. Tampoco se unen tramos al analizar por zona: se reporta cuántas horas
hay (N) y el margen de error, que será ancho donde haya pocas horas. Los tramos que pasan
al Módulo 2 son estos mismos 4.

**Alternativa considerada y descartada (para el análisis por hora):** escala de lluvias de
la SEMAR (https://www.semar.gob.mx/meteorologia/tabla_pcp.htm): escasas < 5 mm,
ligeras 5–10, moderadas 10–20, fuertes 20–50, muy fuertes 50–70, intensas > 70.
- Clasifica lluvia **acumulada** (en los boletines mexicanos, por 24 h), no intensidad
  por hora. El dataset está en mm/hr.
- Aplicada por hora casi todo caería en "escasas" (< 5 mm/hr junta llovizna con lluvia
  moderada AMS) y no se vería dosis-respuesta.
- No se puede convertir dividiendo entre 24: la lluvia no cae uniforme durante el día.
- **Uso posible:** si alguna pregunta se analiza por día (p. ej. P4), la SEMAR aplica a la
  lluvia acumulada diaria (suma de las 24 horas). Se decide junto con la unidad de
  análisis (1.6).

### 1.4 Earnings normal (rango base) ✅

**Criterio:** como el earnings de Rappi no es un precio fijo, la base es un **rango**. Se
toma el `EARNINGS` en **condiciones normales** —horas **sin lluvia** (tramo Seco), con
ratio **Saludable** (0.9 – 1.2) y **fuera de las horas pico** (12–14 h y 19–21 h)—.

**El rango normal es un valor estimado, no un dato fijo:** se calcula con los datos del Excel
en cada ejecución (Etapa 0), como el mínimo, la mediana y el máximo del `EARNINGS` en las
condiciones normales de arriba. Ningún valor del rango se escribe a mano en el código: todo lo
que lo usa (MXN extra, gasto ineficiente, el "de X" del Módulo 2) toma el valor calculado. Si
cambia el Excel, cambia el rango.

**Rango normal estimado con el Excel del caso: 49.0 – 52.6 – 60.0 MXN** (mínimo, mediana y
máximo), de 1,546 horas. Estas cifras son la referencia de este Excel, no constantes.

- Se excluyen las horas pico porque, con ellas, la mediana subía a 55.7.
- Es una **base única para las 14 zonas**.

**Niveles de pago:** el earnings no es continuo. Se paga en **tres niveles separados por
huecos** (no hay ningún pago entre 61 y 66 MXN), y cada zona-hora se etiqueta por su nivel,
no por la hora en que ocurre:

| Nivel | Earnings (MXN) | Cuándo aparece |
|---|---|---|
| Normal | 49 – 61 | Casi todas las horas |
| Recargo | 67 – 79 | ~La mitad de las horas pico, en las 14 zonas |
| Alto | 80 – 97 | En bloques de las 14 zonas, dentro y fuera de hora pico |

- **Pago extra** = nivel Recargo o Alto. Los pocos pagos de 60.1 a 60.9 MXN quedan en
  Normal: son ruido del corte, no un incentivo.
- **MXN extra** = `(EARNINGS − máximo del rango normal estimado) × ORDERS`, solo en horas con
  pago extra (con el Excel del caso, el máximo es 60.0 MXN).

**Por qué:** la base es lo que se paga cuando no llueve y la operación está sana, es decir,
cuando no hacía falta incentivo extra. Los pagos normales forman un bloque continuo de 49 a
60 MXN y luego hay un hueco hasta ~66 MXN. Etiquetar por nivel (y no por hora) evita que un
mismo pago de 85 MXN se llame "recargo" en hora pico y "otro incentivo" fuera de ella, y
deja las mismas categorías y colores en todo el informe (Etapa 0, P4 y P5).

**Dónde se usa:**
- 1.5 Gasto ineficiente y 1.5.1 Sub-inversión: "pago extra" = nivel Recargo o Alto.
- P4: MXN extra por hora, separado por nivel (recargo / alto).
- P5: efecto de cada nivel de pago sobre los repartidores.
- Módulo 2: el "de X" de la recomendación, con X = mediana del rango normal estimado
  (**52.6 MXN** con el Excel del caso).

### 1.5 Gasto ineficiente ✅

Una zona-hora tiene **gasto ineficiente** cuando tiene **pago extra** (nivel Recargo o Alto,
ver 1.4) y, **sin ese incentivo**, el ratio esperado ya estaba en **Saludable, Holgura o
Sobre-oferta** (≤ 1.2): se pagó un incentivo que la operación no necesitaba.

`Ratio esperado sin incentivo = mediana del ratio en seco con pago normal (misma zona y
hora del día) + efecto de la lluvia del tramo (regresión de P2)`

| Categoría | Regla |
|---|---|
| Ineficiente | Pago extra y ratio esperado sin incentivo ≤ 1.2 |
| Pago extra justificado | Pago extra y ratio esperado sin incentivo > 1.2 |
| Sub-inversión (1.5.1) | Sin pago extra y ratio observado > 1.8 |
| Calibrada | El resto |

**Por qué:** el incentivo existe para atraer repartidores cuando faltan; pagarlo cuando
ya sobran o alcanzan es costo sin retorno. Se compara con el ratio **esperado sin
incentivo** y no con el observado porque el observado ya incluye el efecto del incentivo:
un recargo que atrajo repartidores y evitó la saturación deja el ratio en ≤ 1.2 y, con la
regla del ratio observado, se contaba como desperdicio. Con los datos, esa regla daba un
71 % del pago extra como ineficiente; con el ratio esperado sale un 6 %.

Cada hora ineficiente lleva su nivel de 1.4 (**recargo** o **alto**).

### 1.5.1 Sub-inversión ✅

Una zona-hora tiene **sub-inversión** cuando el earnings **no tiene pago extra**
(nivel Normal, ver 1.4) mientras el ratio está en **Saturación** (ratio > 1.8, incluidas las
horas con 0 repartidores y pedidos > 0): faltó incentivo cuando la operación lo necesitaba.

**Por qué:** P4 pregunta si el earnings está "bien calibrado", es decir, si sigue a la
necesidad. Se puede fallar por los dos lados: pagar de más sin necesidad (gasto
ineficiente, 1.5) o no pagar cuando hacía falta (sub-inversión). Revisar ambos completa
P4 y sirve de puente con P5.

### 1.6 Unidad de análisis ✅

**Base: zona-hora** (una fila del dataset). Se agrupa a nivel **día** solo en **P4**.

**Por qué:** la lluvia y la saturación cambian de una hora a otra; agrupar por día
diluiría un aguacero de una hora o una saturación en hora pico.

| Pregunta | Unidad |
|---|---|
| P1 Horas y zonas críticas | Zona-hora |
| P2 Lluvia y ratio | Zona-hora (misma hora y con desfase de 1–3 h) |
| P3 Zonas vulnerables | Zona-hora, resultado resumido por zona |
| P4 Calibración en el mes | Día y zona-día |
| P5 Earnings y saturación | Zona-hora |

**Reglas para agrupar por día (P4):**

| Medida diaria | Cálculo | Por qué no el promedio simple |
|---|---|---|
| Ratio del día | Total pedidos ÷ total repartidores | El promedio de ratios horarios pesa igual 4 am que 8 pm, y las horas con 0 repartidores lo vuelven infinito |
| Earnings del día | Promedio ponderado por pedidos | El costo real es earnings × pedidos |
| Lluvia del día | Suma de mm de las 24 h | Lluvia acumulada diaria (aquí aplica la escala SEMAR) |
| Gasto extra del día | Suma de `(EARNINGS − máximo del rango normal) × ORDERS` en horas ineficientes (regla de 1.5) | Se calcula por hora y se suma, sin perder qué horas fueron |

**Precaución de muestra: la lluvia es la misma en toda la ciudad.** En cada una de las 720
fechas-hora, las 14 zonas tienen exactamente los mismos mm/hr. Por eso:
- La muestra real de lluvia son **días**, no zona-horas: 14 días con lluvia ligera, 7 con
  moderada y 5 con fuerte.
- Las zona-horas de una misma hora de lluvia no son independientes. Los intervalos de
  confianza se calculan **remuestreando días completos** (bootstrap por día) o con errores
  **agrupados por fecha** en las regresiones (P2, P3 y P5).
- Una celda con muchas zona-horas pero pocos días (p. ej. 52 zona-horas en 2 días) no es
  fiable: la fiabilidad se juzga por el número de días, no por el de filas.

### 1.7 Atributos de zona (de la hoja ZONE_INFO) ✅

Las descripciones de las zonas aportan atributos que pueden explicar por qué una zona se
satura más o reacciona distinto a la lluvia. Se usan en las hipótesis de P1, P3 y P5.

| Zona | Descripción (resumida) | Atributos |
|---|---|---|
| Centro | Centro, alta densidad comercial/residencial | Densidad alta, uso mixto |
| Mitras Centro | Barrio tradicional residencial/comercial | Uso mixto |
| Apodaca Centro | Municipio suburbano, mezcla industrial | Suburbano, industrial |
| Escobedo | Suburbio residencial del norte | Suburbano, residencial |
| Carretera Nacional | Corredor de carretera sur, vías abiertas, comida rápida | Acceso por carretera, oferta de restaurantes |
| MTY_Apodaca_Huinalá | Zona industrial/logística del norte | Industrial |
| San Nicolás | Municipio residencial grande | Residencial |
| Santa Catarina | Suburbio oeste, lomas (~150 m sobre el valle) | Elevación |
| San Pedro | Municipio acomodado, ticket alto (~100 m) | Nivel socioeconómico alto, elevación |
| Cumbres Poniente | Residencial oeste, desarrollos nuevos (~80 m) | Elevación |
| La Fe | Residencial del este | Residencial |
| MTY_Guadalupe | Municipio del este, residencial mixto | Residencial |
| Independencia | Barrio popular, alta densidad de pedidos | Densidad alta, nivel socioeconómico popular |
| Santiago | Montaña/rural sur, solo acceso por carretera (~500 m) | Elevación, acceso por carretera, rural |

**Variables candidatas y mecanismo posible:**

| Variable | Zonas destacadas | Mecanismo posible |
|---|---|---|
| 1. Elevación / terreno | Santiago (500 m), Santa Catarina (150), San Pedro (100), Cumbres (80) | Subir lomas en moto con lluvia es peligroso → más repartidores se desconectan. Tiene orden natural: ¿la sensibilidad crece con la altura? |
| 2. Acceso vial | Santiago (solo carretera), Carretera Nacional | Una sola vía: sin ruta alternativa y difícil traer repartidores de otras zonas |
| 3. Densidad de pedidos | Centro, Independencia | Doble efecto posible: más repartidores cerca (aguanta mejor) o demanda que se dispara (se satura antes). Candidata a saturación estructural (P1) |
| 4. Nivel socioeconómico | San Pedro (acomodado), Independencia (popular) | Afecta al numerador: clientes con más poder adquisitivo podrían pedir más con lluvia |
| 5. Uso de suelo | MTY_Apodaca_Huinalá (industrial), Apodaca Centro (mixto) | Demanda de oficina/mediodía: la lluvia podría moverla menos o en otras horas |
| 6. Lejanía del centro | Santiago, zonas periféricas | Menos repartidores alrededor → subir earnings podría atraer menos (conecta con P5) |

**Precauciones:**
1. **Misma lluvia en todas las zonas.** Se temía que las zonas de montaña recibieran **más
   lluvia** (efecto orográfico) y se confundiera exposición con sensibilidad. Los datos lo
   descartan: la lluvia es idéntica en las 14 zonas en cada hora (ver 1.6). La comparación
   de P3 queda pareada de forma natural: mismas horas y mismos mm/hr para todas.
2. **Solo 14 zonas.** No alcanza para probar estadísticamente que un atributo causa la
   sensibilidad. Se mide la sensibilidad por zona con los datos y se revisa si el
   **ranking coincide con los atributos** (p. ej., ¿las zonas elevadas quedan arriba?).
   Se presenta como explicación coherente con los datos, no como prueba.

> Nota de datos: verificar que los nombres de zona coincidan entre RAW_DATA, ZONE_INFO y
> ZONE_POLYGONS (dos zonas usan prefijo `MTY_`, y hay acentos) antes de cruzar hojas.

---

## Paso 2 — Hipótesis por pregunta

### P1. Horas y zonas críticas ✅

> ¿En qué horas del día y en qué zonas la operación alcanza niveles críticos de
> saturación? Cuantifica.

**Hipótesis:** la saturación (ratio > 1.8) no es aleatoria: se concentra en **horas pico
(comida y cena)** y en **ciertas zonas**, y se repite día tras día.

**La confirma:** la saturación se concentra en ciertas horas del día de forma repetida, y
hay zonas cuyo % de saturación tiene un intervalo de confianza (por día) que no se
superpone con el de otras.

**La descarta:** saturación dispersa sin patrón de hora ni zona, o concentrada solo en
unos pocos días (señal de otra causa, probablemente lluvia → P2).

**Cuantificación** (frecuencia + impacto, ver 1.2.1):
- **Total del mes:** zona-horas saturadas (número y %) y pedidos ocurridos en ellas.
- **Por hora del día:** % de zona-horas en Saturación, en tres grupos: seco con pago
  extra, seco sin pago extra y con lluvia.
- **Por zona:** % de saturación en hora pico seca sin pago extra, con IC por día, y pedidos
  afectados en el mes.

**Por qué por hora y por zona, y no un mapa zona × hora:** con ~30 días por celda, las
diferencias de color entre zonas a una misma hora son ruido (no significativas salvo a las
20 h). La señal está en la hora, y entre zonas solo aparece al quitar las horas con
recargo.

**Separación de causas:** distingue tres problemas:
- **Saturación por falta de incentivo:** en seco, en hora pico y **sin recargo**. Con los
  datos, casi toda la saturación en seco es de este tipo (de 513 zona-horas saturadas, 509
  no tenían pago extra; en hora pico seca con recargo la saturación es 0 %). No es un
  problema estructural de la zona sino de **sub-inversión** (conecta con P4 y P5).
- **Saturación por lluvia:** solo aparece cuando llueve. Es la que ataca el motor de
  alertas (Módulo 2).
- **Saturación estructural de la zona:** la que quedaría incluso con incentivo; se revisa
  en H-A.

Evita confundir hora pico con lluvia (variable confusora) y conecta P1 con P2 y P4.

### P2. Variable externa y mecanismo ✅

> ¿Qué variable externa del dataset se correlaciona con el deterioro del ratio
> operacional? Describe el mecanismo.

**Hipótesis:** la variable es la **precipitación**. A más mm/hr el ratio sube, y lo hace
**por los dos lados a la vez**:
- **Suben los pedidos** (numerador): la gente no sale y pide a domicilio.
- **Bajan los repartidores conectados** (denominador): manejar moto con lluvia es peligroso.

**La confirma:**
1. **Dosis-respuesta:** el ratio sube escalonado entre Seco → Ligera → Moderada → Fuerte.
2. **Resiste los controles:** el efecto se mantiene comparando la **misma zona a la misma
   hora del día** con y sin lluvia (descarta que la lluvia solo coincida con la hora pico).
3. **Mecanismo visible en cada lado:** cambio % de pedidos y cambio % de repartidores
   frente a la misma zona-hora en seco.

**La descarta o la cambia:**
- **El efecto desaparece al controlar la hora:** la lluvia solo coincidía con la hora
  pico (variable confusora).
- **Solo se mueve un lado:** no descarta la hipótesis, pero **cambia el mecanismo** y la
  acción. Si el problema son los repartidores, la palanca es el earnings; si son los
  pedidos, el earnings no alcanza.

**Métodos:**

| Qué | Para qué |
|---|---|
| Exceso de ratio por tramo de lluvia frente a la misma zona-hora en seco (todos los valores + mediana) | Dosis-respuesta sin mezclar la hora pico |
| Regresión: `ratio ~ tramo_lluvia + hora + zona + día_semana + nivel_pago` | Efecto de la lluvia descontando lo demás |
| Cambio % de pedidos y de repartidores frente a la misma zona-hora en seco, **solo en horas con pago normal** | Mecanismo: qué lado se mueve |
| Desfase: lluvia en *t* vs. ratio en *t+1*, *t+2*, *t+3* | ¿El efecto dura tras la lluvia? Alimenta la decisión "¿1h o 3h?" del Módulo 2 |
| Correlación (Spearman) | Dato inicial, **no conclusión** |

**Por qué el exceso y no el ratio en bruto:** la mitad de las zona-horas con lluvia cae en
hora pico (que es solo el 25 % del día), así que el ratio en bruto mezcla la lluvia con la
hora. Medido como exceso sobre la misma zona-hora en seco, la caja de puntos y el efecto de
la regresión miden lo mismo. El umbral de saturación (1.8) se dibuja traducido a exceso
para una hora pico típica con lluvia (base en seco ≈ 1.27 + exceso ≈ 0.53).

**Día de la semana:** no es variable externa, pero puede confundir (si llovió justo en
fines de semana, de más demanda, parecería efecto de la lluvia). Entra como control.

**Nivel de pago:** tampoco es variable externa, pero con lluvia se pagaron incentivos que
atrajeron repartidores y tapaban parte del efecto. Entra como control en la regresión y,
en el mecanismo, se usan solo horas con pago normal: en las horas con incentivo, el lado de
los repartidores lo mueve el pago, no la lluvia. Con este control, la lluvia fuerte pasa a
tener un efecto concluyente.

### P3. Zonas vulnerables ✅

> ¿Todas las zonas responden igual a esa variable? Identifica las más vulnerables y
> explica por qué tienen mayor sensibilidad.

**Hipótesis:** las zonas **no** responden igual. Las más vulnerables serían las de
**elevación** y **acceso limitado** (Santiago, Santa Catarina, Carretera Nacional; ver 1.7).
Alternativa a vigilar: zonas de **alta densidad** (Centro, Independencia), donde la demanda
podría dispararse con la lluvia.

**Cómo medir la sensibilidad por zona** (todas las zonas reciben **los mismos mm/hr** a la
misma hora, ver 1.6 y 1.7, así que la comparación ya es pareada):

| Medida | Qué dice | Para qué sirve |
|---|---|---|
| Aumento del ratio con lluvia moderada/fuerte vs. misma zona-hora en seco, comparado con la **mediana de las otras 13 zonas** a la misma hora | Cuánto más empeora la zona que el resto | Medida principal del ranking |
| Umbral de quiebre: mm/hr a partir del cual la zona supera 1.8 | Con cuánta lluvia se satura | **Umbral de alerta por zona** en el Módulo 2 (ver precaución) |
| Qué lado se mueve: cambio % de pedidos y de repartidores por zona, con lluvia moderada/fuerte y pago normal | El "por qué" de la sensibilidad | Explicación con datos, cruzada con los atributos (1.7) |

**Por qué la mediana de las otras zonas y no la media:** las zonas más sensibles mueven la
media del resto; con la media, otras zonas salían "más resistentes" solo por restar a las
sensibles. Por eso solo se marca el grupo **más sensible** (IC de la diferencia por encima
de 0); el resto se reporta como "como el resto".

**Vulnerable ≠ solo sensible:**
`Vulnerabilidad = qué tan cerca de 1.8 está la zona en seco + cuánto sube con lluvia.`
Una zona con ratio 1.6 en seco se satura con un aumento pequeño; una con 0.9 aguanta
aumentos grandes. Se reportan ambos: el aumento y el nivel alcanzado.

**La confirma:** zonas cuya diferencia frente a la mediana del resto tiene un IC por
encima de 0, y ranking coherente con los atributos (p. ej., zonas elevadas arriba).
Con los datos: Santiago, Carretera Nacional y Santa Catarina (elevación o acceso por
carretera). Lo que las separa es la **caída de repartidores** (−55 %, −45 % y −39 %, frente
a −22 % a −33 % en el resto); los pedidos suben parecido en todas.

**La descarta:** efectos parecidos en todas las zonas (intervalos que cruzan 0).
También es un hallazgo válido: el Módulo 2 usaría un **umbral único** para todas.

**Precaución de muestra:** la lluvia moderada o fuerte ocurre en solo 7 días, iguales para
todas las zonas (ver 1.6). Los intervalos se calculan remuestreando días y salen anchos; se
dice explícitamente. El **umbral de quiebre por zona** puede no ser estimable con tan pocos
días: si su intervalo es demasiado ancho, se reporta como no concluyente y el Módulo 2 usa
el grupo de sensibilidad (más sensible / como el resto) en vez de un umbral por zona.

### Hipótesis adicional H-A. Ratio alto estructural por tipo de zona ✅

> Complementa P1 (saturación estructural) y P3 (vulnerabilidad).

**Hipótesis:** las zonas **lejanas y de alta montaña** o de **nivel socioeconómico bajo**
tienen ratios más altos **incluso sin lluvia**.

**Mecanismos posibles (distintos según el tipo de zona):**
- **Lejanas / alta montaña** (Santiago, Santa Catarina): pocos repartidores conectados
  (denominador bajo). Menos repartidores viven cerca o quieren trabajar ahí.
- **Nivel socioeconómico bajo** (Independencia, "working-class"): muchos pedidos
  (numerador alto: "high order density") frente a la oferta de repartidores.

**Cómo se prueba:**
- Ratio mediano por zona **solo en horas secas**, comparando **la misma hora del día**
  para no confundir con la hora pico.
- Ranking de zonas por ratio en seco: ¿las lejanas, de montaña o populares quedan arriba?
- Qué lado explica el ratio alto en cada zona: pocos repartidores o muchos pedidos.
- **Desviación del ratio** de cada zona frente a la ciudad, mostrada en la gráfica de
  pedidos vs. repartidores como la distancia vertical a la diagonal
  (`pedidos relativos ÷ repartidores relativos − 1`). Con los datos va de −16 %
  (MTY_Apodaca_Huinalá) a +11 % (Santa Catarina).

**La confirma:** esas zonas encabezan el ranking en seco, y el lado que se mueve coincide
con el mecanismo esperado (montaña → pocos repartidores; popular → muchos pedidos).

**La descarta:** sus ratios en seco son parecidos al resto.

**Precauciones:**
- Solo 14 zonas: se presenta como coherencia entre ranking y atributos, no como prueba (ver 1.7).
- El nivel socioeconómico solo es explícito en dos descripciones: Independencia
  ("working-class") y San Pedro ("affluent"). Para el resto no hay dato; no se asume.
- Las medianas de las 24 horas las dominan las horas de noche (≈1 pedido y 2 repartidores),
  que dicen poco del ratio. Como comprobación, en **hora pico seca** (suma de pedidos ÷
  suma de repartidores) todas las zonas quedan a menos de ±5 % del ratio de la ciudad: la
  hipótesis no se sostiene con fuerza.

**Conexión:** si se confirma, estas zonas parten más cerca de 1.8 en seco, así que son
**más vulnerables** a la lluvia (P3) y en el Módulo 2 podrían necesitar un umbral de
alerta más bajo.

### P4. Calibración del earnings en el mes ✅

> ¿El nivel de earnings (incentivos) está bien calibrado a lo largo del mes? ¿Detectas
> periodos con gasto ineficiente? Muestra los días exactos.

**Hipótesis:** **no** está bien calibrado. Hay **días o bloques de días concretos** con
pago extra (nivel Recargo o Alto) sin necesidad (gasto ineficiente, 1.5), y posiblemente
horas saturadas sin pago extra (sub-inversión, 1.5.1).

**Patrones a buscar (explican por qué se descalibró):**
- **Inercia:** el earnings sube por un evento de lluvia y se queda alto los días
  siguientes aunque ya no llueva.
- **Calendario fijo:** sube en días fijos (fines de semana, quincena 15 y 30, inicio de
  mes) sin relación con la demanda real.
- **Respuesta tardía:** sube **después** de la saturación, no antes.

**Cómo se analiza** (agrupado por día, reglas de 1.6):

| Qué | Para qué |
|---|---|
| Clasificar cada zona-hora (1.5): ineficiente / justificado / sub-inversión / calibrada | Base de todo lo demás |
| MXN extra por día, separado en ineficiente (recargo / alto) y justificado, con la lluvia del día y las zona-horas en sub-inversión | Dar los **días exactos** y cuantificar: "X MXN de más, Y % del pago extra" |
| Calendario día × hora con **cantidades sumadas** de las 14 zonas: MXN ineficientes y zona-horas en sub-inversión | ¿El problema es el día entero o ciertas horas? |

**Por qué cantidades sumadas en el calendario:** un calendario con la clase de la ciudad
(promedio de earnings de las 14 zonas) pintaba como "justificado" horas donde unas zonas
tenían recargo y otras no, y contradecía a las barras por día. Sumando MXN y zona-horas,
ambas gráficas cuadran.

**La confirma:** fechas concretas con pago extra donde no hacía falta, u horas saturadas
sin pago extra.

**La descarta:** el pago extra solo aparece donde, sin él, la operación se habría acercado
a la saturación (bien calibrado; también se reporta).

**Con los datos:** el resultado se invierte respecto a la regla anterior. **Sobra poco:**
el 6 % del pago extra del mes (32,409 de 506,338 MXN) fue ineficiente, concentrado en
incentivos de nivel alto fuera de hora pico los días 3, 7, 14, 20 y 22. **Falta en hora
pico:** 509 zona-horas saturadas sin pago extra (ver P1). De los patrones, la
inercia solo tiene un indicio débil (3 casos: incentivos dos días después de días de
lluvia).

**Resultado esperado:** lista de fechas con su categoría, gasto extra en MXN y el patrón
que lo explica (inercia, calendario o respuesta tardía).

### P5. Earnings y saturación ✅

> ¿Qué relación tiene el nivel de earnings con la saturación operacional? ¿Es una
> relación simple o depende de otras condiciones?

**Hipótesis:** la relación **no es simple; depende de las condiciones**:
- **Seco o lluvia ligera:** subir el earnings atrae repartidores y baja el ratio.
- **Lluvia fuerte:** el efecto se debilita (aunque se pague más, menos gente sale en moto).
- **Zonas lejanas / de montaña** (H-A, 1.7): efecto menor, hay pocos repartidores alrededor.
- **Rendimientos decrecientes:** pasado cierto nivel de pago, pagar más ya no atrae a más
  gente.

**Trampa principal: causalidad inversa.** Si Rappi sube el earnings **porque** ya hay
saturación, la correlación simple mostrará "earnings alto ↔ ratio alto" y parecerá que el
incentivo empeora las cosas. Para evitarla:

| Técnica | Cómo ayuda |
|---|---|
| Medir el efecto sobre **repartidores conectados**, no sobre el ratio | El earnings actúa sobre la oferta; los pedidos no dependen del pago al repartidor |
| Comparar dentro del mismo tramo de lluvia, zona y hora | Condiciones iguales: solo cambia el earnings |
| Orden en el tiempo: earnings en *t* vs. repartidores en *t+1* | Si primero sube el earnings y luego llegan repartidores, apunta a causa |
| Regresión con interacción: `log(repartidores) ~ nivel_pago × tramo_lluvia + hora + zona`, y la misma para el ratio | ¿El efecto del pago **cambia** según la lluvia? Responde "¿depende de otras condiciones?" |
| Los 3 niveles de pago de 1.4 (Normal, Recargo, Alto) en vez de una pendiente por MXN | Detectar rendimientos decrecientes sin suponer que cada peso suma lo mismo |

**Por qué niveles y no una pendiente por MXN:** el earnings viene en tres niveles separados
por huecos (1.4). Una pendiente "repartidores por MXN" mide en realidad el salto entre
niveles y lo reparte por peso como si fuera continuo. **Por qué en %:** en hora pico seca
el recargo sube los repartidores un +52–58 % en todas las zonas, pero en número absoluto va
de +4 a +12 según el tamaño de la zona; el % se puede trasladar a cualquier zona.

**Gráfica:** una sola, de interacción: una línea por tramo de lluvia sobre los tres
niveles de pago, en dos paneles (repartidores en % y ratio). Si las líneas no son
paralelas, el efecto depende de la lluvia. Las celdas con menos de 5 días distintos se
dibujan sin IC (tendencia, no estimación; ver 1.6).

**La confirma:** el efecto del pago sobre los repartidores es claramente distinto según el
tramo de lluvia.

**La descarta:** mismo efecto en todas las condiciones (relación simple).

**Con los datos:** la relación no es simple, pero dos hipótesis no se cumplen:
- Con lluvia fuerte el pago **no** pierde efecto: el pago alto lleva el ratio de todos los
  tramos a niveles parecidos (≈ −0.4 frente a seco con pago normal).
- El efecto proporcional del recargo es parecido en todas las zonas (+52–58 %): la zona
  no cambia el efecto en %, solo el número de repartidores que representa.

**Lo que entrega al Módulo 2:** **% de repartidores extra por nivel de pago y tramo de
lluvia**. Con eso se calcula la recomendación:
1. Repartidores necesarios = pedidos esperados ÷ ratio objetivo.
2. Faltantes = necesarios − conectados esperados.
3. Nivel de pago = el más bajo (Recargo o Alto) cuyo % extra, aplicado a los conectados
   esperados de la zona, cubre a los faltantes en ese tramo de lluvia.
4. Resultado: "pasar de pago normal (*52.6* MXN) a recargo (~73 MXN)" o "a nivel alto
   (~85–93 MXN)".

(El ratio objetivo —volver a 1.2 o solo bajar de 1.8— se decide en el Módulo 2.)

**Precauciones:**
- Son datos observados, no un experimento: la causalidad inversa se **reduce** con estas
  técnicas, pero no se elimina del todo, y se dice explícitamente.
- Varias combinaciones de nivel × lluvia tienen solo 1–4 días: su efecto es una tendencia
  y se reporta así.

## Paso 3 — Orden de trabajo ✅

| # | Etapa | Qué produce | Depende de |
|---|---|---|---|
| 0 | Revisión de datos | 10,080 filas (14 zonas × 24 h × 30 días) sin combinaciones faltantes; nombres de zona iguales en las 3 hojas; nulos y negativos; nº de horas con 0 repartidores (1.2: ninguna); horas y días por tramo de lluvia (1.3, 1.6); lluvia igual en todas las zonas (1.6); **rango base estimado** y **niveles de pago** (1.4: con el Excel del caso, 49.0 – 52.6 – 60.0 MXN; Normal / Recargo / Alto) | — |
| 1 | P1 | Saturación por hora (seco con y sin pago extra, y con lluvia) y por zona (hora pico seca sin pago extra), con el total del mes | 0 |
| 2 | H-A | Ranking de zonas por ratio en seco | P1 (cálculo en seco) |
| 3 | P2 | Efecto de la lluvia, mecanismo y desfase | P1 (línea base) |
| 4 | P3 | Sensibilidad y vulnerabilidad por zona, umbral de quiebre | P2, H-A |
| 5 | P4 | Días exactos de gasto ineficiente y sub-inversión, en MXN | 0 (rango base) |
| 6 | P5 | Efecto de cada nivel de pago según la lluvia (% de repartidores extra y cambio del ratio) | P2, P3, H-A |
| 7 | Resumen de 1 página | Patrones + impacto cuantificado (entregable del caso) | Todo |

## Paso 4 — Qué necesita el Módulo 2 del análisis ✅

| Lo que pide el motor | De dónde sale |
|---|---|
| Umbral de mm/hr que dispara la alerta, ¿igual para todas las zonas? | P3: umbral de quiebre por zona (o único si responden igual). Con solo 7 días de lluvia moderada/fuerte puede no ser estimable por zona: entonces se usa el grupo de sensibilidad de P3 |
| Umbral más bajo en zonas vulnerables | H-A + P3: zonas que en seco ya están cerca de 1.8 |
| Anticipación (forecast 1h vs. 3h) | P2: análisis de desfase |
| Nivel de riesgo (bajo / medio / alto / crítico) | 1.1: categorías del ratio proyectado |
| "Subir earnings de X a Y MXN" | X = mediana del rango base estimado (52.6 MXN con el Excel del caso, 1.4); Y = nivel de pago que cubre a los repartidores faltantes: Recargo (~73 MXN) o Alto (~85–93 MXN), según el % extra de P5 |
| Ratio proyectado ("~1.9 basado en histórico") | P2 + P3: ratio esperado por zona y tramo de lluvia |
| Zonas secundarias a monitorear | P3 + 1.7: zonas vecinas con sensibilidad parecida |
| Evitar alertas repetidas | No sale del análisis: decisión de diseño del Módulo 2 |
