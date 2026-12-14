# 2a · Elección de la weather API

**Decisión: Open-Meteo** (`/v1/forecast`, variable `precipitation`, `timezone=America/Monterrey`).

Es la única de las tres que, en su plan gratuito y sin registro, da pronóstico **horario en mm/h**
(la misma unidad y resolución que `PRECIPITATION_MM`) para las 14 zonas **en una sola llamada**, y
además trae el histórico para validar.

Código de la investigación: [`comparar_apis.py`](comparar_apis.py). Resultados de la última corrida
(13-dic-2026): [`resultados.json`](resultados.json).
Qué se envía y qué se usa de la respuesta: [`contrato_open_meteo.md`](contrato_open_meteo.md).

## Comparación

| Criterio (para este caso) | Open-Meteo | WeatherAPI.com | OpenWeatherMap |
|---|---|---|---|
| Registro / API key | No | Sí (gratis, sin tarjeta) | Sí; One Call pide suscripción aparte |
| Paso del pronóstico en plan gratis | **1 h** (y 15 min interpolado) | 1 h | **3 h** (`rain.3h`). Horario solo en planes de pago o One Call 3.0 |
| Unidad de precipitación | mm, suma de la hora anterior = **mm/h**, igual que el dataset | `precip_mm` por hora (la doc no aclara el intervalo) | mm en 3 h (gratis) o mm/h (One Call) |
| Horizonte | Hasta 16 días | 3 días (gratis) | 5 días en pasos de 3 h |
| 14 zonas en una llamada | **Sí** (lat/lon separados por comas) | No: el *bulk* es de Pro+ en adelante → 14 llamadas | No → 14 llamadas |
| Cómo resuelve la coordenada | Devuelve la celda del modelo (lat/lon + elevación) | Devuelve el **lugar con nombre** más cercano ("Monterrey", "Guadalupe"…) | Devuelve la coordenada pedida |
| Probabilidad de lluvia | `precipitation_probability` (%) | `chance_of_rain` (%) | `pop` (0–1) |
| Cupo gratis | 600/min · 5,000/h · 10,000/día | 100,000/mes · 10/s | 60/min · 1M/mes; One Call 1,000/día |
| Consumo con sondeo cada 15 min (14 zonas) | 1,344/día → **13 % del cupo** | ~40,300/mes → 40 % | 1,344/día > 1,000 de One Call → cobra |
| Histórico para validar el motor | Sí: *archive* (reanálisis) y *historical forecast* | Solo el día anterior en plan gratis | No en plan gratis |
| Uso comercial en plan gratis | **No** (producción en Rappi exige plan de pago con key) | Sí | Sí, con atribución |
| Riesgo operativo | Sin SLA en plan gratis | 95.5 % de disponibilidad en plan gratis | One Call 3.0 se va a deprecar (recomiendan 4.0) |

Las cifras de cupos, planes y unidades salen de la documentación oficial de cada API (consultada el
13-dic-2026). Las de las filas "14 zonas en una llamada", "Cómo resuelve la coordenada" y el
comportamiento de Open-Meteo se comprobaron con el script. WeatherAPI y OpenWeatherMap **no se
llamaron**: no hay API key en el entorno. El script las prueba solo con `WEATHERAPI_KEY` y
`OWM_API_KEY`.

## Por qué Open-Meteo

1. **Misma unidad que el histórico.** Los umbrales del Módulo 1 están en mm/h por hora
   (tramos 2.5 y 7.6 mm/h). Open-Meteo los entrega igual, sin convertir. OpenWeatherMap gratis da
   acumulados de 3 h: habría que dividir entre 3 y se pierde el pico, justo lo que dispara la alerta.
2. **Permite responder "1 h vs 3 h" (2b).** El pronóstico horario deja comparar actuar con 1 h o con
   3 h de anticipación. Con pasos de 3 h esa pregunta no tiene respuesta.
3. **Granularidad por zona real.** WeatherAPI convierte la coordenada en un lugar con nombre, así que
   varias zonas pueden acabar en el mismo "Monterrey". Open-Meteo devolvió **14 celdas distintas**
   para las 14 zonas, con elevaciones de 409 m (Huinalá) a 671 m (Santa Catarina). Eso importa porque
   el Módulo 1 encontró que las zonas altas son más sensibles.
4. **Una llamada, sin key.** La demo en vivo no depende de un registro ni de una key que se active
   tarde. Menos puntos de falla.
5. **Histórico en la misma API** para validar y calibrar el motor (ver hallazgo 3).

**Desventajas que asumimos:** sin SLA y sin uso comercial en el plan gratis. Para el caso no
importa. Para producción en Rappi se cambiaría a `customer-api.open-meteo.com` con key de pago; la
respuesta es la misma, solo cambia la URL. El motor debe tener reintentos y un respaldo (último
pronóstico válido) si el API no responde.

## Hallazgos de la prueba con datos reales

1. **Dos polígonos están cortados en el Excel.** Santiago y Carretera Nacional miden exactamente
   32,767 caracteres, el máximo de una celda de Excel. Al WKT le faltan el final y los `))`: no es
   WKT válido. El script los repara: descarta el último par incompleto y cierra el
   anillo. Aun así, el **centroide oficial de Santiago cae fuera** del polígono reparado: falta un
   pedazo de la zona.
2. **La celda del API no siempre cae en la zona pedida.** Al pedir el centroide de Independencia,
   Open-Meteo devuelve una celda cuyo centro cae dentro de **Centro**. Independencia es pequeña y la
   celda del modelo es más grande. Consecuencia para el motor: el pronóstico se **asocia a la zona por
   la que se pidió**. El point-in-polygon sirve para validar y para el sentido contrario (dado un
   punto con lluvia, ¿qué zona es?). No sirve para reasignar la celda, porque Independencia se
   quedaría sin pronóstico.
3. **La lluvia del dataset es sintética y no coincide con la real.** En marzo de 2024, en Centro, la
   correlación hora a hora con el reanálisis de Open-Meteo es **−0.04**. Coinciden 3 de 44 horas con
   lluvia. El máximo del dataset es 10.3 mm/h y el real 3.1 mm/h. Además, el dataset tiene **un
   solo valor de lluvia por hora para toda la ciudad** (las 14 zonas iguales), mientras que el API da
   un valor por zona. Consecuencias:
   - Los umbrales se calibran con el dataset, no con el histórico real.
   - El pronóstico real casi nunca llegará a 7.6 mm/h, así que la demo necesita un **modo
     simulación** (inyectar un pronóstico) además del modo en vivo.
   - El motor recibe lluvia por zona, aunque se calibró con lluvia de ciudad. Hay que decidir si usa
     el valor de cada zona o el máximo de la ciudad.

## Pendiente para el Módulo 2

- `shapely` no está en las dependencias. El script usa `matplotlib.path` para el point-in-polygon y
  así no añadir nada durante la investigación. El motor debería usar `shapely`, como sugiere el caso.
- Corregir los dos polígonos truncados: pedir los originales o repararlos como hace el script, y
  documentarlo.
