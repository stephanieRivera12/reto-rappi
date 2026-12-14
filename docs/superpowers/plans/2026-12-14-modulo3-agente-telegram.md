# Módulo 3 · Agente AI con notificaciones Telegram — plan de implementación

> **For agentic workers:** REQUIRED SUB-SKILL: Use superpowers:subagent-driven-development (recommended) or superpowers:executing-plans to implement this plan task-by-task. Steps use checkbox (`- [ ]`) syntax for tracking.
>
> **quality-rules ACTIVADA.** Cada implementador y revisor carga y cumple la skill `quality-rules` (no pregunta). Cada tarea se hace con `mattpocock-skills:tdd` y termina con la revisión de la sección 4 de `quality-rules`, casilla por casilla. **Excepción acordada:** no hay archivo `constantes.py`; las constantes con nombre van arriba del módulo que las usa (igual que el Módulo 2).
>
> Antes de cada commit se usa la skill `conventional-commits`. Al terminar cada tarea, el agente principal envía la notificación push "Se implementó la tarea: <nombre>" con un resumen de una línea.

**Goal:** Los avisos del Módulo 2 llegan a un chat de Telegram como mensajes de 10 segundos redactados por Gemini Flash, con verificación de números, reintentos, memoria y resumen diario.

**Architecture:** Paquete nuevo `modulo3_agente_telegram/agente_telegram` con puertos y adaptadores, igual que el Módulo 2. `NotificadorAgente` implementa el puerto `Notificador` del Módulo 2 y se inyecta en su servicio; el LLM (`RedactorMensaje`) y Telegram (`CanalMensajeria`) son puertos separados con su adaptador, y los dos comparten el envoltorio `ConReintentos`.

**Tech Stack:** Python ≥ 3.15, LangChain (`langchain-core`, `langchain-google-genai`) solo en el adaptador del LLM, `urllib` para Telegram, SQLite, pandas (lectura del Excel, ya instalado), pytest, uv.

**Spec:** `docs/superpowers/specs/2026-12-14-modulo3-agente-telegram-design.md` (diagramas en `modulo3_agente_telegram/docs/`).

## Global Constraints

- El LLM solo redacta. Todo número publicado sale del aviso del Módulo 2, de `EventosSimilares` o del impacto real; `verificar` lo garantiza antes de publicar.
- Alucinación: fila en `alucinaciones` (intento 1) + **un** reintento con `solicitud_corregida`; si repite, fila (intento 2) + plantilla. `REINTENTOS_POR_ALUCINACION = 1`.
- Backoff: espera del intento `n` (desde 0) = `min(BACKOFF_MAX_S, BACKOFF_BASE_S × 2^n)`; sin jitter. Transitorios: 429, 500, 502, 503, 504, tiempo agotado, error de red. 400/401/403 no se reintentan. Telegram 429: `max(retry_after, backoff)` sin pasar `BACKOFF_MAX_S`.
- Telegram: texto plano, sin `parse_mode`; máximo 4096 caracteres por mensaje.
- LangChain solo se importa en `adaptadores/llm_langchain.py` (y sus pruebas); dominio y aplicación no lo conocen. LangSmith apagado: ningún `LANGSMITH_*` en `.env.example` ni en el código.
- Gemini: la clave va como `SecretStr` al cliente de LangChain, nunca en una URL ni en un log. Telegram: el token va en la ruta; ninguna excepción, log ni fila de base contiene la URL, el token o la clave.
- Variables nuevas (archivo `modulo3_agente_telegram/.env`): `CANAL` (`telegram`|`consola`), `TELEGRAM_BOT_TOKEN`, `TELEGRAM_CHAT_ID`, `TELEGRAM_URL`, `GEMINI_API_KEY`, `GEMINI_MODELO`, `GEMINI_URL`, `TIEMPO_ESPERA_LLM_S` (0,60], `REINTENTOS_LLM` 0–5, `REINTENTOS_TELEGRAM` 0–5, `BACKOFF_BASE_S` (0,10], `BACKOFF_MAX_S` ≥ base y ≤ 60, `VENTANA_MEMORIA_MIN` 0–1440, `HORA_RESUMEN` 0–23. Inválida o ausente → una línea que nombra la variable, código 2, sin imprimir valores secretos.
- `TELEGRAM_BOT_TOKEN` y `GEMINI_API_KEY` solo son obligatorias si `CANAL=telegram` (el token) y siempre (la clave). URLs: https; http solo a `localhost`/`127.0.0.1` (misma regla del Módulo 2).
- Forma del mensaje (por bloque de zona, máx. 4 líneas): ver Tarea 3.
- Códigos de salida de `agente.py`: los del Módulo 2 (0, 1, 2, 3). `probar` devuelve 0 si Gemini y Telegram respondieron, 1 si alguno falló.
- Constantes con nombre arriba del módulo que las usa; tipos de dominio, no primitivos sueltos; dataclasses `frozen=True, slots=True`.

## Review Focus

1. **El LLM escribe la hora o el dinero con otro formato** ("$78", "78.00 MXN", "7:30 pm"): un formato distinto del pedido cuenta como alucinación y cae a reintento/plantilla, nunca publica un número alterado → pruebas en Tarea 4 (`$78` válido; `78.00` válido; `7:30 pm` inválido).
2. **Gemini devuelve 200 con `candidates` vacío o `finishReason: SAFETY`**: `RedaccionFallida` sin reintento, el mensaje sale con plantilla → prueba en Tarea 9.
3. **Telegram contesta 400 "chat not found"** (chat mal configurado): no se reintenta, el grupo queda pendiente y el error no incluye el token → prueba en Tarea 10.
4. **Grupo con 14 zonas (lluvia en toda la ciudad)**: el texto pasa de 4096 caracteres o el LLM corta la respuesta; se divide en varios mensajes por bloque sin perder zonas → pruebas en Tareas 3 y 10.
5. **`servir` corre cuando la hora ya pasó `HORA_RESUMEN` al arrancar, o el proceso se reinicia**: el resumen del día se envía una sola vez → prueba en Tarea 7.

---

## Estructura de archivos

```
modulo3_agente_telegram/
├── agente.py                          CLI (Tarea 12)
├── .env.example · README.md           (Tarea 12)
├── prompts/ reglas.md · alerta.md · resumen.md   (Tarea 6)
├── agente_telegram/
│   ├── puertos.py                     (Tarea 6)
│   ├── composicion.py                 (Tarea 12)
│   ├── dominio/
│   │   ├── tipos.py                   (Tarea 2)
│   │   ├── reintentos.py              espera_backoff (Tarea 2)
│   │   ├── plantilla.py               plantilla de alertas y resumen (Tarea 3)
│   │   ├── cifras.py                  cifras_esperadas (Tarea 3)
│   │   ├── verificacion.py            verificar, solicitud_corregida (Tarea 4)
│   │   ├── memoria.py                 filtrar_por_memoria (Tarea 5)
│   │   ├── similares.py               eventos similares desde el histórico (Tarea 5)
│   │   └── impacto.py                 impacto_del_dia (Tarea 5)
│   ├── aplicacion/
│   │   ├── notificador_agente.py      (Tarea 6)
│   │   ├── resumir_dia.py             (Tarea 7)
│   │   └── preparar_agente.py         (Tarea 7)
│   └── adaptadores/
│       ├── sqlite/ alucinaciones.py · memoria.py · similares.py · alertas_del_dia.py   (Tarea 8)
│       ├── bitacora_jsonl.py          (Tarea 8)
│       ├── reintentos.py              ConReintentos (Tarea 9)
│       ├── llm_langchain.py           RedactorLangChain (Tarea 9)
│       ├── telegram.py · consola.py   (Tarea 10)
│       ├── historico_excel.py · impacto_excel.py · impacto_open_meteo.py   (Tarea 11)
│       └── configuracion.py           (Tarea 12)
└── tests/  dominio/ · aplicacion/ (dobles.py) · adaptadores/ (servidor_http.py) · e2e/
```

Cambios en el Módulo 2 solo en la Tarea 1.

---

### Task 1: Puntos de extensión del Módulo 2 y migración 004

Spec §6.10, §11 (cambios mínimos en el Módulo 2). Capa: composición, CLI, adaptador SQLite y Open-Meteo del Módulo 2.

**Files:**
- Modify: `modulo2_motor_alertas/motor_alertas/composicion.py` (`construir_servicio`, `Servicio`)
- Modify: `modulo2_motor_alertas/alertas.py` (comandos públicos con `construir`)
- Modify: `modulo2_motor_alertas/motor_alertas/adaptadores/open_meteo.py` (renombrar `_leer_json` → `leer_json`, `_horario_valido` → `horario_valido`)
- Create: `modulo2_motor_alertas/motor_alertas/adaptadores/sqlite/migraciones/004_agente.sql`
- Modify: `modulo2_motor_alertas/.env.example` (quitar el bloque comentado "Módulo 3")
- Test: `modulo2_motor_alertas/tests/test_composicion.py`, `tests/test_alertas.py`, `tests/adaptadores/test_sqlite.py`

**Interfaces:**
- Produces:
  - `construir_servicio(config: Configuracion, reloj: Reloj | None = None, notificador: Notificador | None = None) -> Servicio` (sin `notificador` → `NotificadorLog` como hoy).
  - `Servicio.al_terminar_ciclo: Callable[[], None]` (campo con valor por defecto que no hace nada); `ciclo()` lo llama después de `despachar.ejecutar()`.
  - `ConstruirServicio = Callable[[Configuracion, Reloj | None], Servicio]` en `alertas.py`.
  - `alertas.servir(config, ciclos, construir) -> int`, `alertas.revisar(config, construir) -> int`, `alertas.repetir(config, desde, hasta, construir) -> int`, `alertas.informar_preparacion(resumen) -> None`; `main(argumentos=None, construir=construir_servicio)`.
  - Tablas de la migración 004 (abajo).

- [ ] **Step 1: Write the failing tests**
  - `test_construir_servicio_usa_el_notificador_recibido`: un notificador falso recibe el grupo tras `servicio.ciclo()` en repetición `2024-03-12T19`.
  - `test_ciclo_llama_al_terminar_ciclo_despues_de_despachar`: con `dataclasses.replace(servicio, al_terminar_ciclo=espia)`, el espía se llama una vez por ciclo y después del notificador.
  - `test_main_acepta_otra_construccion`: `main(["revisar"], construir=fabrica_espia)` usa la fábrica.
  - `test_migracion_004_crea_tablas_del_agente`: `SqliteEsquema(ruta).migrar() == 4` y existen `alucinaciones`, `envios_canal`, `eventos_similares` con las columnas de abajo; una base en `user_version` 3 con datos migra sin perderlos.

- [ ] **Step 2: Run them to verify they fail**

Run: `uv run pytest modulo2_motor_alertas/tests -k "notificador_recibido or al_terminar or otra_construccion or 004" -v`
Expected: FAIL (parámetro, campo y tablas no existen)

- [ ] **Step 3: Implement**

`004_agente.sql` (copia exacta):

```sql
CREATE TABLE IF NOT EXISTS alucinaciones (
    id INTEGER PRIMARY KEY,
    revision_en TEXT NOT NULL,
    zonas_json TEXT NOT NULL,
    modelo TEXT NOT NULL,
    intento INTEGER NOT NULL CHECK (intento IN (1, 2)),
    texto_llm TEXT NOT NULL,
    faltantes_json TEXT NOT NULL,
    inventadas_json TEXT NOT NULL,
    creada_en TEXT NOT NULL
);

CREATE TABLE IF NOT EXISTS envios_canal (
    id INTEGER PRIMARY KEY,
    tipo TEXT NOT NULL CHECK (tipo IN ('abre', 'escala', 'sube', 'cierra', 'resumen')),
    zona TEXT,
    nivel TEXT,
    pago_a_mxn REAL,
    fecha_resumen TEXT,
    origen_texto TEXT NOT NULL,
    id_mensaje_canal TEXT,
    publicado_en TEXT NOT NULL,
    CHECK ((tipo = 'resumen') = (fecha_resumen IS NOT NULL))
);
CREATE INDEX IF NOT EXISTS envios_por_zona ON envios_canal(zona, publicado_en);
CREATE UNIQUE INDEX IF NOT EXISTS un_resumen_por_dia ON envios_canal(fecha_resumen) WHERE tipo = 'resumen';

CREATE TABLE IF NOT EXISTS eventos_similares (
    zona TEXT NOT NULL,
    es_pico INTEGER NOT NULL CHECK (es_pico IN (0, 1)),
    banda TEXT NOT NULL CHECK (banda IN ('ligera', 'moderada', 'fuerte')),
    horas_parecidas INTEGER NOT NULL,
    horas_saturadas INTEGER NOT NULL,
    ratio_mediano REAL NOT NULL,
    PRIMARY KEY (zona, es_pico, banda)
);
```

Los comandos de `alertas.py` pasan a recibir `construir`; `_ejecutar` y `main` lo propagan. Comportamiento del Módulo 2 sin cambios.

- [ ] **Step 4: Run the whole Módulo 2 suite**

Run: `uv run pytest modulo2_motor_alertas/tests -v` y `uv run pytest modulo2_motor_alertas/tests -m e2e`
Expected: PASS (todas, incluidas las existentes)

- [ ] **Step 5: Review (quality-rules §4) and commit**

---

### Task 2: Paquete del Módulo 3, tipos del dominio y backoff

Spec §6.2, §6.11. Capa: dominio.

**Files:**
- Create: `modulo3_agente_telegram/agente_telegram/__init__.py`, `dominio/__init__.py`, `dominio/tipos.py`, `dominio/reintentos.py`
- Modify: `pyproject.toml` (`pythonpath` y `testpaths` añaden `modulo3_agente_telegram` y `modulo3_agente_telegram/tests`; dependencias `langchain-core>=1.9.4` y `langchain-google-genai>=4.6.0` con `uv add`; `uv sync` debe instalar todo en Python 3.15 — si un paquete no tiene rueda para 3.15, detente y avisa)
- Test: `modulo3_agente_telegram/tests/dominio/test_tipos.py`, `test_reintentos.py`

**Interfaces:**
- Consumes (Módulo 2): `Aviso`, `GrupoAvisos`, `NivelRiesgo`, `TipoAviso`, `NombreZona`, `Mxn`, `MmPorHora`, `Ratio`.
- Produces (`dominio/tipos.py`):
  - NewTypes: `TextoMensaje(str)`, `NombreModelo(str)`, `IdMensajeCanal(str)`, `Segundos(float)`.
  - `class OrigenTexto(StrEnum)`: `LLM="llm"`, `LLM_CORREGIDO="llm_corregido"`, `PLANTILLA_ALUCINACION="plantilla_alucinacion"`, `PLANTILLA_FALLO_LLM="plantilla_fallo_llm"`.
  - `class BandaLluvia(StrEnum)`: `LIGERA="ligera"`, `MODERADA="moderada"`, `FUERTE="fuerte"`.
  - `Cifra(etiqueta: str, texto: str, obligatoria: bool)`.
  - `EventosSimilares(horas_parecidas: int, horas_saturadas: int, ratio_mediano: Ratio)`.
  - `ContextoGrupo(eventos: Mapping[NombreZona, EventosSimilares | None])`.
  - `class TipoSolicitud(StrEnum)`: `ALERTA="alerta"`, `RESUMEN="resumen"` (elige el prompt).
  - `Correccion(faltan: tuple[str, ...], sobran: tuple[str, ...])`.
  - `SolicitudRedaccion(tipo: TipoSolicitud, datos: Mapping[str, object], cifras: tuple[Cifra, ...], correccion: Correccion | None = None)`. `datos` es el JSON del spec §6.12 sin `correccion`; el adaptador añade `correccion` al serializar.
  - `Redaccion(texto: TextoMensaje, modelo: NombreModelo, tokens_entrada: int, tokens_salida: int)`.
  - `ResultadoVerificacion(faltantes: tuple[Cifra, ...], inventadas: tuple[str, ...])` con propiedad `valido`.
  - `Alucinacion(revision_en: datetime, zonas: tuple[NombreZona, ...], modelo: NombreModelo, intento: int, texto_llm: TextoMensaje, verificacion: ResultadoVerificacion, creada_en: datetime)`.
  - `EnvioCanal(tipo: TipoEnvio, zona: NombreZona | None, nivel: NivelRiesgo | None, pago_a: Mxn | None, fecha_resumen: date | None, origen: OrigenTexto, id_mensaje: IdMensajeCanal | None, publicado_en: datetime)`; `TipoEnvio(StrEnum)` = valores de `TipoAviso` + `RESUMEN="resumen"`.
  - `AlertaDelDia(zona, hora: datetime, nivel, mm: MmPorHora, ratio: Ratio)`; `RealDeHora(mm: MmPorHora, ratio: Ratio | None)`; `ImpactoAlerta(alerta: AlertaDelDia, real: RealDeHora | None, saturo: bool | None, falso_positivo: bool | None)`; `ImpactoDia(fecha: date, impactos: tuple[ImpactoAlerta, ...], con_ratio_real: bool)`.
  - `PoliticaReintentos(reintentos: int, base: Segundos, maximo: Segundos)`.
  - `EventoAgente(evento: str, momento: datetime, detalle: Mapping[str, object])`.
- Produces (`dominio/reintentos.py`): `espera_backoff(intento: int, politica: PoliticaReintentos) -> Segundos`.

- [ ] **Step 1: Write the failing tests**
  - `test_espera_backoff_crece_al_doble`: base 1, máx 16 → intentos 0..5 dan `1, 2, 4, 8, 16, 16`.
  - `test_espera_backoff_respeta_el_maximo_con_base_grande`: base 10, máx 15 → `10, 15`.
  - `test_resultado_verificacion_valido_sin_faltantes_ni_inventadas`.

- [ ] **Step 2: Run to verify they fail** — `uv run pytest modulo3_agente_telegram/tests/dominio -v` → FAIL (módulo no existe)
- [ ] **Step 3: Implement the types and `espera_backoff`**
- [ ] **Step 4: Run to verify they pass** → PASS
- [ ] **Step 5: Review and commit**

---

### Task 3: Plantilla de 10 segundos y cifras esperadas

Spec §6.4 (forma del mensaje), §6.6, §6.9. Capa: dominio.

**Files:**
- Create: `agente_telegram/dominio/intensidad.py`, `agente_telegram/dominio/plantilla.py`, `agente_telegram/dominio/cifras.py`
- Test: `tests/dominio/test_plantilla.py`, `tests/dominio/test_cifras.py`

**Interfaces:**
- Consumes: tipos de la Tarea 2.
- Produces:
  - `hora_limite(revision_en: datetime, aviso: Aviso) -> datetime` = `revision_en + minutos_para_actuar`.
  - `banda_de(mm: MmPorHora) -> BandaLluvia | None` en `dominio/intensidad.py`: `LIMITE_LIGERA_MODERADA = 2.5`, `LIMITE_MODERADA_FUERTE = 7.6` mm/h (clasificación de intensidad de lluvia de la OMM; se cita en el README); `mm <= 0` → `None`.
  - `plantilla(grupo: GrupoAvisos, contexto: ContextoGrupo) -> TextoMensaje`.
  - `plantilla_resumen(impacto: ImpactoDia) -> TextoMensaje`.
  - `cifras_esperadas(grupo: GrupoAvisos, contexto: ContextoGrupo) -> tuple[Cifra, ...]`.
  - `cifras_resumen(impacto: ImpactoDia) -> tuple[Cifra, ...]`.
  - `datos_alerta(grupo: GrupoAvisos, contexto: ContextoGrupo) -> Mapping[str, object]` (incluye `intensidad_lluvia` por bloque, salvo en `cierra`) y `datos_resumen(impacto: ImpactoDia, modo: Modo) -> Mapping[str, object]`: los JSON del spec §6.12 (campos, nombres y valores como texto formateado), con los mismos formateadores que la plantilla. `accion`: CIERRA → `volver`; nivel sin subida de pago → `mantener`; CRITICO → `subir_tope`; resto → `subir`.
  - Formatos (constantes, una sola definición que comparten plantilla y cifras — DRY): MXN `{:.0f}`, mm y ratio `{:.1f}`, hora `%H:%M`, fecha `%d/%m`.

Forma exacta (copia fija del spec):

```
🔴 ALTO · Santiago · lluvia moderada
Sube earnings de 55 a 78 MXN antes de las 19:30
Lluvia 7.2 mm/h en 2 h · ratio ~1.9 (se saturó en 6 de 8 horas parecidas de marzo)
Vigila: Carretera Nacional, Santa Catarina
```

- Intensidad (línea 1, después de la zona): `lluvia ligera` | `lluvia moderada` | `lluvia fuerte`, con `banda_de` (definida aquí; la Tarea 5 la reutiliza).
- Icono: BAJO `⚪`, MEDIO `🟡`, ALTO `🔴`, CRITICO `🚨`; etiqueta CRITICO = `CRÍTICO`.
- ESCALA: línea 1 `🔴 ALTO (antes MEDIO) · Santiago`.
- Nivel sin subida de pago (BAJO/MEDIO): línea 2 `Mantén earnings en 55 MXN y vigila hasta las 19:30`.
- CRITICO: línea 2 `Sube earnings de 55 a 97 MXN (tope) antes de las 19:30`.
- Sin `EventosSimilares` (o con menos de `MIN_HORAS_SIMILARES`): la línea 3 termina en `ratio ~1.9` sin paréntesis. Horizonte 1 → `en 1 h`.
- Sin secundarias: la línea 4 no aparece.
- CIERRA: un renglón `✅ Termina · Santiago — vuelve earnings de 78 a 55 MXN`.
- Bloques separados por una línea en blanco.
- Resumen: `📊 Resumen 12/03 · 3 alertas`, un renglón por alerta `Santiago 19:00 · ratio 1.9 → real 2.1 · lluvia 7.2 → 6.8 mm/h` (sin ratio real en vivo: `Santiago 19:00 · lluvia 7.2 → 0.0 mm/h · falso positivo`), y al final `Saturaron 2 de 3 · falsos positivos 0` (en vivo solo `Falsos positivos 1 de 3 · sin pedidos reales en vivo`). Sin alertas: `📊 Resumen 12/03 · sin alertas`.

Cifras obligatorias por bloque: zona, etiqueta de nivel, pago de, pago a (si sube o cierra), hora límite (si no cierra), cada secundaria. Opcionales (permitidas, no exigidas): mm, ratio, horizonte, horas_saturadas, horas_parecidas.

- [ ] **Step 1: Write the failing tests**
  - `test_banda_de_limites` (`0` → None, `2.4` → LIGERA, `2.5` → MODERADA, `7.6` → FUERTE).
  - `test_plantilla_alto_igual_al_ejemplo_del_spec` (texto completo igual al bloque de arriba).
  - `test_plantilla_escala_dice_el_nivel_anterior`, `test_plantilla_critico_dice_tope`, `test_plantilla_medio_mantiene_y_vigila`, `test_plantilla_cierra_en_un_renglon`, `test_plantilla_sin_eventos_omite_el_parentesis`, `test_plantilla_sin_secundarias_omite_vigila`.
  - `test_plantilla_catorce_zonas_tiene_catorce_bloques`.
  - `test_cifras_alto_obligatorias`: `{"Santiago", "ALTO", "moderada", "55", "78", "19:30", "Carretera Nacional", "Santa Catarina"}` y opcionales `{"7.2", "1.9", "2", "6", "8"}`.
  - `test_cifras_cierra_no_exige_hora_ni_secundarias`.
  - `test_datos_alerta_igual_al_json_del_spec` (el ejemplo de §6.12 completo, incluido el bloque `cierra`), `test_datos_alerta_historico_null_sin_eventos`, `test_datos_alerta_no_incluye_corte_ni_ids` (ninguna clave fuera de la lista del spec), `test_datos_resumen_vivo_pone_null_en_ratio_real`.
  - `test_plantilla_resumen_repeticion`, `test_plantilla_resumen_vivo_marca_falso_positivo`, `test_plantilla_resumen_sin_alertas`.

- [ ] **Step 2: Run → FAIL**
- [ ] **Step 3: Implement** — líneas por bloque como tuplas declarativas; `plantilla` y `cifras_esperadas` usan las mismas funciones de formato.
- [ ] **Step 4: Run → PASS**
- [ ] **Step 5: Review and commit**

---

### Task 4: Verificación antialucinación y solicitud corregida

Spec §6.6. Capa: dominio.

**Files:**
- Create: `agente_telegram/dominio/verificacion.py`
- Test: `tests/dominio/test_verificacion.py`

**Interfaces:**
- Produces:
  - `verificar(texto: TextoMensaje, cifras: tuple[Cifra, ...]) -> ResultadoVerificacion`.
  - `solicitud_corregida(solicitud: SolicitudRedaccion, resultado: ResultadoVerificacion) -> SolicitudRedaccion` (misma solicitud con `correccion = Correccion(faltan=("pago_a: 78", …), sobran=("45", …))`).

Algoritmo:
1. Normaliza el texto: quita `$`, convierte `CRITICO` → `CRÍTICO`, colapsa espacios.
2. Faltantes: cifras obligatorias cuyo `texto` no aparece en el texto normalizado (para números, coincidencia como número completo: `78` no cuenta dentro de `178`).
3. Números del texto: tokens que cumplen `\d{1,2}:\d{2}|\d+(?:\.\d+)?`, en ese orden de prioridad. Un número `N.0…0` se compara también como `N` (así `78.00` vale por `78`).
4. Inventadas: tokens que no están en el conjunto de textos de todas las cifras (obligatorias y opcionales).

- [ ] **Step 1: Write the failing tests**
  - `test_texto_de_la_plantilla_es_valido` (la plantilla de la Tarea 3 pasa su propia verificación, para cualquier grupo de los fixtures).
  - `test_falta_el_pago_destino`, `test_pago_cambiado_es_faltante_e_inventado` (`80` en lugar de `78`).
  - `test_numero_extra_es_inventado` (`"…en 45 min"`).
  - `test_signo_pesos_es_valido` (`$78`), `test_decimales_cero_son_validos` (`78.00`).
  - `test_hora_en_otro_formato_es_invalida` (`7:30 pm` en lugar de `19:30`).
  - `test_numero_dentro_de_otro_no_cuenta` (`178` no satisface `78`).
  - `test_critico_sin_acento_es_valido`.
  - `test_intensidad_equivocada_es_faltante` (dato `moderada`, el texto dice "tormenta fuerte" → falta `moderada`).
  - `test_redaccion_libre_con_cifras_correctas_es_valida` ("🔴 ALTO en Santiago por lluvia moderada / Sube earnings de 55 a 78 MXN antes de las 19:30 / …" con otro orden de palabras).
  - `test_solicitud_corregida_lista_faltantes_e_inventadas`.
- [ ] **Step 2: Run → FAIL**
- [ ] **Step 3: Implement**
- [ ] **Step 4: Run → PASS**
- [ ] **Step 5: Review and commit**

---

### Task 5: Memoria, eventos similares e impacto del día

Spec §6.5, §6.8, §6.9. Capa: dominio.

**Files:**
- Create: `agente_telegram/dominio/memoria.py`, `similares.py`, `impacto.py`
- Test: `tests/dominio/test_memoria.py`, `test_similares.py`, `test_impacto.py`

**Interfaces:**
- Produces:
  - `filtrar_por_memoria(grupo: GrupoAvisos, previos: tuple[EnvioCanal, ...]) -> GrupoAvisos`: quita un aviso no-CIERRA si en `previos` hay un envío de la misma zona con el mismo `nivel` y el mismo `pago_a`. `previos` ya viene acotado a la ventana por el puerto. CIERRA nunca se quita.
  - (usa `banda_de` de la Tarea 3).
  - `FilaHistorica(zona, fecha: date, hora: int, mm: MmPorHora, ordenes: int, repartidores: int)`.
  - `ClaveSimilar(zona, es_pico: bool, banda: BandaLluvia)`.
  - `calcular_similares(filas: Iterable[FilaHistorica], horas_pico: Mapping[NombreZona, frozenset[int]], corte: Ratio) -> Mapping[ClaveSimilar, EventosSimilares]` (ratio real = órdenes / repartidores; filas con 0 repartidores se descartan; saturada = ratio ≥ corte; mediana con `statistics.median`).
  - `MIN_HORAS_SIMILARES = 3` (constante en `similares.py`; debajo de eso el contexto es `None`).
  - `impacto_del_dia(fecha: date, alertas: tuple[AlertaDelDia, ...], reales: Mapping[tuple[NombreZona, datetime], RealDeHora], corte: Ratio) -> ImpactoDia`: `saturo = ratio_real ≥ corte` (None si no hay ratio real); `falso_positivo = mm_real == 0`; `con_ratio_real` si alguna real trae ratio.

- [ ] **Step 1: Write the failing tests**
  - `test_memoria_silencia_mismo_nivel_y_pago`, `test_memoria_deja_pasar_pago_distinto`, `test_memoria_nunca_silencia_cierre`, `test_memoria_sin_previos_no_cambia_el_grupo`, `test_memoria_puede_dejar_el_grupo_vacio`.
  - `test_calcular_similares_cuenta_y_mediana` (filas a mano con resultado conocido), `test_calcular_similares_descarta_cero_repartidores`.
  - `test_impacto_repeticion_saturo_y_no_saturo`, `test_impacto_vivo_falso_positivo_sin_ratio`, `test_impacto_sin_alertas`.
- [ ] **Step 2: Run → FAIL**
- [ ] **Step 3: Implement**
- [ ] **Step 4: Run → PASS**
- [ ] **Step 5: Review and commit**

---

### Task 6: Puertos, prompt y `NotificadorAgente`

Spec §6.3, §6.4, §6.6 (reintento por alucinación). Capa: puertos y aplicación.

**Files:**
- Create: `agente_telegram/puertos.py`, `agente_telegram/aplicacion/notificador_agente.py`, `modulo3_agente_telegram/prompts/reglas.md`, `prompts/alerta.md`, `prompts/resumen.md`
- Test: `tests/aplicacion/dobles.py`, `tests/aplicacion/test_notificador_agente.py`

**Interfaces:**
- Produces (`puertos.py`, `typing.Protocol` + excepciones):
  - `RedaccionFallida(Exception)`, `PublicacionFallida(Exception)`.
  - `RedactorMensaje.redactar(solicitud: SolicitudRedaccion) -> Redaccion`.
  - `CanalMensajeria.publicar(texto: TextoMensaje) -> IdMensajeCanal`.
  - `RepositorioAlucinaciones.guardar(alucinacion: Alucinacion) -> None`.
  - `MemoriaEnvios.recientes(desde: datetime) -> tuple[EnvioCanal, ...]`, `.anotar(envios: tuple[EnvioCanal, ...]) -> None`, `.resumen_enviado(fecha: date) -> bool`.
  - `FuenteEventosSimilares.similares(zona: NombreZona, hora: datetime, mm: MmPorHora) -> EventosSimilares | None`.
  - `FuenteAlertasDelDia.del_dia(fecha: date) -> tuple[AlertaDelDia, ...]`.
  - `FuenteImpactoReal.reales(fecha: date, zonas: tuple[NombreZona, ...]) -> Mapping[tuple[NombreZona, datetime], RealDeHora]`.
  - `BitacoraAgente.anotar(evento: EventoAgente) -> None`.
- Produces (`notificador_agente.py`):
  - `DependenciasAgente(redactor, canal, alucinaciones, memoria, similares, bitacora, reloj, ventana: timedelta)`.
  - `class NotificadorAgente` con `enviar(grupo: GrupoAvisos) -> None` (implementa `Notificador` del Módulo 2) y `redactar_verificado(solicitud, plantilla_texto, revision_en, zonas) -> tuple[TextoMensaje, OrigenTexto]` (público: lo reutiliza `ResumirDia`).
  - `REINTENTOS_POR_ALUCINACION = 1`.
  - Eventos de bitácora: `silenciado`, `fallo_llm`, `alucinacion`, `enviado` (detalle: `zonas`, `origen_texto`, `modelo`, `tokens_entrada`, `tokens_salida`, `id_mensaje_canal`).

Orden de `enviar` (spec §6.4): memoria (`memoria.recientes(ahora - ventana)` + `filtrar_por_memoria`; vacío → `silenciado` y retorna) → contexto (`similares` por zona) → solicitud (`datos_json` con el grupo filtrado y el contexto; `cifras_esperadas`) → `redactar_verificado` → `canal.publicar` (`PublicacionFallida` → `NotificacionFallida` del Módulo 2) → `memoria.anotar` (un `EnvioCanal` por bloque) → `enviado`.

Prompts (copia base; se itera en la Tarea 13 con `repetir`). **Sin llaves `{` `}`**: LangChain las tomaría como variables de plantilla.

`prompts/reglas.md`:

```
Eres el redactor de alertas para un Operations Manager de Rappi en Monterrey que lee en el celular,
en plena operación. Tiene 10 segundos para entender qué hacer.

Reglas:
1. Usa SOLO los datos del JSON. Copia cada número exactamente como viene (ya está formateado).
2. No escribas ningún número que no esté en el JSON: ni minutos, ni porcentajes, ni rangos, ni sumas.
3. Sin saludos, sin despedidas, sin Markdown. Español de México, en imperativo.
4. Si el JSON trae "correccion", tu respuesta anterior tenía errores: incluye exactamente lo de
   "faltan" y elimina lo de "sobran".
```

`prompts/alerta.md`:

```
Tu tarea: convertir cada bloque del JSON en un aviso que el Operations Manager entienda y ejecute
en 10 segundos.

Cada bloque dice, en este orden de importancia:
1. Qué pasa y dónde: el nivel de riesgo, la zona y la causa, nombrando la intensidad de
   "intensidad_lluvia" (ligera, moderada o fuerte).
2. Qué hacer y para cuándo: la acción con los pagos exactos y la hora límite.
3. Por qué: la lluvia en mm/h, las horas de anticipación y el ratio. Si "historico" no es null,
   lo que pasó en horas parecidas de marzo.
4. Qué vigilar: las zonas secundarias, si hay.

Cómo escribirlo:
- Máximo 4 líneas cortas por bloque, una idea por línea; bloques separados por una línea en blanco.
- La primera línea se entiende sola: nivel, zona y causa. La acción va en la segunda.
- Empieza cada bloque con el icono del nivel: BAJO ⚪, MEDIO 🟡, ALTO 🔴, CRITICO 🚨 (escribe CRÍTICO).
  No uses otros iconos, salvo ✅ al terminar una alerta.
- Redacta con naturalidad y varía las frases entre bloques; no repitas la misma estructura.
  Di "tormenta" solo si la intensidad es "fuerte".
- "accion" decide qué pides: subir → subir earnings de pago_de a pago_a; subir_tope → subir hasta
  el tope, pago_a; mantener → mantener el pago y vigilar; volver → la alerta terminó, regresar el pago.
- Si "aviso" es "escala", deja claro que el riesgo subió desde "nivel_anterior".
- Un bloque con accion "volver" ocupa una sola línea.

Ejemplos de tono, no los copies palabra por palabra:

🔴 ALTO en Santiago por lluvia moderada
Sube earnings de 55 a 78 MXN antes de las 19:30
7.2 mm/h en las próximas 2 h, ratio ~1.9: en 6 de 8 horas así en marzo se saturó
Ojo con Carretera Nacional y Santa Catarina

🟡 Llovizna ligera en camino a Cumbres, riesgo MEDIO
Mantén earnings en 55 MXN y vigila hasta las 18:30
1.2 mm/h en 1 h, ratio ~1.6

✅ Terminó la alerta en Centro: regresa earnings de 78 a 55 MXN
```

`prompts/resumen.md`:

```
Tu tarea: resumir el día en un mensaje que se lea en 10 segundos: cuántas alertas hubo, si
acertaron y qué zonas destacan.

- Primera línea: 📊, la fecha y cuántas alertas hubo.
- Una línea por alerta: zona, hora, ratio proyectado contra el real (si "ratio_real" no es null)
  y lluvia pronosticada contra la real. Señala las que fueron falso positivo.
- Cierra con una línea de balance: cuántas saturaron y cuántos falsos positivos. Si "modo" es
  "vivo", aclara que en vivo no hay pedidos reales y solo se compara la lluvia.
- Sin alertas: una sola línea con la fecha que lo diga.
- Redacta con naturalidad; no uses otros iconos.

Ejemplo de tono, no lo copies palabra por palabra:

📊 12/03 · 2 alertas de lluvia
Santiago 19:00: esperábamos ratio 1.9 y llegó a 2.1 (lluvia 7.2 → 6.8 mm/h)
Cumbres 20:00: ratio 1.6 contra 1.4 real (lluvia 1.2 → 0.9 mm/h)
Balance: 1 de 2 saturó, sin falsos positivos
```

- [ ] **Step 1: Write the failing tests** (dobles en `dobles.py`: `RedactorGuionado(respuestas)` que devuelve `Redaccion` o lanza en orden, `CanalEspia`, `CanalQueFalla`, `MemoriaEnLista`, `AlucinacionesEnLista`, `BitacoraEnLista`, `SimilaresFijos`)
  - `test_llm_valido_publica_el_texto_del_llm` (origen `llm`, una publicación, sin alucinaciones).
  - `test_alucina_y_corrige_publica_llm_corregido` (1 fila intento 1; la segunda solicitud trae `correccion`).
  - `test_alucina_dos_veces_publica_plantilla` (2 filas, intentos 1 y 2; texto = `plantilla`).
  - `test_alucina_y_el_reintento_falla_publica_plantilla` (1 fila + evento `fallo_llm`).
  - `test_llm_falla_publica_plantilla_sin_alucinacion`.
  - `test_canal_falla_lanza_notificacion_fallida_y_no_anota_memoria`.
  - `test_todo_silenciado_no_publica_y_registra_silenciado`.
  - `test_anota_un_envio_por_bloque_publicado`.
  - `test_alerta_pide_tipo_alerta_y_resumen_pide_tipo_resumen` (el redactor recibe el `TipoSolicitud` correcto).
- [ ] **Step 2: Run → FAIL**
- [ ] **Step 3: Implement**
- [ ] **Step 4: Run → PASS**
- [ ] **Step 5: Review and commit**

---

### Task 7: `ResumirDia` y `PrepararAgente`

Spec §6.5 (precálculo en el paso 0), §6.9. Capa: aplicación.

**Files:**
- Create: `agente_telegram/aplicacion/resumir_dia.py`, `agente_telegram/aplicacion/preparar_agente.py`
- Modify: `agente_telegram/puertos.py` (añade `FuenteHistorico.filas() -> tuple[FilaHistorica, ...]` y `RepositorioSimilares.reemplazar(similares: Mapping[ClaveSimilar, EventosSimilares]) -> None`)
- Test: `tests/aplicacion/test_resumir_dia.py`, `test_preparar_agente.py`

**Interfaces:**
- Consumes: `NotificadorAgente.redactar_verificado`, `impacto_del_dia`, `plantilla_resumen`, `cifras_resumen`, `RepositorioReferencia` del Módulo 2 (horas pico y corte).
- Produces:
  - `ResumirDia.enviar(fecha: date) -> None`: alertas del día → reales → `ImpactoDia` → redactar verificado → publicar → `memoria.anotar(EnvioCanal tipo resumen)` → evento `resumen_enviado`. Si `resumen_enviado(fecha)` ya es verdadero, no hace nada.
  - `ResumirDia.si_toca() -> None`: si `reloj.ahora().hour >= hora_resumen` y no se envió el de hoy, llama `enviar(hoy)`. Se usa como `Servicio.al_terminar_ciclo`.
  - `PrepararAgente.ejecutar() -> int` (claves guardadas): `historico.filas()` + referencia → `calcular_similares` → `similares.reemplazar`.

- [ ] **Step 1: Write the failing tests**
  - `test_si_toca_antes_de_la_hora_no_envia`, `test_si_toca_despues_de_la_hora_envia_una_vez` (dos llamadas → una publicación).
  - `test_resumen_ya_enviado_no_se_repite` (memoria con el resumen de hoy, p. ej. tras reiniciar el proceso).
  - `test_resumen_sin_alertas_envia_sin_alertas`.
  - `test_resumen_que_falla_al_publicar_no_queda_anotado` (se reintenta en el siguiente ciclo).
  - `test_preparar_agente_guarda_las_claves_calculadas`.
- [ ] **Step 2: Run → FAIL**
- [ ] **Step 3: Implement**
- [ ] **Step 4: Run → PASS**
- [ ] **Step 5: Review and commit**

---

### Task 8: Adaptadores SQLite y bitácora JSONL

Spec §6.6, §6.8, §6.10, §8. Capa: adaptadores.

**Files:**
- Create: `agente_telegram/adaptadores/sqlite/alucinaciones.py`, `memoria.py`, `similares.py`, `alertas_del_dia.py`, `agente_telegram/adaptadores/bitacora_jsonl.py`
- Test: `tests/adaptadores/test_sqlite_agente.py`, `test_bitacora_jsonl.py`

**Interfaces:**
- Consumes: `motor_alertas.adaptadores.sqlite.conexion.abrir`, `aviso_json.desde_json`, `dominio.proyeccion.hora_objetivo` del Módulo 2; tablas de la Tarea 1.
- Produces: `SqliteAlucinaciones(ruta)`, `SqliteMemoriaEnvios(ruta)`, `SqliteSimilares(ruta)` (implementa `FuenteEventosSimilares` y `RepositorioSimilares`; necesita la referencia para saber si la hora es pico: recibe `RepositorioReferencia`), `SqliteAlertasDelDia(ruta)` (mensajes `abre`, `escala`, `sube` de la fecha; hora = `hora_objetivo(revision_en)`), `BitacoraJsonl(ruta)`.

- [ ] **Step 1: Write the failing tests** (base temporal migrada con `SqliteEsquema`)
  - `test_guarda_alucinacion_con_listas_json`.
  - `test_memoria_recientes_respeta_desde`, `test_memoria_resumen_enviado`, `test_segundo_resumen_del_mismo_dia_es_rechazado` (índice único).
  - `test_similares_reemplaza_y_consulta_por_banda_y_pico`, `test_similares_lluvia_cero_devuelve_none`.
  - `test_alertas_del_dia_lee_solo_esa_fecha_sin_cierres`.
  - `test_bitacora_escribe_una_linea_json_por_evento` en el mismo archivo que usa el Módulo 2.
- [ ] **Step 2: Run → FAIL**
- [ ] **Step 3: Implement** (consultas con parámetros `?`, nunca formateo de SQL)
- [ ] **Step 4: Run → PASS**
- [ ] **Step 5: Review and commit**

---

### Task 9: `ConReintentos` y `RedactorLangChain`

Spec §6.7, §6.11, §6.12, §8; §4 (orquestación con LangChain). Capa: adaptadores.

**Files:**
- Create: `agente_telegram/adaptadores/reintentos.py`, `agente_telegram/adaptadores/llm_langchain.py`
- Create: `modulo3_agente_telegram/tests/adaptadores/servidor_http.py` (servidor local programable, mismo patrón que `modulo2_motor_alertas/tests/servidor_clima.py`, guarda ruta, cabeceras y cuerpo de cada petición)
- Test: `tests/adaptadores/test_reintentos.py`, `test_llm_langchain.py`

**Interfaces:**
- Consumes: `Pausa` del Módulo 2 (minutos; `ConReintentos` convierte segundos → minutos), `BitacoraAgente`, `espera_backoff`, `SolicitudRedaccion`, `TipoSolicitud`.
- Produces:
  - `ErrorTransitorio(Exception)` con `espera_minima: Segundos` (0 salvo `retry_after`).
  - `ConReintentos(politica: PoliticaReintentos, pausa: Pausa, bitacora: BitacoraAgente, servicio: str)`, método `ejecutar(operacion: Callable[[], T]) -> T`: reintenta solo `ErrorTransitorio`; espera `min(maximo, max(espera_minima, espera_backoff(n)))`; anota `reintento` (servicio, intento, espera_s, motivo); al agotar relanza el último `ErrorTransitorio`.
  - `cargar_prompts(carpeta: Path) -> Mapping[TipoSolicitud, str]`: `reglas.md` + `\n\n` + `alerta.md` / `resumen.md`.
  - `construir_cadenas(prompts: Mapping[TipoSolicitud, str], modelo: BaseChatModel) -> Mapping[TipoSolicitud, Runnable]`: por tipo, `ChatPromptTemplate.from_messages([("system", texto), ("human", "{datos}")]) | modelo`.
  - `AjustesLLM(url: str, modelo: NombreModelo, clave: SecretStr, tiempo_espera: Segundos)` y `modelo_gemini(ajustes: AjustesLLM) -> ChatGoogleGenerativeAI` con `model`, `google_api_key`, `base_url`, `temperature=TEMPERATURA (0.2)`, `max_output_tokens=MAX_TOKENS_SALIDA (1024)`, `timeout`, `max_retries=1` (`ConReintentos` hace el backoff) y el razonamiento al mínimo que acepte el modelo configurado (`thinking_level` o `thinking_budget`, según la versión de `langchain-google-genai`; se elige leyendo su documentación).
  - `RedactorLangChain(cadenas: Mapping[TipoSolicitud, Runnable], modelo: NombreModelo, reintentos: ConReintentos)` implementa `RedactorMensaje`: serializa `datos` + `correccion` con `json.dumps(..., ensure_ascii=False)`, invoca `cadenas[solicitud.tipo]` dentro de `reintentos.ejecutar`, lee `AIMessage.content` (texto) y `usage_metadata` (`input_tokens`, `output_tokens`). Errores de la API (`google.genai.errors.APIError` con `code` 429 o ≥ 500), tiempo agotado y red → `ErrorTransitorio`; agotados, 4xx, respuesta bloqueada o texto vacío → `RedaccionFallida(motivo)` sin URL ni clave.

- [ ] **Step 1: Write the failing tests** (`PausaEspia` que guarda las esperas)
  - `test_con_reintentos_espera_1_2_4_y_relanza` (3 reintentos, siempre transitorio: esperas `[1, 2, 4]` s, 4 llamadas).
  - `test_con_reintentos_respeta_espera_minima_sin_pasar_el_maximo` (`retry_after=30`, máx 16 → espera 16).
  - `test_con_reintentos_no_reintenta_otro_error`, `test_con_reintentos_cero_reintentos_llama_una_vez`.
  - `test_prompts_no_tienen_llaves` (los tres `.md` reales sin `{` ni `}`).
  - `test_cadena_alerta_usa_reglas_y_alerta` y `test_cadena_resumen_usa_reglas_y_resumen` (con `GenericFakeChatModel` de `langchain_core.language_models.fake_chat_models`; se inspecciona el mensaje de sistema y el humano recibidos).
  - `test_redactor_serializa_datos_y_correccion` (el mensaje humano es el JSON con `correccion`).
  - `test_redactor_lee_texto_y_tokens` (`AIMessage` falso con `usage_metadata`).
  - `test_redactor_gemini_real_contra_servidor_local` (`modelo_gemini` con `base_url` del servidor local responde 200 con un `generateContent` válido → texto y tokens; la clave viaja en cabecera, no en la ruta ni en la consulta).
  - `test_redactor_429_reintenta_y_luego_acierta`, `test_redactor_500_agotado_lanza_redaccion_fallida`, `test_redactor_400_no_reintenta` (servidor local).
  - `test_redactor_bloqueado_por_seguridad_lanza` (200 con `finishReason: "SAFETY"` y sin texto), `test_redactor_texto_vacio_lanza`.
  - `test_redactor_error_no_contiene_la_clave` (recorre `str(error)` y la bitácora).
- [ ] **Step 2: Run → FAIL**
- [ ] **Step 3: Implement**
- [ ] **Step 4: Run → PASS**
- [ ] **Step 5: Review and commit**

---

### Task 10: `CanalTelegram` y `CanalConsola`

Spec §6.7, §6.11. Capa: adaptadores.

**Files:**
- Create: `agente_telegram/adaptadores/telegram.py`, `agente_telegram/adaptadores/consola.py`
- Test: `tests/adaptadores/test_telegram.py`, `test_consola.py`

**Interfaces:**
- Consumes: `ConReintentos`, `servidor_http.py` (Tarea 9).
- Produces:
  - `AjustesTelegram(url: str, token: str, chat_id: int, tiempo_espera: Segundos)`.
  - `CanalTelegram(ajustes, reintentos: ConReintentos)` implementa `CanalMensajeria`: POST `{url}/bot{token}/sendMessage` con JSON `{"chat_id", "text"}` (sin `parse_mode`); respuesta `{"ok": true, "result": {"message_id"}}`. 429 lee `parameters.retry_after` → `ErrorTransitorio(espera_minima)`. Textos de más de `LIMITE_TELEGRAM = 4096` se parten en trozos por bloques (separador `\n\n`), cada uno ≤ 4096; un bloque más largo que el límite se corta en el límite. Devuelve el id del último trozo. 4xx no-429, `ok: false` o agotados → `PublicacionFallida(motivo)` sin URL ni token.
  - `CanalConsola(salida: TextIO)` imprime el texto y devuelve un id `consola-<n>`.

- [ ] **Step 1: Write the failing tests**
  - `test_telegram_envia_texto_plano_sin_parse_mode`, `test_telegram_devuelve_message_id`.
  - `test_telegram_429_espera_retry_after`, `test_telegram_503_reintenta_con_backoff`.
  - `test_telegram_400_chat_not_found_no_reintenta_y_no_filtra_token`.
  - `test_telegram_texto_largo_se_parte_por_bloques` (14 bloques largos → varios POST, todos ≤ 4096, ninguna zona perdida).
  - `test_telegram_error_de_red_agotado_lanza_publicacion_fallida`.
  - `test_consola_imprime_y_devuelve_id`.
- [ ] **Step 2: Run → FAIL**
- [ ] **Step 3: Implement**
- [ ] **Step 4: Run → PASS**
- [ ] **Step 5: Review and commit**

---

### Task 11: Histórico e impacto real (Excel y Open-Meteo)

Spec §6.5, §6.9. Capa: adaptadores.

**Files:**
- Create: `agente_telegram/adaptadores/historico_excel.py`, `impacto_excel.py`, `impacto_open_meteo.py`
- Test: `tests/adaptadores/test_historico_excel.py`, `test_impacto_excel.py`, `test_impacto_open_meteo.py`

**Interfaces:**
- Consumes: `open_meteo.leer_json`, `open_meteo.horario_valido`, `AjustesOpenMeteo`, `nombres.a_nfc`, `ERRORES_DE_LECTURA` del Módulo 2.
- Produces:
  - `HistoricoExcel(ruta_excel: Path)` implementa `FuenteHistorico` (hoja `RAW_DATA`, columnas `DATE`, `HOUR`, `ZONE`, `PRECIPITATION_MM`, `ORDERS`, `CONNECTED_RT`). Lee el Excel una vez y lo guarda en memoria del proceso.
  - `ImpactoExcel(historico: HistoricoExcel, zona_horaria: ZoneInfo)` implementa `FuenteImpactoReal` con lluvia y ratio reales.
  - `ImpactoOpenMeteo(ajustes: AjustesOpenMeteo, zonas: Callable[[], tuple[ZonaReferencia, ...]])` implementa `FuenteImpactoReal` con `past_days=1&forecast_days=1&hourly=precipitation`; `ratio=None`. Fallo → `RealDeHora` ausente (el resumen dice que no hubo dato), evento en bitácora.

- [ ] **Step 1: Write the failing tests**
  - `test_historico_lee_las_10080_filas_del_excel_real` (marca `e2e`), `test_historico_excel_ilegible_da_referencia_invalida`.
  - `test_impacto_excel_ratio_real_es_ordenes_entre_repartidores`.
  - `test_impacto_open_meteo_pide_past_days_y_devuelve_lluvia_observada` (servidor local).
  - `test_impacto_open_meteo_sin_respuesta_devuelve_vacio`.
- [ ] **Step 2: Run → FAIL**
- [ ] **Step 3: Implement**
- [ ] **Step 4: Run → PASS**
- [ ] **Step 5: Review and commit**

---

### Task 12: Configuración, composición, CLI y README

Spec §5, §7, §9. Capa: adaptador de configuración, composición, CLI, documentación.

**Files:**
- Create: `agente_telegram/adaptadores/configuracion.py`, `agente_telegram/composicion.py`, `modulo3_agente_telegram/agente.py`, `modulo3_agente_telegram/.env.example`, `modulo3_agente_telegram/README.md`
- Modify: `modulo2_motor_alertas/motor_alertas/adaptadores/configuracion.py` (`_url_valida` → `url_valida`, pública, para reutilizarla), `README.md` raíz (enlace al Módulo 3)
- Test: `tests/adaptadores/test_configuracion.py`, `tests/test_composicion.py`, `tests/test_agente.py`

**Interfaces:**
- Consumes: todo lo anterior; `alertas.servir/revisar/repetir/informar_preparacion`, `leer_entorno`, `cargar_configuracion`, `construir_servicio(config, reloj, notificador)` del Módulo 2.
- Produces:
  - `ConfiguracionAgente` (dataclass con las variables de Global Constraints, ya tipadas) y `cargar_configuracion_agente(entorno: Mapping[str, str]) -> ConfiguracionAgente`; lanza `ConfiguracionInvalida` del Módulo 2. `__repr__` oculta `telegram_bot_token` y `gemini_api_key`.
  - `construir_agente(config: Configuracion, config_agente: ConfiguracionAgente, reloj: Reloj | None = None) -> Agente` donde `Agente(servicio: Servicio, resumir: ResumirDia, preparar: PrepararAgente, redactor: RedactorMensaje, canal: CanalMensajeria)`; el servicio lleva `notificador=NotificadorAgente(...)` y `al_terminar_ciclo=resumir.si_toca`.
  - `agente.py`: `servir [--ciclos N]`, `revisar`, `repetir --desde --hasta` (al final, `resumir.enviar(fecha)` por cada fecha del rango), `resumen --fecha AAAA-MM-DD`, `probar`. Lee `modulo2_motor_alertas/.env` y `modulo3_agente_telegram/.env`. Tras `servicio.arrancar()` llama `preparar.ejecutar()`. Mismos códigos de salida y errores de una línea que el Módulo 2.
  - `probar`: publica `MENSAJE_PRUEBA = "✅ Prueba del agente de alertas Rappi: Telegram conectado"` y hace una redacción mínima; imprime `Telegram: ok|falló (<motivo>)` y `Gemini: ok (<modelo>)|falló (<motivo>)`.
  - `.env.example` con todas las variables nuevas, valores de ejemplo de la tabla del spec §7, secretos vacíos y una nota: "una clave de Gemini por proyecto de Google: desarrollo y demo".
  - `README.md` del Módulo 3: crear el bot con BotFather, obtener `chat_id`, crear las claves en AI Studio (dos proyectos), `.env`, comandos, ensayo con `probar`, guion de demo (`repetir --desde 2024-03-12T17 --hasta 2024-03-12T22`), bandas de lluvia (OMM), costo: $0 en plan gratuito; con facturación, tokens medios por alerta (de la bitácora de una corrida de `repetir`) × precio vigente de Gemini Flash consultado ese día, con la fecha de consulta.
  - En el mismo README: decisiones técnicas (por qué Gemini Flash gratuito y LangChain solo en el borde, trade-offs), respuestas del Q&A (falsos positivos, alert fatigue, escalar a otras ciudades), bonus de nivel por zona con un ejemplo de dos zonas del dataset, y limitaciones con lo que se haría con más tiempo o datos (spec §9).
  - `README.md` raíz: pasos de reproducción del Módulo 3 (instalar, `.env`, `probar`, `repetir`), igual que los otros módulos.

- [ ] **Step 1: Write the failing tests**
  - Configuración: `test_falta_gemini_api_key_nombra_la_variable`, `test_token_obligatorio_solo_con_canal_telegram`, `test_token_con_formato_invalido`, `test_backoff_max_menor_que_base_es_invalido`, `test_url_http_externa_es_invalida`, `test_error_no_imprime_el_valor_secreto`, `test_repr_oculta_secretos`.
  - Composición: `test_construir_agente_inyecta_notificador_y_gancho` (con `CANAL=consola` y Gemini local).
  - CLI: `test_resumen_fecha_invalida_sale_con_2`, `test_probar_informa_ok_y_fallo` (Telegram local ok, Gemini local 401 → salida 1 y las dos líneas).
- [ ] **Step 2: Run → FAIL**
- [ ] **Step 3: Implement**
- [ ] **Step 4: Run → PASS**, más `uv run pytest` completo.
- [ ] **Step 5: Review and commit**

---

### Task 13: E2E, casos frontera y seguridad

quality-rules §5; spec §10. Herramienta E2E: **pytest invocando `agente.py` como subproceso** (CLI), con Gemini y Telegram falsos en el servidor HTTP local (`GEMINI_URL` y `TELEGRAM_URL` a `http://127.0.0.1:<puerto>`), carpeta de datos propia en `modulo2_motor_alertas/datos/` como en el Módulo 2. Marca `e2e`; las llamadas reales van con marca `red`.

**Files:**
- Create: `modulo3_agente_telegram/tests/e2e/conftest.py`, `test_e2e_casos_de_uso.py`, `test_e2e_frontera.py`, `test_e2e_seguridad.py`, `tests/e2e/test_red.py`
- Modify: `pyproject.toml` (añade la carpeta de pruebas si falta)

Casos de uso (uno o más E2E cada uno):

| Caso de uso (spec §5) | Prueba |
|---|---|
| `repetir` publica alertas redactadas por el LLM | `test_repetir_tarde_lluviosa_publica_en_telegram` (`2024-03-12T17`→`T22`: al menos un POST a `sendMessage`, texto = respuesta del LLM falso válida) |
| `repetir` envía el resumen | `test_repetir_envia_resumen_de_la_fecha` |
| Alucinación con reintento | `test_e2e_alucina_y_corrige` y `test_e2e_alucina_dos_veces_usa_plantilla` (filas en `alucinaciones`) |
| Gemini caído | `test_e2e_gemini_503_publica_plantilla` (con reintentos y evento `fallo_llm`) |
| Telegram caído | `test_e2e_telegram_caido_deja_pendiente_y_reenvia` (segunda corrida lo envía) |
| `revisar` | `test_revisar_en_repeticion_publica` |
| `servir --ciclos 2` con resumen | `test_servir_envia_resumen_una_vez` (`HORA_RESUMEN` ya pasada) |
| `resumen --fecha` | `test_resumen_por_fecha` |
| `probar` | `test_probar_ok` |
| Memoria | `test_memoria_silencia_reapertura_en_la_ventana` |

Frontera: `.env` del Módulo 3 ausente; variable vacía; `HORA_RESUMEN=24`; `BACKOFF_MAX_S < BACKOFF_BASE_S`; fecha de `resumen` fuera de marzo; LLM devuelve 14 zonas truncadas (`MAX_TOKENS`) → plantilla; texto > 4096 → varios mensajes; `VENTANA_MEMORIA_MIN=0` no silencia nada.

Seguridad: el token y la clave no aparecen en stdout, stderr, bitácora JSONL ni en ninguna tabla SQLite tras una corrida con fallos; el texto del LLM con `<b>` o `*` llega literal (sin `parse_mode`); `TELEGRAM_URL=http://ejemplo.com` es rechazada; zona con comillas en el JSON del LLM no rompe la verificación; `uv run pip-audit` sin vulnerabilidades conocidas.

Red (`-m red`, manual antes de la demo): `test_langchain_gemini_real_redacta_y_pasa_la_verificacion`, `test_telegram_real_publica`.

- [ ] **Step 1: Write the E2E, frontera y seguridad tests**
- [ ] **Step 2: Run** — `uv run pytest -m e2e modulo3_agente_telegram/tests/e2e -v` → los que fallen señalan defectos; se corrigen en la tarea dueña del código, con su prueba.
- [ ] **Step 2b: Entorno limpio** (marca `e2e`): clonar la rama en `$TMPDIR`, seguir el README al pie de la letra (`uv sync`, copiar `.env.example`) y correr `agente.py probar` y `agente.py repetir` contra los servidores falsos. Expected: sale 0 y el canal falso recibe los mensajes. La rúbrica pide que "el código corre en un entorno limpio siguiendo el README".

- [ ] **Step 3: Iterar el prompt** con `repetir` real (marca `red`) hasta que la mayoría de bloques pasen la verificación al primer intento; guardar el resultado (bloques, origen de cada texto, alucinaciones) en el README.
- [ ] **Step 4: Run everything** — `uv run pytest`, `uv run pytest -m e2e`, `uv run pip-audit`; informe con la salida real.
- [ ] **Step 5: Review and commit**
