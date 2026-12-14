"""Afirmaciones de P4: calibración del earnings (clases por zona-hora, MXN por día, patrones) y sus dos figuras."""
import math
import re

import pandas as pd
import pytest

import recalculo

pytestmark = pytest.mark.e2e

ID_DIA, ID_CAL = "p4_dia_a_dia", "p4_calendario_clase"
CERO_NEGATIVO = re.compile(r"(?<![\d.])[-−]0(?:\.0+)?(?![\d.])")
OPCIONES_PATRON = ("indicio", "no se observa")


def cerca(a, b):
    return math.isclose(a, b, rel_tol=1e-9, abs_tol=1e-12)


def _h(diag):
    return diag.value("hallazgos_json()")


@pytest.fixture(scope="module")
def calib(excel):
    return recalculo.calibracion(excel)


@pytest.fixture(scope="module")
def dias(excel):
    return recalculo.dias_p4(excel)


@pytest.fixture(scope="module")
def calendario(excel):
    return recalculo.calendario_p4(excel)


@pytest.fixture(scope="module")
def patrones(excel):
    return recalculo.patrones_p4(excel)


# ---------------------------------------------------------------- nivel 3 (★)
def test_mxn_extra_total_e_ineficiente_coinciden_con_el_reajuste(diag, calib):
    h = _h(diag)
    assert cerca(h["P4.mxn_extra_total"], calib["mxn_extra_total"])
    assert cerca(h["P4.mxn_ineficiente"], calib["mxn_ineficiente"])


def test_porcentaje_ineficiente_es_ineficiente_sobre_el_total(diag, calib):
    h = _h(diag)
    assert cerca(h["P4.pct_ineficiente"], calib["pct_ineficiente"])
    assert cerca(h["P4.pct_ineficiente"], h["P4.mxn_ineficiente"] / h["P4.mxn_extra_total"])


def test_dias_con_mxn_ineficiente_y_zona_horas_en_subinversion_coinciden(diag, calib):
    h = _h(diag)
    assert h["P4.dias_ineficiente"] == calib["dias_ineficiente"]
    assert h["P4.zh_subinversion"] == calib["zh_subinversion"]
    assert h["P4.zh.subinversion"] == calib["zh_subinversion"]


def test_mxn_por_nivel_y_justificado_coinciden_y_suman_el_pago_extra(diag, calib):
    h = _h(diag)
    for nivel, valor in calib["mxn_ineficiente_nivel"].items():
        assert cerca(h[f"P4.mxn_ineficiente.{nivel.lower()}"], valor)
    assert cerca(h["P4.mxn_justificado"], calib["mxn_justificado"])
    assert cerca(h["P4.mxn_ineficiente"] + h["P4.mxn_justificado"], h["P4.mxn_extra_total"])
    assert cerca(h["P4.mxn_ineficiente.recargo"] + h["P4.mxn_ineficiente.alto"], h["P4.mxn_ineficiente"])


def test_la_regla_anterior_usa_el_ratio_observado(diag, calib):
    assert cerca(_h(diag)["P4.pct_regla_anterior"], calib["pct_regla_anterior"])


def test_zona_horas_por_clase_coinciden_y_suman_todas_las_filas(diag, excel, calib):
    h = _h(diag)
    for clave, clase in (("ineficiente", "Ineficiente"), ("justificado", "Justificado"),
                         ("subinversion", "Sub-inversión"), ("calibrada", "Calibrada")):
        assert h[f"P4.zh.{clave}"] == calib["zh_por_clase"].get(clase, 0), clave
    assert sum(h[f"P4.zh.{c}"] for c in ("ineficiente", "justificado", "subinversion", "calibrada")) == len(excel["RAW_DATA"])


def test_el_efecto_de_la_lluvia_sale_de_p2_y_no_de_la_sensibilidad_de_p3(diag, excel):
    """El esperado de P4 no suma la diferencia de P3: con ella la clasificación sería otra función de los datos."""
    c = recalculo.clasificar_p4(excel)
    assert (c.clase == "Ineficiente").sum() == _h(diag)["P4.zh.ineficiente"]


def test_dias_exactos_son_las_fechas_con_mxn_ineficiente(diag, dias):
    esperado = [f.strftime("%Y-%m-%d") for f in dias.index[(dias.ineficiente_recargo + dias.ineficiente_alto) > 0]]
    h = _h(diag)
    assert list(h["P4.fechas_ineficiente"]) == esperado and h["P4.dias_ineficiente"] == len(esperado)
    assert h["P4.n_dias"] == len(dias)


def test_veredicto_confirma_si_hay_dias_ineficientes_o_subinversion(diag, calib):
    h = _h(diag)
    hay = calib["dias_ineficiente"] > 0 or calib["zh_subinversion"] > 0
    assert h["P4.veredicto"] == ("se confirma" if hay else "se descarta")
    texto = diag.value("rellenar(conclusiones['P4.hipotesis'])")
    assert h["P4.veredicto"] in texto and ("se descarta" if hay else "se confirma") not in texto


# ---------------------------------------------------------------- patrones
def test_inercia_cuenta_dias_ineficientes_secos_tras_lluvia(diag, patrones):
    n, veredicto = patrones["inercia"]
    h = _h(diag)
    assert h["P4.patron.inercia"] == n and h["P4.patron.inercia.veredicto"] == veredicto
    assert list(h["P4.patron.inercia.fechas"]) == patrones["inercia_fechas"]


def test_calendario_compara_dias_ineficientes_en_dias_fijos_con_la_base(diag, patrones):
    n, pct_ineficientes, pct_base, veredicto = patrones["calendario"]
    h = _h(diag)
    assert h["P4.patron.calendario"] == n and h["P4.patron.calendario.veredicto"] == veredicto
    assert cerca(h["P4.patron.calendario.pct_ineficientes"], pct_ineficientes)
    assert cerca(h["P4.patron.calendario.pct_base"], pct_base)
    assert h["P4.patron.calendario.fines_de_semana"] + h["P4.patron.calendario.dias_fijos"] >= n


def test_respuesta_tardia_es_la_mejor_correlacion_rezagada(diag, patrones):
    mejor, k, misma_hora, veredicto = patrones["respuesta_tardia"]
    h = _h(diag)
    assert cerca(h["P4.patron.respuesta_tardia"], mejor) and h["P4.patron.respuesta_tardia.k"] == k
    assert cerca(h["P4.patron.respuesta_tardia.corr_misma_hora"], misma_hora)
    assert h["P4.patron.respuesta_tardia.veredicto"] == veredicto
    for rezago, valor in patrones["corr"].items():
        assert cerca(h[f"P4.patron.respuesta_tardia.corr.{rezago}"], valor)


def test_los_veredictos_de_patron_siguen_las_reglas_de_la_configuracion(diag, patrones):
    h = _h(diag)
    minimo, corr_min = diag.value("[MIN_DIAS_PATRON_P4, CORR_MIN_RESPUESTA_TARDIA_P4]")
    assert (h["P4.patron.inercia.veredicto"] == "indicio") is (h["P4.patron.inercia"] >= minimo)
    sobre = h["P4.patron.calendario.pct_ineficientes"] > h["P4.patron.calendario.pct_base"]
    assert (h["P4.patron.calendario.veredicto"] == "indicio") is (h["P4.patron.calendario"] >= minimo and sobre)
    mejor = h["P4.patron.respuesta_tardia"]
    assert (h["P4.patron.respuesta_tardia.veredicto"] == "indicio") is (
        mejor >= corr_min and mejor > h["P4.patron.respuesta_tardia.corr_misma_hora"])
    for patron in ("inercia", "calendario", "respuesta_tardia"):
        assert h[f"P4.patron.{patron}.veredicto"] in OPCIONES_PATRON


def test_concentracion_en_horas_o_en_dias_enteros(diag, excel):
    mediana, texto = recalculo.concentracion_p4(excel)
    h = _h(diag)
    assert cerca(h["P4.horas_por_dia_ineficiente"], mediana) and h["P4.concentracion"] == texto
    mxn, _ = recalculo.calendario_p4(excel)
    assert list(h["P4.horas_ineficiente"]) == [int(x) for x in mxn.columns[(mxn > 0).any(axis=0)]]


# ---------------------------------------------------------------- nivel 2: barras por día y franja
def _barras(diag, color):
    return diag.value(f"[[p.get_x() + p.get_width() / 2, p.get_height()] for p in figs['{ID_DIA}'].axes[1].patches "
                    f"if isinstance(p, plt.matplotlib.patches.Rectangle) and plt.matplotlib.colors.to_hex(p.get_facecolor()) == {color!r}]")


def _colores(diag):
    return diag.value("[C_NIVEL['Recargo'], C_NIVEL['Alto'], VERDE_JUSTIFICADO, C_FIN_DE_SEMANA]")


def test_las_barras_apiladas_de_cada_dia_son_la_tabla(diag, dias):
    recargo, alto, justificado, _ = _colores(diag)
    for color, columna in ((recargo, "ineficiente_recargo"), (alto, "ineficiente_alto"), (justificado, "justificado")):
        barras = _barras(diag, color)
        assert [x for x, _ in barras] == pytest.approx(list(range(len(dias))))
        assert [h for _, h in barras] == pytest.approx(dias[columna].tolist(), rel=1e-9)


def test_las_barras_apiladas_empiezan_donde_acaba_la_anterior(diag):
    recargo, alto, justificado, _ = _colores(diag)
    bases = diag.value(f"[[p.get_y(), p.get_height()] for p in figs['{ID_DIA}'].axes[1].patches "
                     f"if isinstance(p, plt.matplotlib.patches.Rectangle) and plt.matplotlib.colors.to_hex(p.get_facecolor()) in {[recargo, alto, justificado]!r}]")
    n = len(bases) // 3
    for i in range(n):
        assert bases[i][0] == 0
        assert bases[n + i][0] == pytest.approx(bases[i][1])
        assert bases[2 * n + i][0] == pytest.approx(bases[i][1] + bases[n + i][1])


def test_las_barras_suman_el_pago_extra_y_lo_ineficiente_del_mes(diag):
    h = _h(diag)
    recargo, alto, justificado, _ = _colores(diag)
    ineficiente = sum(v for _, v in _barras(diag, recargo)) + sum(v for _, v in _barras(diag, alto))
    assert ineficiente == pytest.approx(h["P4.mxn_ineficiente"], rel=1e-9)
    assert ineficiente + sum(v for _, v in _barras(diag, justificado)) == pytest.approx(h["P4.mxn_extra_total"], rel=1e-9)


def test_datos_de_la_figura_son_la_tabla_por_dia(diag, dias):
    datos = diag.value(f"datos_fig_json('{ID_DIA}')")
    col = datos["columns"]
    assert [f[col.index("fecha")][:10] for f in datos["data"]] == [f.strftime("%Y-%m-%d") for f in dias.index]
    for nombre in ("ineficiente_recargo", "ineficiente_alto", "justificado", "zh_subinversion"):
        assert [f[col.index(nombre)] for f in datos["data"]] == pytest.approx(dias[nombre].tolist(), rel=1e-9)
    assert [f[col.index("tramo_max")] for f in datos["data"]] == dias.tramo_max.tolist()


def test_franja_superior_trae_los_numeros_de_sub_inversion_de_cada_dia(diag, dias):
    resalte = diag.value("RESALTE_SUBINVERSION")
    textos = diag.value(f"[[t.get_text(), float(t.get_position()[0]), t.get_fontweight()] for t in figs['{ID_DIA}'].axes[0].texts]")
    por_dia = {round(x): (texto, peso) for texto, x, peso in textos}
    assert sorted(por_dia) == list(range(len(dias)))
    for i, n in enumerate(dias.zh_subinversion.astype(int)):
        assert por_dia[i][0] == str(n)
        assert (por_dia[i][1] == "bold") is (n >= resalte), i


def test_franja_superior_pinta_el_tramo_maximo_de_lluvia_del_dia(diag, dias):
    colores = diag.value("C_TRAMO")
    rects = diag.value(f"[[p.get_x() + p.get_width() / 2, plt.matplotlib.colors.to_hex(p.get_facecolor())] for p in figs['{ID_DIA}'].axes[0].patches "
                     f"if isinstance(p, plt.matplotlib.patches.Rectangle) and plt.matplotlib.colors.to_hex(p.get_facecolor()) in {list(colores.values())!r} and p.get_width() < 1]")
    por_dia = {round(x): c for x, c in rects}
    for i, tramo in enumerate(dias.tramo_max):
        if tramo == "Seco":
            assert i not in por_dia
        else:
            assert por_dia[i] == colores[tramo], i


def test_franja_superior_no_tiene_eje_de_valores_ni_hay_doble_eje(diag):
    diag.inject(f'''
def _estructura_p4():
    fig = figs["{ID_DIA}"]
    franja = fig.axes[0]
    return {{"ejes": len(fig.axes), "etiquetas_y": [t.get_text() for t in franja.get_yticklabels()],
            "marcas_y": [float(l.get_markersize()) for l in franja.yaxis.get_ticklines()],
            "espinas": [s.get_visible() for s in franja.spines.values()]}}
''')
    e = diag.value("_estructura_p4()")
    assert e["ejes"] == 2
    assert len(e["etiquetas_y"]) == 2 and not any(re.fullmatch(r"[-\d.,]+", t) for t in e["etiquetas_y"])
    assert not any(e["espinas"]) and set(e["marcas_y"]) <= {0.0}


def test_bajo_cada_fecha_va_el_dia_de_la_semana_y_los_fines_de_semana_van_en_gris(diag, dias):
    nombres = diag.value("DIAS_SEMANA_ES")
    etiquetas = diag.value(f"[t.get_text() for t in figs['{ID_DIA}'].axes[1].get_xticklabels()]")
    assert etiquetas == [f"{f.day}\n{nombres[f.day_of_week]}" for f in dias.index]
    gris = _colores(diag)[3]
    for indice in (0, 1):
        centros = diag.value(f"[p.get_x() + p.get_width() / 2 for p in figs['{ID_DIA}'].axes[{indice}].patches "
                           f"if isinstance(p, plt.matplotlib.patches.Rectangle) and plt.matplotlib.colors.to_hex(p.get_facecolor()) == {gris!r}]")
        assert sorted(round(c, 6) for c in centros) == [float(i) for i, dow in enumerate(dias.dow) if dow >= 5]


def test_eje_de_las_barras_es_uno_solo_en_mxn(diag):
    ejes = diag.value(f"[[a.get_ylabel(), a.get_shared_x_axes().joined(a, figs['{ID_DIA}'].axes[0])] for a in figs['{ID_DIA}'].axes]")
    assert ejes[1][0].startswith("MXN") and ejes[1][1]


def _titulo_y_subtitulo(diag, id_fig):
    return diag.value(f"[figs['{id_fig}']._suptitle.get_text(), [t for t in figs['{id_fig}'].texts if t is not figs['{id_fig}']._suptitle][0].get_text()]")


def test_titulo_del_dia_a_dia_sale_de_los_hallazgos(diag, calib):
    h = _h(diag)
    titulo, subtitulo = _titulo_y_subtitulo(diag, ID_DIA)
    assert h["P4.veredicto"] in titulo and "\n" not in titulo
    assert f"{calib['pct_ineficiente']:.0%}" in titulo and f"{calib['zh_subinversion']:,}" in titulo
    assert f"{calib['pct_regla_anterior']:.0%}" in subtitulo
    assert f"{calib['mxn_ineficiente']:,.0f}" in subtitulo and f"{calib['mxn_extra_total']:,.0f}" in subtitulo
    assert f"{h['P4.n_dias']} días" in subtitulo


def test_titulo_y_subtitulo_no_se_encima_con_nada_en_ninguna_figura(diag):
    for id_fig in (ID_DIA, ID_CAL):
        diag.inject(f'''
def _solapan_{id_fig}():
    fig = figs["{id_fig}"]
    fig.canvas.draw()
    pintor = fig._get_renderer()
    titulo = fig._suptitle.get_window_extent(pintor)
    subtitulo = [t for t in fig.texts if t is not fig._suptitle][0].get_window_extent(pintor)
    ejes = [a.get_tightbbox(pintor) for a in fig.axes[:2]]
    return [bool(titulo.overlaps(subtitulo)), float(titulo.y0 - subtitulo.y1)] + [bool(subtitulo.overlaps(e)) for e in ejes] + [
        bool(titulo.x1 > fig.bbox.x1)]
''')
        titulo_con_subtitulo, separacion, *con_ejes, fuera = diag.value(f"_solapan_{id_fig}()")
        assert not titulo_con_subtitulo and separacion >= 0, id_fig
        assert not any(con_ejes), id_fig
        assert not fuera, id_fig


# ---------------------------------------------------------------- nivel 2: calendario
def _matriz(diag, indice):
    return diag.value(f"imagen(figs['{ID_CAL}'].axes[{indice}])")


def _como_imagen(matriz):
    return [[None if v == 0 else float(v) for v in fila] for fila in matriz.values.tolist()]


def _comparar(dibujada, esperada):
    assert len(dibujada) == len(esperada)
    for fila_d, fila_e in zip(dibujada, esperada):
        for d, e in zip(fila_d, fila_e):
            assert (d is None) is (e is None)
            if e is not None:
                assert d == pytest.approx(e, rel=1e-9)


def test_calendario_de_mxn_son_los_mxn_ineficientes_sumados_de_las_zonas(diag, calendario):
    _comparar(_matriz(diag, 0), _como_imagen(calendario[0]))


def test_calendario_de_sub_inversion_son_las_zona_horas_sumadas(diag, calendario):
    _comparar(_matriz(diag, 1), _como_imagen(calendario[1]))


def test_la_suma_del_calendario_de_mxn_es_la_de_las_barras_ineficientes(diag):
    recargo, alto, _, _ = _colores(diag)
    barras = sum(v for _, v in _barras(diag, recargo)) + sum(v for _, v in _barras(diag, alto))
    celdas = sum(v for fila in _matriz(diag, 0) for v in fila if v is not None)
    assert celdas == pytest.approx(barras, rel=1e-9) and celdas == pytest.approx(_h(diag)["P4.mxn_ineficiente"], rel=1e-9)


def test_cada_fila_del_calendario_cuadra_con_la_barra_y_la_franja_de_su_dia(diag, dias):
    mxn, sub = _matriz(diag, 0), _matriz(diag, 1)
    for i, dia in enumerate(dias.itertuples()):
        assert sum(v for v in mxn[i] if v is not None) == pytest.approx(dia.ineficiente_recargo + dia.ineficiente_alto, rel=1e-9, abs=1e-9)
        assert sum(v for v in sub[i] if v is not None) == dia.zh_subinversion


def test_calendario_etiqueta_fechas_y_horas(diag, dias):
    nombres = diag.value("DIAS_SEMANA_ES")
    fechas = diag.value(f"[t.get_text() for t in figs['{ID_CAL}'].axes[0].get_yticklabels()]")
    assert fechas == [f"{f.day} {nombres[f.day_of_week]}" for f in dias.index]
    horas = diag.value(f"[t.get_text() for t in figs['{ID_CAL}'].axes[1].get_xticklabels()]")
    assert horas == [str(h) for h in range(24)]


def test_datos_del_calendario_son_las_matrices_en_formato_largo(diag, calendario):
    datos = diag.value(f"datos_fig_json('{ID_CAL}')")
    col = datos["columns"]
    assert len(datos["data"]) == calendario[0].size
    assert sum(f[col.index("mxn_ineficiente")] for f in datos["data"]) == pytest.approx(calendario[0].to_numpy().sum(), rel=1e-9)
    assert sum(f[col.index("zh_subinversion")] for f in datos["data"]) == pytest.approx(calendario[1].to_numpy().sum())


def test_titulo_del_calendario_dice_horas_o_dias_enteros_segun_los_hallazgos(diag):
    h = _h(diag)
    titulo, subtitulo = _titulo_y_subtitulo(diag, ID_CAL)
    assert h["P4.concentracion"] in titulo and "\n" not in titulo
    assert f"{h['P4.horas_por_dia_ineficiente']:g}" in titulo
    assert f"{h['P4.pct_subinversion_en_pico']:.0%}" in titulo
    otro = "días enteros" if h["P4.concentracion"] == "ciertas horas" else "ciertas horas"
    assert otro not in titulo
    assert "coinciden con las barras" in subtitulo


# ---------------------------------------------------------------- textos
def test_conclusiones_no_llevan_digitos_en_la_plantilla(diag):
    plantillas = diag.value("{k: v for k, v in conclusiones.items() if k.startswith('P4.')}")
    assert {"P4.hipotesis", "P4.gasto", "P4.subinversion", "P4.concentracion", "P4.patrones"} <= set(plantillas)
    for clave, plantilla in plantillas.items():
        assert not re.search(r"\d", re.sub(r"\{[^{}]*\}", "", plantilla)), clave


def test_el_gasto_cita_los_mxn_los_porcentajes_y_los_dias_exactos(diag, calib, dias):
    texto = diag.value("rellenar(conclusiones['P4.gasto'])")
    for valor in (f"{calib['mxn_ineficiente']:,.0f}", f"{calib['mxn_extra_total']:,.0f}", f"{calib['pct_ineficiente']:.0%}",
                  f"{calib['pct_regla_anterior']:.0%}", f"{calib['mxn_ineficiente_nivel']['Alto']:,.0f}",
                  f"{calib['mxn_justificado']:,.0f}"):
        assert valor in texto, valor
    for fecha in _h(diag)["P4.fechas_ineficiente"]:
        assert str(pd.Timestamp(fecha).day) in texto


def test_la_subinversion_cita_zona_horas_y_dias_resaltados(diag, calib, dias):
    texto = diag.value("rellenar(conclusiones['P4.subinversion'])")
    assert f"{calib['zh_subinversion']:,}" in texto
    resalte = diag.value("RESALTE_SUBINVERSION")
    resaltados = [f.strftime("%Y-%m-%d") for f in dias.index[dias.zh_subinversion >= resalte]]
    h = _h(diag)
    assert list(h["P4.dias_resaltados"]) == resaltados and h["P4.n_dias_resaltados"] == len(resaltados)


def test_los_patrones_citan_conteo_o_correlacion_y_su_veredicto(diag, patrones):
    texto = diag.value("rellenar(conclusiones['P4.patrones'])")
    for patron, veredicto in (("inercia", patrones["inercia"][1]), ("calendario", patrones["calendario"][3]),
                              ("respuesta_tardia", patrones["respuesta_tardia"][3])):
        assert veredicto in diag.value(f"hallazgos['P4.lectura_{patron}']")
        assert diag.value(f"hallazgos['P4.lectura_{patron}']") in texto
    assert f"{patrones['inercia'][0]}" in texto
    assert f"{patrones['respuesta_tardia'][0]:+.2f}" in texto.replace("−", "-") or f"{patrones['respuesta_tardia'][0]:.2f}" in texto


def test_ningun_texto_de_p4_muestra_un_cero_negativo(diag):
    for id_fig in (ID_DIA, ID_CAL):
        textos = diag.value(f"[figs['{id_fig}']._suptitle.get_text()] + [a.get_title(loc='left') for a in figs['{id_fig}'].axes] "
                          f"+ [t.get_text() for a in figs['{id_fig}'].axes for t in a.texts + a.get_xticklabels() + a.get_yticklabels()]")
        assert not [t for t in textos if CERO_NEGATIVO.search(t)], id_fig
    conclusiones = diag.value("[rellenar(v) for k, v in conclusiones.items() if k.startswith('P4.')]")
    assert not [t for t in conclusiones if CERO_NEGATIVO.search(t)]


def test_parametros_nuevos_estan_en_la_configuracion_y_son_los_del_recalculo(diag, excel):
    assert diag.value("[MIN_DIAS_PATRON_P4, VENTANA_INERCIA_DIAS_P4, tuple(DIAS_FIJOS_P4), tuple(DOW_FIN_DE_SEMANA_P4), "
                    "K_RESPUESTA_TARDIA_P4, CORR_MIN_RESPUESTA_TARDIA_P4, FRACCION_DIA_ENTERO_P4]") == [
        recalculo.MIN_DIAS_PATRON_P4, recalculo.VENTANA_INERCIA_DIAS_P4, list(recalculo.DIAS_FIJOS_P4),
        list(recalculo.DOW_FIN_DE_SEMANA_P4), recalculo.K_RESPUESTA_TARDIA_P4, recalculo.CORR_MIN_RESPUESTA_TARDIA_P4,
        recalculo.FRACCION_DIA_ENTERO_P4]
    assert diag.value("CORTE_INEFICIENTE") == recalculo.CORTE_INEFICIENTE_P4
    assert diag.value("hallazgos['E0.rango_normal.maximo']") == recalculo.rango_normal(excel)[2]


def test_ningun_pago_extra_queda_sin_ratio_esperado(diag):
    """La clasificación no deja zona-horas con pago extra sin ratio esperado: si faltara la base, el script se detiene."""
    assert diag.value("int(d.loc[d.pago_extra, 'esperado'].isna().sum())") == 0


def test_el_texto_de_sub_inversion_en_pico_solo_cita_el_porcentaje(diag):
    h = _h(diag)
    texto = diag.value("rellenar(conclusiones['P4.concentracion'])")
    assert f"{h['P4.pct_subinversion_en_pico']:.0%} de las zona-horas en sub-inversión cae en hora pico" in texto
    assert "en cambio" not in texto


def test_la_regla_anterior_se_cita_solo_como_comparacion_de_porcentajes(diag, calib):
    texto = diag.value("rellenar(conclusiones['P4.gasto'])")
    assert "que sí evitó" not in texto
    assert f"saldría {calib['pct_regla_anterior']:.0%}, frente al {calib['pct_ineficiente']:.0%}" in texto


def test_la_muestra_de_los_patrones_cita_los_pares_y_los_dias(diag, excel):
    h = _h(diag)
    texto = diag.value("rellenar(conclusiones['P4.patrones'])")
    assert f"{h['P4.patron.respuesta_tardia.n']:,} pares zona-hora" in texto
    assert f"solo {h['P4.n_dias']} días" in texto and "muestra de" not in texto
    lluvia_igual = len(excel["RAW_DATA"].groupby(["DATE", "HOUR"]).PRECIPITATION_MM.nunique().unique()) == 1
    assert h["E0.lluvia_igual_en_zonas"] in (True, lluvia_igual) and ("lluvia es idéntica" in texto) is lluvia_igual


# ---------------------------------------------------------------- figura ↔ Excel (spec 8.1.1): lo dibujado frente al recálculo
def _dibujado_por_dia(diag, dias):
    """Lo dibujado en `p4_dia_a_dia`, un renglón por fecha del Excel: barras por clase y número de la franja."""
    recargo, alto, justificado, _ = _colores(diag)
    franja = {round(x): int(texto) for texto, x in diag.value(
        f"[[t.get_text(), float(t.get_position()[0])] for t in figs['{ID_DIA}'].axes[0].texts]")}
    return pd.DataFrame({"recargo": [v for _, v in _barras(diag, recargo)], "alto": [v for _, v in _barras(diag, alto)],
                         "justificado": [v for _, v in _barras(diag, justificado)],
                         "zh": [franja[i] for i in range(len(dias))]}, index=dias.index)


def _numeros_en(texto):
    return [int(n) for n in re.findall(r"\b\d{1,2}\b", texto)]


def test_dia_a_dia_dibuja_los_dias_del_excel_y_solo_las_tres_clases_de_mxn(diag, excel, dias):
    """Cobertura: un día por fecha del Excel; en el panel de barras no hay más rectángulos que las tres clases y los fondos de fin de semana."""
    assert len(dias) == excel["RAW_DATA"].DATE.nunique()
    recargo, alto, justificado, gris = _colores(diag)
    colores = diag.value(f"[plt.matplotlib.colors.to_hex(p.get_facecolor()) for p in figs['{ID_DIA}'].axes[1].patches]")
    fines = int(dias.dow.isin(recalculo.DOW_FIN_DE_SEMANA_P4).sum())
    assert {c: colores.count(c) for c in set(colores)} == {
        recargo: len(dias), alto: len(dias), justificado: len(dias), **({gris: fines} if fines else {})}
    leyenda = diag.value(f"[t.get_text() for t in figs['{ID_DIA}'].axes[1].get_legend().get_texts()]")
    assert leyenda[3:] == [f"Lluvia {t.lower()}" for t in recalculo.TRAMOS[1:]]


def test_dia_a_dia_marca_el_maximo_del_rango_normal_el_corte_y_el_resalte(diag, excel):
    """Umbrales: el eje y el subtítulo usan el máximo del rango normal estimado del Excel, el corte de 1.2 y el resalte de la spec."""
    maximo = recalculo.rango_normal(excel)[2]
    eje = diag.value(f"figs['{ID_DIA}'].axes[1].get_ylabel()")
    assert eje.endswith(f"(> {maximo:g})")
    _, subtitulo = _titulo_y_subtitulo(diag, ID_DIA)
    assert f"ratio esperado ya era ≤ {recalculo.CORTE_INEFICIENTE_P4:g}" in subtitulo
    assert f"MXN = (EARNINGS − {maximo:g}) × pedidos" in subtitulo
    assert f"(resaltadas desde {recalculo.RESALTE_SUBINVERSION_P4})" in subtitulo
    assert diag.value("RESALTE_SUBINVERSION") == recalculo.RESALTE_SUBINVERSION_P4


def test_titulo_y_subtitulo_del_dia_a_dia_citan_lo_dibujado(diag, excel, dias):
    dibujado = _dibujado_por_dia(diag, dias)
    ineficiente = float((dibujado.recargo + dibujado.alto).sum())
    total = ineficiente + float(dibujado.justificado.sum())
    titulo, subtitulo = _titulo_y_subtitulo(diag, ID_DIA)
    assert f"el {ineficiente / total:.0%} del pago extra fue ineficiente" in titulo
    assert f"y {int(dibujado.zh.sum()):,} zona-horas saturadas" in titulo
    assert f"{ineficiente:,.0f} de {total:,.0f} MXN" in subtitulo
    raw = excel["RAW_DATA"]
    assert f"de las {raw.ZONE.nunique()} zonas · N = {len(raw):,} zona-horas, {len(dibujado)} días" in subtitulo


def test_las_conclusiones_citan_el_mxn_y_la_sub_inversion_de_cada_dia_dibujado(diag, dias):
    dibujado = _dibujado_por_dia(diag, dias)
    ineficiente = dibujado.recargo + dibujado.alto
    gasto = diag.value("rellenar(conclusiones['P4.gasto'])")
    citados = [(int(dia), mxn) for dia, mxn in re.findall(r"el (\d+) \(([\d,]+) MXN\)", gasto)]
    assert citados == [(f.day, f"{v:,.0f}") for f, v in ineficiente.items() if v > 0]

    sub = diag.value("rellenar(conclusiones['P4.subinversion'])")
    assert sub.startswith(f"**Sub-inversión.** {int(dibujado.zh.sum()):,} zona-horas")
    resaltados = [f.day for f, n in dibujado.zh.items() if n >= recalculo.RESALTE_SUBINVERSION_P4]
    if resaltados:
        lista = re.search(rf"llegan a {recalculo.RESALTE_SUBINVERSION_P4} o más \(([^)]*)\)", sub)
        assert lista and _numeros_en(lista.group(1)) == resaltados
        assert f"el máximo es de {dibujado.zh.max()} zona-horas, el {dibujado.zh.idxmax().day}." in sub
    else:
        assert f"el máximo es de {dibujado.zh.max()} zona-horas" in sub


def _calendario_dibujado(diag):
    """(MXN, sub-inversión) dibujados como DataFrames fecha × hora, con 0 donde la celda queda en gris."""
    return tuple(pd.DataFrame(_matriz(diag, i)).fillna(0.0) for i in (0, 1))


def test_calendario_cubre_los_dias_del_excel_y_las_24_horas_en_los_dos_paneles(diag, excel):
    n_dias = excel["RAW_DATA"].DATE.nunique()
    for indice in (0, 1):
        matriz = _matriz(diag, indice)
        assert len(matriz) == n_dias and {len(fila) for fila in matriz} == {24}, indice
        horas = diag.value(f"[t.get_text() for t in figs['{ID_CAL}'].axes[{indice}].get_xticklabels()]")
        assert horas == [str(h) for h in range(24)], indice


def test_escala_de_color_del_calendario_va_de_cero_al_maximo_recalculado(diag, excel, calendario):
    """Umbrales y marcas: cada panel empieza en 0 y llega al máximo del recálculo, con su escala de un solo tono."""
    for indice, (matriz, mapa) in enumerate(zip(calendario, ("Oranges", "Purples"))):
        vmin, vmax, nombre = diag.value(f"escala_imagen_p4(figs['{ID_CAL}'].axes[{indice}])")
        assert vmin == 0 and vmax == pytest.approx(float(matriz.to_numpy().max()), rel=1e-9) and nombre == mapa
    etiquetas = diag.value(f"[a.get_ylabel() for a in figs['{ID_CAL}'].axes[2:]]")
    assert etiquetas[1] == f"Zona-horas (de {excel['RAW_DATA'].ZONE.nunique()})"
    titulos = diag.value(f"[''.join(a.get_title(loc=l) for l in ('left', 'center', 'right')) for a in figs['{ID_CAL}'].axes[:2]]")
    assert "ineficiente" in titulos[0] and titulos[1].startswith("Sub-inversión")


def test_titulo_del_calendario_y_su_conclusion_citan_lo_dibujado(diag, excel):
    mxn, sub = _calendario_dibujado(diag)
    horas_por_dia = (mxn[mxn.sum(axis=1) > 0] > 0).sum(axis=1)
    mediana = float(horas_por_dia.median())
    concentracion = "días enteros" if mediana >= recalculo.FRACCION_DIA_ENTERO_P4 * 24 else "ciertas horas"
    en_pico = float(sub[recalculo.horas_pico(excel)].to_numpy().sum() / sub.to_numpy().sum())
    titulo, subtitulo = _titulo_y_subtitulo(diag, ID_CAL)
    assert f"se concentra en {concentracion} (mediana de {mediana:g} h por día afectado)" in titulo
    assert f"y el {en_pico:.0%} de la sub-inversión cae en hora pico" in titulo
    raw = excel["RAW_DATA"]
    assert f"de las {raw.ZONE.nunique()} zonas" in subtitulo and f"N = {len(raw):,} zona-horas, {len(mxn)} días" in subtitulo

    texto = diag.value("rellenar(conclusiones['P4.concentracion'])")
    horas = re.search(r"en las horas ([^:]*):", texto)
    assert horas and [int(h) for h in re.findall(r"\d+", horas.group(1))] == [int(h) for h in mxn.columns[(mxn > 0).any(axis=0)]]
    assert f"En los {len(horas_por_dia)} días con MXN ineficiente, el gasto ocupa una mediana de {mediana:g} de las 24 horas" in texto
    assert f"son {concentracion}" in texto and f"El {en_pico:.0%} de las zona-horas en sub-inversión cae en hora pico" in texto
