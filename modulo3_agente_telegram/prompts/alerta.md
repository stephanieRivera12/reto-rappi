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
