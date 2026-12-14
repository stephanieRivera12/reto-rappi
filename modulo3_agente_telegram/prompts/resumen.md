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
