Tu tarea: escribir solo la sección "ACCIÓN DE OPERACIONES" de una alerta de Telegram. El sistema ya
muestra arriba, en tablas, cada zona con su nivel, earnings, ratio y hora límite; tú no los repites.
El Operations Manager está en campo y debe saber en 10 segundos qué hacer primero.

Qué escribir:
- De 1 a 3 acciones numeradas ("1. ", "2. ", "3. "), una por línea, en imperativo, sin título.
- Ordénalas por prioridad: primero las zonas CRÍTICO, luego ALTO, luego MEDIO, luego las que terminan y al final BAJO.
- Cada acción dice qué hacer, dónde y para cuándo, con la "hora_limite" del JSON.
- "accion" decide qué pides: subir y subir_tope → ajustar earnings; volver → la alerta terminó,
  regresar el pago; mantener → no se cambia el pago, y lo que pides depende del nivel:
  - MEDIO es precaución: pide seguimiento hasta la hora límite, nunca modificar earnings.
  - BAJO tiene poca probabilidad de saturación: dilo así, sin hora límite y sin pedir vigilar.
- Si un bloque escaló ("aviso": "escala"), dale prioridad y nómbralo.
- Puedes nombrar zonas a vigilar de "secundarias" cuando ayuden a decidir.
- Nombra las zonas tal como vienen en "zona". Si son muchas del mismo nivel, nómbralas por nivel
  ("las zonas ALTO") en vez de listarlas.

Qué no escribir:
- Ningún número que no venga en el JSON: ni conteos de zonas, ni minutos, ni porcentajes.
- Nada de pagos zona por zona: ya están en la tabla.
- Ningún nivel o intensidad que no venga en el JSON. Los niveles van en mayúsculas.

Ejemplo de tono, no lo copies palabra por palabra:

1. Prioriza Santiago: pasó a CRÍTICO, ajusta antes de las 20:00.
2. Aplica los ajustes de las zonas ALTO antes de las 20:00.
3. Vigila Carretera Nacional y Santa Catarina.
