# Resumen del diagnóstico operacional

**Datos.** 10,080 zona-horas, 14 zonas y 30 días. 6 horas pico: 12, 13, 14, 19, 20 y 21 h. El pago normal va de 49.0 a 60.0 MXN (mediana 52.6).

**Saturación:** se confirma que se concentra en las horas pico y se repite: 513 zona-horas saturadas (5.1%), el 97% en hora pico y en 30 de 30 días. En hora pico seca sin pago extra se satura del 26% (MTY_Apodaca_Huinalá) al 53% (San Nicolás).
![](figuras/p1_horas_y_zonas.png)

**Diferencias estructurales (H-A):** se descarta que las zonas lejanas, de montaña o de nivel socioeconómico bajo tienen ratios más altos sin lluvia: solo 1 de las 3 zonas de la hipótesis queda entre las 3 primeras del ranking y, en hora pico seca, la más alejada queda a 3.9% de la ciudad, dentro del margen.

**Lluvia:** se confirma que la precipitación mueve el ratio, en escalera: +0.23 con lluvia ligera (IC [+0.04, +0.43]), +0.49 con moderada (IC [+0.35, +0.64]) y +0.61 con fuerte (IC [+0.25, +0.96]). Pedidos suben y repartidores bajan; con IC solo en ligera. No hay evidencia de que el efecto dure después de la lluvia: el exceso de las horas siguientes no se separa de cero por arriba. Desfase recomendado: 0 h.
![](figuras/p2_1_dosis_respuesta.png)

**Zonas:** se confirma que las zonas no responden igual a la lluvia: Santiago, Carretera Nacional y Santa Catarina son las más sensibles frente al resto y se confirma que son de elevación o acceso por carretera. Con lluvia moderada o fuerte el ratio de la ciudad sube +0.55; los repartidores de esas zonas cambian -46 % frente a -26 % en el resto (tendencia sin IC: cada zona tiene menos de 5 días de lluvia moderada o fuerte con pago normal). Umbral de quiebre estimable en 3 de 14 zonas.
![](figuras/p3_sensibilidad_zonas.png)

**Earnings:** se confirma que el earnings no está bien calibrado: 32,409 de 506,318 MXN de pago extra (6%) fueron ineficientes, el 97% de nivel alto; además 509 zona-horas saturadas sin pago extra, el 97% en hora pico. De los patrones, solo hay indicio de inercia.
![](figuras/p4_dia_a_dia.png)

**Pago y repartidores:** tendencia, no concluyente, a que el efecto del pago dependa de la lluvia. En promedio el recargo suma +55 % de repartidores (IC [+53, +57]) y el nivel alto +104 % (IC [+92, +116]). Con pago extra, +12 % en la hora siguiente (IC [+6, +19]). Frente al pago normal con la misma lluvia, con lluvia fuerte el efecto no se debilita: es mayor que en seco en ambos niveles (recargo +86 % frente a +55 % en seco; nivel alto +139 % frente a +100 %). Frente a seco con pago normal (la figura), con lluvia fuerte el recargo llega a +39 % y el nivel alto a +78 %, menos que en seco (+55 % y +100 %), porque con pago normal la lluvia fuerte ya resta 25 % de repartidores. Las celdas de lluvia fuerte son de 1 día (recargo) y 2 días (nivel alto), sin IC.
![](figuras/p5_interaccion_pago_lluvia.png)

**Limitaciones.**
- Un solo mes; la lluvia es la misma en toda la ciudad, así que la muestra real son días: 14 ligera, 7 moderada y 5 fuerte.
- Sin IC con menos de 5 días o 20 filas en pago: es tendencia.
- Hay 14 zonas: la coherencia con los atributos no es prueba. El pago se fija mirando la demanda: su efecto no se puede leer como causal.

**Valores para el módulo siguiente** (`salidas/parametros_modulo2.json`): cortes, rango normal, 3 niveles de pago, horas pico, efectos de lluvia y pago, umbral por grupo_sensibilidad y 1,344 ratios esperados por zona, hora y tramo.
