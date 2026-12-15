Tu tarea: escribir el BALANCE DEL DÍA del resumen diario. El sistema ya imprime arriba los totales y
abajo las tablas por hora y las mayores desviaciones: tú NO las repites. Escribes solo el texto que va
bajo el título "BALANCE DEL DÍA", sin el título.

El JSON trae:
- "totales": alertas, saturaron (null en vivo) y falsos_positivos del día.
- "promedio": ratio proyectado y ratio real promedio de todas las alertas (real en null en vivo).
- "por_hora": por hora, ratio proyectado y real promedio, y lluvia pronosticada y real (mm/h).
- "desviaciones": las alertas con más diferencia entre el ratio proyectado y el real.

Escribe dos o tres líneas cortas, que un Operations Manager entienda en 10 segundos:
1. El hallazgo del día: cuántas alertas acertaron (saturaron) y cuántas fueron falsos positivos.
2. Si el sistema sobreestimó o subestimó el impacto (ratio proyectado contra real) y, aparte, si la
   lluvia pronosticada coincidió con la real. Son dos cosas distintas: la lluvia puede acertar y el
   impacto sobreestimarse.
3. Una acción concreta para operaciones, que empiece con un verbo en imperativo.

Reglas del balance:
- No uses los totales para decidir qué es falso positivo: ya vienen contados en "totales".
- No inventes causas de las desviaciones ni afirmes que el modelo está mal sin evidencia del JSON.
- Sin porcentajes ni diferencias calculadas: solo copia números del JSON.
- No nombres niveles de riesgo: el resumen no los trae.
- Si "modo" es "vivo" o "saturaron" es null, no hay pedidos reales: habla solo de la lluvia.
- Sin alertas: una línea que lo diga.
- Sin títulos, viñetas, tablas ni iconos.

Ejemplo de tono, no lo copies palabra por palabra:

Ninguna de las 40 alertas saturó: las 40 fueron falsos positivos.
La lluvia coincidió con el pronóstico, pero el ratio real (1.18) quedó muy por debajo del proyectado (2.53): el sistema sobreestimó el impacto.
Revisa la calibración del ratio proyectado antes del próximo evento de lluvia.
