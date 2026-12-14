# Módulo 2b · Motor de decisión de alertas por lluvia

Este documento responde las cuatro preguntas del motor de decisión, da las fórmulas que usa el servicio y muestra la forma del mensaje.
Todos los números salen del Módulo 1 (`modulo1_diagnostico/salidas/parametros_modulo2.json`, esquema 2.1.0) y de los datos de marzo de 2024 (`rappi_delivery_case_data.xlsx`).
Las tablas que se mencionan están en el [modelo de datos](modelo-de-datos-del-motor-de-alertas-sqlite-6-tablas-light.svg) y las perillas de política en [`.env.example`](../.env.example).

---

## Resumen

| Pregunta | Respuesta |
|---|---|
| ¿Qué umbral dispara la alerta? | No hay un solo número de mm/h. Con lluvia, el ratio proyectado de la zona en esa hora da uno de cuatro niveles: **BAJO** por debajo de **1.51**, **MEDIO** entre **1.51 y 1.8**, **ALTO** desde **1.8** y **CRÍTICO** cuando el pago necesario pasa el tope de 97 MXN (ratio ~3.73 o más). Los mm/h necesarios cambian por zona y hora: a las 20 h van de **0.7 mm/h** (San Nicolás) a **3.0 mm/h** (Centro); a las 17 h, de **4.5 mm/h** (Santiago) a **18.7 mm/h** (Centro). |
| ¿Con cuánta anticipación? | **1 hora.** El pago extra trae repartidores en la misma hora (+55 %) y casi nada después (+12 %), y la lluvia mueve el ratio sin desfase (0 h). Anticipar 3 h gasta antes de que llueva sin dejar repartidores guardados. |
| ¿Cuánto subir el earnings? | El pago que, según el efecto medido en P5, trae los repartidores que faltan para bajar el ratio a **1.51**. Ejemplo: ratio 1.9 → **de 55 a 63 MXN**. En marzo la recomendación en ALTO o CRÍTICO quedó entre **61 y 97 MXN**, con mediana de **74 MXN**. |
| ¿Cómo no repetir la alerta? | Una alerta abierta por zona. Solo se manda mensaje cuando la zona **abre**, **escala** a un nivel mayor, **sube** el pago 5 MXN o más o **cierra** (si se había subido el pago). En marzo esto quita los **230** bloques que solo repetían lo ya dicho, y todo sale en **44** de las 720 revisiones horarias. |

---

## Fórmulas

### Datos de entrada

| Símbolo | Qué es | De dónde sale |
|---|---|---|
| `mm` | lluvia esperada en la próxima hora (mm/h) | Open-Meteo (modo vivo) o la hoja `RAW_DATA` del Excel (modo repetición) |
| `h` | hora local de la hora pronosticada (0–23) | reloj del servicio, `ZONA_HORARIA` |
| `base(z, h)` | ratio sin lluvia de la zona `z` a la hora `h` | `base_ratio.ratio_base` |
| `pico(z, h)` | 1 si `h` es hora pico de la zona | `base_ratio.es_pico` (misma fila que `base(z, h)`) |
| `pend_pico(z)`, `pend_fuera(z)` | cuánto sube el ratio por cada mm/h, en hora pico y fuera de ella | `zonas.pendiente_pico_mm_h`, `zonas.pendiente_fuera_pico_mm_h` |
| `CORTE` | ratio de saturación, 1.8 | `parametros_modulo1.corte_saturacion` |
| `V` | variación de la proyección del percentil elegido: +18.83 % con p80 | `parametros_modulo1.variacion_p80_pct` (o `_p90_pct`), según `PERCENTIL_COBERTURA` |
| `(P0, 0)`, `(P1, R1)`, `(P2, R2)` | pago típico y repartidores extra: normal (54.5 MXN, 0 %), recargo (72.6 MXN, +55.09 %), alto (85.7 MXN, +103.87 %) | `parametros_modulo1.pago_*_mxn`, `repartidores_*_pct` |
| `TOPE` | pago máximo observado, 97 MXN | `parametros_modulo1.pago_tope_mxn` |
| secundarias(z) | zonas a vigilar junto con `z` | `zonas_secundarias` |

### 1. Ratio proyectado

```
pendiente(z, h) = pend_pico(z)   si pico(z, h) = 1
                  pend_fuera(z)  si no

ratio_proyectado = base(z, h) + pendiente(z, h) × mm
```

Es la función de P3 del Módulo 1, ajustada con horas de pago normal.

### 2. Ratio objetivo

```
objetivo = CORTE ÷ (1 + V / 100) = 1.8 ÷ 1.1883 = 1.51
```

En las horas de alerta de marzo el ratio real quedó hasta 18.83 % por encima del proyectado en 8 de cada 10 horas (P3, IC [7.1, 46.6]). Si el motor apunta a 1.51, el ratio real queda por debajo de 1.8 en 8 de cada 10 horas.

### 3. Nivel de riesgo

```
si mm = 0                         → sin nivel (la saturación sin lluvia la resuelve el earnings fijo, P4)
si ratio_proyectado < objetivo    → BAJO
si ratio_proyectado < CORTE       → MEDIO
si pago sin tope (fórmula 5) > TOPE → CRITICO
si no                             → ALTO
```

Los niveles tienen orden BAJO < MEDIO < ALTO < CRITICO. CRITICO no usa un ratio nuevo: sale del tope del Módulo 1 (ni el pago más alto observado cubre el hueco). En el código, la base y el `.env` se guarda `CRITICO`; el mensaje dice `CRÍTICO`.

Cada nivel se activa o desactiva en el `.env` con una sola variable JSON:

```
NIVELES_RIESGO={"BAJO": true, "MEDIO": true, "ALTO": true, "CRITICO": true}
```

Si falta, los cuatro quedan activos. Un nivel desactivado se trata como "sin nivel" en su rango: no abre ni escala. Por ejemplo, con BAJO en `false` las lloviznas no avisan. Un JSON mal formado, un nivel desconocido o faltante, o un valor que no sea `true`/`false` detiene el arranque con código 2.

### 4. Umbral de lluvia implícito

Para mostrar o explicar el umbral en mm/h de una zona y hora:

```
mm_para_ALTO(z, h)  = max(0, (CORTE    − base(z, h)) ÷ pendiente(z, h))
mm_para_MEDIO(z, h) = max(0, (objetivo − base(z, h)) ÷ pendiente(z, h))
```

Si da 0, la zona ya está saturada sin lluvia a esa hora y cualquier lluvia la pone en ALTO o CRÍTICO.

### 5. Earnings recomendado (solo en ALTO y CRÍTICO)

```
faltan_pct = 100 × (ratio_proyectado ÷ objetivo − 1)        # repartidores extra que hacen falta

si faltan_pct ≤ R1:  pago = P0 + faltan_pct ÷ R1 × (P1 − P0)
si faltan_pct ≤ R2:  pago = P1 + (faltan_pct − R1) ÷ (R2 − R1) × (P2 − P1)
si no:               pago = P2 + (faltan_pct − R2) ÷ (R2 − R1) × (P2 − P1)   # sigue la última pendiente

pago = min(pago, TOPE), redondeado al MXN más cercano (las mitades hacia arriba)
```

Se interpola entre los tres niveles de pago de P5 en vez de usar una sola pendiente, porque una recta (+2.4 % de repartidores por MXN) sobrestima el nivel alto.
En BAJO y MEDIO no se sube el pago: es un aviso para estar atentos.

| Ratio proyectado | Repartidores que faltan | Pago recomendado |
|---|---|---|
| 1.8 | +19 % | 61 MXN |
| 1.9 | +25 % | 63 MXN |
| 2.0 | +32 % | 65 MXN |
| 2.2 | +45 % | 69 MXN |
| 2.5 | +65 % | 75 MXN |
| 3.0 | +98 % | 84 MXN |
| 3.5 | +131 % | 93 MXN |
| 3.73 o más | +146 % o más | 97 MXN (tope): **CRÍTICO** |

La última fila es CRÍTICO: el pago sin tope pasa de 97 MXN y se recomienda el tope.

### 6. Pago "de" en el mensaje

```
de = round(P0) = 55 MXN                  al abrir, o al escalar desde BAJO o MEDIO
de = earnings_mxn de la alerta abierta   al subir, o al escalar de ALTO a CRÍTICO
```

---

## 1. ¿Qué umbral de precipitación dispara una alerta? ¿Es el mismo para todas las zonas?

**No es el mismo.** Ni siquiera es un solo número por zona: depende de la hora.

El problema no es la lluvia en sí, sino que el ratio pase de 1.8. Una misma lluvia empuja más a unas zonas que a otras, y una zona a la hora de la cena ya está cerca de saturarse sin lluvia. Por eso el motor no compara mm/h contra un umbral fijo: proyecta el ratio con la función de cada zona (fórmula 1) y lo compara contra 1.51 (de BAJO a MEDIO) y 1.8 (ALTO); por encima, el tope del pago separa ALTO de CRÍTICO (fórmula 3).

Lo que dice el Módulo 1:
- **Cada mm/h pesa distinto por zona.** En hora pico, Santiago sube +0.32 de ratio por mm/h, Carretera Nacional +0.20 y Santa Catarina +0.18. Centro sube +0.10 y Cumbres Poniente +0.07. Son las tres zonas que el Módulo 1 marca como más sensibles.
- **La hora cambia el punto de partida.** Las horas pico (12–14 y 19–21 h) parten de un ratio base mucho más alto que el resto del día.

Umbral implícito (fórmula 4), en mm/h para llegar a ALTO:

| Zona | 13 h (comida) | 20 h (cena) | 17 h (fuera de pico) |
|---|---|---|---|
| Santiago | 0.37 | 0.79 | 4.53 |
| Carretera Nacional | 0.13 | 0.81 | 5.57 |
| Santa Catarina | 0 | 0.83 | 8.74 |
| San Nicolás | 0 | 0.72 | 17.43 |
| Independencia | 0 | 0.88 | 11.86 |
| Apodaca Centro | 0 | 1.66 | 14.37 |
| Escobedo | 0 | 1.93 | 11.64 |
| MTY_Guadalupe | 0 | 1.94 | 14.89 |
| San Pedro | 0.42 | 2.02 | 15.79 |
| MTY_Apodaca_Huinalá | 0 | 2.05 | 14.90 |
| La Fe | 0.48 | 2.13 | 12.23 |
| Mitras Centro | 0 | 2.27 | 14.44 |
| Cumbres Poniente | 0 | 2.52 | 12.46 |
| Centro | 0 | 2.95 | 18.74 |

Cómo se lee:
- **A la hora de la comida** casi todas las zonas ya parten saturadas, así que cualquier lluvia las pone en ALTO o CRÍTICO.
- **En la cena** basta con menos de 1 mm/h en Santiago, Carretera Nacional, Santa Catarina, San Nicolás e Independencia; Centro necesita casi 3 mm/h.
- **Fuera de pico** se necesita lluvia fuerte. En marzo la lluvia máxima fue 10.3 mm/h, así que en varias zonas fuera de pico la alerta no se dispara nunca.

En marzo, de las 616 zona-horas con lluvia, **270** quedaron en BAJO, **63** en MEDIO, **275** en ALTO y **8** en CRÍTICO (todas en Santiago, con ratio de 3.85 a 4.97). Hubo alguna alerta en 13 días; ALTO o CRÍTICO, en 10.

**Evidencia de que la regla funciona** (horas con lluvia y pago normal, marzo): de las zona-horas con ratio proyectado de 1.8 o más, saturó el **93 %** (155 zona-horas, 7 días). Entre 1.51 y 1.8 saturó el **30 %** (54, 6 días), lo que justifica un aviso MEDIO sin subir el pago. Por debajo de 1.51 casi no hubo saturación: **0 %** entre 1.2 y 1.51 y **1 %** por debajo de 1.2; por eso BAJO solo pide vigilar.

---

## 2. ¿Con cuánta anticipación actuar? (1 h frente a 3 h)

**1 hora.** El servicio revisa cada hora el pronóstico de la hora siguiente (`HORIZONTE_H=1`) y pide actuar en los próximos 30 minutos.

El costo de cada opción:
- **3 h da más ventana, pero cuesta más.** Se subiría el pago antes de que llueva, y en horas que muchas veces terminan secas: en marzo, 12 de las 19 rachas de lluvia fueron lloviznas de 1 a 2 horas, de 0.7 mm/h o menos. Además, el pronóstico se equivoca más mientras más lejos mira.
- **1 h da menos ventana, pero es suficiente aquí.** Los datos muestran que no hace falta más:
  - **El pago trae repartidores de inmediato.** El recargo suma +55 % de repartidores en la misma hora (IC [+53, +57]) y solo +12 % en la hora siguiente (IC [+6, +19]) (P5). Pagar antes no deja repartidores "guardados" para cuando empiece la lluvia.
  - **La lluvia mueve el ratio en la misma hora.** El desfase recomendado por P2 es 0 h: no hay efecto que se arrastre a las horas siguientes.
  - **Las tormentas crecen poco a poco.** Las 7 tormentas de marzo de 3 horas o más duraron de 3 a 7 horas y llegaron a su máximo entre la hora 3 y la 5. La alerta abre en la primera hora y el pago se ajusta hacia arriba hora por hora (mensaje "sube") conforme se acerca el máximo.
- **Cierre:** la alerta se cierra con todo el horizonte seco (ninguna hora pronosticada con lluvia) y se avisa que se puede volver al pago normal, para no seguir pagando de más.

**Lo que no se pudo medir:** el Excel trae la lluvia observada, no pronósticos, así que no podemos comparar la precisión de Open-Meteo a 1 h frente a 3 h. El modo repetición usa la lluvia real como si fuera un pronóstico perfecto.

---

## 3. ¿Cuánto debe subir el earnings recomendado?

**Un número por zona y hora**, calculado con la fórmula 5. No es un rango.

1. Se proyecta el ratio con la lluvia esperada.
2. Se calcula qué porcentaje de repartidores falta para bajarlo a 1.51.
3. Se convierte ese porcentaje en pago, interpolando entre los niveles de pago que midió P5:

| Nivel de pago | Pago típico | Repartidores extra frente al pago normal |
|---|---|---|
| normal | 54.5 MXN | 0 % |
| recargo | 72.6 MXN | +55.1 % (IC [+53.5, +56.7], 30 días) |
| alto | 85.7 MXN | +103.9 % (IC [+91.9, +115.8], 6 días) |

Se apunta a 1.51 y no a 1.8 por el margen de 8 de cada 10 horas (fórmula 2). Si se apuntara a 1.8, en la mitad de las horas el ratio real quedaría encima.

**Ejemplo del caso:** con ratio proyectado de 1.9 faltan 1.9 ÷ 1.51 − 1 = **+25.4 %** de repartidores. Eso cae entre el pago normal y el recargo: 54.5 + 25.4 ÷ 55.1 × (72.6 − 54.5) = **62.9**, que redondeado da **63 MXN**.

**En marzo**, en las 283 zona-horas en ALTO o CRÍTICO el pago recomendado fue:
- mínimo **61 MXN**;
- cuartil inferior **69**;
- mediana **74**;
- cuartil superior **79**;
- máximo **97 MXN** (el tope).

Por nivel: las 275 en ALTO van de 61 a 97 MXN con mediana 73; las 8 en CRÍTICO quedan todas en el tope de 97.

El tope existe porque 97 MXN fue el pago más alto que se vio en marzo: por encima no hay datos de cuántos repartidores trae.

---

## 4. ¿Cómo evitar mandar la misma alerta dos veces por el mismo evento?

El estado vive en la tabla `alertas`, y un índice único parcial impide tener más de una alerta abierta por zona. En cada revisión, para cada zona:

Los niveles tienen orden BAJO < MEDIO < ALTO < CRÍTICO. Solo cuentan los niveles activos (`NIVELES_RIESGO`); si uno intermedio está desactivado, el salto va al siguiente activo.

| Situación | Qué hace | ¿Manda mensaje? |
|---|---|---|
| Sin alerta abierta y nivel activo | abre la alerta | sí, **abre** |
| Abierta y el nivel proyectado es mayor (cualquier salto, p. ej. BAJO → ALTO) | escala; en ALTO o CRÍTICO fija el pago | sí, **escala** |
| Abierta en ALTO y el pago recomendado sube 5 MXN o más | guarda el pago nuevo | sí, **sube** |
| Abierta y el nivel es igual o menor, o el pago sube menos de 5 MXN | nada: el nivel y el pago no bajan mientras siga lloviendo | no |
| Abierta en ALTO o CRÍTICO y la hora siguiente viene seca | cierra la alerta y vuelve el pago normal | sí, **cierra** |
| Abierta en BAJO o MEDIO y la hora siguiente viene seca | cierra la alerta | no (nunca se subió el pago) |

En CRÍTICO el pago ya está en el tope, así que no hay avisos de **sube**.

¿Por qué 5 MXN (`PASO_SUBIDA_MXN`)? Por la pendiente del recargo, 5 MXN equivalen a unos +15 % de repartidores, menos que el margen de +19 % de la proyección. Cambios menores caen dentro del error y no vale la pena volver a avisar.

La tabla `mensajes` es el **outbox**: los avisos de una revisión se guardan en la misma transacción que la alerta, se emiten después y se reintentan hasta que `enviado_en` tiene fecha. La entrega es al menos una vez: si el proceso cae entre emitir y marcar, el aviso se reemite una vez al arrancar.

Los bloques de una misma revisión se agrupan en **una sola salida**. Si llueve en toda la ciudad sale un mensaje con varias zonas, no 14 mensajes.

**Simulación con marzo** (la lluvia real como pronóstico):

| | Bloques por zona |
|---|---|
| Sin deduplicar (un bloque por cada zona-hora con nivel) | 616 |
| ...de los cuales solo repetían lo ya dicho | 230 |
| Con el motor | 487 = 266 aperturas + 51 escalamientos + 69 subidas + 101 cierres |
| Revisiones con alguna salida | 44 de 720 |

Por nivel, las aperturas son 168 en BAJO, 41 en MEDIO y 57 en ALTO; los escalamientos, 4 a MEDIO, 43 a ALTO y 4 a CRÍTICO. El motor no manda ningún bloque repetido. Los 101 cierres (97 desde ALTO y 4 desde CRÍTICO) son información nueva que la versión ingenua no da: le dicen al equipo cuándo puede volver al pago normal. Las alertas en BAJO o MEDIO cierran sin aviso.

BAJO es el nivel que más ruido hace (168 aperturas por lloviznas). Con `NIVELES_RIESGO` y BAJO en `false` esos avisos desaparecen.

---

## Forma del mensaje

Una salida por revisión, con un bloque por cada zona que cambió; la escribe `NotificadorLog` en el log. Se sigue el formato del caso; la precipitación es de la próxima hora porque el horizonte es de 1 h.

**Abre en ALTO** (Santiago a las 17 h con 7.2 mm/h):

```
Zona: Santiago
Precipitación esperada: 7.2 mm/hr en la próxima hora
Riesgo: ALTO (ratio proyectado ~2.4 basado en histórico)
Acción recomendada: subir earnings de 55 a 74 MXN en los próximos 30 min
Zonas secundarias a monitorear: Carretera Nacional
```

**Abre en MEDIO:**

```
Zona: San Pedro
Precipitación esperada: 1.2 mm/hr en la próxima hora
Riesgo: MEDIO (ratio proyectado ~1.7 basado en histórico)
Acción recomendada: mantener earnings en 55 MXN y vigilar la próxima hora
Zonas secundarias a monitorear: Independencia, Centro
```

**Abre en BAJO** (llovizna; se redacta como MEDIO):

```
Zona: Centro
Precipitación esperada: 0.5 mm/hr en la próxima hora
Riesgo: BAJO (ratio proyectado ~0.6 basado en histórico)
Acción recomendada: mantener earnings en 55 MXN y vigilar la próxima hora
Zonas secundarias a monitorear: ninguna
```

**Escala a ALTO:**

```
Zona: San Pedro
Precipitación esperada: 3.0 mm/hr en la próxima hora
Riesgo: ALTO, antes MEDIO (ratio proyectado ~1.9 basado en histórico)
Acción recomendada: subir earnings de 55 a 63 MXN en los próximos 30 min
Zonas secundarias a monitorear: Independencia, Centro
```

**Sube:**

```
Zona: Santiago
Precipitación esperada: 10.3 mm/hr en la próxima hora
Riesgo: ALTO (ratio proyectado ~3.2 basado en histórico)
Acción recomendada: subir earnings de 74 a 88 MXN en los próximos 30 min
Zonas secundarias a monitorear: Carretera Nacional
```

**Escala a CRÍTICO** (Santiago el 8 de marzo a las 14 h con 8.4 mm/h; el pago queda en el tope):

```
Zona: Santiago
Precipitación esperada: 8.4 mm/hr en la próxima hora
Riesgo: CRÍTICO, antes ALTO (ratio proyectado ~4.6 basado en histórico)
Acción recomendada: subir earnings de 96 a 97 MXN (tope histórico) en los próximos 30 min
Zonas secundarias a monitorear: ninguna
```

**Cierra:**

```
Zona: Santiago
Precipitación esperada: 0.0 mm/hr en la próxima hora
Riesgo: termina la alerta
Acción recomendada: volver earnings de 88 a 55 MXN
```

Reglas del texto:
- **Precipitación:** con un decimal.
- **Ratio:** con un decimal y "~", porque es una proyección.
- **Pagos:** en MXN enteros.
- **Zonas secundarias:** las de `zonas_secundarias` para esa zona que no tengan alerta propia abierta. Si no queda ninguna, se escribe "ninguna". La lista viene del Módulo 1 (P3): hasta 2 zonas, las más cercanas del mismo grupo de sensibilidad y a 20 km o menos. Santa Catarina no tiene ninguna dentro de ese radio.
- **"En los próximos 30 min":** sale de `MINUTOS_PARA_ACTUAR`.
- **Vigilar:** en BAJO y MEDIO la acción dice "vigilar la próxima hora" con horizonte de 1 h y "vigilar las próximas N horas" con horizonte mayor, igual que la línea de precipitación.
- **Cierre:** el bloque de cierre no lleva línea de zonas secundarias.
- **Entrega:** los grupos pendientes se emiten en orden de revisión y la entrega se detiene en el primer fallo; el resto espera a la siguiente ejecución.

Las lluvias de los ejemplos son ilustrativas, pero ratios y pagos salen de las fórmulas: Santiago a las 17 h con 7.2 mm/h y a las 18 h con 10.3 mm/h; San Pedro a las 20 h con 1.2 y 3.0 mm/h.
