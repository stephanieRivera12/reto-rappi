# Diseño — Módulo 3: Agente AI con notificaciones Telegram

Fecha: 2026-12-14 · Se construye sobre el Módulo 2 (`modulo2_motor_alertas`, ya en `main`), que
decide **qué** avisar y con **qué números**. Este documento define cómo esos avisos se vuelven un
mensaje en lenguaje natural redactado por un LLM y se envían a Telegram.

Marcas de origen: *(decidido por la persona)*, *(decisión del diseño)* = tomada al escribir este
documento, corregible en la revisión.

Diagramas (fuente archify en `modulo3_agente_telegram/docs/`):
- Arquitectura: [`arquitectura-modulo3.archify.html`](../../../modulo3_agente_telegram/docs/arquitectura-modulo3.archify.html)
- Secuencia: [`secuencia-modulo3.archify.html`](../../../modulo3_agente_telegram/docs/secuencia-modulo3.archify.html)

## 1. Intención

El PDF pide que un Operations Manager en campo reciba en Telegram un mensaje que **pueda leer en 10
segundos y saber exactamente qué hacer**. Ese es el criterio de calidad del agente (15 % de la
rúbrica) y es el criterio de este diseño *(decidido por la persona)*. La demo en vivo debe enviar al
menos un mensaje real a Telegram (parte del 20 % de "sistema funcional").

## 2. Objetivos, no-objetivos y anti-objetivos

**Entregables del caso (PDF, Módulo 3) y cómo se cumplen**

| Entregable | Dónde |
|---|---|
| LLM integrado al pipeline del Módulo 2 | `NotificadorAgente` implementa el puerto `Notificador` del Módulo 2 (§6.3) |
| Mensaje con zona y nivel, qué se espera según eventos históricos similares, acción con número, ventana para actuar y zonas secundarias | Solicitud al LLM (§6.4) + contexto histórico (§6.5) + verificación (§6.6) |
| Mensajes reales a un canal de Telegram | Adaptador `CanalTelegram` (§6.7) |
| Demo en vivo | `agente.py repetir` sobre una tarde lluviosa de marzo y `agente.py probar` (§5) |
| README con reproducción y costo estimado de API por uso | §9 |
| Bonus: memoria del agente | §6.8 *(decidido por la persona)* |
| Bonus: resumen diario real vs proyectado | §6.9 *(decidido por la persona)* |
| Bonus: nivel diferenciado por zona | Cubierto indirectamente por los cuatro niveles y las pendientes por zona del Módulo 2 *(decidido por la persona)* |

**Objetivos**
- LLM: **Gemini Flash, plan gratuito**, con respaldo de plantilla *(decidido por la persona)*.
  Dos claves de proyectos de Google distintos: una para desarrollo y otra para la demo; el código
  solo ve `GEMINI_API_KEY` *(decidido por la persona)*.
- **El LLM solo redacta, no decide** *(decidido por la persona)*. Todo número del mensaje sale del
  Módulo 2 o del histórico.
- Antes de enviar, el código verifica el texto del LLM. Si cambió, omitió o inventó un dato, se envía
  la **plantilla** y se guarda el caso en la tabla **`alucinaciones`** para darle seguimiento
  *(decidido por la persona)*. Antes de la plantilla se hace **un reintento** con el LLM, diciéndole
  qué corregir *(decidido por la persona)*.
- Las llamadas a Gemini y a Telegram se reintentan con **backoff exponencial** ante errores
  transitorios *(decidido por la persona)*.
- Puertos y adaptadores separados para **LLM** y **Telegram**, con la misma arquitectura, estilo y
  reglas de calidad del Módulo 2 *(decidido por la persona)*.

**No-objetivos**
- Cambiar las reglas, umbrales o números del motor (Módulo 2).
- Conversación con el bot (comandos de Telegram, respuestas del manager). El bot solo envía.
- Despliegue en la nube.

**Anti-objetivos** (fallaría aunque "funcione")
- Un número en Telegram que no venga del motor o del histórico.
- Que la demo dependa de que llueva en Monterrey ese día o de la cuota gratuita de Gemini.
- Un secreto (`GEMINI_API_KEY`, `TELEGRAM_BOT_TOKEN`) en el log, en la base o en un mensaje de error.
- Mensajes largos que no se leen en 10 segundos.

## 3. Restricciones

- Python 3.15, `uv`. Gemini vía **LangChain** (`langchain-core` + `langchain-google-genai`) *(decidido
  por la persona)*; LangChain solo se importa en el adaptador del LLM. Telegram con `urllib` de la
  biblioteca estándar (es un POST JSON, como Open-Meteo). Resolución comprobada para Python 3.15:
  `langchain-core 1.9.4`, `langchain-google-genai 4.6.0` (42 paquetes con sus dependencias); que todos
  instalen en 3.15 se confirma con `uv sync` en la primera tarea.
- LangSmith (trazas de LangChain) queda **apagado**: no se define `LANGSMITH_TRACING` ni
  `LANGSMITH_API_KEY`, así ningún prompt ni dato sale a otro servicio. El README lo dice.
- Quality rules activadas: SOLID, TDD por tarea, dependencias hacia interfaces, constantes con nombre
  **en el módulo que las usa, sin `constantes.py`** (convención del Módulo 2), tipos de dominio.
- Plan gratuito de Gemini: límites bajos por minuto y por día, contados **por proyecto**.
- Telegram: máximo 4096 caracteres por mensaje; ~1 mensaje por segundo por chat.

## 4. Enfoques considerados

| Enfoque | A favor | En contra | Elección |
|---|---|---|---|
| **A. Gemini Flash gratis + plantilla de respaldo** | $0; la demo no cae si el LLM falla; el respaldo es una respuesta de "manejo de errores" | Hay que explicar el respaldo | **Elegido** *(decidido por la persona)* |
| B. Gemini con facturación | Más cuota | Tarjeta; mismo código | Disponible sin cambiar el diseño |
| C. Otro proveedor de pago | Calidad similar | No aporta nada defendible extra | Descartado |
| D. Modelo local (Ollama) | Sin límites | Lento, depende de la laptop en la demo, README más difícil | Descartado |

**Orquestación del LLM** *(decidido por la persona)*

| Enfoque | Elección |
|---|---|
| **LangChain en el adaptador**: `ChatPromptTemplate` por tipo de mensaje + `ChatGoogleGenerativeAI` encadenados con LCEL, detrás del puerto `RedactorMensaje` | **Elegido**. Es una opción de orquestación sugerida por el caso; da plantillas de prompt, abstracción del modelo (cambiar a otro proveedor es cambiar la clase del modelo en un adaptador), conteo de tokens y modelos falsos para pruebas. El núcleo no conoce LangChain |
| Llamada directa a la API REST | Funciona igual para una sola llamada, pero no muestra el uso de un framework de orquestación |
| Agentes de LangChain / LangGraph, herramientas, memoria de LangChain | **Descartado**: el motor decide de forma determinista y el LLM solo redacta; no hay pasos que el modelo deba elegir. La memoria ya está en SQLite. Se explica en la presentación |

La lógica de verificación, reintento por alucinación y plantilla vive en la aplicación
(`NotificadorAgente`), no en LangChain, para que el núcleo no dependa del framework. El backoff de
Gemini usa el mismo `ConReintentos` que Telegram (una sola política); el cliente de LangChain va con
sus reintentos internos apagados.

**Cómo se integra con el Módulo 2**

| Enfoque | Elección |
|---|---|
| **1. Módulo 3 implementa el puerto `Notificador` y reutiliza el servicio del Módulo 2** (revisión, bandeja de salida, reintentos, reservas). El Módulo 2 solo gana un parámetro para recibir el notificador | **Elegido** *(decisión del diseño)*: el motor no cambia (abierto/cerrado), y el outbox ya garantiza "no enviar dos veces" |
| 2. Módulo 3 lee la tabla `mensajes` por su cuenta y envía | Duplica el despacho y las reservas del Módulo 2 (viola DRY) |
| 3. Módulo 3 copia el motor | Descartado |

## 5. Casos de uso (comandos)

`uv run python modulo3_agente_telegram/agente.py <comando>`, desde la raíz:

| Comando | Qué hace |
|---|---|
| `servir [--ciclos N]` | Igual que en el Módulo 2, pero los avisos salen por el agente a Telegram. Además envía el **resumen diario** a la `HORA_RESUMEN` (§6.9). |
| `revisar` | Una revisión; envía lo que haya. |
| `repetir --desde … --hasta …` | Repite horas de marzo 2024 con lluvia de `RAW_DATA` y **envía mensajes reales a Telegram**. Al terminar, envía el resumen de cada fecha del rango (con las horas repetidas). Es la **demo garantizada** aunque no llueva *(decisión del diseño)*. |
| `resumen --fecha AAAA-MM-DD` | Envía el resumen de un día (vivo o repetición según `MODO`). |
| `probar` | Envía un mensaje de prueba fijo a Telegram y una llamada mínima a Gemini; dice qué funcionó. Para el ensayo previo a la demo. |

Códigos de salida: los del Módulo 2 (0, 1, 2, 3). Un fallo de Gemini **no** es error de salida (hay
respaldo); un fallo de Telegram deja el grupo pendiente en la bandeja, como en el Módulo 2.

## 6. La solución

### 6.1 Capas y dirección de dependencias

```
agente.py (CLI) ─► composicion.py ─► adaptadores ─► puertos ◄─ aplicacion ─► dominio
                         │
                         └─► motor_alertas (Módulo 2) como librería
```

- `dominio/`: funciones puras. Tipos, plantilla del mensaje, cifras esperadas, verificación,
  memoria, comparación real vs proyectado. Sin I/O.
- `aplicacion/`: casos de uso `NotificadorAgente` y `ResumirDia`. Solo conocen puertos.
- `puertos.py`: `typing.Protocol` + excepciones de cada contrato.
- `adaptadores/`: `llm_langchain.py` (único lugar con LangChain), `telegram.py`, `consola.py`, SQLite, Excel, Open-Meteo histórico,
  configuración.
- `composicion.py`: arma todo según `.env` y le pasa `NotificadorAgente` al servicio del Módulo 2.

El dominio y la aplicación del Módulo 3 pueden importar **tipos** del dominio del Módulo 2
(`Aviso`, `GrupoAvisos`, `NivelRiesgo`, `NombreZona`, `Mxn`…), nunca sus adaptadores.

### 6.2 Dominio

Tipos nuevos (`dominio/tipos.py`), todos `frozen`:

- `TextoMensaje` (NewType `str`), `NombreModelo`, `IdMensajeCanal`.
- `Cifra`: un dato que el mensaje **debe** contener (`etiqueta`, `valor_texto`): zona, nivel, pago
  de, pago a, hora límite, mm/h, ratio, zonas secundarias, conteo histórico.
- `SolicitudRedaccion`: tipo (alerta o resumen, elige el prompt) + datos en JSON (§6.12) + `cifras` permitidas + corrección opcional.
- `ResultadoVerificacion`: `valido`, `faltantes: tuple[Cifra]`, `inventadas: tuple[str]`.
- `Alucinacion`: `revision_en`, `zonas`, `modelo`, `intento`, `texto_llm`, `faltantes`, `inventadas`,
  `creada_en`.
- `OrigenTexto` (StrEnum): `LLM`, `LLM_CORREGIDO` (válido en el reintento por alucinación),
  `PLANTILLA_ALUCINACION`, `PLANTILLA_FALLO_LLM`.
- `PoliticaReintentos`: `reintentos`, `base_s`, `max_s` (§6.11).
- `EventosSimilares`: `horas_parecidas`, `horas_saturadas`, `ratio_mediano` (§6.5).
- `ImpactoDia`: por alerta del día, proyectado vs real (§6.9).

Funciones puras:
- `cifras_esperadas(grupo, contexto) -> tuple[Cifra, ...]`
- `verificar(texto, cifras) -> ResultadoVerificacion`
- `plantilla(grupo, contexto) -> TextoMensaje`: el respaldo, ya con el formato de 10 segundos (§6.4)
- `filtrar_por_memoria(grupo, envios_previos) -> GrupoAvisos` (§6.8); la ventana la aplica el puerto
  `MemoriaEnvios.recientes(desde)`
- `impacto_del_dia(alertas, reales) -> ImpactoDia` (§6.9)
- `espera_backoff(intento, politica) -> float`: `min(max_s, base_s × 2^intento)` (§6.11)
- `solicitud_corregida(solicitud, verificacion) -> SolicitudRedaccion`: la misma solicitud más la
  lista de cifras faltantes e inventadas que debe corregir (§6.6)

### 6.3 Puertos (contratos)

| Puerto | Responsabilidad | Adaptadores |
|---|---|---|
| `RedactorMensaje` | `redactar(solicitud) -> Redaccion` (texto, modelo, tokens de entrada y salida, para el costo del README); lanza `RedaccionFallida` (cuota, tiempo, respuesta vacía o bloqueada) | `RedactorLangChain`; `RedactorFijo` en pruebas |
| `CanalMensajeria` | `publicar(texto) -> IdMensajeCanal`; lanza `PublicacionFallida` | `CanalTelegram`; `CanalConsola` (sin secretos, para desarrollo) |
| `RepositorioAlucinaciones` | `guardar(alucinacion)` | `SqliteAlucinaciones` |
| `MemoriaEnvios` | `recientes(zonas, desde) ` y `anotar(envio)` | `SqliteMemoriaEnvios` |
| `FuenteEventosSimilares` | `similares(zona, hora, mm) -> EventosSimilares` | `SqliteEventosSimilares` (tabla precalculada, §6.5) |
| `FuenteImpactoReal` | `reales(fecha, zonas) -> …` | `ImpactoRealExcel` (repetición), `ImpactoRealOpenMeteo` (vivo) |
| `BitacoraAgente` | `anotar(evento: EventoAgente)`: auditoría del agente (enviado, silenciado, fallo_llm, alucinacion, reintento, resumen_enviado) | `BitacoraJsonl`, en el mismo archivo JSONL del Módulo 2 (`RUTA_LOG` / `RUTA_LOG_REPETICION`) |
| `FuenteAlertasDelDia` | `del_dia(fecha) -> tuple[AlertaDelDia, ...]` | `SqliteAlertasDelDia` (lee `mensajes` del Módulo 2) |
| `Reloj`, `Pausa` | Se reutilizan los del Módulo 2 | — |

El Módulo 3 **no** define un puerto `Notificador` nuevo: implementa el del Módulo 2.

### 6.4 `NotificadorAgente` (implementa `Notificador` del Módulo 2)

Orden de `enviar(grupo)`:

1. **Memoria**: quita los bloques repetidos dentro de la ventana (§6.8). Si no queda ninguno, registra
   `silenciado` y retorna sin publicar (la bandeja lo marca enviado).
2. **Contexto**: pide `EventosSimilares` de cada zona.
3. **Solicitud**: arma `SolicitudRedaccion` y `cifras_esperadas`.
4. **Redactar**: `RedactorMensaje.redactar`. El adaptador ya reintenta con backoff exponencial los
   errores transitorios (§6.11). Si aun así lanza `RedaccionFallida` → texto = `plantilla`, origen
   `PLANTILLA_FALLO_LLM`, evento `fallo_llm` en el registro (no es alucinación).
5. **Verificar**: si no es válido → guarda `Alucinacion` (intento 1), evento `alucinacion` y hace
   **un reintento** con `solicitud_corregida` *(decidido por la persona)*. Si el segundo texto es
   válido → origen `LLM_CORREGIDO`. Si vuelve a alucinar → guarda `Alucinacion` (intento 2), texto =
   `plantilla`, origen `PLANTILLA_ALUCINACION`. Si el reintento lanza `RedaccionFallida` → plantilla,
   origen `PLANTILLA_FALLO_LLM`. El número de reintentos por alucinación es la constante
   `REINTENTOS_POR_ALUCINACION = 1` en `notificador_agente.py`.
6. **Publicar**: `CanalMensajeria.publicar`. El adaptador reintenta con backoff exponencial (§6.11).
   Si aun así lanza `PublicacionFallida` → relanza como `NotificacionFallida` (el Módulo 2 lo deja
   pendiente y reintenta en el siguiente ciclo).
7. **Anotar**: memoria de envíos y registro con `origen_texto`, `modelo`, `id_mensaje_canal`.

**Forma del mensaje (10 segundos)** *(decisión del diseño)*: una zona por bloque, máximo 4 líneas,
la acción en la segunda línea; texto plano (sin Markdown de Telegram, para que un carácter del LLM no
rompa el envío):

```
🔴 ALTO · Santiago · lluvia moderada
Sube earnings de 55 a 78 MXN antes de las 19:30
Lluvia 7.2 mm/h en 2 h · ratio ~1.9 (se saturó en 6 de 8 horas parecidas de marzo)
Vigila: Carretera Nacional, Santa Catarina
```

Nivel → icono: BAJO ⚪, MEDIO 🟡, ALTO 🔴, CRÍTICO 🚨. Cierre: `✅ Termina · Santiago — vuelve
earnings de 78 a 55 MXN`. La hora límite es `revision_en + minutos_para_actuar` del aviso.

**Prompt**: dos prompts separados, alerta y resumen, con reglas comunes en un solo archivo (§6.12)
*(decidido por la persona)*.

### 6.5 Contexto histórico ("qué se espera que pase")

El PDF pide decir qué pasó en **eventos históricos similares del dataset**. En el paso 0 se precalcula
desde `RAW_DATA` la tabla `eventos_similares` *(decisión del diseño)*:

- Clave: zona × franja (pico / fuera de pico, según `horas_pico` del Módulo 1) × banda de lluvia.
- Valores: horas parecidas, cuántas pasaron el corte 1.8 (`corte_saturacion` del Módulo 1) y ratio
  mediano real.
- Bandas de lluvia: constantes con nombre en el adaptador; se justifican en el README con la
  distribución de `PRECIPITATION_MM`.

Si una combinación tiene menos de `MIN_HORAS_SIMILARES` (constante) el mensaje omite el dato
histórico en vez de dar un número débil.

### 6.6 Verificación de números (antialucinación)

- La palabra de intensidad (`ligera`, `moderada`, `fuerte`, de `banda_de`) es una cifra obligatoria:
  el LLM puede describir la lluvia como quiera, pero tiene que nombrar la intensidad correcta (no puede
  convertir una lluvia ligera en "tormenta fuerte").
- `cifras_esperadas` produce el texto exacto de cada dato tal como se formatea (enteros para MXN,
  un decimal para mm y ratio, `HH:MM` para la hora límite, nombres de zona tal cual).
- `verificar` comprueba que **cada cifra esperada aparezca** y que **ningún número del texto** quede
  fuera del conjunto permitido (detecta inventados). Normaliza espacios, `$`, comas de miles y
  acentos de nivel (`CRÍTICO`/`CRITICO`).
- Tabla `alucinaciones`: `id`, `revision_en`, `zonas` (JSON), `modelo`, `intento` (1 o 2), `texto_llm`,
  `faltantes` (JSON), `inventadas` (JSON), `creada_en`. Solo guarda alucinaciones; los fallos de
  cuota o red van al registro JSONL como `fallo_llm`.

### 6.7 Adaptadores LLM y Telegram

**`RedactorLangChain`** (implementa `RedactorMensaje`): una cadena LCEL por tipo,
`ChatPromptTemplate([("system", reglas + alerta|resumen), ("human", "{datos}")]) | ChatGoogleGenerativeAI`.
El modelo se crea con `model=GEMINI_MODELO`, `google_api_key=GEMINI_API_KEY` (`SecretStr`),
`base_url=GEMINI_URL` (permite el servidor falso en E2E), `temperature=0.2`,
`max_output_tokens=1024`, `timeout=TIEMPO_ESPERA_LLM_S`, `max_retries=1` (un solo intento; el backoff
lo hace `ConReintentos`) y el razonamiento interno ("thinking") al mínimo que permita el modelo, para
bajar latencia y costo. Los tokens salen de `AIMessage.usage_metadata`. Errores de la API con código
429, 5xx, tiempo agotado o red → transitorios (backoff, §6.11). 400, 401 y 403 no se reintentan. Al
agotar los reintentos, o con respuesta vacía o bloqueada → `RedaccionFallida` con un motivo sin
secretos. Los archivos de prompt no contienen llaves `{` `}` (LangChain las tomaría como variables);
una prueba lo comprueba.

**`CanalTelegram`**: `POST {TELEGRAM_URL}/bot{token}/sendMessage` con `chat_id` y `text`, sin
`parse_mode`. El token va en la ruta (así lo exige Telegram): ningún mensaje de error ni log incluye la
URL. Reintentos con backoff exponencial (§6.11) para 429, 5xx, tiempo agotado y error de red; en un
429 la espera es `max(retry_after, backoff)` sin pasar `BACKOFF_MAX_S`. 400, 401 y 403 no se
reintentan. Texto mayor a 4096 caracteres se corta en bloques de zona.

### 6.8 Memoria del agente (bonus)

Además del "no repetir" del Módulo 2 (una alerta abierta por zona, avisos solo al cambiar), el agente
evita el aleteo: si en los últimos `VENTANA_MEMORIA_MIN` ya se **publicó** un bloque de la misma zona
con el **mismo nivel y la misma acción** (mismo pago destino), el bloque se omite y queda en el
registro como `silenciado` *(decisión del diseño)*. Un cierre nunca se silencia si su apertura se
publicó. Tabla `envios_canal`: `id`, `zona`, `tipo`, `nivel`, `pago_a`, `origen_texto`,
`id_mensaje_canal`, `publicado_en`.

### 6.9 Resumen diario (bonus)

Un mensaje por día con las alertas del día, **proyectado vs real** *(decisión del diseño)*:

| Modo | "Real" | Qué muestra |
|---|---|---|
| Repetición | `RAW_DATA`: lluvia real y ratio real (`ORDERS / CONNECTED_RT`) a la hora de cada alerta | Por alerta: ratio proyectado vs real, lluvia pronosticada vs real; totales: aciertos (ALTO o CRÍTICO que saturó, BAJO que no), falsos positivos (ALTO o CRÍTICO que no pasó el corte) y en seguimiento (MEDIO) |
| Vivo | Open-Meteo, lluvia ya observada del día (`past_days`) | Lluvia pronosticada vs observada → falsos positivos de pronóstico. El ratio real no existe en vivo (no hay pedidos reales) y se dice así en el mensaje |

**Formato agrupado por hora** *(decidido por la persona, 14/12)*: el mensaje no lista una línea por
alerta. El código arma, en este orden: encabezado y totales (alertas, saturaciones, falsos
positivos; en vivo, sin saturaciones y con la nota de que solo se compara la lluvia), el **BALANCE
DEL DÍA**, la tabla de ratio proyectado contra real por hora con el promedio general (dos
decimales, media aritmética de las alertas de cada hora), la lluvia pronosticada contra la real por
hora y las 3 alertas con mayor |ratio proyectado − real|. El LLM escribe solo el balance (hallazgo,
si se sobreestimó el impacto, si la lluvia coincidió y una acción); el balance va arriba para que
se lea primero. Sin ratio real no hay tabla de ratio ni desviaciones.

El balance se redacta con el mismo flujo (LLM → verificar → respaldo) y el mensaje se publica por el
mismo canal. El balance de respaldo da los conteos y el ratio promedio. En
`servir` se envía una vez al día cuando la hora local pasa `HORA_RESUMEN`; `envios_canal` con tipo
`resumen` y la fecha evita enviarlo dos veces.

### 6.10 Datos (SQLite)

Misma base del Módulo 2 (`RUTA_BD` / `RUTA_BD_REPETICION`). Migraciones nuevas, aplicadas por el
mismo migrador (`PRAGMA user_version`) *(decisión del diseño: una base, un migrador)*:

- `004_agente.sql`: `alucinaciones`, `envios_canal`, `eventos_similares`.

### 6.11 Reintentos con backoff exponencial *(decidido por la persona)*

Un único envoltorio `ConReintentos` (adaptadores) lo usan Gemini y Telegram (DRY). Recibe la
`PoliticaReintentos`, una función que dice si un error es transitorio y el puerto `Pausa` del
Módulo 2 (las pruebas no esperan de verdad). Intento `n` (desde 0) espera
`min(BACKOFF_MAX_S, BACKOFF_BASE_S × 2^n)` antes del siguiente. Sin jitter: hay un solo proceso por
base (README del Módulo 2), así que no hay ráfagas de clientes que separar. Cada reintento escribe
un evento `reintento` en el registro con servicio (`llm` o `telegram`), intento, espera y motivo,
nunca la URL ni el secreto.

Presupuesto: con los valores de ejemplo (3 reintentos, base 1 s, máximo 16 s) una llamada espera
como mucho 1 + 2 + 4 = 7 s más sus tiempos de espera, así que una revisión de `servir` no se atrasa
minutos.

**`CanalConsola`**: imprime el texto; permite correr todo sin Telegram (`CANAL=consola`).

### 6.12 Datos que recibe el LLM *(decidido por la persona)*

Cada llamada lleva tres partes:

| Parte | Contenido |
|---|---|
| Mensaje de sistema | `prompts/reglas.md` + `prompts/alerta.md` o `prompts/resumen.md` (texto fijo, versionado) |
| Mensaje humano | El JSON de abajo (`{datos}` en la plantilla) |
| Configuración | `temperature 0.2`, `max_output_tokens 1024`, razonamiento al mínimo |

- `reglas.md`: solo números del JSON, copiados tal cual; ningún número extra; sin Markdown; español de
  México en imperativo; sin saludos.
- `alerta.md`: formato del bloque por `aviso` y `accion`, iconos, cierre, uso de `historico` y de
  `correccion`, y un ejemplo de alerta.
- `resumen.md`: qué debe decir el balance del día, diferencia vivo / repetición y un ejemplo de tono.

Todos los números viajan **como texto ya formateado** (`"78"`, `"7.2"`, `"19:30"`), con el mismo
formato que usan la plantilla y la verificación; así el LLM los copia tal cual y la verificación
compara el mismo texto.

**Alerta**

```json
{
  "tipo": "alerta",
  "bloques": [
    {
      "zona": "Santiago",
      "aviso": "abre",
      "nivel": "ALTO",
      "nivel_anterior": null,
      "accion": "subir",
      "pago_de": "55",
      "pago_a": "78",
      "hora_limite": "19:30",
      "intensidad_lluvia": "moderada",
      "lluvia_mm_h": "7.2",
      "horizonte_h": "2",
      "ratio": "1.9",
      "historico": { "horas_parecidas": "8", "horas_saturadas": "6" },
      "secundarias": ["Carretera Nacional", "Santa Catarina"]
    },
    {
      "zona": "Cumbres", "aviso": "cierra", "nivel": "ALTO",
      "accion": "volver", "pago_de": "78", "pago_a": "55"
    }
  ],
  "correccion": null
}
```

- `aviso`: `abre` | `escala` | `sube` | `cierra` (del Módulo 2). `accion`: `subir` | `subir_tope` |
  `mantener` | `volver`, derivada del aviso y del nivel.
- `historico`: `null` con menos de `MIN_HORAS_SIMILARES` horas parecidas.
- Un bloque `cierra` solo lleva zona, aviso, nivel, acción y pagos.

**Redacción libre con reglas** *(decidido por la persona)*: los prompts no le dan al LLM una
plantilla línea por línea (eso ya lo hace la plantilla de respaldo). Le dicen qué debe comunicar y en
qué orden de importancia (qué pasa y dónde con su causa, qué hacer y para cuándo, por qué, qué
vigilar), los límites para leerlo en 10 segundos (máximo 4 líneas cortas por zona, la primera línea
se entiende sola, la acción en la segunda) y ejemplos de tono que no debe copiar. Así puede escribir
"🔴 ALTO en Santiago por lluvia moderada" o "🟡 Llovizna ligera en camino a Cumbres". La libertad es
solo en palabras: los números, la zona, el nivel y la intensidad los sigue comprobando la
verificación. "Tormenta" solo se permite con intensidad `fuerte`.

**Resumen**

```json
{
  "tipo": "resumen",
  "fecha": "12/03",
  "modo": "repeticion",
  "totales": { "alertas": "40", "saturaron": "0", "falsos_positivos": "40" },
  "promedio": { "ratio_proyectado": "2.53", "ratio_real": "1.17" },
  "por_hora": [
    { "hora": "19:00", "ratio_proyectado": "2.02", "ratio_real": "1.21",
      "lluvia_pronosticada": "2.9", "lluvia_real": "2.9" }
  ],
  "desviaciones": [
    { "zona": "Santiago", "hora": "20:00", "ratio_proyectado": "4.1", "ratio_real": "1.2" }
  ],
  "correccion": null
}
```

Sin ratio real (vivo), `totales.saturaron`, `promedio.ratio_real` y `por_hora[].ratio_real` van en
`null` y `desviaciones` va vacío. Todas las cifras del resumen son opcionales para la verificación
(las tablas ya las imprimen): el balance solo no puede traer números ni niveles que no estén aquí.

**Corrección** (solo en el reintento por alucinación):
`{"faltan": ["pago_a: 78"], "sobran": ["45"]}`.

**No se envía**: el corte 1.8, el tope (salvo como `pago_a` con `subir_tope`), base por hora,
pendientes, percentil, ids de alerta y mensaje, coordenadas, polígonos, pronóstico hora por hora,
zonas fuera del grupo, rutas, URLs ni secretos. La lista de cifras permitidas tampoco: la usa solo la
verificación.

**Tamaño estimado**: ~600 tokens de sistema + ~150 por zona de entrada y ~70 por zona de salida.

## 7. Variables de entorno nuevas

En `modulo3_agente_telegram/.env` (con `.env.example` sin valores secretos). El Módulo 3 también lee
el `.env` del Módulo 2 para todo lo del motor. Se quita el bloque comentado "Módulo 3" del
`.env.example` del Módulo 2.

| Variable | Secreta | Valor de ejemplo | Validación |
|---|---|---|---|
| `CANAL` | no | `telegram` | `telegram` o `consola` |
| `TELEGRAM_BOT_TOKEN` | **sí** | — | obligatoria si `CANAL=telegram`; formato `<número>:<texto>` |
| `TELEGRAM_CHAT_ID` | no | `-100…` | entero (con signo) |
| `TELEGRAM_URL` | no | `https://api.telegram.org` | https (http solo localhost, como Open-Meteo) |
| `GEMINI_API_KEY` | **sí** | — | obligatoria; una clave por proyecto de Google (desarrollo / demo) |
| `GEMINI_MODELO` | no | modelo Flash vigente | no vacío; se confirma el nombre en AI Studio al escribir el README |
| `GEMINI_URL` | no | `https://generativelanguage.googleapis.com` | https (http solo localhost, para el servidor falso de E2E) |
| `TIEMPO_ESPERA_LLM_S` | no | `10` | (0, 60] |
| `REINTENTOS_LLM` | no | `3` | 0–5 |
| `REINTENTOS_TELEGRAM` | no | `3` | 0–5 |
| `BACKOFF_BASE_S` | no | `1` | (0, 10] |
| `BACKOFF_MAX_S` | no | `16` | ≥ `BACKOFF_BASE_S` y ≤ 60 |
| `VENTANA_MEMORIA_MIN` | no | `90` | 0–1440 (0 apaga la memoria) |
| `HORA_RESUMEN` | no | `23` | 0–23 |

Una variable ausente o inválida detiene el arranque con una línea que la nombra (código 2), igual
que el Módulo 2. Los valores secretos nunca se imprimen, ni en ese error.

## 8. Errores, respaldo y auditoría

| Falla | Qué pasa |
|---|---|
| Gemini: cuota (429), 5xx, red, tiempo | Reintentos con backoff; si se agotan, plantilla y evento `fallo_llm`; el mensaje sale igual |
| Gemini: respuesta vacía o bloqueada, 400/401/403 | Plantilla sin reintentar; evento `fallo_llm` |
| Gemini responde con datos alterados | Fila en `alucinaciones` y un reintento con la corrección; si vuelve a fallar, plantilla y segunda fila |
| Telegram: 429, 5xx, red, tiempo | Reintentos con backoff (respeta `retry_after`); si se agotan, `NotificacionFallida` y el grupo queda pendiente en la bandeja del Módulo 2 |
| Telegram: 400/401/403 (token o chat mal) | `NotificacionFallida` sin reintentar |
| Clave o token faltante | No arranca (código 2) |

Cada publicación escribe en el JSONL del Módulo 2: `evento`, `zonas`, `origen_texto`, `modelo`,
`id_mensaje_canal`. Nunca el token ni la clave.

## 9. README y costo

Sección Módulo 3: crear el bot con BotFather, obtener `chat_id`, crear la clave en AI Studio (y por
qué dos proyectos), `.env`, comandos, ensayo con `probar`, y el guion de la demo (`repetir` sobre
`2024-03-12T17`–`T22`). **Costo**: $0 con el plan gratuito; con facturación, estimado por alerta =
tokens de entrada (~prompt + datos) y salida por el precio de Gemini Flash vigente, calculado con los
tokens reales del registro y verificado en la página de precios al escribir el README.

Respuestas para el Q&A que el diseño soporta: falsos positivos (resumen diario y `past_days`), alert
fatigue (avisos solo al cambiar + memoria + niveles configurables), escalar a otras ciudades (zonas y
parámetros como datos; el agente no sabe de Monterrey).

El README también lleva, porque el PDF los pide para la presentación y la rúbrica:
- **Decisiones técnicas:** por qué Gemini Flash gratuito (costo, cuota por proyecto, el LLM solo
  redacta), por qué LangChain solo en el borde y no agentes, y los trade-offs (dependencia de la cuota
  gratuita, plantilla de respaldo).
- **Respuestas del Q&A** escritas: falsos positivos, alert fatigue y escalar a otras ciudades.
- **Bonus de nivel por zona:** cómo la sensibilidad de cada zona del Módulo 1 (pendientes por zona)
  cambia el nivel con la misma lluvia, con un ejemplo de dos zonas del dataset.
- **Limitaciones y qué haríamos con más tiempo o datos.**
- El `README.md` raíz tiene los pasos para reproducir los tres módulos, no solo un enlace.

## 10. Pruebas

- **Unitarias (TDD por tarea)**: verificación (faltantes, inventados, normalización), plantilla,
  memoria, impacto del día, `NotificadorAgente` con dobles de cada puerto (LLM ok, LLM falla, LLM
  alucina, canal falla, todo silenciado).
- **Adaptador LLM**: la cadena con `GenericFakeChatModel` de `langchain_core` (qué prompt y qué JSON
  recibe, lectura de tokens) y `RedactorLangChain` real contra el servidor HTTP local vía `base_url`.
- **Adaptadores**: Gemini y Telegram contra un servidor HTTP local de prueba (429, 5xx, tiempo,
  respuesta bloqueada, `retry_after`); comprobación de que ningún error contiene la clave o el token.
- **Backoff**: `espera_backoff` (crece al doble, se corta en el máximo); `ConReintentos` con una
  `Pausa` falsa (qué errores reintenta, cuántas veces, qué esperas pidió, que no reintenta 4xx).
- **Reintento por alucinación**: alucina y luego acierta (`LLM_CORREGIDO`, una fila); alucina dos
  veces (plantilla, dos filas); alucina y el reintento falla (plantilla, una fila + `fallo_llm`).
- **E2E (`-m e2e`)**: `agente.py repetir` con `CANAL=consola` y redactor local; `resumen`; arranque
  con variables faltantes.
- **Red (`-m red`)**: una llamada real a Gemini y un envío real a Telegram (`probar`).
- **Seguridad**: secretos fuera de logs, base y excepciones; texto del LLM enviado sin `parse_mode`;
  validación de URLs; `pip-audit`.

## 11. Estructura

```
modulo3_agente_telegram/
├── agente.py
├── .env.example
├── README.md
├── prompts/  reglas.md, alerta.md, resumen.md
├── docs/  (diagramas archify)
├── agente_telegram/
│   ├── puertos.py
│   ├── composicion.py
│   ├── dominio/  tipos.py, plantilla.py, verificacion.py, memoria.py, impacto.py
│   ├── aplicacion/  notificador_agente.py, resumir_dia.py
│   └── adaptadores/  configuracion.py, llm_langchain.py, reintentos.py, telegram.py, consola.py, impacto_excel.py,
│                     impacto_open_meteo.py, sqlite/ (alucinaciones, memoria, eventos_similares)
└── tests/
```

Cambios mínimos en el Módulo 2 *(decisión del diseño)*: `construir_servicio` recibe el `Notificador`
(por defecto `NotificadorLog`); `Servicio` acepta un gancho `al_terminar_ciclo` (por defecto no hace
nada) que el Módulo 3 usa para el resumen diario; los comandos de `alertas.py` reciben la función que
construye el servicio, para que `agente.py` los reutilice sin copiarlos; `open_meteo.py` expone sus
funciones de lectura del JSON; y la migración `004_agente.sql` vive en la carpeta de migraciones del
Módulo 2.

## 12. Lo que queda para quien construye

- Bandas de lluvia y `MIN_HORAS_SIMILARES` exactos (§6.5), justificados con el dataset.
- Texto final del prompt, iterado contra la verificación con casos reales de `repetir`.
- Nombre exacto del modelo Flash vigente y su precio, al escribir el README.
