# Diseño — Módulo 2: Motor de alertas tempranas por lluvia (servicio)

Fecha: 2026-12-14 · Fuente de verdad de las **reglas** del motor:
[`modulo2_motor_alertas/docs/motor_decision.md`](../../../modulo2_motor_alertas/docs/motor_decision.md) (fórmulas, umbrales,
deduplicación y forma del mensaje) y [`modulo2_motor_alertas/docs/modelo-de-datos-del-motor-de-alertas-sqlite-6-tablas-light.svg`](../../../modulo2_motor_alertas/docs/modelo-de-datos-del-motor-de-alertas-sqlite-6-tablas-light.svg)
(6 tablas SQLite). Por qué Open-Meteo y cómo se llama:
[`modulo2_motor_alertas/spike/apis/`](../../../modulo2_motor_alertas/spike/apis/). Este documento define **cómo se construye el
servicio**; el **qué decide el motor** ya está escrito en esos documentos y no se cambia sin
consultar a la persona.

Las marcas *(decidido por la persona)* y *(propuesta, sin objeción)* indican el origen de cada
decisión; *(decisión del diseño)* son decisiones tomadas al escribir este documento, que la persona
puede corregir al revisarlo.

## 1. Intención

Operations gestiona hoy el balance pedidos/repartidores de forma reactiva. El Módulo 2 lo vuelve
proactivo: cada hora mira el pronóstico de lluvia de las 14 zonas de Monterrey, proyecta el ratio con
las funciones que midió el Módulo 1 y, si la zona va a saturarse, dice **qué hacer y con qué número**
("subir earnings de 55 a 74 MXN en los próximos 30 min"). Sin repetir lo que ya dijo.

Es la pieza central del caso: vale 35 % y conecta el análisis (Módulo 1) con el agente de Telegram
(Módulo 3). En la evaluación pesa que **los números del motor salgan del histórico**, que **la demo
corra sin errores** y que **la arquitectura se pueda defender** (escalar a otras ciudades).

## 2. Objetivos, no-objetivos y anti-objetivos

**Entregables del caso (PDF, Módulo 2) y cómo se cumplen**

| Entregable | Dónde |
|---|---|
| 2a. Weather API pública con forecast horario para las 14 zonas, usando los polígonos de `ZONE_POLYGONS` para mapear coordenadas a zonas, y justificación del API | Adaptador Open-Meteo + adaptador de polígonos (§6.4); justificación ya escrita en `spike/apis/investigacion_apis.md` |
| 2b. Motor de decisión justificado con el histórico | Dominio (§6.2), implementa `motor_decision.md` sin cambiar sus reglas |
| 2c. Script ejecutable que, al correrlo ahora, muestra alertas con el formato del caso (las escribe `NotificadorLog` en el log de la consola) | `uv run python modulo2_motor_alertas/alertas.py revisar` (§5) |
| Documento de 1 página con umbrales y reglas | Fuera de este trabajo: lo hace la persona después *(decidido por la persona)* |

**Objetivos**
- Servicio **de línea de comandos** *(decidido por la persona)*: `servir`, `revisar` y `repetir`
  (§5). Al arrancar, cualquiera de ellos prepara la base (paso 0, §6.6). El Módulo 3 lo usa como
  librería.
- **Guardar y emitir con patrón outbox** *(decidido por la persona)*: un aviso solo se emite si quedó
  guardado en la base, y no se pierde ni se repite por una falla al emitir (§6.7).
- **Desacoplado de la infraestructura** *(decidido por la persona)*: la base de datos, el API del
  clima, el Excel, el notificador, el reloj **y el propio motor de reglas** se cambian sin tocar el
  servicio. Todo entra por contratos (§6.3).
- Reproducir con el modo repetición la simulación de marzo que ya documenta `motor_decision.md`
  (318 bloques = 140 aperturas + 6 escalamientos + 71 subidas + 101 cierres, en 32 de 720
  revisiones). Esa simulación es la prueba de aceptación del motor (§8).
- Auditoría: qué alertó, cuándo y por qué (§7).
- Si Open-Meteo falla, el servicio no se cae ni inventa alertas (§7).

**No-objetivos**
- LLM, Telegram, resumen diario, probabilidad de lluvia en la decisión: son del Módulo 3.
- El documento de 1 página del PDF: lo escribe la persona después *(decidido por la persona)*.
- API HTTP, despliegue en la nube, Docker *(decidido por la persona: opción comando)*.
- Cambiar umbrales, fórmulas o reglas de `motor_decision.md`.
- Varias ciudades a la vez. El diseño lo permite (otro JSON del Módulo 1 + otra hoja de polígonos)
  pero no se construye.

**Anti-objetivos** (fallaría aunque "funcione")
- Un número del motor escrito a mano en el código en lugar de leerse de las tablas cargadas desde
  `parametros_modulo2.json`.
- Mandar dos veces el mismo aviso por el mismo evento, o "subir" el pago hacia abajo.
- Emitir un aviso que no quedó guardado, o perder uno que sí se guardó porque falló la salida.
- Que el dominio o los casos de uso importen `sqlite3`, `urllib`, `openpyxl`, `shapely`, `datetime.now`
  o `print`.
- Que una caída del API cierre alertas abiertas (sin dato no se cambia nada).
- Que la demo dependa de que llueva de verdad en Monterrey.

## 3. Restricciones

- Python 3.15 con `uv` (mismo `pyproject.toml` y `uv.lock` de la raíz).
- Dependencias nuevas: **`shapely`** (point-in-polygon y reparación de WKT; tiene wheels para 3.15) y
  **`python-dotenv`** (leer `modulo2_motor_alertas/.env`) *(decisión del diseño)*. HTTP con `urllib` de la
  biblioteca estándar, como el spike; SQLite con `sqlite3`.
- `quality-rules` activa *(decidido por la persona)*, con una excepción *(decidido por la persona)*:
  **no hay archivo aparte de constantes**; las constantes van con nombre, arriba del módulo que las
  usa.
- Idioma: español en código, pruebas, comentarios y documentos; commits en inglés (como el Módulo 1).
- Configuración en `modulo2_motor_alertas/.env` (plantilla en `.env.example`, ya escrita). Los números del Módulo 1
  **no** van en el `.env`: se cargan a SQLite desde `parametros_modulo2.json`.

## 4. Enfoques considerados

| Enfoque | Qué da | Qué cuesta | Decisión |
|---|---|---|---|
| **1. Núcleo puro con contratos (puertos y adaptadores)** | Vivo/repetición/Telegram se cambian enchufando otra pieza; las reglas se prueban sin red ni BD; cada bloque se explica en la demo | Unos archivos más | **Elegido** *(decidido por la persona)* |
| 2. Módulos por paso con funciones directas | Lo más corto | `if modo == ...` dentro del motor; el Módulo 3 edita el motor; probar deduplicación exige SQLite | Descartado |
| 3. Todo en tablas con pandas | Mismo estilo que el Módulo 1 | La deduplicación depende del estado previo de cada zona, incómodo y opaco con `np.select`; con 14 filas no hay ganancia | Descartado |

También se descartó una **API HTTP** (FastAPI) frente al comando: más piezas que mantener y defender,
sin que el caso lo pida *(decidido por la persona)*.

## 5. Casos de uso (comandos)

Se corren desde la raíz: `uv run python modulo2_motor_alertas/alertas.py <comando>`. Los tres empiezan
con el **paso 0** (§6.6): migran la base si hace falta, recargan la referencia del Módulo 1 y despachan
los avisos que hubieran quedado pendientes.

| Comando | Qué hace | Qué se ve |
|---|---|---|
| `servir` | **El servicio.** Se levanta una vez y queda corriendo: paso 0 al arrancar y después una revisión cada `FRECUENCIA_MIN` minutos (60 por defecto) hasta Ctrl+C. Solo `MODO=vivo`. No hace falta cron. | Los avisos de cada revisión, o "Sin cambios" |
| `revisar` | **Una** revisión y termina (el "script que al correrlo produce output" del PDF, 2c; sirve para la demo). En `MODO=vivo` usa Open-Meteo y la hora actual; en `MODO=repeticion` usa la lluvia de `RAW_DATA` en `FECHA_REPETICION`. | Un bloque por zona que cambió (formato de `motor_decision.md`) o "Sin cambios" |
| `repetir --desde AAAA-MM-DDTHH --hasta AAAA-MM-DDTHH` | Revisión hora por hora sobre marzo de 2024, en una **base de repetición aparte** que se recrea al empezar (§6.5), y al final imprime el conteo de bloques por tipo. | Los bloques de cada hora + resumen (aperturas, escalamientos, subidas, cierres, revisiones con salida) |

Si `parametros_modulo2.json` cambia, basta con reiniciar el servicio: el paso 0 recarga la referencia y
conserva las alertas abiertas. No hay comando `cargar` *(decidido por la persona)*: el arranque hace
su trabajo.

## 6. La solución

### 6.1 Capas y dirección de dependencias

```
alertas.py (entrada) ──► composicion.py ──► adaptadores/*  ─┐
                                   │                        │ implementan
                                   ▼                        ▼
                         aplicacion/*  ──────────────►  puertos.py  ◄── dominio/*
                                   │                                   ▲
                                   └───────────────────────────────────┘
```

- **dominio**: tipos y reglas puras. No importa nada de las otras capas ni de infraestructura.
- **puertos**: los contratos (`typing.Protocol`). Solo dependen de tipos del dominio.
- **aplicacion**: casos de uso (`PrepararBase`, `RevisarZonas`, `DespacharAvisos`). Solo conocen puertos y dominio.
- **adaptadores**: SQLite, Open-Meteo, Excel, polígonos, notificador, reloj, `.env`. Implementan puertos.
- **composicion**: único lugar que sabe qué adaptador va con cada puerto según el `.env`.

### 6.2 Dominio (implementa `motor_decision.md`)

Tipos propios en lugar de primitivos *(quality-rules)*: `NombreZona`, `MmPorHora`, `Ratio`, `Mxn`,
`HoraLocal`, `NivelRiesgo` (MEDIO, ALTO), `TipoAviso` (abre, escala, sube, cierra), `EstadoAlerta`.
Datos inmutables (`dataclass(frozen=True)`).

- **Proyección** (fórmulas 1–5 del documento): ratio proyectado, objetivo, nivel, mm implícito y pago
  recomendado interpolado entre los tres niveles de P5, con tope y redondeo "mitades hacia arriba".
- **Decisión por zona** (tabla de la sección 4 del documento): recibe la alerta abierta de la zona (o
  ninguna), la proyección y la política, y devuelve una decisión: abrir, escalar, subir, cerrar
  (avisando o no) o nada. Reglas fijas: una alerta abierta por zona; el pago no baja; ALTO no regresa
  a MEDIO mientras llueva; "sube" solo si el pago sube `PASO_SUBIDA_MXN` o más; cierra cuando todo
  el horizonte viene seco; cerrar una MEDIO no avisa.
- **Zonas secundarias del aviso**: las de `zonas_secundarias` sin alerta propia abierta **después**
  de aplicar las decisiones de esa revisión; si no queda ninguna, "ninguna".
- **`MotorReglasModulo1`** implementa el contrato `MotorDecision` (§6.3) componiendo lo anterior.
  Otro motor (por ejemplo, un modelo entrenado) sería otra clase con el mismo contrato.

### 6.3 Contratos (puertos)

| Contrato | Qué promete | Implementaciones |
|---|---|---|
| `FuentePronostico` | Lluvia esperada (mm/h) por zona para las horas objetivo | `OpenMeteo`, `RepeticionExcel`, `ConRespaldo` (envuelve otra fuente) |
| `MotorDecision` | Dadas las zonas, sus parámetros, el pronóstico y las alertas abiertas, devuelve las decisiones y los avisos de la revisión | `MotorReglasModulo1` (dominio) |
| `EsquemaBD` | Dejar la base en la última versión del esquema (paso 0) y decir si ya está al día | `SqliteEsquema` |
| `RepositorioReferencia` | Leer y reemplazar zonas, base por hora, secundarias y parámetros del Módulo 1 | `SqliteReferencia` |
| `RepositorioAlertas` | Leer alertas abiertas; guardar decisiones y sus avisos pendientes en **una** transacción (outbox) | `SqliteAlertas` |
| `BandejaSalida` | Leer avisos pendientes en orden; marcar un grupo como enviado; anotar un intento fallido | `SqliteBandejaSalida` |
| `FuenteParametrosModulo1` | Parámetros del Módulo 1 ya validados | `JsonModulo1` |
| `FuenteZonas` | Nombre, centroide y polígono (válido) de cada zona | `ExcelZonas` |
| `Notificador` | **Enviar** a la interfaz del equipo los avisos de una revisión como **un solo mensaje**; falla con una excepción si no pudo | `NotificadorLog` en el Módulo 2: no envía, solo escribe en el log el mensaje que se enviaría, con el formato del PDF y de `motor_decision.md` *(decidido por la persona)*. El Módulo 3 añade `NotificadorTelegram`, que sí envía |
| `Reloj` | Hora local actual / hora simulada | `RelojSistema`, `RelojRepeticion` |
| `Registro` | Registrar cada decisión para auditoría | `RegistroJsonl` (§7) |

`Notificador` recibe **avisos estructurados** (zona, tipo, nivel, mm, ratio, pago de/a, secundarias,
horizonte, minutos para actuar), no texto. El texto del caso lo arma `NotificadorLog`; el
Módulo 3 arma el suyo con el LLM. Así el motor no cambia cuando cambia la forma del mensaje.

### 6.4 Clima y polígonos (2a)

- **Punto de consulta por zona** *(propuesta, sin objeción)*: el centroide de `ZONE_INFO` si cae dentro
  del polígono de la zona; si no (Santiago, por el polígono cortado), un punto interior del polígono
  (`representative_point`). Se calcula en el paso 0 con point-in-polygon y se guarda en `zonas.lat/lon`.
  Así cada zona pide su pronóstico con un punto que el polígono confirma como suyo.
- **Asignación de la respuesta**: por la **posición** en la lista que devuelve Open-Meteo (el contrato
  de `spike/apis/contrato_open_meteo.md`). La celda que devuelve el API se pasa por point-in-polygon y,
  si cae en otra zona (le pasa a Independencia, que cae en Centro), se registra como advertencia en el
  log; **no** se reasigna, porque la zona quedaría sin pronóstico.
- **Polígonos cortados** *(decidido por la persona)*: Santiago y Carretera Nacional miden 32,767
  caracteres (límite de celda de Excel) y no cierran. Al cargar se quita el último par incompleto, se
  cierra el anillo con el primer punto y se exige `is_valid`. Las 14 zonas se tratan igual. Se
  documenta como limitación del dataset en el README del Módulo 2.
- **Lluvia por zona** *(propuesta, sin objeción)*: se usa el valor de cada zona, no el máximo de la
  ciudad (las pendientes del Módulo 1 son por zona). En repetición, el Excel da el mismo valor para
  todas, como en marzo.
- **Hora objetivo** *(decisión del diseño, siguiendo el contrato del spike)*: una revisión a las
  `t` mira la hora operativa `H` = la siguiente hora en punto. El ratio base es el de `H` y la lluvia
  es el valor de Open-Meteo con etiqueta `H` (el PDF dice que `PRECIPITATION_MM` tiene "el mismo
  formato que Open-Meteo").
- **Horizonte** *(propuesta pendiente de confirmar con la persona)*: `HORIZONTE_H` acepta de 1 a 3 y se
  cambia **solo en el `.env`**, sin tocar código. Con `n` se miran `H … H+n−1`; entre las horas con
  lluvia se usa la de mayor ratio proyectado (si ninguna trae lluvia, la zona viene seca). El mensaje
  dice "en la próxima hora" o "en las próximas n horas". Por defecto `n = 1`, como decide
  `motor_decision.md`. `HORAS_SECAS_PARA_CERRAR` se quita del `.env`: el cierre es siempre con el
  horizonte seco, así que no hace falta guardar un conteo de horas secas.
- Llamada: una sola para las 14 zonas, `timezone=America/Monterrey`, `forecast_hours` suficiente para
  el horizonte, `TIEMPO_ESPERA_S` y `REINTENTOS` del `.env`. Se valida `utc_offset_seconds = -21600`,
  unidad `mm`, 14 elementos y horas presentes; si algo no cuadra, la respuesta es inválida (§7).

### 6.5 Datos

- Las 6 tablas de `modelo-datos.html`, con estos cambios *(decisión del diseño)*:
  - `zonas` guarda `poligono_wkt` (para verificar la celda del API en cada revisión) y el `lat/lon`
    guardado es el punto de consulta (§6.4).
  - `mensajes` pasa a ser la **bandeja de salida (outbox)** *(decidido por la persona)*: se quita
    `texto` y quedan `id`, `alerta_id`, `revision_en` (agrupa los avisos de una misma revisión en una
    sola salida), `tipo`, `earnings_de_mxn`, `earnings_a_mxn`, `aviso_json` (el aviso estructurado
    completo, congelado al decidir: zona, nivel, mm, ratio, secundarias, horizonte, minutos),
    `creado_en`, `enviado_en` (nulo = pendiente), `intentos` y `ultimo_error`, con un índice sobre los
    pendientes. En el Módulo 2 "enviar" es escribir el mensaje en el log (`NotificadorLog`); el texto se arma al enviar y no se
    guarda.
  - Se actualiza `modelo-datos.archify.json` y su HTML.
- Reglas en la base: índice único parcial (una alerta `abierta` por zona), `CHECK` en `nivel`,
  `estado` y `tipo`, `parametros_modulo1` con una fila, consultas siempre parametrizadas.
- El paso 0 valida el JSON con `esquema_parametros_modulo2.json` del Módulo 1 (versión `2.x`) y rechaza
  todo si falta una zona, una hora o un parámetro.
- **Base de repetición aparte** *(decisión del diseño)*: `MODO=repeticion` y `repetir` usan
  `RUTA_BD_REPETICION` (nueva en `.env.example`, por defecto `modulo2_motor_alertas/datos/repeticion.db`), para que
  ensayar con marzo no mezcle alertas con las del modo vivo. `repetir` la recrea y hace el paso 0 sobre ella al empezar.

### 6.6 Paso 0 · Al arrancar (`PrepararBase`) *(decidido por la persona)*

Corre **una vez cada vez que se levanta el servicio** (`servir`) o que empieza `revisar` o `repetir`;
no en cada revisión. En este orden:

0a. **Migración** con `EsquemaBD`: crea el archivo si no existe y aplica, en orden y cada una en su
    transacción, las migraciones SQL versionadas que falten (`adaptadores/sqlite/migraciones/001_inicial.sql`
    crea las 6 tablas con sus `CHECK`, el índice único parcial y el índice de pendientes). La versión
    aplicada se guarda en `PRAGMA user_version`. Es idempotente: con la base al día no cambia nada ni
    borra alertas.
0b. **Referencia**: lee y valida el JSON del Módulo 1 y el Excel, repara los polígonos y reemplaza las 4
    tablas de referencia en una transacción, conservando los `id` de zona.
0c. **Pendientes**: `DespacharAvisos` emite los avisos que quedaron sin enviar en una corrida anterior
    (por ejemplo, si el proceso se cayó entre guardar y emitir).

Si 0a o 0b fallan, el proceso se detiene antes de revisar y dice qué falló (§7).

### 6.7 Orden de una revisión (`RevisarZonas` + `DespacharAvisos`)

1. Hora objetivo desde el `Reloj`.
2. Referencia y alertas abiertas desde los repositorios.
3. Pronóstico desde la `FuentePronostico`. Si no hay dato válido: se registra, no se decide nada y
   termina (código de salida ≠ 0 en `revisar`; `servir` sigue al siguiente ciclo).
4. `MotorDecision` decide.
5. **Guardar (outbox)**: en **una sola transacción** se aplican las decisiones a `alertas` y se
   insertan sus avisos en `mensajes` como pendientes (`enviado_en` nulo). Si la transacción falla, no
   queda nada guardado y **no se emite nada**.
6. **Despachar**: `DespacharAvisos` lee los pendientes en orden, los agrupa por `revision_en` y por
   cada grupo llama al `Notificador` por su contrato. Si envía bien, marca `enviado_en`; si falla, suma `intentos`, guarda
   `ultimo_error`, deja el grupo pendiente y se detiene (se reintenta en la siguiente revisión o al
   próximo arranque, sin volver a decidir).
7. Se registra cada zona (con o sin cambio) para auditoría.

**Garantía** *(decisión del diseño)*: nunca se emite un aviso que no quedó guardado, y un aviso guardado
no se pierde. Si el proceso se cae justo después de emitir y antes de marcar `enviado_en`, ese grupo se
emite otra vez al arrancar (entrega "al menos una vez"). Es una ventana de milisegundos; el `id` del
mensaje viaja en el aviso para que el Módulo 3 pueda descartar un duplicado en Telegram.

## 7. Errores, respaldo y auditoría

- **Open-Meteo no responde o responde mal** (timeout, 4xx/5xx, JSON inválido o que no pasa la
  validación de §6.4): `REINTENTOS` reintentos. Si siguen fallando, `ConRespaldo` usa el último
  pronóstico válido **de ese mismo proceso** si cubre la hora objetivo (en `servir`, la llamada anterior
  ya traía esa hora); si no lo hay (`revisar` suelto), la revisión no decide nada. Nunca se cierran
  alertas por falta de dato.
- **Configuración inválida** (`.env` con valores fuera de rango, `MODO` desconocido, rutas que salen del
  repositorio, `FECHA_REPETICION` fuera de marzo de 2024): se detiene antes de empezar con un mensaje que
  dice qué variable falla.
- **Paso 0 falla** (migración, JSON o WKT inválidos): el proceso se detiene antes de revisar, sin estado a medias.
- **La salida falla**: los avisos quedan pendientes en `mensajes` con `intentos` y `ultimo_error`; se reintentan en la siguiente revisión.
- **Auditoría**: `RegistroJsonl` escribe una línea JSON por zona y revisión en `RUTA_LOG` (nueva en
  `.env.example`, por defecto `modulo2_motor_alertas/datos/motor.log`, ignorada por git con `modulo2_motor_alertas/datos/`):
  hora de la revisión, hora objetivo, fuente (vivo, repetición, respaldo), mm, ratio, nivel, decisión y
  motivo. Además, `logging` a la consola con `NIVEL_LOG`. Las tablas `alertas` y `mensajes` guardan el
  estado, lo que se decidió avisar y cuándo se emitió.

## 8. Pruebas

Con `quality-rules`: cada tarea con TDD (`mattpocock-skills:tdd`) y revisión; al final E2E, casos
frontera y seguridad. Se suman a `pyproject.toml` (`testpaths`, `pythonpath`) junto a las del Módulo 1.

- **Dominio**: tabla de pagos de `motor_decision.md` (1.8→61 … 3.73→97), umbrales implícitos de la
  tabla de la sección 1, ejemplo del caso (1.9 → de 55 a 63), cada fila de la tabla de deduplicación.
- **Aplicación**: `RevisarZonas`, `DespacharAvisos` y `PrepararBase` con fuentes, repositorios y salida
  en memoria (sin red ni BD). Outbox: si guardar falla no se llama al `Notificador`; si el `Notificador` falla el
  grupo queda pendiente y se emite en la siguiente revisión sin duplicar decisiones.
- **Adaptadores**: SQLite real en archivo temporal (la migración crea las 6 tablas, el índice parcial
  rechaza una segunda alerta abierta, migrar dos veces no cambia nada); Open-Meteo contra un servidor HTTP local de prueba
  (respuesta buena, 400, 429, timeout, 13 elementos, unidad distinta); reparación de los dos polígonos
  reales; point-in-polygon de Independencia.
- **E2E (CLI con `subprocess`, sobre el Excel y el JSON reales)**, una por caso de uso:
  - Paso 0: `revisar` sin base → la crea con 14 zonas, 336 filas de base, 2 polígonos reparados;
    otra vez con una alerta abierta → la alerta sigue ahí y la versión no cambia.
  - Outbox: un aviso pendiente dejado en la base (simula una caída entre guardar y emitir) → se emite
    al arrancar y queda con `enviado_en`; con un `Notificador` que falla → el aviso queda pendiente y sale
    en la revisión siguiente.
  - `repetir` de todo marzo → **318 bloques = 140 + 6 + 71 + 101, 32 revisiones con salida**, y
    recomendaciones entre 61 y 97 MXN con mediana 74 (cifras de `motor_decision.md`).
  - `revisar` en repetición en una hora con lluvia → bloque con el formato del caso.
  - `revisar` en vivo contra el servidor local de prueba (`OPEN_METEO_URL` apuntando a él) → con
    lluvia alerta, sin lluvia "Sin cambios", con el servidor caído no cambia nada y sale con error.
  - `servir` dos ciclos con reloj acelerado y respaldo cuando el segundo ciclo falla.
  - Una prueba marcada `red` llama al Open-Meteo real (se excluye por defecto, como `e2e`).
- **Seguridad**: `pip-audit`; consultas parametrizadas (nombre de zona con comillas en el JSON);
  rutas del `.env` fuera del repositorio rechazadas; JSON o WKT malformado rechazado sin estado a
  medias; el log no contiene variables del `.env` que parezcan secretos (preparado para los tokens del
  Módulo 3).

## 9. Estructura

```
modulo2_motor_alertas/
├── alertas.py                 # entrada: servir | revisar | repetir
├── motor_alertas/
│   ├── dominio/               # tipos, proyección, decisión por zona, MotorReglasModulo1
│   ├── puertos.py             # contratos
│   ├── aplicacion/            # PrepararBase, RevisarZonas, DespacharAvisos
│   ├── adaptadores/           # open_meteo, repeticion_excel, respaldo, sqlite, json_modulo1,
│   │                          # excel_zonas (polígonos), notificador_log, reloj, registro, configuracion
│   └── composicion.py         # arma las piezas según el .env
├── tests/                     # dominio, aplicacion, adaptadores, e2e
├── docs/                      # motor_decision.md, modelo-datos (actualizado)
├── spike/                     # sin cambios
├── .env.example               # + RUTA_BD_REPETICION, RUTA_LOG
└── README.md                  # cómo correrlo, limitaciones (polígonos, lluvia sintética)
```

**Renombre** *(decidido por la persona)*: la carpeta `modulo2/` pasa a `modulo2_motor_alertas/`, como
sugiere el PDF y como el Módulo 1 (`modulo1_diagnostico/`). Es lo primero que se hace, antes de crear
código: se mueve con `git mv` lo que ya existe (docs, spike, `.env.example`) y se ajustan las rutas del
`.env.example`, la entrada `modulo2/datos/` del `.gitignore` y los enlaces de los documentos. En el mismo paso se
quita `HORAS_SECAS_PARA_CERRAR` del `.env.example` y de `motor_decision.md` (§6.4), y se suman
`RUTA_BD_REPETICION` y `RUTA_LOG`.

El README de la raíz suma una sección del Módulo 2 con los comandos.

## 10. Lo que queda para quien construye

- Nombres internos, reparto exacto en archivos y forma de los objetos de aviso, respetando §6.
- Cómo se mapean las claves del JSON del Módulo 1 a `parametros_modulo1` (las cifras deben dar las de
  `motor_decision.md`; si alguna no da, se detiene y se pregunta). Pista del revisor: el corte 1.8 sale
  de `categorias_ratio`, el tope de `niveles_pago[alto].hasta_mxn` y R1/R2 de
  `efecto_pago_repartidores_pct.agrupado`.
- La simulación de marzo de `motor_decision.md` se tomó como verdad. El revisor la reprodujo leyendo las
  reglas tal cual (lluvia de `RAW_DATA` en la hora H con la base de H, p80 sin redondear, tope 97,
  mitades hacia arriba): **318 = 140 + 6 + 71 + 101 en 32 de 720 revisiones, pagos de 61 a 97, mediana
  74**. Si el E2E da otros conteos, se investiga cuál está mal antes de ajustar nada.
- `FECHA_REPETICION` es la **hora objetivo** H, no la hora en que se corre la revisión.
- Rangos válidos de cada variable del `.env`. `FRECUENCIA_MIN` puede ser menor que 60: revisar dos
  veces la misma hora objetivo no repite avisos, porque la deduplicación ya lo impide.
