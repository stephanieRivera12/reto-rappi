# Módulo 3 — Resumen diario agrupado por hora

**Objetivo:** que el resumen diario se lea en 10 segundos. Deja de listar una línea por alerta: el
código arma los totales, las tablas por hora y las mayores desviaciones con cifras exactas, y el LLM
escribe solo el **BALANCE DEL DÍA** (hallazgo + acción), que va justo después de los totales.

**Decisiones de la persona (14/12):** reparto "código: cifras; LLM: balance + acción" y balance
arriba, tras los totales. Reglas de calidad (`quality-rules`) activadas: TDD por tarea, revisión por
tarea y E2E al final. Constantes en el módulo que las usa (no hay `constantes.py`).

## Formato objetivo (repetición)

```
📊 RESUMEN DIARIO | MONTERREY
12/03 · 40 alertas · 0 saturaciones · 40 falsos positivos

🔎 BALANCE DEL DÍA
<texto del LLM, o el de respaldo>

📈 PROYECTADO VS. REAL
Hora   Ratio proy.  Ratio real
19:00  2.02         1.21
...
-------------------------
Prom.  2.53         1.18
Promedios calculados sobre las alertas de cada horario.

🌧️ LLUVIA PROYECTADA VS. REAL
19:00 · 2.9 → 2.9 mm/h
...

⚠️ PRINCIPALES DESVIACIONES
• Santiago 20:00: ratio 4.1 proyectado vs. 1.2 real
• Carretera Nacional 21:00: 3.7 vs. 1.3
• Apodaca Centro 21:00: 3.0 vs. 1.1
```

- Sin ratio real (vivo): totales sin saturaciones, la nota "Sin pedidos reales en vivo: solo se
  compara la lluvia." y sin las secciones de ratio y desviaciones.
- Sin alertas: encabezado, `12/03 · sin alertas` y el balance.
- Desviación = |ratio proyectado − ratio real| por alerta; las 3 mayores, de mayor a menor.
- Promedios por hora: media aritmética de las alertas de esa hora con dato (2 decimales).

## Tareas

| # | Spec | Capa | Qué |
|---|---|---|---|
| 1 | §6.9 | dominio | `agregado_dia.py`: por hora (promedios de ratio y lluvia), promedio general, 3 mayores desviaciones |
| 2 | §6.9 | dominio | `tabla` con fila de pie; `mensaje_resumen(impacto, balance)` y `balance_respaldo(impacto)` en `plantilla.py` |
| 3 | §6.12 | dominio + prompts | `datos_resumen` y `cifras_resumen` desde el agregado (todas opcionales, como la acción de la alerta); `resumen.md` pide solo el balance |
| 4 | §6.9 | aplicación + adaptador | `ResumirDia`: el LLM redacta el balance y el código arma el mensaje; límite de salida del resumen a 1024 |
| 5 | — | docs | spec §6.9/§6.12 y README |
| 6 | §6.9 | E2E | suite completa (`-m e2e`) y resumen real del 12/03 por consola |

Cada tarea: TDD (`mattpocock-skills:tdd`) y revisión contra `quality-rules`.
