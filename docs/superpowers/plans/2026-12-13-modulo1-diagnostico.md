# Módulo 1 · Diagnóstico Operacional — Plan de implementación

> **For agentic workers:** REQUIRED SUB-SKILL: Use superpowers:subagent-driven-development (recommended) or superpowers:executing-plans to implement this plan task-by-task. Steps use checkbox (`- [ ]`) syntax for tracking.

**Goal:** Un script reproducible (`modulo1_diagnostico/diagnostico.py`) que responde P1–P5 y H-A, dibuja una gráfica por hallazgo, valida sus afirmaciones y sus gráficas contra el Excel, escribe `parametros_modulo2.json` validado contra un esquema y genera `reporte.html`, un reporte estático tipo dashboard cuya primera página es el resumen de hallazgos.

**Architecture:** Un solo archivo con configuración, estado (`hallazgos`, `conclusiones`, `datos_fig`, `figs`), utilidades, carga y una función por etapa; `cierre()` escribe el JSON (con `contrato_modulo2/`), el resumen y el reporte. Las pruebas importan el script, llaman a `ejecutar()` una vez y comprueban texto, figuras y números contra el Excel (spec 8.1). `contrato_modulo2/` sigue `quality-rules` (spec 8.2).

**Tech Stack:** Python 3.15 con uv · pandas, numpy, scipy, statsmodels, matplotlib, seaborn, openpyxl · jsonschema · pytest, pip-audit. Sin dependencias nuevas: el HTML se arma con la biblioteca estándar.

**Spec:** `docs/superpowers/specs/2026-12-13-modulo1-diagnostico-design.md` (cómo se construye) y `plan_analisis.md` (qué se analiza; fuente de verdad).

## Global Constraints

- Python 3.15, `uv`, `.venv`; se ejecuta con `uv run`.
- Idioma: español en código, reporte, pruebas y documentos; mensajes de commit en inglés, estilo `conventional-commits`, sin ninguna línea de atribución a una IA. **Antes de cada commit se pregunta a la persona.**
- `quality-rules` completa solo en `contrato_modulo2/` (no cambia en este plan).
- Al terminar cada tarea: notificación push "Se implementó la tarea: <nombre>" + resumen de ≤ 15 palabras.
- Cada etapa (Tareas 3–9) se muestra a la persona (figuras + conclusiones en consola) antes de seguir.
- Ningún parámetro del análisis fuera del bloque de configuración; ningún número escrito a mano en conclusiones, `resumen_plantilla.md` ni `reporte_plantilla.html`.
- **El rango normal de earnings se estima con el Excel** (plan 1.4): no hay constantes con 49.0, 52.6 ni 60.0. Los **cortes entre niveles de pago** (64.0 y 79.5 MXN) siguen en la configuración *(decisión del constructor, corregible por la persona)*.
- IC: bootstrap **por día** (2,000 remuestreos, 95 %, semilla de configuración) o errores **agrupados por fecha**; con menos de 5 días distintos, valor sin IC.

## Review Focus

1. **Ejecutar desde otra carpeta**: mismas rutas y salidas. → `test_rutas_no_dependen_del_cwd` (Tarea 1).
2. **Ejecutar dos veces en el mismo proceso**: `ejecutar()` resetea el estado y los IC no cambian. → `test_reejecutar_no_cambia_el_ic` (Tarea 1).
3. **Excel alterado** (zona renombrada, lluvia distinta entre zonas, zona-hora faltante, pago en el hueco): el script termina con código ≠ 0 y dice qué falla. → Tarea 2.
4. **Excel con pagos normales distintos**: el rango estimado y el MXN extra cambian. → `test_rango_normal_se_estima_del_excel` (Tarea 2).
5. **Dos ejecuciones completas en procesos nuevos dan el mismo JSON byte a byte.** → Tarea 10.
6. **El reporte se ve sin internet** y sus números son los de `hallazgos`. → Tarea 12.

---

## Estructura de archivos

```
pyproject.toml
modulo1_diagnostico/
├── diagnostico.py                     # análisis completo + reporte (Tareas 1–12)
├── reporte_plantilla.html             # maqueta del dashboard con marcadores (Tarea 12)
├── resumen_plantilla.md               # resumen con marcadores
├── reporte.html · resumen_hallazgos.md · figuras/ · salidas/parametros_modulo2.json   # generados
├── contrato_modulo2/                  # sin cambios
└── tests/
    ├── contrato/                      # sin cambios
    └── afirmaciones/
        ├── conftest.py                # fixture `diag` (ejecutar() + value(expr)) y `excel`
        ├── lectura_figuras.py         # leer lo dibujado en figuras matplotlib
        ├── recalculo.py               # recálculo independiente con pandas
        └── test_base.py · test_etapa0.py · test_p1.py · test_ha.py · test_p2.py · test_p3.py
            · test_p4.py · test_p5.py · test_cierre.py · test_presentacion.py · test_reporte.py
```

## Claves de `hallazgos` que lee el contrato

Definidas como constantes en `contrato_modulo2/constantes.py` y registradas por el script. `{tramo}` ∈ `seco, ligera, moderada, fuerte`; `{nivel}` ∈ `normal, recargo, alto`; `{zona}` = nombre exacto de `RAW_DATA.ZONE`. `Estimacion` es el tipo de `tipos.py`.

| Clave | Tipo | Etapa |
|---|---|---|
| `cfg.cortes_ratio` | `tuple[float, float, float, float]` = (0.5, 0.9, 1.2, 1.8) | config |
| `cfg.cortes_lluvia_mm_h` | `tuple[float, float]` = (2.5, 7.6) | config |
| `E0.rango_normal.minimo` / `.mediana` / `.maximo` | `float` | E0 |
| `E0.rango_normal.n` | `int` | E0 |
| `E0.horas_pico` | `tuple[int, ...]` | E0 |
| `E0.nivel.{nivel}.desde` / `.hasta` / `.tipico` | `float` (típico = mediana) | E0 |
| `E0.nivel.{nivel}.n` | `int` | E0 |
| `P2.efecto_lluvia.{tramo}` (sin `seco`) | `Estimacion` | P2 |
| `P2.desfase_recomendado_h` | `int` (0–3) | P2 |
| `P3.zonas` | `tuple[str, ...]` (14) | P3 |
| `P3.tipo_umbral` | `str` ∈ `por_zona, unico, grupo_sensibilidad` | P3 |
| `P3.umbral_unico_mm_h` | `Estimacion \| None` | P3 |
| `P3.grupo.{zona}` | `str` ∈ `mas_sensible, como_el_resto` | P3 |
| `P3.diferencia_vs_resto.{zona}` | `Estimacion` | P3 |
| `P3.vulnerable.{zona}` | `bool` | P3 |
| `P3.umbral_mm_h.{zona}` | `Estimacion \| None` | P3 |
| `P3.base_por_hora.{zona}` | `dict[int, float] \| None` (24 horas) | P3 |
| `P3.pendiente_mm_h.{zona}` | `Estimacion \| None` | P3 |
| `P3.ratio_esperado.{zona}` | `dict[tuple[int, str], Estimacion]` (hora, tramo) | P3 |
| `P3.zonas_secundarias.{zona}` | `tuple[str, ...]` | P3 |
| `P5.efecto_rt_pct.{nivel}.{tramo}` (nivel ∈ recargo, alto) | `Estimacion` con `significativo` | P5 |
| `P5.efecto_rt_pct_agrupado.{nivel}` | `Estimacion` con `significativo` | P5 |

Las demás claves las nombra cada tarea de etapa; todas siguen `<Etapa>.<nombre>` en minúsculas y sin acentos salvo el nombre de zona.

## Forma de `parametros_modulo2.json`

Cada objeto del JSON lleva `additionalProperties: false` y todos sus campos en `required`. `contrato_modulo2/tipos.py` la refleja en dataclasses y `esquema_parametros_modulo2.json` en el esquema:

```
version_esquema: "1.0.0"
categorias_ratio: [{categoria, desde, hasta|null}]              # 5, en orden
tramos_lluvia: [{tramo, desde_mm_h, hasta_mm_h|null}]           # 4: seco 0–0, ligera 0–2.5, moderada 2.5–7.6, fuerte 7.6–null
rango_normal_earnings: {minimo_mxn, mediana_mxn, maximo_mxn, n}
horas_pico: [int 0–23]                                           # 1–24 elementos, únicos
niveles_pago: [{nivel, desde_mxn, hasta_mxn, tipico_mxn, n}]     # 3, en orden
efecto_lluvia_ratio: {ligera, moderada, fuerte: Estimacion}
desfase_recomendado_h: int 0–3
umbral_lluvia: {tipo, unico_mm_h: Estimacion|null}
zonas: {<zona>: {grupo_sensibilidad, diferencia_vs_resto: Estimacion, vulnerable: bool,
                 umbral_mm_h: Estimacion|null,
                 funcion_ratio: {base_por_hora: {"0".."23": number}, pendiente_por_mm_h: Estimacion} | null,
                 ratio_esperado: {"0".."23": {seco, ligera, moderada, fuerte: Estimacion}},
                 zonas_secundarias: [<zona>]}}
efecto_pago_repartidores_pct: {recargo: {seco..fuerte: Estimacion}, alto: {…}, agrupado: {recargo, alto: Estimacion}}
Estimacion: {valor: number, ic_inferior: number|null, ic_superior: number|null, n: int ≥ 0, dias: int ≥ 0, significativo?: bool|null}
```

Nombres de zona: `propertyNames` con `minLength 1`, `maxLength 60` y patrón sin caracteres de control; `zonas` con `minProperties 1`. Rangos: mm/h ≥ 0, MXN > 0, horas 0–23.

---

## Tareas

Formato de cada etapa (Tareas 3–9): implementar la función, escribir sus pruebas con `diag`, añadir el bloque **figura ↔ Excel** de spec 8.1.1 para cada figura de la etapa (valores, cobertura, orden, filtro, umbrales, lo que cita el texto), correr `RAPPI_ETAPAS=<etapa> uv run pytest -m e2e tests/afirmaciones/test_<etapa>.py` y mostrar figuras y conclusiones a la persona.

### Task 1: Esqueleto del script y fixture de pruebas

**Files:** `diagnostico.py`, `tests/afirmaciones/conftest.py`, `tests/afirmaciones/test_base.py`, `pyproject.toml`

- [ ] `diagnostico.py`: configuración (sin rango normal), estilo (backend `Agg`), estado, utilidades (`registrar`, `rellenar`, `conclusion` que imprime, `figura`, `ic_por_dia`, `estimacion_media`, `ols_agrupada`, `estimacion_lineal`, `hallazgos_json`, `datos_fig_json`), carga, `ETAPAS` en orden, `ejecutar(etapas=None)` que resetea el estado, `main()` con `argparse --etapas` y `RAPPI_ETAPAS`.
- [ ] `conftest.py`: fixture de sesión `diag` (importa el módulo, `ejecutar()`, carga `lectura_figuras.py` en su espacio de nombres; `value(expr)` = `json.loads(json.dumps(eval(expr, vars(modulo))))`), fixture `excel`.
- [ ] `test_base.py`: plantillas sin números, marcadores existentes, `rellenar`, IC determinista, IC sin días, rutas sin depender del cwd (subprocess desde otra carpeta), `estimacion_lineal`, `estimacion_media`, `ols_agrupada`, re-ejecutar no cambia el IC, `--etapas` corre base + pedidas en orden, etapa desconocida falla con la lista de válidas.
- [ ] `pyproject.toml`: `pythonpath` incluye `modulo1_diagnostico`; `uv lock`.
- [ ] Verificar: `uv run pytest -m e2e tests/afirmaciones/test_base.py` y `uv run pytest` (contrato) pasan.

### Task 2: Etapa 0 · calidad, lluvia, horas pico, rango normal estimado y niveles

**Files:** `diagnostico.py` (`etapa0()`), `test_etapa0.py`, `recalculo.py`

- [ ] Comprobaciones de calidad que terminan el script con mensaje (10,080 filas, sin huecos ni duplicados, zonas iguales, sin nulos ni negativos, lluvia idéntica entre zonas, sin pagos en el hueco).
- [ ] **Rango normal estimado** (mínimo, mediana, máximo, n) registrado en `hallazgos` **antes** de calcular la columna `extra`, que usa el máximo calculado.
- [ ] Figuras `e0_histograma_earnings` y `e0_dispersion_earnings_hora` + bloques figura ↔ Excel.
- [ ] `test_rango_normal_se_estima_del_excel`: con el Excel real coincide con el recálculo; con un Excel con los pagos normales +5 MXN, el rango y el MXN extra cambian en la misma cantidad.
- [ ] `test_etapa0_rechaza_excel_alterado` (4 casos) con subprocess: código ≠ 0 y mensaje.

### Task 3: P1 · horas y zonas críticas
**Files:** `p1()`, `test_p1.py` — figura `p1_horas_y_zonas` (panel A por hora y grupo; panel B por zona, ordenado, con IC).

### Task 4: H-A · ratio alto estructural
**Files:** `ha()`, `test_ha.py` — figura `ha_pedidos_vs_repartidores` (dispersión log-log, diagonal, desviación por zona).

### Task 5: P2 · lluvia, mecanismo y desfase
**Files:** `p2()`, `test_p2.py` — figuras `p2_1_dosis_respuesta`, `p2_2_mecanismo`, `p2_4_desfase`. Registra en `intermedios` la base en seco que usan P3 y P4.

### Task 6: P3 · zonas vulnerables
**Files:** `p3()`, `test_p3.py` — figuras `p3_sensibilidad_zonas`, `p3_por_que_zonas`. Bloques figura ↔ Excel completos de las dos figuras. Registra el ratio esperado por zona, hora y tramo (lo usa P4 y el JSON).

### Task 7: P4 · calibración del earnings
**Files:** `p4()`, `test_p4.py` — figuras `p4_dia_a_dia`, `p4_calendario_clase`. El MXN extra usa el máximo del rango estimado.

### Task 8: P5 · earnings y repartidores
**Files:** `p5()`, `test_p5.py` — figura `p5_interaccion_pago_lluvia`. Bloque figura ↔ Excel completo (cada punto por nivel × tramo, celdas sin IC con menos de 5 días).

### Task 9: Cierre · JSON y resumen
**Files:** `cierre()`, `test_cierre.py`
- [ ] JSON con `contrato_modulo2`, `resumen_hallazgos.md` desde la plantilla; la ejecución parcial no escribe nada de esto.
- [ ] Todas las pruebas de `test_cierre.py` con `diag` (JSON válido y coincidente con el recálculo, resumen en una página, enlaces a figuras, 12 figuras).

### Task 10: Reproducibilidad
- [ ] `test_json_es_reproducible`: dos ejecuciones del script en procesos nuevos, desde carpetas distintas, dan el mismo JSON byte a byte y los mismos IC.

### Task 11: Calidad de presentación de las figuras
**Files:** estilo en `diagnostico.py`, `test_presentacion.py`
- [ ] Estilo a juego con el reporte (sin marco superior y derecho, rejilla suave, tipografía del sistema), manteniendo la paleta de datos.
- [ ] Prueba común a las 12 figuras (spec 8.1.1): título, ejes con nombre y unidad, leyenda si hay más de una serie, colores solo de la paleta y consistentes por tramo y nivel, sin series vacías ni `NaN`, ejes de % entre 0 y 100.
- [ ] Re-ejecutar todas las pruebas e2e: el cambio de estilo no altera lo dibujado.

### Task 12: Reporte HTML
**Files:** `reporte_plantilla.html`, generación en `cierre()`, `test_reporte.py`
- [ ] Maqueta (spec 6, "Reporte"): barra lateral con índice, cabecera, 4 tarjetas KPI con mini-serie SVG, resumen de 1 página, una tarjeta por hallazgo con etiqueta de veredicto, figura y conclusión, limitaciones y tabla del Módulo 2; `@media print` (resumen en la página 1, sin cortar tarjetas).
- [ ] Marcadores rellenados desde `hallazgos` (escapados para HTML); figuras en base64; las series de los KPI se registran en `hallazgos`.
- [ ] `test_reporte.py` (spec 8.1.2): autocontenido, 12 figuras idénticas a los PNG, KPI y mini-series contra el Excel, sin marcadores, cada cifra sale de `hallazgos`, un bloque y una tarjeta por pregunta con su veredicto, resumen dentro del límite, hoja de impresión presente.
- [ ] Abrir `reporte.html` en el navegador, mostrarlo a la persona y ajustar el estilo con su aprobación.

### Task 13: Verificación final
- [ ] `uv run pytest` y `uv run pytest -m e2e` pasan; `uv run pip-audit` sin vulnerabilidades.
- [ ] Clon limpio en otra carpeta: `uv sync` + `uv run python modulo1_diagnostico/diagnostico.py` termina con código 0 y produce las salidas de spec 11.
- [ ] Revisión independiente (un agente que no participó) de spec 11 contra el resultado.
