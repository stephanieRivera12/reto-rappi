# Módulo 2 · Motor de alertas tempranas por lluvia — Plan de implementación

> **For agentic workers:** REQUIRED SUB-SKILL: Use superpowers:subagent-driven-development (recommended) or superpowers:executing-plans to implement this plan task-by-task. Steps use checkbox (`- [ ]`) syntax for tracking.

**Goal:** Servicio de línea de comandos (`servir`, `revisar`, `repetir`) que cada hora proyecta el ratio de las 14 zonas con el pronóstico de lluvia, decide alertas sin repetirlas y las entrega por un notificador con patrón outbox.

**Architecture:** Puertos y adaptadores. `dominio/` (reglas puras de `motor_decision.md`) y `aplicacion/` (casos de uso `PrepararBase`, `RevisarZonas`, `DespacharAvisos`) solo conocen los contratos de `puertos.py`. Los adaptadores (SQLite, Open-Meteo, Excel, JSON del Módulo 1, notificador, reloj, registro, `.env`) los implementan y `composicion.py` los conecta según el `.env`.

**Tech Stack:** Python 3.15, `uv`, `sqlite3`, `urllib`, `shapely`, `python-dotenv`, `jsonschema`, `pandas`/`openpyxl` (ya instalados), `pytest`.

**Spec:** [`docs/superpowers/specs/2026-12-14-modulo2-motor-alertas-design.md`](../specs/2026-12-14-modulo2-motor-alertas-design.md). Reglas del motor: `modulo2_motor_alertas/docs/motor_decision.md` (tras la Tarea 1).

## Global Constraints

- `quality-rules` **activa** (decidido por la persona): cada tarea con `mattpocock-skills:tdd` (prueba roja → mínimo → limpieza) y al final la revisión de la sección 4 de `quality-rules`; la Tarea 11 son las pruebas E2E, casos frontera y seguridad.
- **Excepción a `quality-rules`** (decidido por la persona): **no hay archivo de constantes**. Cada constante va con nombre en MAYÚSCULAS arriba del módulo que la usa; ningún número, texto, ruta, URL o tiempo suelto en la lógica.
- Idioma: español en código, pruebas, comentarios y documentos. Commits en inglés, Conventional Commits, **siempre con la skill `conventional-commits`** y sin líneas de atribución a IA. El primer commit pedirá a la persona idioma/estilo/versionado del repo.
- Al terminar cada tarea, el agente principal envía `PushNotification`: "Se implementó la tarea: <nombre>" + resumen de ≤15 palabras.
- Los números del Módulo 1 **nunca** van en código ni en `.env`: salen de `parametros_modulo2.json` → SQLite.
- El dominio y la aplicación no importan `sqlite3`, `urllib`, `openpyxl`, `pandas`, `shapely`, `logging`, `datetime.now`, `time.sleep` ni `print`.
- Tipos de dominio inmutables (`@dataclass(frozen=True, slots=True)`), `NewType` para valores y `StrEnum` para estados.
- Funciones con ≤ 2 parámetros; 3 con justificación en el docstring; más se agrupan en un objeto.
- Comandos: `uv run python modulo2_motor_alertas/alertas.py <servir|revisar|repetir>` desde la raíz.
- Pruebas: `uv run pytest` (rápidas), `uv run pytest -m e2e`, `uv run pytest -m red` (Open-Meteo real). Los nombres de archivo de prueba no repiten los del Módulo 1 (`test_base`, `test_tipos`, `test_validacion`, `test_construccion`, `test_escritura`…).

## Review Focus

- **Pronóstico con huecos:** Open-Meteo devuelve `null` en `precipitation` para alguna hora pedida → esa zona no tiene dato; la revisión entera queda "sin dato" (no se trata como 0 mm ni se cierran alertas). Prueba en Tarea 7.
- **Reinicio a mitad de una tormenta:** se reinicia `servir` con alertas abiertas y un aviso pendiente → el paso 0 recarga la referencia sin cerrar alertas ni cambiar sus `zona_id`, y despacha el pendiente una sola vez. Prueba en Tareas 4 y 5.
- **La misma hora revisada dos veces** (`FRECUENCIA_MIN` < 60 o `revisar` manual repetido) → la segunda revisión no produce avisos. Prueba en Tarea 4.
- **Reloj justo en punto** (`20:00:00`) → la hora objetivo es `21:00`, no `20:00`. Prueba en Tarea 2.
- **Nombres con acento distintos en bytes** (`San Nicolás`, `MTY_Apodaca_Huinalá` en NFC vs NFD entre JSON y Excel) → se normalizan a NFC y casan; un nombre que de verdad no casa detiene el paso 0 nombrando la zona. Prueba en Tarea 6.

---

## Estructura de archivos

```
modulo2_motor_alertas/                       (renombrado desde modulo2/)
├── alertas.py                               entrada CLI
├── motor_alertas/
│   ├── __init__.py
│   ├── dominio/
│   │   ├── __init__.py
│   │   ├── tipos.py                         NewType, StrEnum y dataclasses del dominio
│   │   ├── proyeccion.py                    fórmulas 1–5 y selección del horizonte
│   │   ├── decision.py                      decisión por zona (abre/escala/sube/cierra/nada)
│   │   └── motor.py                         MotorReglasModulo1
│   ├── puertos.py                           Protocols y errores de los contratos
│   ├── aplicacion/
│   │   ├── __init__.py
│   │   ├── preparar_base.py                 PrepararBase (paso 0)
│   │   ├── revisar_zonas.py                 RevisarZonas (pasos 1–5 y 7)
│   │   └── despachar_avisos.py              DespacharAvisos (paso 6, outbox)
│   ├── adaptadores/
│   │   ├── __init__.py
│   │   ├── configuracion.py                 .env → Configuracion validada
│   │   ├── sqlite/
│   │   │   ├── __init__.py
│   │   │   ├── conexion.py                  abrir conexión (foreign_keys, busy_timeout)
│   │   │   ├── esquema.py                   SqliteEsquema
│   │   │   ├── referencia.py                SqliteReferencia
│   │   │   ├── alertas.py                   SqliteAlertas
│   │   │   ├── bandeja.py                   SqliteBandejaSalida
│   │   │   └── migraciones/001_inicial.sql
│   │   ├── json_modulo1.py                  JsonModulo1
│   │   ├── excel_zonas.py                   ExcelZonas (WKT, punto de consulta)
│   │   ├── open_meteo.py                    OpenMeteo
│   │   ├── repeticion_excel.py              RepeticionExcel
│   │   ├── respaldo.py                      ConRespaldo
│   │   ├── notificador_log.py               NotificadorLog
│   │   ├── reloj.py                         RelojSistema, RelojRepeticion, PausaSistema
│   │   └── registro_jsonl.py                RegistroJsonl
│   └── composicion.py                       arma el servicio según Configuracion
├── tests/
│   ├── conftest.py                          fixtures comunes (rutas reales, referencia real)
│   ├── dominio/  aplicacion/  adaptadores/  e2e/
├── docs/ (motor_decision.md, modelo-datos.*)  spike/  .env.example  README.md
```

---

### Task 1: Renombre, dependencias y configuración

Cumple: spec §3, §9 (renombre), §7 (configuración inválida). Capa: adaptadores (`configuracion.py`) + proyecto.
Constantes nuevas (arriba de `configuracion.py`): nombres de variables del `.env`, rangos de cada una, `FORMATO_FECHA_REPETICION = "%Y-%m-%dT%H"`, `INICIO_REPETICION`/`FIN_REPETICION`, `NIVELES_LOG`, `HOSTS_HTTP_PERMITIDOS = ("127.0.0.1", "localhost")`.

**Files:**
- Move: `git mv modulo2 modulo2_motor_alertas`
- Modify: `.gitignore` (`modulo2/datos/` → `modulo2_motor_alertas/datos/`), `pyproject.toml`, `modulo2_motor_alertas/.env.example`, `modulo2_motor_alertas/docs/motor_decision.md` (quitar `HORAS_SECAS_PARA_CERRAR`; el cierre es "con todo el horizonte seco"), enlaces `modulo2/` en `modulo2_motor_alertas/docs/*.md` y `spike/apis/*.md`
- Create: `modulo2_motor_alertas/motor_alertas/__init__.py`, `.../dominio/__init__.py`, `.../dominio/tipos.py` (solo `Modo` y `Percentil`), `.../adaptadores/__init__.py`, `.../adaptadores/configuracion.py`
- Test: `modulo2_motor_alertas/tests/adaptadores/test_configuracion.py`, `modulo2_motor_alertas/tests/conftest.py`

**Interfaces:**
- Produces:
  - `class Modo(StrEnum): VIVO = "vivo"; REPETICION = "repeticion"` y `class Percentil(StrEnum): P80 = "p80"; P90 = "p90"` (en `dominio/tipos.py`, se crea aquí solo con estos dos enums).
  - `@dataclass(frozen=True) class Configuracion` con: `ruta_bd: Path`, `ruta_bd_repeticion: Path`, `ruta_parametros_modulo1: Path`, `ruta_excel: Path`, `ruta_log: Path`, `open_meteo_url: str`, `zona_horaria: ZoneInfo`, `tiempo_espera_s: float`, `reintentos: int`, `modo: Modo`, `fecha_repeticion: datetime | None` (con tz), `frecuencia_min: float`, `nivel_log: str`, `percentil: Percentil`, `horizonte_h: int`, `paso_subida_mxn: float`, `minutos_para_actuar: int`, y la propiedad `ruta_bd_activa` (según `modo`).
  - `def cargar_configuracion(entorno: Mapping[str, str], raiz: Path) -> Configuracion` — pura sobre el `Mapping` recibido.
  - `def leer_entorno(ruta_env: Path) -> dict[str, str]` — `dotenv_values` + `os.environ` (este gana).
  - `class ConfiguracionInvalida(ValueError)` — mensaje con el nombre de la variable.

- [ ] **Step 1: Renombre y proyecto.** `git mv modulo2 modulo2_motor_alertas`; ajustar `.gitignore`, enlaces y `.env.example`: quitar `HORAS_SECAS_PARA_CERRAR`, cambiar `RUTA_BD=modulo2_motor_alertas/datos/motor_alertas.db`, añadir `RUTA_BD_REPETICION=modulo2_motor_alertas/datos/repeticion.db` y `RUTA_LOG=modulo2_motor_alertas/datos/motor.log`, comentar el rango `HORIZONTE_H` (1–3). En `pyproject.toml`: `uv add shapely python-dotenv`; `pythonpath = ["modulo1_diagnostico", "modulo2_motor_alertas"]`; `testpaths = ["modulo1_diagnostico/tests", "modulo2_motor_alertas/tests"]`; marcador `red: llama al Open-Meteo real`; `addopts = "-m 'not e2e and not red'"`. Verificar: `uv run pytest` → las pruebas del Módulo 1 siguen pasando.

- [ ] **Step 2: Pruebas rojas de configuración** en `test_configuracion.py`, con un `ENTORNO_VALIDO` copiado de `.env.example`:
  - `test_entorno_valido_da_configuracion`: `horizonte_h == 1`, `percentil is Percentil.P80`, `modo is Modo.VIVO`, `ruta_bd == raiz / "modulo2_motor_alertas/datos/motor_alertas.db"`.
  - `test_rechaza_valor_fuera_de_rango` (parametrizada): `HORIZONTE_H` ∈ {"0","4","x"}, `REINTENTOS`="-1", `TIEMPO_ESPERA_S`="0", `FRECUENCIA_MIN`="0", `PASO_SUBIDA_MXN`="0", `MINUTOS_PARA_ACTUAR`="0", `MODO`="otro", `PERCENTIL_COBERTURA`="p70", `NIVEL_LOG`="RUIDO", `ZONA_HORARIA`="Marte/Base" → `ConfiguracionInvalida` cuyo mensaje contiene el nombre de la variable.
  - `test_rechaza_ruta_fuera_del_repositorio`: `RUTA_BD="../fuera.db"` y `RUTA_BD="/tmp/x.db"` → `ConfiguracionInvalida("RUTA_BD…")`.
  - `test_url_debe_ser_https_salvo_localhost`: `http://ejemplo.com` falla; `http://127.0.0.1:8765/v1/forecast` pasa.
  - `test_fecha_repeticion`: con `MODO=repeticion`, `2024-03-12T19` → `datetime(2024,3,12,19,tzinfo=America/Monterrey)`; `2024-04-01T00`, `2024-03-12 19`, vacía → `ConfiguracionInvalida`.
  - `test_variable_faltante_nombra_la_variable`.

- [ ] **Step 3: Correr y ver que fallan.** `uv run pytest modulo2_motor_alertas/tests/adaptadores/test_configuracion.py -v` → FAIL (módulo inexistente).

- [ ] **Step 4: Implementar `cargar_configuracion` y `leer_entorno`.** Rangos como constantes: `HORIZONTE_H` 1–3, `REINTENTOS` 0–5, `TIEMPO_ESPERA_S` (0, 60], `FRECUENCIA_MIN` (0, 1440] (acepta decimales, para pruebas), `PASO_SUBIDA_MXN` (0, 50], `MINUTOS_PARA_ACTUAR` 1–120, `FECHA_REPETICION` entre `2024-03-01T00` y `2024-03-30T23`. Rutas: `(raiz / valor).resolve()` debe quedar dentro de `raiz.resolve()`. Un validador por variable (tabla `nombre → función`) para no anidar `if`.

- [ ] **Step 5: Correr y ver que pasan**, más `uv run pytest` completo.

- [ ] **Step 6: Revisión `quality-rules` §4 y commit** (`conventional-commits`): `chore: rename module 2 folder and add service configuration`.

---

### Task 2: Dominio · tipos y proyección

Cumple: spec §6.2 (proyección), §6.4 (hora objetivo, horizonte); `motor_decision.md` fórmulas 1–6. Capa: dominio.
Constantes nuevas: `HORAS_DEL_DIA = 24`, `PORCENTAJE = 100`, `MXN_ENTERO = Decimal("1")` (redondeo a MXN entero) en `proyeccion.py`. Ningún valor del Módulo 1.

**Files:**
- Modify: `modulo2_motor_alertas/motor_alertas/dominio/tipos.py`
- Create: `.../dominio/proyeccion.py`
- Test: `modulo2_motor_alertas/tests/dominio/test_proyeccion.py`; fixture `referencia_real` en `tests/conftest.py` (lee el JSON real con `json` y construye `Referencia`; solo para pruebas).

**Interfaces:**
- Produces (`tipos.py`):
  - `NombreZona = NewType("NombreZona", str)`, `MmPorHora = NewType(float)`, `Ratio = NewType(float)`, `Mxn = NewType(float)`.
  - `class NivelRiesgo(StrEnum): MEDIO = "MEDIO"; ALTO = "ALTO"`; `class TipoAviso(StrEnum): ABRE="abre"; ESCALA="escala"; SUBE="sube"; CIERRA="cierra"`; `class Accion(StrEnum): ABRIR, ESCALAR, SUBIR, CERRAR, NADA` (valores en minúscula); `class OrigenPronostico(StrEnum): VIVO, REPETICION, RESPALDO`.
  - `ParametrosModulo1(version_esquema: str, corte_saturacion: Ratio, variacion_p80_pct: float, variacion_p90_pct: float, pago_normal_mxn: Mxn, pago_recargo_mxn: Mxn, repartidores_recargo_pct: float, pago_alto_mxn: Mxn, repartidores_alto_pct: float, pago_tope_mxn: Mxn)` con `variacion_pct(percentil: Percentil) -> float`.
  - `ZonaReferencia(nombre: NombreZona, lat: float, lon: float, poligono_wkt: str, pendiente_pico: float, pendiente_fuera_pico: float, base_por_hora: tuple[Ratio, ...]  # 24, horas_pico: frozenset[int], secundarias: tuple[NombreZona, ...])`.
  - `Referencia(parametros: ParametrosModulo1, zonas: tuple[ZonaReferencia, ...])` con `zona(nombre) -> ZonaReferencia`.
  - `Politica(percentil: Percentil, horizonte_h: int, paso_subida_mxn: Mxn, minutos_para_actuar: int)`.
  - `Pronostico(origen: OrigenPronostico, lluvias: Mapping[NombreZona, Mapping[datetime, MmPorHora]])`.
  - `Proyeccion(zona: NombreZona, hora: datetime, mm: MmPorHora, ratio: Ratio, nivel: NivelRiesgo | None, pago: Mxn | None)`; `mm == 0` en todo el horizonte ⇒ `nivel is None` y la proyección es "seca" (`es_seca` property).
- Produces (`proyeccion.py`):
  - `hora_objetivo(ahora: datetime) -> datetime` — siguiente hora en punto, estrictamente mayor.
  - `horas_del_horizonte(objetivo: datetime, politica: Politica) -> tuple[datetime, ...]`.
  - `ratio_objetivo(parametros: ParametrosModulo1, percentil: Percentil) -> Ratio` = `corte ÷ (1 + V/100)`.
  - `ratio_proyectado(zona: ZonaReferencia, hora: datetime, mm: MmPorHora) -> Ratio` = `base[h] + pendiente(pico si h ∈ horas_pico) × mm`.
  - `mm_para_ratio(zona: ZonaReferencia, hora: datetime, umbral: Ratio) -> MmPorHora` = `max(0, (umbral − base) ÷ pendiente)`.
  - `pago_recomendado(ratio: Ratio, contexto: ContextoPago) -> Mxn` con `ContextoPago(parametros, objetivo)`; interpolación por tramos de la fórmula 5, `min(pago, tope)`, redondeo mitades hacia arriba (`Decimal.quantize(ROUND_HALF_UP)`).
  - `redondear_mxn(valor: float) -> Mxn`.
  - `proyectar(zona: ZonaReferencia, entrada: EntradaProyeccion) -> Proyeccion` con `EntradaProyeccion(referencia, politica, pronostico, objetivo)`: entre las horas del horizonte **con lluvia** toma la de mayor ratio; si ninguna llueve, proyección seca; `ALTO` si ratio ≥ corte, `MEDIO` si ≥ objetivo, si no `None`; `pago` solo en `ALTO`.

- [ ] **Step 1: Pruebas rojas** (`test_proyeccion.py`, con `referencia_real`):
  - `test_ratio_objetivo_p80`: `round(ratio_objetivo(p, P80), 2) == 1.51`.
  - `test_tabla_de_pagos` (parametrizada, ratio → MXN): 1.8→61, 1.9→63, 2.0→65, 2.2→69, 2.5→75, 3.0→84, 3.5→93, 3.73→97, 5.0→97.
  - `test_ejemplo_del_caso`: ratio 1.9 → `redondear_mxn(pago_normal) == 55` y pago 63.
  - `test_mm_para_alto` (parametrizada, `round(…, 2)`): Santiago 13 h 0.37, 20 h 0.79, 17 h 4.53; Centro 20 h 2.95, 17 h 18.74; Santa Catarina 13 h 0.0.
  - `test_nivel`: Santiago 17 h con 7.2 mm → `ALTO`, ratio redondeado a 1 decimal 2.4, pago 74; San Pedro 20 h con 1.2 mm → `MEDIO`, `pago is None`.
  - `test_sin_lluvia_es_seca`: 0 mm → `es_seca`, `nivel is None`.
  - `test_hora_objetivo`: 19:58 → 20:00; **20:00:00 → 21:00**; 23:30 → 00:00 del día siguiente.
  - `test_horizonte_toma_la_hora_lluviosa_de_mayor_ratio`: horizonte 3, lluvias {H: 0, H+1: 2.0, H+2: 1.0} → `proyeccion.hora == H+1`.
  - `test_horizonte_seco_entero`: horizonte 3, todo 0 → `es_seca`.
- [ ] **Step 2:** `uv run pytest modulo2_motor_alertas/tests/dominio/test_proyeccion.py -v` → FAIL.
- [ ] **Step 3: Implementar** los tipos y funciones con las firmas de arriba.
- [ ] **Step 4:** misma orden → PASS.
- [ ] **Step 5: Revisión §4 y commit:** `feat: add rain projection and recommended earnings`.

---

### Task 3: Dominio · decisión por zona y `MotorReglasModulo1`

Cumple: spec §6.2 (decisión, secundarias, motor); `motor_decision.md` §4 y "Forma del mensaje". Capa: dominio.
Constantes nuevas: textos de `motivo` (p. ej. `MOTIVO_SUBE_MENOS_DEL_PASO`) en `decision.py`.

**Files:**
- Modify: `.../dominio/tipos.py`
- Create: `.../dominio/decision.py`, `.../dominio/motor.py`
- Test: `modulo2_motor_alertas/tests/dominio/test_decision.py`, `.../dominio/test_motor.py`

**Interfaces:**
- Consumes: Task 2.
- Produces (`tipos.py`):
  - `Alerta(id: int | None, zona: NombreZona, nivel: NivelRiesgo, mm: MmPorHora, ratio: Ratio, earnings_mxn: Mxn | None, abierta_en: datetime, actualizada_en: datetime)` (solo alertas abiertas).
  - `Aviso(zona: NombreZona, tipo: TipoAviso, nivel: NivelRiesgo, nivel_anterior: NivelRiesgo | None, mm: MmPorHora, ratio: Ratio, pago_de: Mxn, pago_a: Mxn | None, secundarias: tuple[NombreZona, ...], horizonte_h: int, minutos_para_actuar: int)`.
  - `Decision(zona: NombreZona, accion: Accion, proyeccion: Proyeccion, alerta: Alerta | None, aviso: Aviso | None, motivo: str)` — `alerta` es el estado resultante (o la que se cierra).
  - `EntradaMotor(referencia: Referencia, politica: Politica, pronostico: Pronostico, abiertas: Mapping[NombreZona, Alerta], ahora: datetime)`.
- Produces (`decision.py`): `decidir_zona(abierta: Alerta | None, contexto: ContextoDecision) -> Decision` con `ContextoDecision(proyeccion, politica, pago_normal: Mxn, ahora)`.
- Produces (`motor.py`): `class MotorReglasModulo1` con `decidir(self, entrada: EntradaMotor) -> tuple[Decision, ...]` (una por zona, en el orden de `referencia.zonas`). Calcula secundarias **después** de todas las decisiones: `zona.secundarias` sin alerta abierta resultante; vacías en `CIERRA`.

Tabla de reglas (exacta, `motor_decision.md` §4; "seca" = todo el horizonte sin lluvia):

| Abierta | Proyección | Acción | Aviso |
|---|---|---|---|
| no | MEDIO/ALTO | ABRIR | `abre`; ALTO: de 55 a pago; MEDIO: de 55, `pago_a=None` |
| MEDIO | ALTO | ESCALAR | `escala`, `nivel_anterior=MEDIO`, de 55 a pago |
| ALTO | ALTO con pago ≥ `earnings + PASO_SUBIDA_MXN` | SUBIR | `sube`, de `earnings` a pago nuevo |
| ALTO | seca | CERRAR | `cierra`, de `earnings` a 55 |
| MEDIO | seca | CERRAR | ninguno |
| sí | cualquier otro caso con lluvia (sube < paso, baja, MEDIO→MEDIO, ALTO→MEDIO, sin nivel) | NADA | ninguno; la alerta no cambia |
| no | sin nivel o seca | NADA | ninguno |

(55 = `redondear_mxn(pago_normal_mxn)`.)

- [ ] **Step 1: Pruebas rojas** `test_decision.py`: una prueba por fila de la tabla (`test_abre_alto`, `test_abre_medio_sin_pago`, `test_escala_de_medio_a_alto`, `test_sube_con_paso_completo` con earnings 74 → 79, `test_no_sube_con_menos_del_paso` 74 → 78, `test_pago_no_baja`, `test_alto_no_regresa_a_medio`, `test_cierra_alto_avisa_de_earnings_a_55`, `test_cierra_medio_sin_aviso`, `test_sin_alerta_ni_nivel_nada`). `test_motor.py`: `test_una_decision_por_zona_en_orden`, `test_secundarias_excluyen_zonas_con_alerta_propia` (Santiago y Carretera Nacional abren a la vez → secundarias de Santiago vacías), `test_cierra_sin_secundarias`, `test_misma_hora_dos_veces_no_repite_avisos` (aplicar el resultado como abiertas y decidir de nuevo → todas `NADA`).
- [ ] **Step 2:** `uv run pytest modulo2_motor_alertas/tests/dominio -v` → FAIL.
- [ ] **Step 3: Implementar** `decidir_zona` como tabla de reglas (lista de `(condición, constructor)` evaluada en orden; sin `if` anidados) y `MotorReglasModulo1`.
- [ ] **Step 4:** → PASS.
- [ ] **Step 5: Revisión §4 y commit:** `feat: add per-zone alert decisions and rules engine`.

---

### Task 4: Puertos y casos de uso (outbox)

Cumple: spec §6.1, §6.3, §6.6, §6.7, §7 (sin dato, notificador falla). Capa: puertos + aplicación.
Constantes nuevas: `EVENTO_SIN_DATO = "sin_dato"`, `EVENTO_DECISION`, `EVENTO_ENVIADO`, `EVENTO_FALLO_ENVIO` en `aplicacion/`.

**Files:**
- Create: `.../puertos.py`, `.../aplicacion/__init__.py`, `preparar_base.py`, `revisar_zonas.py`, `despachar_avisos.py`
- Modify: `.../dominio/tipos.py` (tipos de abajo)
- Test: `modulo2_motor_alertas/tests/aplicacion/dobles.py` (dobles en memoria de cada puerto), `test_preparar_base.py`, `test_revisar_zonas.py`, `test_despachar_avisos.py`

**Interfaces:**
- Produces (`tipos.py`): `FuncionZona(base_por_hora, horas_pico, pendiente_pico, pendiente_fuera_pico, secundarias)`; `DatosModulo1(parametros: ParametrosModulo1, funciones: Mapping[NombreZona, FuncionZona])`; `ZonaGeografica(nombre, lat, lon, poligono_wkt, reparada: bool)`; `AvisoPendiente(id_mensaje: int, revision_en: datetime, aviso: Aviso)`; `GrupoAvisos(revision_en: datetime, avisos: tuple[AvisoPendiente, ...])`; `EntradaRegistro(revision_en, hora_objetivo, origen: OrigenPronostico | None, decision: Decision | None, evento: str)`; `ResumenPreparacion(version_bd: int, zonas: int, poligonos_reparados: tuple[NombreZona, ...], version_esquema: str)`; `ResultadoRevision(hora_objetivo: datetime, decisiones: tuple[Decision, ...], sin_dato: bool)` con `avisos` property; `ResultadoDespacho(enviados: int, pendientes: int)`.
- Produces (`puertos.py`, `typing.Protocol`):
  - `FuentePronostico.pronosticar(self, zonas: tuple[ZonaReferencia, ...], horas: tuple[datetime, ...]) -> Pronostico` — lanza `PronosticoNoDisponible`.
  - `MotorDecision.decidir(self, entrada: EntradaMotor) -> tuple[Decision, ...]`.
  - `EsquemaBD.migrar(self) -> int` (versión final).
  - `RepositorioReferencia.reemplazar(self, referencia: Referencia) -> None`; `leer(self) -> Referencia`.
  - `RepositorioAlertas.abiertas(self) -> Mapping[NombreZona, Alerta]`; `guardar(self, revision_en: datetime, decisiones: tuple[Decision, ...]) -> None` — **una transacción**: aplica alertas e inserta avisos pendientes.
  - `BandejaSalida.pendientes(self) -> tuple[GrupoAvisos, ...]` (orden `revision_en`, `id`); `marcar_enviado(self, grupo: GrupoAvisos, enviado_en: datetime) -> None`; `anotar_fallo(self, grupo: GrupoAvisos, error: str) -> None`.
  - `Notificador.enviar(self, grupo: GrupoAvisos) -> None` — lanza `NotificacionFallida`.
  - `FuenteParametrosModulo1.leer(self) -> DatosModulo1`; `FuenteZonas.leer(self) -> tuple[ZonaGeografica, ...]`.
  - `Reloj.ahora(self) -> datetime`; `Pausa.esperar(self, minutos: float) -> None`; `Registro.registrar(self, entrada: EntradaRegistro) -> None`.
  - Errores: `PronosticoNoDisponible`, `NotificacionFallida`, `ReferenciaInvalida` (todas `Exception` con mensaje).
- Produces (`aplicacion/`):
  - `PrepararBase(dependencias: DependenciasPreparacion)` con `ejecutar(self) -> ResumenPreparacion`; `DependenciasPreparacion(esquema, parametros, zonas, referencia)`. Une `DatosModulo1` y `ZonaGeografica` por nombre; si los conjuntos de nombres no coinciden lanza `ReferenciaInvalida` nombrando las zonas sobrantes/faltantes. El despacho de pendientes (0c) lo hace `composicion` justo después.
  - `RevisarZonas(dependencias: DependenciasRevision)` con `ejecutar(self) -> ResultadoRevision`; `DependenciasRevision(referencia, alertas, fuente, motor, reloj, registro, politica)`. Orden del spec §6.7 pasos 1–5 y 7; con `PronosticoNoDisponible` registra `evento="sin_dato"` y devuelve `sin_dato=True` sin llamar al motor ni guardar.
  - `DespacharAvisos(dependencias: DependenciasDespacho)` con `ejecutar(self) -> ResultadoDespacho`; `DependenciasDespacho(bandeja, notificador, reloj, registro)`. Por grupo en orden: `enviar` → `marcar_enviado`; ante `NotificacionFallida`: `anotar_fallo` y se detiene (los grupos siguientes quedan pendientes).

- [ ] **Step 1: Pruebas rojas** (con dobles en memoria):
  - `test_preparar_base_migra_antes_de_reemplazar` (orden de llamadas), `test_preparar_base_zonas_que_no_casan` → `ReferenciaInvalida` con el nombre.
  - `test_revisar_guarda_decisiones_y_avisos_juntos`, `test_revisar_sin_dato_no_decide_ni_guarda` (el doble de alertas no recibe `guardar`; registro con `sin_dato`), `test_revisar_si_guardar_falla_no_hay_pendientes` (el doble lanza → la excepción sube y la bandeja queda vacía), `test_revisar_registra_cada_zona` (14 entradas), `test_misma_hora_dos_veces_un_solo_aviso`.
  - `test_despachar_envia_y_marca`, `test_despachar_notificador_falla_queda_pendiente` (`intentos` +1, `ultimo_error`), `test_despachar_reintenta_en_la_siguiente_corrida_sin_duplicar` (falla una vez y luego pasa → el notificador recibe el grupo 2 veces en total, la bandeja 1 marca), `test_despachar_respeta_orden_y_se_detiene_al_fallar`.
- [ ] **Step 2:** `uv run pytest modulo2_motor_alertas/tests/aplicacion -v` → FAIL.
- [ ] **Step 3: Implementar** puertos, tipos y los tres casos de uso.
- [ ] **Step 4:** → PASS. Además: `grep -rE "import (sqlite3|urllib|openpyxl|pandas|shapely|logging)|datetime\.now|print\(" modulo2_motor_alertas/motor_alertas/{dominio,aplicacion}` → sin resultados.
- [ ] **Step 5: Revisión §4 y commit:** `feat: add use cases with outbox dispatch`.

---

### Task 5: Adaptador SQLite (migración, referencia, alertas, bandeja)

Cumple: spec §6.5, §6.6 (0a), §6.7 (outbox). Capa: adaptadores.
Constantes nuevas: `ESPERA_BLOQUEO_MS = 5000`, `CARPETA_MIGRACIONES`, `PATRON_MIGRACION = "[0-9][0-9][0-9]_*.sql"`, estados y tipos tal como en los `CHECK`.

**Files:**
- Create: `.../adaptadores/sqlite/{__init__,conexion,esquema,referencia,alertas,bandeja}.py`, `.../adaptadores/sqlite/migraciones/001_inicial.sql`
- Modify: `modulo2_motor_alertas/docs/modelo-datos.archify.json` (+ `zonas.poligono_wkt`; `mensajes` como abajo) y regenerar `modelo-datos.html` con archify (`finalize erd`)
- Test: `modulo2_motor_alertas/tests/adaptadores/test_sqlite.py`

**Interfaces:**
- Consumes: puertos de Task 4.
- Produces: `abrir(ruta: Path) -> sqlite3.Connection` (`PRAGMA foreign_keys=ON`, `busy_timeout` 5000 ms, `isolation_level=None` y transacciones explícitas `BEGIN IMMEDIATE`); `SqliteEsquema(ruta)`, `SqliteReferencia(ruta)`, `SqliteAlertas(ruta)`, `SqliteBandejaSalida(ruta)` implementan `EsquemaBD`, `RepositorioReferencia`, `RepositorioAlertas`, `BandejaSalida`. Fechas en ISO 8601 con zona; `aviso_json` es `Aviso` serializado con claves en español.

Esquema de `001_inicial.sql` (decisiones del modelo de datos + spec §6.5):
- `zonas(id INTEGER PK, nombre TEXT NOT NULL UNIQUE, lat REAL NOT NULL, lon REAL NOT NULL, poligono_wkt TEXT NOT NULL, pendiente_pico_mm_h REAL NOT NULL, pendiente_fuera_pico_mm_h REAL NOT NULL)`
- `base_ratio(zona_id → zonas, hora INTEGER CHECK (hora BETWEEN 0 AND 23), ratio_base REAL NOT NULL, es_pico INTEGER NOT NULL CHECK (es_pico IN (0,1)), PK(zona_id, hora))`
- `zonas_secundarias(zona_id → zonas, secundaria_id → zonas, PK(zona_id, secundaria_id), CHECK (zona_id <> secundaria_id))`
- `parametros_modulo1(id INTEGER PK CHECK (id = 1), version_esquema TEXT, cargado_en TEXT, corte_saturacion, variacion_p80_pct, variacion_p90_pct, pago_normal_mxn, pago_recargo_mxn, repartidores_recargo_pct, pago_alto_mxn, repartidores_alto_pct, pago_tope_mxn — REAL NOT NULL)`
- `alertas(id INTEGER PK, zona_id → zonas, nivel TEXT CHECK IN ('MEDIO','ALTO'), estado TEXT CHECK IN ('abierta','cerrada'), mm_h REAL, ratio_proyectado REAL, earnings_mxn REAL NULL, abierta_en TEXT, actualizada_en TEXT, cerrada_en TEXT NULL)` + `CREATE UNIQUE INDEX una_abierta_por_zona ON alertas(zona_id) WHERE estado = 'abierta'`
- `mensajes(id INTEGER PK, alerta_id → alertas, revision_en TEXT NOT NULL, tipo TEXT CHECK IN ('abre','escala','sube','cierra'), earnings_de_mxn REAL, earnings_a_mxn REAL NULL, aviso_json TEXT NOT NULL, creado_en TEXT NOT NULL, enviado_en TEXT NULL, intentos INTEGER NOT NULL DEFAULT 0, ultimo_error TEXT NULL)` + `CREATE INDEX mensajes_pendientes ON mensajes(revision_en, id) WHERE enviado_en IS NULL`

Migraciones: archivos `NNN_*.sql` en orden; cada una en su transacción y `PRAGMA user_version = NNN` al final de la misma.

- [ ] **Step 1: Pruebas rojas** (`tmp_path`):
  - `test_migrar_crea_las_seis_tablas` (y `user_version == 1`), `test_migrar_dos_veces_no_cambia_nada` (misma versión, una alerta abierta sigue).
  - `test_indice_rechaza_segunda_alerta_abierta` (`sqlite3.IntegrityError`).
  - `test_reemplazar_referencia_conserva_ids_y_alertas` (recargar con alerta abierta → mismo `zona_id`, alerta abierta).
  - `test_leer_referencia_ida_y_vuelta` (14 zonas, 336 filas en `base_ratio`).
  - `test_guardar_es_atomico`: decisiones con un aviso cuya inserción falla (forzar con una segunda alerta abierta para la misma zona) → ninguna fila nueva en `alertas` ni `mensajes`.
  - `test_pendientes_agrupados_por_revision`, `test_marcar_enviado`, `test_anotar_fallo_suma_intentos`.
  - `test_nombre_con_comillas_no_rompe_sql` (zona `O'Higgins"; DROP TABLE zonas;--` se guarda y se lee igual).
- [ ] **Step 2:** `uv run pytest modulo2_motor_alertas/tests/adaptadores/test_sqlite.py -v` → FAIL.
- [ ] **Step 3: Implementar** con consultas parametrizadas; la recarga usa `INSERT … ON CONFLICT(nombre) DO UPDATE` para `zonas` y borra/reinserta `base_ratio` y `zonas_secundarias` en una transacción.
- [ ] **Step 4:** → PASS. Actualizar y regenerar el ERD de `modelo-datos`.
- [ ] **Step 5: Revisión §4 y commit:** `feat: add sqlite storage with migrations and outbox`.

---

### Task 6: Adaptadores de carga (JSON del Módulo 1 y zonas del Excel)

Cumple: spec §6.4 (punto de consulta, polígonos cortados), §6.6 (0b), §10 (mapeo del JSON). Capa: adaptadores.
Constantes nuevas: nombres de hojas y columnas del Excel, `CIERRE_WKT = "))"`, `PREFIJO_VERSION_ESQUEMA = "2."`, claves del JSON usadas en el mapeo, `FORMA_NORMAL = "NFC"`.

**Files:**
- Create: `.../adaptadores/json_modulo1.py`, `.../adaptadores/excel_zonas.py`
- Test: `modulo2_motor_alertas/tests/adaptadores/test_json_modulo1.py`, `.../test_excel_zonas.py`

**Interfaces:**
- Produces: `JsonModulo1(ruta_json: Path, ruta_esquema: Path)` implementa `FuenteParametrosModulo1`; valida con `jsonschema` (Draft 2020-12) contra `modulo1_diagnostico/contrato_modulo2/esquema_parametros_modulo2.json` (no importa código del Módulo 1); exige `version_esquema` que empiece por `"2."`; lanza `ReferenciaInvalida`. `ExcelZonas(ruta_excel: Path)` implementa `FuenteZonas`.

Mapeo exacto JSON → `ParametrosModulo1`: `corte_saturacion` = `categorias_ratio[categoria=="saturacion"].desde`; `variacion_p80_pct`/`p90` = `variacion_proyeccion_pct.p80.valor`/`p90.valor`; `pago_normal/recargo/alto_mxn` = `niveles_pago[nivel].tipico_mxn`; `repartidores_recargo/alto_pct` = `efecto_pago_repartidores_pct.agrupado.recargo/alto.valor`; `pago_tope_mxn` = `niveles_pago[alto].hasta_mxn`. Por zona: `funcion_ratio.base_por_hora["0".."23"]`, `funcion_ratio.horas_pico`, `pendiente_pico_por_mm_h.valor`, `pendiente_fuera_pico_por_mm_h.valor`, `zonas_secundarias`; `funcion_ratio` nulo → `ReferenciaInvalida`.

Excel: `ZONE_INFO` (`ZONE`, `LATITUDE_CENTER`, `LONGITUDE_CENTER`) y `ZONE_POLYGONS` (`ZONE_NAME`, `GEOMETRY_WKT`), `openpyxl` en solo lectura. Reparación: si el WKT no termina en `"))"`, quitar el último par incompleto, cerrar el anillo con el primer punto, `"))"`, y exigir `is_valid`; marcar `reparada=True`. Punto de consulta: el centroide de `ZONE_INFO` si `poligono.contains(punto)`, si no `poligono.representative_point()`. Nombres normalizados a NFC (`unicodedata.normalize`).

- [ ] **Step 1: Pruebas rojas** (archivos reales del repo):
  - `test_parametros_reales`: corte 1.8, p80 ≈ 18.83, normal 54.5, recargo 72.6 y +55.09 %, alto 85.7 y +103.87 %, tope 97.0; 14 funciones con 24 horas.
  - `test_json_que_no_cumple_el_esquema` (quitar `zonas`) y `test_version_esquema_3` → `ReferenciaInvalida`.
  - `test_reparar_wkt_cortados`: Santiago y Carretera Nacional `reparada=True`, `is_valid`; las otras 12 `reparada=False`.
  - `test_punto_de_consulta_dentro_del_poligono` para las 14 (Santiago usa punto interior).
  - `test_wkt_ilegible_falla_nombrando_la_zona` (texto basura en una copia temporal del Excel).
  - `test_nombres_nfd_casan_con_nfc` (Review Focus).
- [ ] **Step 2:** → FAIL. **Step 3:** implementar. **Step 4:** → PASS.
- [ ] **Step 5: Revisión §4 y commit:** `feat: load module 1 parameters and zone polygons`.

---

### Task 7: Adaptadores de pronóstico (Open-Meteo, repetición, respaldo)

Cumple: spec §2 (2a), §6.4, §7 (Open-Meteo falla). Capa: adaptadores.
Constantes nuevas: `VARIABLE_HORARIA = "precipitation"`, `HORAS_EXTRA_RESPALDO = 3`, `DESFASE_MONTERREY_S = -21600`, `UNIDAD_MM = "mm"`, `ZONAS_ESPERADAS = 14`, `CODIGOS_REINTENTABLES = frozenset({429, 500, 502, 503, 504})`, columnas de `RAW_DATA`.

**Files:**
- Create: `.../adaptadores/open_meteo.py`, `.../adaptadores/repeticion_excel.py`, `.../adaptadores/respaldo.py`
- Test: `modulo2_motor_alertas/tests/adaptadores/servidor_clima.py` (servidor `http.server` local en un hilo, respuestas programables), `test_open_meteo.py`, `test_repeticion_excel.py`, `test_respaldo.py`

**Interfaces:**
- Produces: `OpenMeteo(ajustes: AjustesOpenMeteo)` con `AjustesOpenMeteo(url, zona_horaria, tiempo_espera_s, reintentos)`; `RepeticionExcel(ruta_excel: Path, zona_horaria: ZoneInfo)`; `ConRespaldo(fuente: FuentePronostico)`. Los tres implementan `FuentePronostico`.

Open-Meteo: un `GET` con `latitude`/`longitude` (listas separadas por comas en el orden de `zonas`), `hourly=precipitation`, `timezone=<zona_horaria>`, `forecast_hours = len(horas) + HORAS_EXTRA_RESPALDO (3) + 1`. Valida: lista de 14 elementos, `utc_offset_seconds == -21600`, `hourly_units.precipitation == "mm"`, todas las horas pedidas presentes y no nulas; si no, `PronosticoNoDisponible`. Asigna por posición. La celda devuelta se pasa por point-in-polygon con `shapely` contra `zona.poligono_wkt`; si cae fuera, `logging.warning` con zona y coordenada (no reasigna). Reintenta `reintentos` veces ante timeout, `URLError`, 429 y 5xx. Devuelve **todas** las horas recibidas (para el respaldo), `origen=VIVO`.
RepeticionExcel: lee `RAW_DATA` una vez (`pandas.read_excel`, columnas `DATE`, `HOUR`, `ZONE`, `PRECIPITATION_MM`); hora faltante → `PronosticoNoDisponible`; `origen=REPETICION`.
ConRespaldo: guarda el último `Pronostico` válido en memoria; ante `PronosticoNoDisponible` devuelve ese con `origen=RESPALDO` si contiene todas las horas pedidas para las 14 zonas; si no, relanza.

- [ ] **Step 1: Pruebas rojas:**
  - `test_respuesta_buena_asigna_por_posicion` (14 zonas, valor de la etiqueta H).
  - `test_rechaza_respuesta_invalida` (parametrizada: 13 elementos, offset −18000, unidad `"inch"`, hora faltante, **`null` en precipitación**) → `PronosticoNoDisponible`.
  - `test_reintenta_y_luego_falla` (500 tres veces con `reintentos=2` → 3 llamadas y `PronosticoNoDisponible`), `test_400_no_se_reintenta_y_falla`, `test_timeout`.
  - `test_celda_fuera_de_la_zona_avisa` (`caplog` con "Independencia").
  - `test_repeticion_12_marzo_19h` (mm igual en las 14 zonas = `RAW_DATA`), `test_repeticion_fuera_de_marzo`.
  - `test_respaldo_usa_el_ultimo_valido`, `test_respaldo_sin_cobertura_relanza`.
  - `@pytest.mark.red test_open_meteo_real_responde_14_zonas`.
- [ ] **Step 2:** → FAIL. **Step 3:** implementar. **Step 4:** → PASS.
- [ ] **Step 5: Revisión §4 y commit:** `feat: add open-meteo, replay and fallback forecast sources`.

---

### Task 8: Notificador, reloj y registro

Cumple: spec §6.3 (`Notificador`, `Reloj`, `Registro`), §7 (auditoría); formato de `motor_decision.md` "Forma del mensaje". Capa: adaptadores.
Constantes nuevas: las plantillas de cada línea del mensaje, `SIN_SECUNDARIAS = "ninguna"`, `SEPARADOR_SECUNDARIAS = ", "`, `MINUTOS_ANTES_EN_REPETICION = 30`, `SEGUNDOS_POR_MINUTO = 60`, `CODIFICACION_LOG = "utf-8"`.

**Files:**
- Create: `.../adaptadores/notificador_log.py`, `.../adaptadores/reloj.py`, `.../adaptadores/registro_jsonl.py`
- Test: `modulo2_motor_alertas/tests/adaptadores/test_notificador_log.py`, `test_reloj.py`, `test_registro_jsonl.py`

**Interfaces:**
- Produces: `NotificadorLog(registrador: logging.Logger)` implementa `Notificador` y expone `texto(grupo: GrupoAvisos) -> str`; escribe el texto con `registrador.info`. `RelojSistema(zona_horaria)`; `RelojRepeticion(objetivo: datetime)` devuelve `objetivo − 30 min` (simula revisar media hora antes); `PausaSistema` (`time.sleep(minutos × 60)`). `RegistroJsonl(ruta: Path)` añade una línea JSON por `EntradaRegistro` (claves: `revision_en`, `hora_objetivo`, `origen`, `zona`, `mm`, `ratio`, `nivel`, `accion`, `motivo`, `evento`), crea la carpeta si falta.

Texto exacto por aviso (bloques separados por una línea en blanco; mm con 1 decimal, ratio `~` con 1 decimal, MXN enteros; "en la próxima hora" si `horizonte_h == 1`, si no "en las próximas {n} horas"):

```
Zona: {zona}
Precipitación esperada: {mm:.1f} mm/hr en la próxima hora
Riesgo: ALTO (ratio proyectado ~{ratio:.1f} basado en histórico)
Acción recomendada: subir earnings de {de} a {a} MXN en los próximos {minutos} min
Zonas secundarias a monitorear: {secundarias unidas por ", " | ninguna}
```
- `MEDIO` (abre): `Riesgo: MEDIO (…)` y `Acción recomendada: mantener earnings en {de} MXN y vigilar la próxima hora`.
- `escala`: `Riesgo: ALTO, antes MEDIO (ratio proyectado ~{ratio:.1f} basado en histórico)`.
- `cierra`: `Precipitación esperada: 0.0 mm/hr …`, `Riesgo: termina la alerta`, `Acción recomendada: volver earnings de {de} a {a} MXN`, sin línea de secundarias.

- [ ] **Step 1: Pruebas rojas:** `test_texto_abre_alto` (Santiago 7.2 mm, ~2.4, de 55 a 74, 30 min, "Carretera Nacional" — idéntico al ejemplo de `motor_decision.md`), `test_texto_abre_medio`, `test_texto_escala`, `test_texto_sube`, `test_texto_cierra`, `test_texto_horizonte_3`, `test_secundarias_vacias_dice_ninguna`, `test_grupo_de_dos_zonas_un_solo_mensaje`; `test_reloj_repeticion`; `test_registro_una_linea_json_por_entrada`.
- [ ] **Step 2:** → FAIL. **Step 3:** implementar. **Step 4:** → PASS.
- [ ] **Step 5: Revisión §4 y commit:** `feat: add log notifier, clocks and audit log`.

---

### Task 9: Composición y CLI

Cumple: spec §5 (los tres comandos), §6.1 (composición), §6.6 (paso 0 al arrancar), §7 (códigos de salida). Capa: composición + entrada.
Constantes nuevas: `SALIDA_OK = 0`, `SALIDA_SIN_DATO = 1`, `SALIDA_INVALIDA = 2`, `RUTA_ENV = "modulo2_motor_alertas/.env"`, `RUTA_ESQUEMA_MODULO1`, formatos de logging, plantilla del resumen de `repetir`.

**Files:**
- Create: `.../composicion.py`, `modulo2_motor_alertas/alertas.py`
- Test: `modulo2_motor_alertas/tests/test_composicion.py`

**Interfaces:**
- Consumes: todo lo anterior.
- Produces:
  - `Servicio(preparar: PrepararBase, revisar: RevisarZonas, despachar: DespacharAvisos, pausa: Pausa, frecuencia_min: float)` con `arrancar(self) -> ResumenPreparacion` (paso 0 = preparar + despachar pendientes) y `ciclo(self) -> ResultadoRevision` (revisar + despachar).
  - `construir_servicio(config: Configuracion, reloj: Reloj | None = None) -> Servicio` — `MODO=vivo`: `ConRespaldo(OpenMeteo)` y `ruta_bd`; `MODO=repeticion`: `RepeticionExcel` y `ruta_bd_repeticion` con `RelojRepeticion(fecha_repeticion)`.
  - `configurar_logging(config: Configuracion) -> None` — `StreamHandler(sys.stdout)` con formato `%(message)s` para el notificador y `%(levelname)s %(name)s: %(message)s` para el resto, nivel `NIVEL_LOG`.
  - `alertas.py`: `argparse` con `servir [--ciclos N]`, `revisar`, `repetir --desde AAAA-MM-DDTHH --hasta AAAA-MM-DDTHH`. Códigos: 0 ok; 1 revisión sin dato; 2 configuración o paso 0 inválidos (mensaje en una línea, sin traza). `servir` exige `MODO=vivo`. `repetir` borra y recrea `ruta_bd_repeticion`, hace el paso 0, recorre las horas con `RelojRepeticion` por hora y al final imprime `Resumen: N bloques = A aperturas + E escalamientos + S subidas + C cierres; R de T revisiones con salida`.

- [ ] **Step 1: Pruebas rojas:** `test_modo_vivo_usa_open_meteo_con_respaldo_y_bd_principal`, `test_modo_repeticion_usa_excel_y_bd_de_repeticion`, `test_arrancar_despacha_pendientes`, `test_servir_rechaza_modo_repeticion`.
- [ ] **Step 2:** → FAIL. **Step 3:** implementar. **Step 4:** → PASS; además `MODO=repeticion FECHA_REPETICION=2024-03-12T19 uv run python modulo2_motor_alertas/alertas.py revisar` muestra bloques con el formato del caso.
- [ ] **Step 5: README del Módulo 2** (`modulo2_motor_alertas/README.md`: qué hace, comandos, `.env`, modo repetición para la demo, limitaciones: polígonos cortados, lluvia sintética, entrega "al menos una vez") y sección corta en el `README.md` raíz.
- [ ] **Step 6: Revisión §4 y commit:** `feat: add alert service commands`.

---

### Task 10: Actualizar diagramas y documentos del Módulo 2

Cumple: spec §6.5 (modelo de datos actualizado) y coherencia de `docs/`. Sin código: no aplica TDD; verificación con archify.

**Files:**
- Modify: `modulo2_motor_alertas/docs/modelo-datos.archify.json` (si la Tarea 5 no lo cerró), `motor_decision.md` (sección "¿Cómo evitar…?": `mensajes` es outbox; "Forma del mensaje": la escribe `NotificadorLog`)
- Copy: los diagramas de arquitectura y secuencia de `.archify/` a `modulo2_motor_alertas/docs/` (`arquitectura.html`, `secuencia.html`)

- [ ] **Step 1:** actualizar textos; **Step 2:** `node <archify>/bin/archify.mjs finalize erd …` pasa `validate/deliver/check`; **Step 3:** commit `docs: update module 2 data model and diagrams`.

---

### Task 11: E2E, casos frontera y seguridad

Cumple: spec §8 completo y `quality-rules` §5. Herramienta E2E: `pytest` + `subprocess` sobre la CLI real (proyecto de línea de comandos), con `.env` temporal por prueba vía variables de entorno y el servidor `servidor_clima.py` de la Tarea 7 para el modo vivo.

**Files:**
- Create: `modulo2_motor_alertas/tests/e2e/conftest.py` (corre la CLI con `cwd` = raíz y `env` propio), `test_e2e_repetir.py`, `test_e2e_revisar.py`, `test_e2e_servir.py`, `test_e2e_seguridad.py` (todas `@pytest.mark.e2e`)

Casos (uno o más por caso de uso del spec §5):
- [ ] **Step 1: `repetir` de marzo completo** (`--desde 2024-03-01T00 --hasta 2024-03-30T23`): resumen `318 bloques = 140 aperturas + 6 escalamientos + 71 subidas + 101 cierres; 32 de 720 revisiones con salida`; los pagos "a" de los avisos `abre/escala/sube` en ALTO entre 61 y 97 con mediana 74; ninguna fila de `mensajes` con `enviado_en` nulo al terminar.
- [ ] **Step 2: `revisar` en repetición** (`2024-03-12T19` u otra hora con lluvia): salida con `Zona:`, `Riesgo:`, `Acción recomendada:`; código 0. Correrla dos veces → la segunda no imprime avisos nuevos.
- [ ] **Step 3: `revisar` en vivo** contra el servidor local: con lluvia → alerta y código 0; sin lluvia → "Sin cambios"; servidor caído → código 1, ninguna alerta cerrada, línea `sin_dato` en `motor.log`. **Paso 0:** sin base → se crea (14 zonas, 336 filas, `user_version == 1`); otra vez con una alerta abierta → sigue abierta.
- [ ] **Step 4: Outbox de punta a punta:** insertar a mano un mensaje pendiente (simula caída entre guardar y emitir) → `revisar` lo imprime al arrancar y queda con `enviado_en`.
- [ ] **Step 5: `servir --ciclos 2`** con `FRECUENCIA_MIN=0.001`: dos revisiones; el segundo ciclo con el servidor caído usa el respaldo (`origen=respaldo` en `motor.log`).
- [ ] **Step 6: Frontera:** `.env` con `HORIZONTE_H=4`, `RUTA_BD=../x.db`, `FECHA_REPETICION=2024-04-01T00` → código 2 y mensaje con la variable; JSON del Módulo 1 sin `zonas` → código 2 sin base a medias; Excel con WKT basura → código 2 nombrando la zona.
- [ ] **Step 7: Seguridad:** `TELEGRAM_BOT_TOKEN=secreto-de-prueba` en el entorno → no aparece en stdout, stderr ni `motor.log`; nombre de zona con comillas en una copia del JSON → se guarda y se lee (Tarea 5 ya cubre la unidad; aquí de punta a punta); `uv run pip-audit` sin vulnerabilidades.
- [ ] **Step 8:** `uv run pytest -m e2e -v` → todo PASS; `uv run pytest` → todo PASS. Pegar en el informe final la salida real.
- [ ] **Step 9: Revisión §4 y commit:** `test: add end-to-end and security tests for module 2`.

---

## Cobertura del spec

| Spec | Tareas |
|---|---|
| §2 entregables 2a/2b/2c | 7 / 2–3 / 9 |
| §2 objetivos: comandos, desacople, outbox, simulación de marzo, auditoría, falla del API | 9 / 4 / 4–5 / 11 / 8 / 7 |
| §3 restricciones (deps, idioma, sin archivo de constantes) | 1 y todas |
| §5 casos de uso | 9, 11 |
| §6.2 dominio | 2, 3 |
| §6.3 contratos | 4 (+ implementaciones 5–8) |
| §6.4 clima y polígonos | 6, 7 |
| §6.5 datos | 5, 10 |
| §6.6 paso 0 | 4, 5, 9 |
| §6.7 revisión y outbox | 4, 5 |
| §7 errores y auditoría | 1, 7, 8, 9, 11 |
| §8 pruebas | todas; 11 |
| §9 estructura y renombre | 1 |
