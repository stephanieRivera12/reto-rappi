# Módulo 2 · Cuatro niveles de riesgo — plan de implementación

> **For agentic workers:** REQUIRED SUB-SKILL: Use superpowers:subagent-driven-development (recommended) or superpowers:executing-plans to implement this plan task-by-task. Steps use checkbox (`- [ ]`) syntax for tracking.
>
> **quality-rules ACTIVADA.** Cada implementador y revisor carga y cumple la skill `quality-rules` (no pregunta). Cada tarea se hace con `mattpocock-skills:tdd` y termina con la revisión de la sección 4 de `quality-rules`, casilla por casilla. **Excepción acordada para este módulo:** no hay archivo `constantes.py`; las constantes con nombre van arriba del módulo que las usa.

**Goal:** El motor del Módulo 2 clasifica, guarda y avisa en cuatro niveles (BAJO / MEDIO / ALTO / CRITICO), cada uno activable desde el `.env`.

**Architecture:** Puertos y adaptadores que ya existen. El dominio (`tipos.py`, `proyeccion.py`, `decision.py`) gana el tipo `Riesgo` y las reglas generalizadas. Los adaptadores (configuración, SQLite, notificador de log) se ajustan a los cuatro valores. `composicion.py` pasa los riesgos de la configuración a la `Politica`.

**Tech Stack:** Python ≥ 3.15, pytest, SQLite (`sqlite3`), python-dotenv; uv para correr.

**Spec:** `docs/superpowers/specs/2026-12-14-modulo2-niveles-riesgo-design.md`

## Global Constraints

- Valores guardados de nivel (código, base, `.env`, JSON de avisos): `BAJO`, `MEDIO`, `ALTO`, `CRITICO`. El texto para personas dice `CRÍTICO`.
- Orden de los niveles: BAJO < MEDIO < ALTO < CRITICO (orden de declaración del enum).
- BAJO: hay lluvia y ratio < objetivo. MEDIO: objetivo ≤ ratio < corte (1.8). ALTO: ratio ≥ corte y pago sin tope ≤ tope (97 MXN). CRITICO: ratio ≥ corte y pago sin tope > tope. Sin lluvia: sin nivel.
- Un nivel desactivado se comporta como "sin nivel" en su rango: no abre ni escala.
- Variable `.env`: `NIVELES_RIESGO={"BAJO": true, "MEDIO": true, "ALTO": true, "CRITICO": true}`; si falta, los cuatro activos.
- El nivel y el pago de una alerta nunca bajan mientras siga lloviendo.
- No entra nada del Módulo 3 (LLM, Telegram, texto en lenguaje natural).
- Constantes con nombre arriba del módulo que las usa (sin `constantes.py`).

## Review Focus

1. **`.env` real con el JSON entre comillas simples:** python-dotenv debe entregar el JSON intacto → prueba en Tarea 5 que escribe un `.env` temporal y pasa por `leer_entorno` + `cargar_configuracion`.
2. **Base existente en `user_version` 2 con alertas abiertas y mensajes pendientes:** la migración 003 conserva filas, ids e índice único, y deja las claves foráneas encendidas → prueba en Tarea 4.
3. **Alerta abierta en un nivel que después se desactiva** (BAJO abierta, BAJO desactivado, sigue lloviendo poco): la alerta queda abierta sin avisos y cierra en silencio al secar → prueba en Tarea 3.
4. **CRITICO desactivado con ratio por encima del tope:** por el spec no hay nivel (ni alerta) → prueba en Tarea 2 que fija ese comportamiento y lo deja visible.
5. **ALTO cuyo pago redondeado da 97 sin pasar del tope sin redondear** (p. ej. 96.75): sigue siendo ALTO, no CRITICO → prueba en Tarea 2.

---

### Task 1: Tipo de riesgo en el dominio

**Spec:** "Tipo `Riesgo`", "Niveles" (orden y valores). **Capa:** dominio.

**Files:**
- Modify: `modulo2_motor_alertas/motor_alertas/dominio/tipos.py` (`NivelRiesgo`, `Politica`; nuevo `Riesgo`)
- Create: `modulo2_motor_alertas/tests/dominio/test_tipos.py`

**Interfaces:**
- Produces:
  - `NivelRiesgo(StrEnum)`: `BAJO = "BAJO"`, `MEDIO = "MEDIO"`, `ALTO = "ALTO"`, `CRITICO = "CRITICO"`, en ese orden.
  - `NivelRiesgo.supera(self, otro: NivelRiesgo) -> bool` (estrictamente mayor por orden de declaración).
  - `NivelRiesgo.sube_pago -> bool` (propiedad; `True` en ALTO y CRITICO).
  - `@dataclass(frozen=True, slots=True) class Riesgo: nivel: NivelRiesgo; activo: bool`
  - `RIESGOS_TODOS_ACTIVOS: tuple[Riesgo, ...]` (los cuatro en orden, activos).
  - `Politica.riesgos: tuple[Riesgo, ...] = RIESGOS_TODOS_ACTIVOS` (último campo, con valor por omisión, para no romper las construcciones posicionales existentes).
  - `Politica.esta_activo(self, nivel: NivelRiesgo) -> bool`.

- [ ] **Step 0: Rama y spec.** `git switch -c modulo2-niveles-riesgo` desde `main`; commit del spec y de este plan con la skill `conventional-commits` (`docs: add module 2 risk levels design and plan`).

- [ ] **Step 1: Pruebas que fallan** en `tests/dominio/test_tipos.py`:

```python
def test_orden_de_los_niveles():
    assert list(NivelRiesgo) == [NivelRiesgo.BAJO, NivelRiesgo.MEDIO, NivelRiesgo.ALTO, NivelRiesgo.CRITICO]
    assert NivelRiesgo.CRITICO.supera(NivelRiesgo.ALTO)
    assert NivelRiesgo.MEDIO.supera(NivelRiesgo.BAJO)
    assert not NivelRiesgo.ALTO.supera(NivelRiesgo.ALTO)
    assert not NivelRiesgo.BAJO.supera(NivelRiesgo.CRITICO)

def test_solo_alto_y_critico_suben_pago():
    assert [n for n in NivelRiesgo if n.sube_pago] == [NivelRiesgo.ALTO, NivelRiesgo.CRITICO]

def test_politica_por_omision_tiene_los_cuatro_activos():
    politica = Politica(Percentil.P80, 1, Mxn(5.0), 30)
    assert all(politica.esta_activo(n) for n in NivelRiesgo)

def test_politica_con_bajo_desactivado():
    riesgos = tuple(Riesgo(n, n is not NivelRiesgo.BAJO) for n in NivelRiesgo)
    politica = Politica(Percentil.P80, 1, Mxn(5.0), 30, riesgos)
    assert not politica.esta_activo(NivelRiesgo.BAJO)
    assert politica.esta_activo(NivelRiesgo.MEDIO)
```

- [ ] **Step 2:** `uv run pytest modulo2_motor_alertas/tests/dominio/test_tipos.py -v` → FAIL (`BAJO` no existe).
- [ ] **Step 3: Implementar** las interfaces de arriba en `tipos.py`. `supera` compara posiciones en `tuple(NivelRiesgo)`.
- [ ] **Step 4:** `uv run pytest modulo2_motor_alertas/tests -v` → PASS (las pruebas viejas no cambian: los valores MEDIO/ALTO siguen iguales).
- [ ] **Step 5: Revisión** `quality-rules` §4.
- [ ] **Step 6: Commit** (`feat: add four risk levels and risk activation to the domain`).

---

### Task 2: Clasificación en la proyección

**Spec:** "Niveles" (BAJO y CRITICO), "Tipo `Riesgo`" (desactivado = sin nivel). **Capa:** dominio.

**Files:**
- Modify: `modulo2_motor_alertas/motor_alertas/dominio/proyeccion.py` (`_nivel`, `proyectar`)
- Test: `modulo2_motor_alertas/tests/dominio/test_proyeccion.py`

**Interfaces:**
- Consumes: Task 1 (`NivelRiesgo`, `Politica.esta_activo`, `NivelRiesgo.sube_pago`).
- Produces: `proyectar(zona, entrada) -> Proyeccion` sin cambio de firma. Con lluvia, `Proyeccion.nivel` puede ser cualquiera de los cuatro o `None` (nivel desactivado). `Proyeccion.pago` existe solo si `nivel.sube_pago`; en CRITICO vale el tope.

- [ ] **Step 1: Pruebas que fallan.**
  - En `test_niveles_en_la_frontera` (referencia simple: base 0.5, pendiente 0.5, corte 2.0, objetivo 1.0) cambiar `(0.99, None)` por `(0.99, NivelRiesgo.BAJO)` y añadir `(3.9, NivelRiesgo.ALTO)` (pago sin tope ≈ 96.75; **Review Focus 5**) y `(4.0, NivelRiesgo.CRITICO)` (pago sin tope ≈ 98.09).
  - `test_critico_recomienda_el_tope`: referencia simple, `mm=4.0` → `nivel is CRITICO` y `pago == referencia.parametros.pago_tope_mxn`.
  - `test_bajo_no_recomienda_pago`: `mm=0.5` → `nivel is BAJO`, `pago is None`.
  - `test_nivel_desactivado_no_da_nivel` (parametrizada): con `riesgos` que desactivan solo BAJO, `mm=0.5` → `None`; solo CRITICO, `mm=4.0` → `None` y `pago is None` (**Review Focus 4**); solo MEDIO, `mm=2.0` → `None`.
  - `test_sin_lluvia_es_seca` sigue igual (sin lluvia → `None`, también con BAJO activo).
  - `_entrada`/`_politica` del archivo aceptan `riesgos` opcional.
- [ ] **Step 2:** `uv run pytest modulo2_motor_alertas/tests/dominio/test_proyeccion.py -v` → FAIL.
- [ ] **Step 3: Implementar.** `_nivel(ratio, contexto) -> NivelRiesgo`: ratio < objetivo → BAJO; < corte → MEDIO; si `_pago_sin_tope(faltan_pct, p) > p.pago_tope_mxn` → CRITICO; si no ALTO. El cálculo de `faltan_pct` vive en un solo lugar y lo comparten `_nivel` y `pago_recomendado` (DRY). `proyectar` pasa el nivel por `politica.esta_activo` (inactivo → `None`) y pide el pago solo si `nivel.sube_pago`.
- [ ] **Step 4:** `uv run pytest modulo2_motor_alertas/tests/dominio -v` → PASS.
- [ ] **Step 5: Revisión** `quality-rules` §4.
- [ ] **Step 6: Commit** (`feat: classify projections as low and critical risk`).

---

### Task 3: Reglas de la alerta con cuatro niveles

**Spec:** "Reglas de la alerta". **Capa:** dominio.

**Files:**
- Modify: `modulo2_motor_alertas/motor_alertas/dominio/decision.py`
- Test: `modulo2_motor_alertas/tests/dominio/test_decision.py`

**Interfaces:**
- Consumes: Tasks 1–2.
- Produces: `decidir_zona(abierta, contexto) -> Decision` sin cambio de firma. `TipoAviso` y `Accion` no cambian.

Tabla de reglas resultante (orden = prioridad):

| Condición | Constructor | Aviso |
|---|---|---|
| sin alerta y proyección con nivel | `_abrir` | ABRE |
| abierta y `proyeccion.nivel.supera(abierta.nivel)` | `_escalar` | ESCALA, `nivel_anterior = abierta.nivel`, `pago_de = abierta.earnings_mxn` o el pago normal si es `None`, `pago_a = proyeccion.pago` |
| abierta en ALTO, proyección ALTO y pago ≥ earnings + paso | `_subir` | SUBE |
| abierta con `nivel.sube_pago` y seca | `_cerrar_con_aviso` | CIERRA (de earnings a normal) |
| abierta sin `nivel.sube_pago` y seca | `_cerrar_sin_aviso` | ninguno |
| abierta en ALTO con proyección ALTO | nada (`MOTIVO_SUBE_MENOS_DEL_PASO`) | ninguno |
| abierta | nada (`MOTIVO_SIN_CAMBIO`: el nivel y el pago no bajan mientras siga lloviendo) | ninguno |
| siempre | nada (`MOTIVO_SIN_RIESGO`) | ninguno |

Los textos de `MOTIVO_*` que nombran "MEDIO a ALTO" pasan a decir que el nivel sube; `MOTIVO_CIERRA_MEDIO` pasa a `MOTIVO_CIERRA_SIN_PAGO`.

- [ ] **Step 1: Pruebas que fallan** (las existentes se conservan; nuevas):
  - `test_abre_bajo_sin_pago`: proyección BAJO → ABRIR, aviso ABRE nivel BAJO, `pago_a is None`, `alerta.earnings_mxn is None`.
  - `test_escala_de_bajo_a_medio`: aviso ESCALA, `(nivel, nivel_anterior) == (MEDIO, BAJO)`, `pago_a is None`.
  - `test_escala_salta_niveles_de_bajo_a_alto`: `(ALTO, BAJO)`, `(pago_de, pago_a) == (55.0, 74.0)`, alerta con earnings 74.
  - `test_escala_de_alto_a_critico_parte_del_pago_ya_subido`: abierta ALTO con 80 → proyección CRITICO con 97 → `(pago_de, pago_a) == (80.0, 97.0)`, `nivel_anterior is ALTO`.
  - `test_critico_no_regresa_a_alto` y `test_medio_no_regresa_a_bajo`: acción NADA, sin aviso, alerta intacta.
  - `test_critico_con_critico_no_avisa_sube`: abierta CRITICO 97 → proyección CRITICO 97 → NADA.
  - `test_cierra_critico_avisa_de_97_a_55`.
  - `test_cierra_bajo_sin_aviso`.
  - `test_bajo_abierta_con_nivel_desactivado_sigue_igual_y_cierra_sin_aviso` (**Review Focus 3**): abierta BAJO + proyección con lluvia y `nivel=None` → NADA; luego seca → CERRAR sin aviso.
- [ ] **Step 2:** `uv run pytest modulo2_motor_alertas/tests/dominio/test_decision.py -v` → FAIL.
- [ ] **Step 3: Implementar** la tabla. Las condiciones se apoyan en `supera` y `sube_pago`, sin listas de niveles quemadas.
- [ ] **Step 4:** `uv run pytest modulo2_motor_alertas/tests -v` → PASS.
- [ ] **Step 5: Revisión** `quality-rules` §4.
- [ ] **Step 6: Commit** (`feat: escalate and close alerts across four risk levels`).

---

### Task 4: Migración SQLite 003

**Spec:** "Lo que toca → SQLite". **Capa:** adaptador (persistencia).

**Files:**
- Create: `modulo2_motor_alertas/motor_alertas/adaptadores/sqlite/migraciones/003_cuatro_niveles.sql`
- Modify: `modulo2_motor_alertas/motor_alertas/adaptadores/sqlite/esquema.py` (`_aplicar`)
- Test: `modulo2_motor_alertas/tests/adaptadores/test_sqlite.py`

**Interfaces:**
- Produces: `SqliteEsquema.migrar() -> int` devuelve `3`. `alertas.nivel` acepta `BAJO`, `MEDIO`, `ALTO`, `CRITICO`.

- [ ] **Step 1: Pruebas que fallan:**
  - `test_migrar_llega_a_la_version_3`.
  - `test_alertas_acepta_los_cuatro_niveles_y_rechaza_otro` (inserta `BAJO` y `CRITICO`; `OTRO` → `sqlite3.IntegrityError`).
  - `test_migrar_desde_la_version_2_conserva_alertas_mensajes_e_indice` (**Review Focus 2**): aplica solo 001 y 002 (base en `user_version = 2`), inserta una alerta abierta ALTO y un mensaje pendiente que la referencia, migra; misma alerta con su id, mensaje intacto, una segunda alerta abierta en la misma zona → `IntegrityError` (índice `una_abierta_por_zona`), `PRAGMA foreign_keys` = 1 en una conexión nueva y `PRAGMA foreign_key_check` vacío.
  - `test_guardar_y_leer_alerta_critico` con el repositorio de alertas (ida y vuelta de `NivelRiesgo.CRITICO`), y lo mismo con un aviso CRITICO en `aviso_json`.
- [ ] **Step 2:** `uv run pytest modulo2_motor_alertas/tests/adaptadores/test_sqlite.py -v` → FAIL.
- [ ] **Step 3: Implementar.**
  - `003`: el procedimiento de SQLite para cambiar un `CHECK`: crear `alertas_nueva` con las mismas columnas y el `CHECK (nivel IN ('BAJO', 'MEDIO', 'ALTO', 'CRITICO'))`, copiar las filas, `DROP TABLE alertas`, renombrar y volver a crear `una_abierta_por_zona`.
  - `_aplicar`: apaga `foreign_keys` antes de `BEGIN IMMEDIATE`, corre el script y `user_version` sin cerrar la transacción, ejecuta `PRAGMA foreign_key_check` (si devuelve filas: `ROLLBACK` y error que nombre la migración), hace `COMMIT` y vuelve a encender `foreign_keys` en un `finally`.
- [ ] **Step 4:** `uv run pytest modulo2_motor_alertas/tests -v` → PASS.
- [ ] **Step 5: Revisión** `quality-rules` §4.
- [ ] **Step 6: Commit** (`feat: allow four risk levels in the alerts table`).

---

### Task 5: Variable `NIVELES_RIESGO`

**Spec:** "Tipo `Riesgo`" (configuración y validación). **Capas:** adaptador (configuración) y composición.

**Files:**
- Modify: `modulo2_motor_alertas/motor_alertas/adaptadores/configuracion.py`
- Modify: `modulo2_motor_alertas/motor_alertas/composicion.py` (`_politica`)
- Modify: `modulo2_motor_alertas/.env.example` (sección "Política del motor")
- Test: `modulo2_motor_alertas/tests/adaptadores/test_configuracion.py`, `modulo2_motor_alertas/tests/test_composicion.py`

**Interfaces:**
- Consumes: Task 1 (`Riesgo`, `RIESGOS_TODOS_ACTIVOS`).
- Produces: `VAR_NIVELES_RIESGO = "NIVELES_RIESGO"`; `Configuracion.riesgos: tuple[Riesgo, ...]` (en el orden de `NivelRiesgo`); `_politica(config)` pasa `config.riesgos`.

Mensajes de error exactos (todos con el prefijo `NIVELES_RIESGO: ` que ya pone `_invalida`):
- `"no es un JSON válido"`
- `"debe ser un objeto con los niveles BAJO, MEDIO, ALTO, CRITICO"`
- `"nivel desconocido '{nivel}'"`
- `"faltan los niveles {lista}"`
- `"el valor de {nivel} debe ser true o false"`

- [ ] **Step 1: Pruebas que fallan** en `test_configuracion.py`:
  - `test_sin_niveles_riesgo_quedan_los_cuatro_activos` → `config.riesgos == RIESGOS_TODOS_ACTIVOS`.
  - `test_niveles_riesgo_con_bajo_desactivado`.
  - `test_niveles_riesgo_invalidos` parametrizada, uno por mensaje: `'{"BAJO": true'`, `'[true]'`, `'{"BAJO": true, "MEDIO": true, "ALTO": true, "CRITICO": true, "EXTREMO": true}'`, `'{"BAJO": true}'`, `'{"BAJO": 1, "MEDIO": true, "ALTO": true, "CRITICO": true}'`, `'{"BAJO": "true", ...}'` → `ConfiguracionInvalida` con el texto exacto.
  - `test_env_con_json_entre_comillas_simples` (**Review Focus 1**): escribe en `tmp_path/.env` la línea `NIVELES_RIESGO='{"BAJO": false, "MEDIO": true, "ALTO": true, "CRITICO": true}'` más las variables mínimas, pasa por `leer_entorno` + `cargar_configuracion` → BAJO inactivo.
  - En `test_composicion.py`: la `Politica` armada lleva `config.riesgos`.
- [ ] **Step 2:** `uv run pytest modulo2_motor_alertas/tests/adaptadores/test_configuracion.py modulo2_motor_alertas/tests/test_composicion.py -v` → FAIL.
- [ ] **Step 3: Implementar** un validador `_riesgos_validos(variable)` al estilo de los demás (`json.loads`; un `bool` real, no `1` ni `"true"`) y la lectura opcional de la variable (si falta → `RIESGOS_TODOS_ACTIVOS`). En `.env.example`, comentario de una línea y `NIVELES_RIESGO='{"BAJO": true, "MEDIO": true, "ALTO": true, "CRITICO": true}'`.
- [ ] **Step 4:** `uv run pytest modulo2_motor_alertas/tests -v` → PASS.
- [ ] **Step 5: Revisión** `quality-rules` §4.
- [ ] **Step 6: Commit** (`feat: configure active risk levels with NIVELES_RIESGO`).

---

### Task 6: Texto del aviso en el log

**Spec:** "Lo que toca → Notificador de log". **Capa:** adaptador (salida).

**Files:**
- Modify: `modulo2_motor_alertas/motor_alertas/adaptadores/notificador_log.py`
- Test: `modulo2_motor_alertas/tests/adaptadores/test_notificador_log.py`

**Interfaces:**
- Consumes: Task 1.
- Produces: `NotificadorLog.texto(grupo) -> str` sin cambio de firma.

Texto exacto nuevo:
- `ETIQUETAS_NIVEL`: `CRITICO` → `"CRÍTICO"`; los demás, su valor.
- `ACCION_SUBIR_TOPE = "Acción recomendada: subir earnings de {de:.0f} a {a:.0f} MXN (tope histórico) en los próximos {minutos} min"`

- [ ] **Step 1: Pruebas que fallan:**
  - `test_bajo_se_redacta_como_vigilar`: línea `Riesgo: BAJO (ratio proyectado ~1.3 basado en histórico)` y `Acción recomendada: mantener earnings en 55 MXN y vigilar la próxima hora`.
  - `test_critico_dice_critico_con_acento_y_tope`: `Riesgo: CRÍTICO (...)` y `Acción recomendada: subir earnings de 55 a 97 MXN (tope histórico) en los próximos 30 min`.
  - `test_escala_de_alto_a_critico`: `Riesgo: CRÍTICO, antes ALTO (...)`.
  - `test_cierra_critico`: `Acción recomendada: volver earnings de 97 a 55 MXN`.
- [ ] **Step 2:** `uv run pytest modulo2_motor_alertas/tests/adaptadores/test_notificador_log.py -v` → FAIL.
- [ ] **Step 3: Implementar.** `_accion` decide por `nivel.sube_pago` (no por `is MEDIO`) y usa `ACCION_SUBIR_TOPE` en CRITICO; `_riesgo` usa `ETIQUETAS_NIVEL` para `nivel` y `anterior`.
- [ ] **Step 4:** `uv run pytest modulo2_motor_alertas/tests -v` → PASS.
- [ ] **Step 5: Revisión** `quality-rules` §4.
- [ ] **Step 6: Commit** (`feat: write low and critical risk notices`).

---

### Task 7: E2E, seguridad y documentación

**Spec:** todos los casos de uso; "Lo que toca → Documentación". **Herramienta E2E:** pytest con el CLI real por `subprocess` (`tests/e2e/conftest.py`, marca `e2e`), como en el resto del módulo.

**Files:**
- Modify: `modulo2_motor_alertas/tests/e2e/test_e2e_repetir.py`, `test_e2e_revisar.py`, `test_e2e_frontera.py`, `test_e2e_seguridad.py`
- Modify: `modulo2_motor_alertas/docs/motor_decision.md` (§3, §4, §5, simulación de marzo), `modulo2_motor_alertas/README.md`, `README.md` (raíz, "Cómo decide"), `modulo2_motor_alertas/docs/modelo-datos.archify.json` y su SVG exportado con la skill `archify`

Casos de uso y su E2E:

| Caso de uso | Prueba |
|---|---|
| Marzo completo con los cuatro niveles | `test_marzo_completo_da_las_cifras_de_aceptacion` con el `RESUMEN_ESPERADO` nuevo, y `test_zona_horas_de_marzo_en_el_registro_por_nivel` que fija los cuatro conteos |
| BAJO abre y avisa | `test_revisar_en_repeticion_con_llovizna_avisa_bajo` (hora de marzo con lluvia baja; stdout contiene `Riesgo: BAJO`) |
| CRÍTICO avisa el tope | `test_revisar_con_lluvia_fuerte_avisa_critico` (servidor de clima local con mm alto en una zona; stdout contiene `Riesgo: CRÍTICO` y `(tope histórico)`) |
| Escalamiento en varios niveles | `test_misma_zona_escala_de_bajo_a_alto` (dos `revisar` seguidas con lluvia creciente en el servidor local) |
| Desactivar BAJO | `test_marzo_con_bajo_desactivado_no_emite_bajo` (`NIVELES_RIESGO` con BAJO en `false`; ningún aviso en `mensajes` con nivel BAJO) |
| Actualizar una base vieja | `test_base_en_version_2_migra_al_arrancar` (base de la versión 2 con una alerta abierta → `revisar` sale con 0 y la alerta sigue) |

Frontera y seguridad:
- `test_e2e_frontera.py`: añadir `NIVELES_RIESGO` mal formado, nivel desconocido y valor no booleano a los casos de `test_configuracion_invalida_sale_con_2_y_nombra_la_variable`.
- `test_e2e_seguridad.py`: `NIVELES_RIESGO` con texto de inyección SQL como clave (`{"BAJO'); DROP TABLE alertas;--": true, ...}`) → sale con 2 y la tabla `alertas` sigue; JSON de 1 MB → sale con 2 sin traza de Python en stderr. Volver a correr `test_pip_audit_no_encuentra_vulnerabilidades`.

- [ ] **Step 1:** Escribir las pruebas E2E nuevas; correr `uv run pytest -m e2e modulo2_motor_alertas/tests/e2e -v` → las nuevas fallan donde falta comportamiento.
- [ ] **Step 2:** Correr `MODO=repeticion uv run python modulo2_motor_alertas/alertas.py repetir --desde 2024-03-01T00 --hasta 2024-03-30T23` en un escenario limpio, anotar el resumen real y los conteos por nivel, y fijarlos en `test_e2e_repetir.py` (las zona-horas evaluadas no dependen de las alertas: ALTO + CRITICO debe dar 283 y MEDIO 63, como hoy; si no, se investiga antes de fijarlo. Los avisos y pagos de `test_pagos_a_de_los_avisos_en_alto...` sí pueden cambiar y se vuelven a fijar).
- [ ] **Step 3:** `uv run pytest -m "e2e or not e2e" -v` (todo, menos `red`) → PASS. Pegar en el informe el resultado real.
- [ ] **Step 4: Documentación.** `motor_decision.md`: §3 con los cuatro niveles y `NIVELES_RIESGO`; §5 aclara que CRITICO es la última fila de la tabla (ratio ~3.73 o más); §4 con la tabla de reglas de la Tarea 3; simulación de marzo con las cifras del paso 2. READMEs: "Cómo decide" con los cuatro niveles y la variable. `modelo-datos.archify.json`: `nivel ∈ {BAJO, MEDIO, ALTO, CRITICO}` y la nota de reglas; reexportar el SVG del modelo de datos.
- [ ] **Step 5: Revisión** `quality-rules` §4 y §5 (cada caso de uso con su E2E, frontera, seguridad).
- [ ] **Step 6: Commit** (`test: cover four risk levels end to end` y `docs: document four risk levels in module 2`).
