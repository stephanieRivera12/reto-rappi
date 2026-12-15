# Módulo 3 · agente de Telegram

Publica en un grupo de Telegram los avisos de lluvia del Módulo 2 para leerse en 10 segundos. El
código arma el mensaje agrupado por nivel, con una tabla por nivel (zona, earnings y ratio
esperado); **Gemini Flash** redacta solo la sección "Acción de Operaciones". Cada número sale del
motor, del histórico del Excel o del impacto real, y el código comprueba el texto del LLM antes de
enviarlo. Si el LLM falla o cambia un dato, la acción sale de una plantilla fija.

Además:

- **Contexto histórico**: cuántas horas parecidas de marzo de 2024 (misma zona, franja y banda de
  lluvia) se saturaron. Lo recibe el LLM para priorizar la acción; la tabla no lo muestra.
- **Memoria**: no repite un bloque de la misma zona, nivel y pago dentro de `VENTANA_MEMORIA_MIN`.
- **Resumen diario**: lo proyectado frente a lo que pasó, una vez al día.
- **Alucinaciones**: cada texto rechazado queda en la tabla `alucinaciones` de la base del Módulo 2.

## 1. Preparación

Todo se ejecuta desde la raíz del repositorio, con el entorno ya instalado (`uv sync`) y el
`.env` del Módulo 2 creado (ver el [README raíz](../README.md)).

### Crear el bot (BotFather)

1. En Telegram, abre una conversación con `@BotFather` y envía `/newbot`.
2. Elige el nombre y el usuario del bot (debe terminar en `bot`).
3. BotFather responde con el **token** (`<número>:<texto>`). Es secreto: va solo en el `.env`.

### Obtener el `chat_id` del grupo

1. Crea el grupo y agrega al bot como miembro.
2. Escribe cualquier mensaje en el grupo.
3. Abre en el navegador `https://api.telegram.org/bot<TOKEN>/getUpdates` y busca `"chat":{"id":…}`.
   Los grupos tienen un id negativo que suele empezar con `-100`.

Esa URL lleva el token: no la compartas ni la pegues en capturas.

### Crear las claves de Gemini (AI Studio)

En [Google AI Studio](https://aistudio.google.com/) crea **dos proyectos** y una clave en cada uno:

- **Desarrollo**: para pruebas y ensayos.
- **Demo**: solo para la presentación.

La cuota gratuita es por proyecto. Con dos proyectos, las pruebas no gastan la cuota de la demo. El
código solo ve `GEMINI_API_KEY`: para cambiar de proyecto se cambia la clave en el `.env`.

**Modelo**: `GEMINI_MODELO` debe ser un modelo **Flash de la familia Gemini 3 o posterior**. El
adaptador pide `thinking_level="minimal"` para bajar latencia y costo, y ese parámetro solo existe
desde Gemini 3 (Gemini 2.5 usa `thinking_budget` y rechazaría la llamada).

La corrida real del 14/12/2026 usó `gemini-3-flash-preview` (el del `.env.example`) y respondió bien.
Hay versiones Flash más nuevas (3.5 a 3.8); cambiar de modelo es cambiar `GEMINI_MODELO` y volver a
correr `probar` y `repetir`.

### Configurar el `.env`

```bash
cp modulo3_agente_telegram/.env.example modulo3_agente_telegram/.env
```

Llena `TELEGRAM_BOT_TOKEN`, `TELEGRAM_CHAT_ID` y `GEMINI_API_KEY`. El agente lee los dos `.env`
(el del Módulo 2 para el motor y este para el agente); las variables del proceso ganan a ambos.

| Variable | Ejemplo | Validación |
|---|---|---|
| `CANAL` | `telegram` | `telegram` o `consola` (imprime en vez de enviar) |
| `TELEGRAM_BOT_TOKEN` | — (secreto) | obligatoria con `CANAL=telegram`; formato `<número>:<texto>` |
| `TELEGRAM_CHAT_ID` | `-1001234567890` | obligatoria con `CANAL=telegram`; entero con signo |
| `TELEGRAM_URL` | `https://api.telegram.org` | https (http solo hacia localhost) |
| `GEMINI_API_KEY` | — (secreto) | obligatoria |
| `GEMINI_MODELO` | Flash de Gemini 3+ | no vacío |
| `GEMINI_URL` | `https://generativelanguage.googleapis.com` | https (http solo hacia localhost) |
| `TIEMPO_ESPERA_LLM_S` | `10` | mayor que 0 y hasta 60 |
| `REINTENTOS_LLM`, `REINTENTOS_TELEGRAM` | `3` | 0 a 5 |
| `BACKOFF_BASE_S` | `1` | mayor que 0 y hasta 10 |
| `BACKOFF_MAX_S` | `16` | al menos `BACKOFF_BASE_S` y hasta 60 |
| `VENTANA_MEMORIA_MIN` | `90` | 0 a 1440 (0 apaga la memoria) |
| `HORA_RESUMEN` | `23` | 0 a 23 |

Una variable ausente o inválida detiene el arranque con una línea que la nombra (código 2). Los
secretos nunca se imprimen, ni en ese error.

## 2. Comandos

```bash
uv run python modulo3_agente_telegram/agente.py <comando>
```

| Comando | Qué hace |
|---|---|
| `probar` | Envía un mensaje de prueba fijo y hace una redacción mínima con Gemini. Dice qué funcionó |
| `repetir --desde … --hasta …` | Repite horas de marzo de 2024 con la lluvia del Excel y **envía mensajes reales**. Al final envía el resumen de cada fecha del rango (solo ese: durante la repetición no se manda el de `HORA_RESUMEN`); se corta en el primer resumen que no se pueda publicar |
| `revisar` | Una revisión con el pronóstico de Open-Meteo; envía lo que haya |
| `servir [--ciclos N]` | Revisa cada `FRECUENCIA_MIN` minutos y envía el resumen del día al pasar `HORA_RESUMEN`. Exige `MODO=vivo` |
| `resumen --fecha AAAA-MM-DD` | Envía el resumen de un día (vivo o repetición según `MODO`). En repetición la fecha debe estar entre `2024-03-01` y `2024-03-30`, el mismo rango de `repetir`; fuera de él sale con código 2 y una línea de error, sin enviar nada. Si ese resumen ya se envió, lo dice y sale con 0. Antes despacha los avisos que hubieran quedado pendientes (arranca como los demás comandos) |

Códigos de salida, los mismos del Módulo 2: **0** todo bien; **1** `revisar` no tuvo dato,
`probar` encontró un fallo, o `repetir` o `resumen` no pudieron publicar un resumen; **2**
configuración o paso 0 inválidos; **3** falló la base de datos o el disco. Un fallo de Gemini no
cambia el código: se envía la plantilla. Si Telegram falla con un aviso, el código tampoco cambia
(como en el Módulo 2): el aviso queda pendiente y se reintenta en el siguiente ciclo. `revisar` y
`servir` lo dicen al terminar con una línea en stderr, `N avisos pendientes de publicar`.

## 3. Ensayo con `probar`

```bash
uv run python modulo3_agente_telegram/agente.py probar
```

```
Telegram: ok
Gemini: ok (<modelo>)
```

Si algo falla, la línea dice el motivo sin secretos, por ejemplo
`Gemini: falló (error de la API de Gemini: 401)` (clave inválida) o
`Telegram: falló (Telegram rechazó el mensaje: 400)` (`chat_id` equivocado). Con `CANAL=consola`
la primera línea es `Consola: ok`.

## 4. Guion de la demo

La demo no depende de que llueva ese día: repite una tarde de lluvia real de marzo de 2024.

1. `probar` unos minutos antes (con la clave del proyecto **demo**).
2. Mostrar el grupo de Telegram vacío.
3. Ejecutar:

   ```bash
   uv run python modulo3_agente_telegram/agente.py repetir --desde 2024-03-28T17 --hasta 2024-03-28T22
   ```

4. En el grupo llegan las aperturas de las 17:00 (casi todas BAJO), las escaladas de las 18:00 y
   19:00, y al final el resumen del 28/03. Ese día se pagó el earnings normal (~56 MXN), así que lo
   proyectado se puede comparar con lo real (ver la sección 10).
5. Mostrar en la base las alucinaciones (si hubo) y en `modulo2_motor_alertas/datos/repeticion.log`
   el origen de cada texto (`llm`, `llm_corregido`, `plantilla_alucinacion`, `plantilla_fallo_llm`).

El mensaje de las 19:00 se ve así en Telegram (cifras de la corrida; las tablas salen en
monoespaciado y la acción es la de respaldo):

```
🚨 ALERTA OPERATIVA | MONTERREY
Actualización 18:30 · lluvia fuerte · 9.6 mm/h · 14 zonas

🔴 CRÍTICO — 1 zona
Zona      Earnings  Ratio
Santiago  74 → 97   4.9
⏰ Ajusta antes de las 19:00

🟠 ALTO — 13 zonas
Zona                Earnings  Ratio
Centro              55 → 78   2.7
Carretera Nacional  65 → 95   3.6
…
⏰ Ajusta antes de las 19:00

⚠️ CAMBIOS RELEVANTES
• Centro: BAJO → ALTO
• Santa Catarina: MEDIO → ALTO
• Santiago: ALTO → CRÍTICO
…

📌 ACCIÓN DE OPERACIONES
1. Ajusta las zonas CRÍTICO antes de las 19:00.
2. Ajusta las zonas ALTO antes de las 19:00.

Próxima evaluación 19:30
```

Y así empieza el resumen del día:

```
📊 RESUMEN DIARIO | MONTERREY
28/03 · 31 alertas · 16 saturaciones · 26 aciertos · 2 falsos positivos · 3 en seguimiento
```

Las secciones van de mayor a menor nivel (CRÍTICO, ALTO, MEDIO, BAJO), separadas también por hora
límite. MEDIO es precaución: dice "Mantén y vigila hasta las…" y no cambia el pago. BAJO dice "Poca
probabilidad de saturación". Los cierres van en "✅ TERMINAN". Las zonas que no
cambiaron en la revisión no aparecen. La próxima evaluación es la revisión más la frecuencia del
motor (una hora en `repetir`, `FRECUENCIA_MIN` en vivo). Los nombres de zona se muestran sin el
prefijo `MTY_` ni guiones bajos.

## 5. Bandas de lluvia

La intensidad sigue la clasificación de la OMM: **ligera** menos de 2.5 mm/h, **moderada** de 2.5
a 7.6 mm/h, **fuerte** 7.6 mm/h o más. El encabezado la imprime, y el LLM no puede nombrar una
intensidad que los datos no traen ni convertir una lluvia ligera en "tormenta".

En el Excel (`PRECIPITATION_MM`, igual en toda la ciudad) hay 44 horas con lluvia de 720, en 14
días: 18 ligeras, 17 moderadas y 9 fuertes (máximo 10.3 mm/h). Las tres bandas quedan con
muestras parecidas, así que el dato histórico de "horas parecidas" casi siempre existe. Si una
combinación de zona, franja y banda tiene menos de 3 horas, el mensaje omite ese dato.

## 6. Costo

- **Plan gratuito de Gemini: $0.** Es el plan que usa el proyecto.
- **Con facturación**, el costo por alerta es:

  ```
  costo por alerta = (tokens de entrada × precio de entrada + tokens de salida × precio de salida) / 1 000 000
  ```

  Los tokens salen de una corrida real: cada evento `enviado` del registro guarda `tokens_entrada`
  y `tokens_salida` del mensaje (incluye los borradores rechazados) y sus `zonas`. Tras correr
  `repetir` con Gemini, los tokens medios por alerta (por bloque de zona) son:

  ```bash
  uv run python -c "import json; e=[x for x in map(json.loads, open('modulo2_motor_alertas/datos/repeticion.log')) if x.get('evento')=='enviado' and x.get('zonas')]; n=sum(len(x['zonas']) for x in e); print(sum(x['tokens_entrada'] for x in e)/n, sum(x['tokens_salida'] for x in e)/n)"
  ```

  El precio por millón de tokens se consulta ese día en la página de precios de Gemini. El registro
  se acumula entre corridas: para medir una sola, cuenta solo las líneas que añadió.

| Dato | Valor |
|---|---|
| Modelo | `gemini-3-flash-preview` |
| Tokens medios de entrada por alerta | 188 (7 504 en 40 bloques) |
| Tokens medios de salida por alerta | 4 (172 en 40 bloques; incluye el razonamiento) |
| Precio de entrada y de salida (USD por millón) | 0.50 y 3.00 (página de precios de Gemini, consultada el 14/12/2026) |
| Costo por alerta | ≈ 0.0001 USD (188 × 0.50 + 4 × 3.00 = 106 / 1 000 000) |

Medido en la segunda corrida de `repetir` del 12/03 (sección 11), con el mensaje por nivel: el LLM
solo escribe la acción, así que la salida bajó de 91 a 4 tokens por alerta. El resumen diario no
guarda tokens en su evento, así que no entra en la tabla.

## 7. Decisiones técnicas

- **Gemini Flash en el plan gratuito.** Redactar un aviso corto no necesita un modelo grande: Flash
  es rápido y la demo cuesta $0. La cuota es por proyecto, por eso hay dos claves.
- **El LLM solo redacta la acción, no decide.** El motor (Módulo 2) decide nivel, pago y hora, y
  el código los pone en tablas exactas. El LLM escribe de 1 a 3 acciones priorizadas; `verificar`
  comprueba que no traigan números de más ni un nivel, una intensidad o una "tormenta" que los
  datos no traen. Si falla, hay un reintento diciéndole qué corregir y, si vuelve a fallar, la
  acción de respaldo. Una respuesta cortada por el límite de tokens también va a respaldo.
  Antes el LLM redactaba cada bloque y, en un mensaje de 14 zonas, omitía alguna cifra.
- **LangChain solo en el borde.** Se usa en un archivo (`adaptadores/llm_langchain.py`) para el
  prompt y el cliente de Gemini. No hay agentes ni herramientas: el flujo es fijo y verificable.
  El dominio y la aplicación no conocen LangChain; cambiar de modelo es cambiar un adaptador.
  LangSmith está apagado (no se envía nada a terceros).
- **Reintentos con backoff exponencial** (1, 2, 4 s… sin pasar `BACKOFF_MAX_S`) para cuota, 5xx,
  red y tiempo agotado. Los 400, 401 y 403 no se reintentan.
- **Telegram en HTML**, con todo el texto escapado: las tablas van en `<pre>` y un `<` o `&` del
  LLM o de un nombre de zona se muestra literal, sin romper el envío. El LLM tampoco puede abrir
  un bloque de tabla. El límite de 4096 se mide sobre el texto visible en unidades UTF-16, como lo
  cuenta Telegram (un emoji cuenta dos); el texto se parte antes de convertirlo a HTML.
- **Telegram con httpx2 y no con `urllib`** (lo que decía el diseño): httpx2 ya llega como
  dependencia de google-genai y da tiempos de espera y errores de red claros. Como anota cada
  petición con su URL, y la de Telegram lleva el token, su logger se silencia por debajo de ERROR.
- **El resumen se agrupa por hora y el LLM solo escribe el balance.** El código arma los totales,
  la tabla de ratio proyectado contra real por hora (con el promedio general), la lluvia por hora y
  las 3 alertas con más desviación. El LLM recibe esos agregados y escribe el **BALANCE DEL DÍA**
  (qué pasó, si se sobreestimó el impacto, si la lluvia coincidió y una acción), que va justo
  después de los totales para leerse primero. Antes listaba una línea por alerta (40 en la demo) y
  no se leía en 10 segundos. Si el LLM falla, el balance de respaldo da los conteos y el promedio.

Trade-offs:

- Dependemos de la cuota gratuita. Si se agota, el mensaje sale igual con la plantilla, que es
  correcta pero menos natural.
- La verificación es estricta: puede rechazar un texto bueno que escriba un número de otra forma.
  Se prefiere un rechazo de más a publicar un número inventado.
- Cada revisión con avisos hace al menos una llamada al LLM: unos segundos más por ciclo.

## 8. Preguntas frecuentes

**¿Cómo manejan los falsos positivos?** El resumen diario compara cada alerta con lo que pasó y lo
agrupa por hora, con las mayores desviaciones. En
repetición, con el ratio real del Excel y el corte de saturación (1.8), cada alerta se juzga por lo
que predijo su nivel:

| Nivel | Qué predice o pide | Saturó | No saturó |
|---|---|---|---|
| ALTO y CRÍTICO | Saturación: ajustar earnings | Acierto | Falso positivo |
| MEDIO | Precaución: seguimiento, sin cambiar el pago | En seguimiento | En seguimiento |
| BAJO | Poca probabilidad de saturación | No es acierto | Acierto |

Una alerta BAJO que satura solo se ve en el total de saturaciones. En vivo no hay ratio real (no tenemos pedidos) y el mensaje lo dice; ahí
es falso positivo si se pronosticó lluvia y Open-Meteo no la observó (`past_days`).

**¿Y la fatiga de alertas?** Varias capas: el motor solo avisa al cambiar algo (abrir, escalar,
subir 5 MXN o más, cerrar); la memoria del agente silencia repeticiones dentro de la ventana; los
niveles se activan por separado (`NIVELES_RIESGO`, p. ej. sin BAJO las lloviznas no avisan); y
cada zona ocupa como mucho 4 líneas, con la acción en la segunda.

**¿Cómo escala a otras ciudades?** Las zonas, sus coordenadas y sus parámetros son datos (Excel y
JSON del Módulo 1), no código. El agente no sabe de Monterrey: redacta lo que el motor le pasa.
Para otra ciudad se corre el Módulo 1 con sus datos, se carga su base y se apunta el bot a su
grupo. Hoy falta generalizar la zona horaria, fija en `America/Monterrey`.

## 9. Bonus: nivel distinto por zona con la misma lluvia

La lluvia es la misma en toda la ciudad, pero cada zona reacciona distinto. El Módulo 1 calcula
por zona cuánto sube el ratio por cada mm/h (pendiente) y el motor la usa para el nivel. Ejemplo
real de la demo, el 28/03 a las 18:00 con 7.0 mm/h:

| Zona | Pendiente fuera de hora pico (ratio por mm/h) | Ratio base a las 18 h | Ratio proyectado | Nivel y acción |
|---|---|---|---|---|
| Santiago | 0.23 | 0.82 | ~2.4 | 🟠 ALTO: subir de 55 a 74 MXN |
| Santa Catarina | 0.115 | 0.83 | ~1.6 | 🟡 MEDIO: mantener 55 MXN y dar seguimiento |
| Centro | 0.053 | 0.83 | ~1.2 | 🟢 BAJO: poca probabilidad de saturación |

Pendientes y bases de `modulo1_diagnostico/salidas/parametros_modulo2.json`; ratios y acciones de
la corrida de `repetir` sobre ese día. Centro ya estaba en BAJO desde las 17:00, así que a las 18:00
no se volvió a avisar.

## 10. Limitaciones y qué haríamos con más tiempo

- **Un solo mes de datos.** El histórico de "horas parecidas" tiene pocas horas por combinación
  (en la demo, de 6 a 10). Con más meses, el dato sería más firme.
- **En repetición el pronóstico es la lluvia real**, así que no se mide el error del pronóstico.
  Con más tiempo usaríamos los pronósticos históricos de Open-Meteo.
- **El ratio real ya incluye el pago que se aplicó ese día.** La proyección supone el pago normal
  (~55 MXN). El 28/03 se pagó ~56 MXN y los promedios quedaron cerca: 2.04 proyectado contra 2.12
  real. El 12/03 ya se pagaban ~93 MXN y ninguna de las 40 alertas saturó (2.53 contra 1.17): el
  resumen de ese día cuenta 38 falsos positivos, pero no se puede leer como error del motor ni como
  efecto de la alerta, porque no sabemos qué habría pasado sin ese pago. El resumen todavía no
  muestra el pago real.
- **La verificación compara texto**: no entiende sinónimos de números ("setenta y nueve"). Con más
  tiempo mediríamos la tasa de rechazo con la tabla `alucinaciones` y ajustaríamos el prompt.
- **La verificación es global por grupo, no por bloque.** Las cifras permitidas son las de todas
  las zonas del mensaje: un número o un nivel de otra zona del mismo grupo no se detecta si el LLM
  lo pone en el bloque equivocado.
- **Un mensaje largo que falla a medias se duplica en parte.** Si Telegram rechaza un trozo
  intermedio, los trozos ya publicados se vuelven a enviar cuando se reintenta el grupo.
- **El bot solo envía.** No recibe respuestas del manager (p. ej. confirmar que subió el pago);
  sería el siguiente paso para cerrar el ciclo.
- **Un proceso por base**, como el Módulo 2. Sin despliegue en la nube.

## 11. Pruebas

```bash
uv run pytest modulo3_agente_telegram/tests                  # unitarias y de adaptadores (Gemini y Telegram simulados en local)
uv run pytest -m e2e modulo3_agente_telegram/tests/e2e       # CLI de punta a punta, ~2 min
uv run pytest -m red modulo3_agente_telegram/tests/e2e/test_red.py -v   # Gemini y Telegram reales (a mano, antes de la demo)
uv run pip-audit                                             # vulnerabilidades en las dependencias (requiere internet)
```

Las pruebas `e2e` ejecutan `agente.py` como subproceso contra un Gemini y un Telegram falsos en
`127.0.0.1` y cubren cada comando del agente (`repetir`, `revisar`, `servir --ciclos 2`, `resumen`,
`probar`), las alucinaciones con reintento y plantilla, Gemini y Telegram caídos, la memoria, los
casos frontera (variables vacías o fuera de rango, `.env` del agente ausente, fecha de `resumen`
fuera de marzo en repetición, respuesta cortada, textos de más de 4096 caracteres) y la seguridad
(ningún token ni clave en salidas, registro ni base; HTML del LLM escapado; URLs no
permitidas; zonas con comillas). Una de ellas clona la rama en una carpeta temporal y sigue este
README (`uv sync`, copiar los `.env.example`, `probar`, `repetir`).

Las pruebas `red` leen la configuración real (`modulo3_agente_telegram/.env` o las variables del
proceso) y se saltan si falta la clave de Gemini o el token y el chat de Telegram. Gastan cuota y
publican en el grupo.

### Resultado de la demo con Gemini real

Corridas del 14/12/2026 con `gemini-3-flash-preview` y el grupo de Telegram reales:

- `probar`: `Telegram: ok` y `Gemini: ok (gemini-3-flash-preview)`.
- `pytest -m red`: 2 passed (redacción real que pasa la verificación y publicación real).
- `pip-audit`: `No known vulnerabilities found`.
- `repetir --desde 2024-03-12T17 --hasta 2024-03-12T22`: salida 0, 40 bloques (14 aperturas,
  3 escalamientos, 23 subidas) en 3 mensajes, más el resumen del 12/03.

El 15/12/2026 se repitió con la demo actual, `--desde 2024-03-28T17 --hasta 2024-03-28T22`: 31 bloques
(14 aperturas, 16 escalamientos, 1 subida) en 3 mensajes más el resumen, todos con origen `llm`. La
tabla siguiente es de las corridas del 12/03:

| Mensaje | Bloques | 1.ª corrida (un bloque por zona) | 2.ª corrida (mensaje por nivel) |
|---|---|---|---|
| 19:00 | 14 aperturas | `llm` | `llm` |
| 20:00 | 11 subidas y 3 escalamientos | `plantilla_alucinacion`: omitió el pago `79` y luego la intensidad `fuerte` | `llm` |
| 21:00 | 12 subidas | `llm` | `llm` |
| Resumen 12/03 | 40 alertas | `llm` | `llm` |

En la primera corrida el LLM redactaba los 14 bloques y, aunque no inventó cifras, omitió alguna
en el mensaje más largo; además, los mensajes eran difíciles de leer. Con el mensaje por nivel, el
código pone las cifras en tablas y el LLM solo prioriza la acción: 4 de 4 mensajes salieron del
LLM al primer intento, sin alucinaciones.

Para repetir la medición:

```bash
uv run pytest -m red modulo3_agente_telegram/tests/e2e/test_red.py -v
uv run python modulo3_agente_telegram/agente.py repetir --desde 2024-03-12T17 --hasta 2024-03-12T22
# origen de cada texto (llm, llm_corregido, plantilla_alucinacion, plantilla_fallo_llm)
uv run python -c "import json, collections; e=[x for x in map(json.loads, open('modulo2_motor_alertas/datos/repeticion.log')) if x.get('evento') in ('enviado', 'resumen_enviado') and x.get('origen_texto')]; print(len(e), 'mensajes', collections.Counter(x['origen_texto'] for x in e))"
# alucinaciones: intento, zonas, cifras que faltaron y que sobraron
uv run python -c "import sqlite3; [print(f) for f in sqlite3.connect('modulo2_motor_alertas/datos/repeticion.db').execute('SELECT intento, zonas_json, faltantes_json, inventadas_json FROM alucinaciones')]"
```
