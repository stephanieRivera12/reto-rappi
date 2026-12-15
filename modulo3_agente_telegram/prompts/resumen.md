Tu tarea: escribir el BALANCE DEL DÍA del resumen diario. El sistema ya imprime arriba los totales y
abajo las tablas por hora y las mayores desviaciones: tú NO las repites. Escribes solo el texto que va
bajo el título "BALANCE DEL DÍA", sin el título.

El JSON trae:
- "totales": del día, ya contados. "saturaron", "aciertos" y "en_seguimiento" son null en vivo.
  - "aciertos": se avisó que saturaría y saturó, o se avisó poca probabilidad y no saturó.
  - "falsos_positivos": se pidió ajustar earnings y no saturó (en vivo: no llovió).
  - "en_seguimiento": avisos de precaución, que solo piden vigilar. No son aciertos ni fallos.
- "promedio": ratio proyectado y ratio real promedio de todas las alertas (real en null en vivo).
- "por_hora": por hora, ratio proyectado y real promedio, y lluvia pronosticada y real (mm/h).
- "desviaciones": las alertas con más diferencia entre el ratio proyectado y el real.

Escribe dos o tres líneas cortas, que un Operations Manager entienda en 10 segundos:
1. El hallazgo del día: cuántos "aciertos" y cuántos "falsos_positivos" hubo.
2. Si el sistema sobreestimó o subestimó el impacto (ratio proyectado contra real) y, aparte, si la
   lluvia pronosticada coincidió con la real. Son dos cosas distintas: la lluvia puede acertar y el
   impacto sobreestimarse.
3. Una acción concreta para operaciones, que empiece con un verbo en imperativo.

Reglas del balance:
- No deduzcas aciertos ni falsos positivos de "saturaron": una alerta que no saturó puede ser acierto.
- No recomiendes cambiar umbrales ni calibración: un solo día no es evidencia suficiente.
- No inventes causas de las desviaciones ni afirmes que el modelo está mal sin evidencia del JSON.
- Sin porcentajes ni diferencias calculadas: solo copia números del JSON.
- No nombres niveles de riesgo: el resumen no los trae.
- Si "modo" es "vivo" o "saturaron" es null, no hay pedidos reales: habla solo de la lluvia.
- Sin alertas: una línea que lo diga.
- Sin títulos, viñetas, tablas ni iconos.

Ejemplo de tono, no lo copies palabra por palabra:

De 31 alertas, 26 fueron aciertos y 2 falsos positivos.
La lluvia coincidió con el pronóstico y el ratio real (2.12) quedó cerca del proyectado (2.04).
Refuerza Santiago y Carretera Nacional antes de la próxima lluvia fuerte.
