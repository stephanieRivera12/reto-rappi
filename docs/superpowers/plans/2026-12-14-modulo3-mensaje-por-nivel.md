# Módulo 3 · Mensaje de alerta agrupado por nivel

quality-rules: ACTIVADA (usuaria, 2026-12-14). Sin `constantes.py`: constantes arriba del módulo que las usa.

## Spec (decisiones de la usuaria, 2026-12-14)

Tras la corrida real, los mensajes de 14 bloques eran difíciles de leer. Nuevo formato:

- R1. El **código** arma el cuerpo con cifras exactas; el LLM solo redacta "📌 ACCIÓN DE OPERACIONES"
  (1 a 3 acciones numeradas), verificada como hoy (sin números, niveles ni intensidades inventadas).
- R2. Encabezado: `🚨 ALERTA OPERATIVA | MONTERREY`, hora de la revisión, lluvia (mm/h e intensidad;
  si las zonas difieren, la mayor: "hasta X mm/h") y número de zonas del mensaje.
- R3. Secciones por nivel, de mayor a menor (CRÍTICO, ALTO, MEDIO, BAJO), solo las que tengan zonas;
  cada una con su número de zonas, una tabla monoespaciada y la acción con su hora límite.
- R4. Cada fila: zona, earnings actual → nuevo (o el pago que se mantiene) y **ratio esperado**.
- R5. Sección "✅ TERMINAN" para los cierres (zona, pago de → a).
- R6. "⚠️ CAMBIOS RELEVANTES": zonas que escalaron (nivel anterior → nivel).
- R7. "Próxima evaluación: HH:MM" = revisión + frecuencia de revisión.
- R8. Zonas sin cambios en la revisión no se muestran.
- R9. Telegram muestra las tablas en monoespaciado (HTML `<pre>`, con todo el texto escapado).
- R10. Nombres de zona legibles: sin prefijo `MTY_` y con espacios en vez de `_`.
- R11. Si el LLM falla o alucina, la acción sale de una plantilla con el mismo formato.

Fuera de alcance: el resumen diario (no cambia), "SIN ACTUALIZACIÓN" (decisión R8),
"Ejecutar inmediatamente" (no hay regla en los datos: se usa la hora límite).

## Tareas (cada una con TDD y revisión quality-rules §4)

| # | Tarea | Capa | Cubre |
|---|---|---|---|
| 1 | `tabla.py`: filas alineadas en bloque monoespaciado (marcado con líneas ```` ``` ````); `nombre_visible` en `formato.py` | dominio | R4, R9 (marca), R10 |
| 2 | `plantilla.py`: cuerpo por nivel, terminan, cambios, próxima evaluación y acción de respaldo; `cifras.py`/`datos_llm.py` para la acción | dominio | R2–R8, R10, R11 |
| 3 | `NotificadorAgente`: cuerpo + acción (LLM o respaldo); frecuencia de revisión desde la composición | aplicación, composición | R1, R7, R11 |
| 4 | `prompts/alerta.md`: solo la acción | prompt | R1 |
| 5 | `CanalTelegram` HTML (`parse_mode`, escape, `<pre>`); `CanalConsola` sin marcas | adaptadores | R9 |
| 6 | E2E, frontera y seguridad (inyección HTML, nombres raros, >4096); corrida real; README | e2e, docs | todas |
