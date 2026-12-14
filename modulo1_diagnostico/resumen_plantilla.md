# Resumen del diagnóstico operacional

**Datos.** {E0.filas:,} zona-horas, {E0.zonas} zonas y {E0.dias} días. {E0.n_horas_pico} horas pico: {E0.horas_pico:d} h. El pago normal va de {E0.rango_normal.minimo:.1f} a {E0.rango_normal.maximo:.1f} MXN (mediana {E0.rango_normal.mediana:.1f}).

**Saturación:** {P1.veredicto} que se concentra en las horas pico y se repite: {P1.zh_saturadas:,} zona-horas saturadas ({P1.pct_saturadas:.1%}), el {P1.pct_saturadas_en_hora_pico:.0%} en hora pico y en {P1.dias_con_saturacion} de {E0.dias} días. En hora pico seca sin pago extra se satura del {P1.zona_min_estimacion:.0%} ({P1.zona_min}) al {P1.zona_max_estimacion:.0%} ({P1.zona_max}).
![](figuras/p1_horas_y_zonas.png)

**Diferencias estructurales (H-A):** {HA.veredicto} que las zonas lejanas, de montaña o de nivel socioeconómico bajo tienen ratios más altos sin lluvia: solo {HA.hipotesis_en_cabeza} de las {HA.n_zonas_hipotesis} zonas de la hipótesis queda entre las {HA.n_zonas_hipotesis} primeras del ranking y, en hora pico seca, la más alejada queda a {HA.max_desv_pico_seca:.1%} de la ciudad, {HA.texto_margen}.

**Lluvia:** {P2.veredicto} que la precipitación mueve el ratio{P2.frase_escalera}: {P2.efecto_lluvia.ligera:+.2f} con lluvia ligera (IC {P2.efecto_lluvia.ligera|ic:+.2f}), {P2.efecto_lluvia.moderada:+.2f} con moderada (IC {P2.efecto_lluvia.moderada|ic:+.2f}) y {P2.efecto_lluvia.fuerte:+.2f} con fuerte (IC {P2.efecto_lluvia.fuerte|ic:+.2f}). {P2.frase_mecanismo} {P2.lectura_desfase} Desfase recomendado: {P2.desfase_recomendado_h} h.
![](figuras/p2_1_dosis_respuesta.png)

**Zonas:** {P3.veredicto_desigual} que las zonas no responden igual a la lluvia: {P3.zonas_sensibles} son las más sensibles frente al resto y {P3.veredicto_atributos} que son de elevación o acceso por carretera. Con lluvia moderada o fuerte el ratio de la ciudad sube {P3.ciudad.aumento:+.2f}; los repartidores de esas zonas cambian {P3.cambio_repartidores_pct_sensibles:+.0f} % frente a {P3.cambio_repartidores_pct_resto:+.0f} % en el resto ({P3.por_que.nota_ic}). En hora pico basta {P3.lluvia_satura_pico.minimo:.2f}–{P3.lluvia_satura_pico.maximo:.2f} mm/h para saturar.
![](figuras/p3_sensibilidad_zonas.png)

**Earnings:** {P4.frase_veredicto}: {P4.mxn_ineficiente:,.0f} de {P4.mxn_extra_total:,.0f} MXN de pago extra ({P4.pct_ineficiente:.0%}) fueron ineficientes, el {P4.pct_ineficiente_alto:.0%} de nivel alto; además {P4.zh_subinversion} zona-horas saturadas sin pago extra, el {P4.pct_subinversion_en_pico:.0%} en hora pico. De los patrones, solo hay indicio de {P4.patrones_con_indicio}.
![](figuras/p4_dia_a_dia.png)

**Pago y repartidores:** {P5.frase_veredicto}. En promedio el recargo suma {P5.efecto_rt_pct_agrupado.recargo:+.0f} % de repartidores (IC {P5.efecto_rt_pct_agrupado.recargo|ic:+.0f}) y el nivel alto {P5.efecto_rt_pct_agrupado.alto:+.0f} % (IC {P5.efecto_rt_pct_agrupado.alto|ic:+.0f}). Con pago extra, {P5.desfase_t1:+.0f} % en la hora siguiente (IC {P5.desfase_t1|ic:+.0f}). {P5.lectura_fuerte}
![](figuras/p5_interaccion_pago_lluvia.png)

**Limitaciones.**
- Un solo mes; la lluvia es la misma en toda la ciudad, así que la muestra real son días: {E0.dias_por_tramo.ligera} ligera, {E0.dias_por_tramo.moderada} moderada y {E0.dias_por_tramo.fuerte} fuerte.
- Sin IC con menos de {cfg.min_dias_ic} días o {cfg.min_filas_celda_p5} filas en pago: es tendencia.
- Hay {E0.zonas} zonas: la coherencia con los atributos no es prueba. El pago se fija mirando la demanda: su efecto no se puede leer como causal.

**Valores para el módulo siguiente** (`{cierre.archivo_json}`): cortes, rango normal, {E0.n_niveles} niveles de pago, horas pico, efectos de lluvia y pago, función del ratio y {P3.n_celdas_ratio_esperado:,} ratios esperados por zona, hora y tramo.
