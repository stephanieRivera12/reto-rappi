"""Afirmaciones de P5: efecto de los niveles de pago sobre los repartidores y el ratio, por tramo de lluvia, y su figura."""
import math
import re

import pytest

import recalculo

pytestmark = pytest.mark.e2e

ID_FIG = "p5_interaccion_pago_lluvia"
TRAMOS, NIVELES = recalculo.TRAMOS, recalculo.NIVELES
CON_EXTRA = NIVELES[1:]
CERO_NEGATIVO = re.compile(r"(?<![\d.])[-−]0(?:\.0+)?(?![\d.])")


def cerca(a, b):
    return math.isclose(a, b, rel_tol=1e-9, abs_tol=1e-12)


def cerca_reg(a, b):
    """Coeficientes de regresión: rel_tol 1e-6."""
    return math.isclose(a, b, rel_tol=1e-6, abs_tol=1e-12)


def _h(diag):
    return diag.value("hallazgos_json()")


@pytest.fixture(scope="module")
def pago(excel):
    return recalculo.efecto_pago(excel)


@pytest.fixture(scope="module")
def celdas(excel):
    return recalculo.celdas_relativas_p5(excel)


def _comparar_estimacion(est, esperada):
    """`est` (dict de la Estimacion del script) frente a (valor, ic_inf, ic_sup, n, dias) del reajuste."""
    valor, inf, sup, n, dias = esperada
    assert cerca_reg(est["valor"], valor)
    assert est["n"] == n and est["dias"] == dias
    if inf is None:
        assert est["ic_inferior"] is None and est["ic_superior"] is None and est["significativo"] is None
    else:
        assert cerca_reg(est["ic_inferior"], inf) and cerca_reg(est["ic_superior"], sup)
        assert est["significativo"] is (not (inf <= 0 <= sup))


# ---------------------------------------------------------------- nivel 3 (★)
@pytest.mark.parametrize("nivel", CON_EXTRA)
@pytest.mark.parametrize("tramo", TRAMOS)
def test_efecto_en_pct_de_cada_nivel_por_tramo_coincide_con_el_reajuste(diag, pago, nivel, tramo):
    _comparar_estimacion(_h(diag)[f"P5.efecto_rt_pct.{nivel.lower()}.{tramo.lower()}"], pago["rt_pct"][(nivel, tramo)])


@pytest.mark.parametrize("nivel", CON_EXTRA)
@pytest.mark.parametrize("tramo", TRAMOS)
def test_efecto_en_el_ratio_de_cada_nivel_por_tramo_coincide_con_el_reajuste(diag, pago, nivel, tramo):
    _comparar_estimacion(_h(diag)[f"P5.efecto_ratio.{nivel.lower()}.{tramo.lower()}"], pago["ratio"][(nivel, tramo)])


@pytest.mark.parametrize("nivel", CON_EXTRA)
def test_efecto_agrupado_viene_del_modelo_sin_interaccion(diag, pago, nivel):
    _comparar_estimacion(_h(diag)[f"P5.efecto_rt_pct_agrupado.{nivel.lower()}"], pago["agrupado"][nivel])


def test_el_nivel_normal_no_tiene_efecto_y_las_claves_van_en_minuscula(diag):
    h = _h(diag)
    assert not [k for k in h if k.startswith("P5.efecto_rt_pct") and ".normal" in k]
    assert not [k for k in h if k.startswith("P5.") and any(t in k for t in TRAMOS + NIVELES)]


def test_los_dias_de_cada_efecto_son_los_de_su_celda_nivel_por_tramo(diag, excel):
    raw = excel["RAW_DATA"]
    nivel, tramo = recalculo._nivel(raw.EARNINGS), recalculo._tramo(raw.PRECIPITATION_MM)
    h = _h(diag)
    for n in CON_EXTRA:
        for t in TRAMOS:
            dias = raw.DATE[(nivel == n) & (tramo == t)].nunique()
            assert h[f"P5.efecto_rt_pct.{n.lower()}.{t.lower()}"]["dias"] == dias == h[f"P5.efecto_ratio.{n.lower()}.{t.lower()}"]["dias"]


def test_lineas_paralelas_es_la_prueba_conjunta_de_la_interaccion(diag, pago):
    h = _h(diag)
    for clave, esperado in (("P5.lineas_paralelas", pago["p_rt"]), ("P5.lineas_paralelas_ratio", pago["p_ratio"])):
        assert 0 <= h[clave] <= 1
        assert cerca_reg(math.log(h[clave]), math.log(esperado))   # colas de p muy pequeñas: se compara el logaritmo


def _veredicto_esperado(p, alfa, fiables, total):
    if p >= alfa:
        return "se descarta"
    return "se confirma" if fiables == total else "tendencia, no concluyente"


def test_veredicto_sigue_la_prueba_conjunta_y_la_fiabilidad_de_las_celdas_de_interaccion(diag, pago, celdas):
    h = _h(diag)
    alfa = 1 - diag.value("NIVEL_IC")
    inter = [(n, t) for n in CON_EXTRA for t in TRAMOS[1:]]
    fiables = sum(celdas[("rt_pct", n, t)][3] >= recalculo.MIN_FILAS_CELDA_P5 and celdas[("rt_pct", n, t)][4] >= recalculo.MIN_DIAS_IC_P5
                  for n, t in inter)
    assert h["P5.celdas_interaccion"] == len(inter) and h["P5.celdas_interaccion_fiables"] == fiables
    esperado = _veredicto_esperado(pago["p_rt"], alfa, fiables, len(inter))
    assert h["P5.veredicto"] == esperado
    texto = diag.value("rellenar(conclusiones['P5.hipotesis'])")
    assert h["P5.frase_veredicto"] in texto
    for otro in {"se confirma", "se descarta", "tendencia, no concluyente"} - {esperado}:
        assert otro not in texto


@pytest.mark.parametrize("p, fiables, total, esperado", [
    (1e-9, 6, 6, "se confirma"), (1e-9, 5, 6, "tendencia, no concluyente"), (1e-9, 0, 6, "tendencia, no concluyente"),
    (0.049, 6, 6, "se confirma"), (0.05, 6, 6, "se descarta"), (0.4, 0, 6, "se descarta"), (0.4, 6, 6, "se descarta")])
def test_regla_de_tres_estados_del_veredicto(diag, p, fiables, total, esperado):
    assert diag.value(f"veredicto_interaccion({p}, 0.05, {fiables}, {total})") == esperado


def test_la_lectura_de_lluvia_fuerte_dice_contra_que_compara_y_cita_las_dos_bases(diag, pago, celdas):
    texto = diag.value("rellenar(conclusiones['P5.hipotesis'])").replace("−", "-")
    assert "Frente al pago normal con la misma lluvia" in texto and "Frente a seco con pago normal" in texto
    for valor in (pago["rt_pct"][("Recargo", "Fuerte")][0], pago["rt_pct"][("Recargo", "Seco")][0],
                  celdas[("rt_pct", "Recargo", "Fuerte")][0], celdas[("rt_pct", "Alto", "Fuerte")][0]):
        assert f"{valor:+.0f}" in texto


def test_muestra_del_modelo_es_la_de_las_filas_con_repartidores(diag, pago, excel):
    h = _h(diag)
    raw = excel["RAW_DATA"]
    con_repartidores = raw[raw.CONNECTED_RT > 0]
    assert h["P5.n_filas"] == pago["n"] == len(con_repartidores)
    assert h["P5.n_dias"] == con_repartidores.DATE.nunique()
    assert h["P5.filas_sin_repartidores"] == len(raw) - len(con_repartidores)


def test_desfase_t1_compara_el_pago_en_t_con_los_repartidores_en_t_mas_1(diag, excel):
    t1, t0, persistencia = recalculo.desfase_p5(excel)
    h = _h(diag)
    _comparar_estimacion(h["P5.desfase_t1"], t1)
    _comparar_estimacion(h["P5.desfase_t0"], t0)
    assert cerca(h["P5.desfase_persistencia"], persistencia)


def test_recargo_por_zona_en_pico_seco_da_el_minimo_y_el_maximo(diag, excel):
    por_zona = recalculo.recargo_pct_por_zona_p5(excel)
    h = _h(diag)
    minimo, maximo = min(por_zona, key=por_zona.get), max(por_zona, key=por_zona.get)
    assert cerca_reg(h["P5.recargo_pct_zona_min"], por_zona[minimo]) and h["P5.recargo_pct_zona_min_zona"] == minimo
    assert cerca_reg(h["P5.recargo_pct_zona_max"], por_zona[maximo]) and h["P5.recargo_pct_zona_max_zona"] == maximo
    assert h["P5.recargo_pct_zona_min"] <= h["P5.recargo_pct_zona_max"]
    assert h["P5.n_zonas_recargo"] == len(por_zona)


@pytest.mark.parametrize("panel", ("rt_pct", "ratio"))
def test_celdas_relativas_a_seco_con_pago_normal_coinciden_con_el_reajuste(diag, celdas, panel):
    h = _h(diag)
    for nivel in NIVELES:
        for tramo in TRAMOS:
            _comparar_estimacion(h[f"P5.celda.{panel}.{nivel.lower()}.{tramo.lower()}"], celdas[(panel, nivel, tramo)])


def test_celda_fiable_es_tener_dias_y_filas_suficientes(diag, celdas):
    h = _h(diag)
    dias_min, filas_min = diag.value("[MIN_DIAS_IC, MIN_FILAS_CELDA_P5]")
    assert (dias_min, filas_min) == (recalculo.MIN_DIAS_IC_P5, recalculo.MIN_FILAS_CELDA_P5)
    for nivel in NIVELES:
        for tramo in TRAMOS:
            _, _, _, n, dias = celdas[("rt_pct", nivel, tramo)]
            assert h[f"P5.celda_fiable.{nivel.lower()}.{tramo.lower()}"] is (dias >= dias_min and n >= filas_min)


# ---------------------------------------------------------------- contrato
def test_el_contrato_acepta_el_conjunto_completo_de_hallazgos(diag):
    diag.inject('''
def _comprobar_contrato_completo():
    from contrato_modulo2.construccion import a_diccionario, construir_parametros
    from contrato_modulo2.validacion import validar
    parametros = construir_parametros(hallazgos)
    datos = a_diccionario(parametros)
    validar(datos)
    efecto = parametros.efecto_pago_repartidores_pct
    return [len(efecto.recargo), len(efecto.alto), len(efecto.agrupado), len(parametros.zonas)]
''')
    assert diag.value("_comprobar_contrato_completo()") == [4, 4, 2, diag.value("hallazgos['E0.zonas']")]


# ---------------------------------------------------------------- nivel 2: lo dibujado
def _leer(diag):
    diag.inject(f'''
def _leer_p5():
    fig = figs["{ID_FIG}"]
    salida = []
    for ax in fig.axes[:2]:
        lineas, celdas, barras = {{}}, {{}}, {{}}
        for l in ax.lines:
            g = l.get_gid() or ""
            if g.startswith("linea|"):
                lineas[g[6:]] = [[float(v) for v in l.get_xdata()], [float(v) for v in l.get_ydata()]]
            elif g.startswith("celda|"):
                celdas[g[6:]] = {{"x": float(l.get_xdata()[0]), "y": float(l.get_ydata()[0]),
                                 "vacio": plt.matplotlib.colors.to_hex(l.get_markerfacecolor()) == "#ffffff",
                                 "color": plt.matplotlib.colors.to_hex(l.get_color())}}
        for c in ax.collections:
            g = c.get_gid() or ""
            if g.startswith("barra|"):
                s = c.get_segments()
                barras[g[6:]] = [[float(s[0][0][0]), float(s[0][0][1]), float(s[0][1][1])], len(s)]
        salida.append({{"lineas": lineas, "celdas": celdas, "barras": barras}})
    return salida
''')
    return diag.value("_leer_p5()")


@pytest.fixture(scope="module")
def despl(diag):
    """Separación horizontal entre tramos, leída una sola vez para todas las pruebas del módulo."""
    return diag.value("DESPL_X_TRAMO_P5")


def _x(despl, nivel, tramo):
    return NIVELES.index(nivel) + (TRAMOS.index(tramo) - (len(TRAMOS) - 1) / 2) * despl


def test_cada_linea_une_los_tres_niveles_de_su_tramo_con_la_estimacion_de_la_celda(diag, celdas, despl):
    paneles = _leer(diag)
    for ax, panel in zip(paneles, ("rt_pct", "ratio")):
        assert set(ax["lineas"]) == set(TRAMOS)
        for tramo in TRAMOS:
            xs, ys = ax["lineas"][tramo]
            assert xs == pytest.approx([_x(despl, n, tramo) for n in NIVELES])
            assert ys == pytest.approx([celdas[(panel, n, tramo)][0] for n in NIVELES], rel=1e-6)


def test_la_celda_de_referencia_vale_cero_en_los_dos_paneles(diag):
    for ax in _leer(diag):
        assert ax["celdas"]["Seco|Normal"]["y"] == 0 and ax["lineas"]["Seco"][1][0] == 0


def test_barras_de_error_solo_en_celdas_con_dias_y_filas_suficientes(diag, celdas, despl):
    paneles = _leer(diag)
    for ax, panel in zip(paneles, ("rt_pct", "ratio")):
        esperadas = {f"{t}|{n}": celdas[(panel, n, t)] for n in NIVELES for t in TRAMOS
                     if celdas[(panel, n, t)][1] is not None}
        assert set(ax["barras"]) == set(esperadas)
        assert esperadas, "al menos una celda debe llevar IC"
        for gid, (valor, inf, sup, _, _) in esperadas.items():
            (x, bajo, alto), segmentos = ax["barras"][gid]
            assert segmentos == 1
            assert (bajo, alto) == pytest.approx((inf, sup), rel=1e-6)
            assert ax["celdas"][gid]["y"] == pytest.approx(valor, rel=1e-6)
            tramo, nivel = gid.split("|")
            assert x == pytest.approx(_x(despl, nivel, tramo))


def test_celdas_sin_ic_llevan_marcador_vacio_y_las_demas_marcador_lleno(diag, celdas, despl):
    paneles = _leer(diag)
    colores = diag.value("C_TRAMO")
    for ax, panel in zip(paneles, ("rt_pct", "ratio")):
        assert len(ax["celdas"]) == len(NIVELES) * len(TRAMOS)
        for nivel in NIVELES:
            for tramo in TRAMOS:
                _, inf, _, n, dias = celdas[(panel, nivel, tramo)]
                celda = ax["celdas"][f"{tramo}|{nivel}"]
                referencia = (nivel, tramo) == ("Normal", "Seco")
                fiable = dias >= recalculo.MIN_DIAS_IC_P5 and n >= recalculo.MIN_FILAS_CELDA_P5
                assert celda["vacio"] is (not fiable), (nivel, tramo)
                assert (f"{tramo}|{nivel}" in ax["barras"]) is (fiable and not referencia)
                assert celda["color"] == colores[tramo]
                assert celda["x"] == pytest.approx(_x(despl, nivel, tramo))


def test_las_lineas_y_los_ejes_siguen_la_paleta_y_los_niveles_del_script(diag):
    paneles = _leer(diag)
    diag.inject(f'''
def _estructura_p5():
    fig = figs["{ID_FIG}"]
    return {{"ejes": len(fig.axes), "etiquetas_x": [[t.get_text() for t in a.get_xticklabels()] for a in fig.axes],
            "colores": {{l.get_gid()[6:]: plt.matplotlib.colors.to_hex(l.get_color()) for a in fig.axes[:1] for l in a.lines
                        if (l.get_gid() or "").startswith("linea|")}}}}
''')
    e = diag.value("_estructura_p5()")
    assert e["ejes"] == 2 and len(paneles) == 2
    assert e["colores"] == diag.value("{t: C_TRAMO[t] for t in TRAMOS}")
    for etiquetas in e["etiquetas_x"]:
        assert len(etiquetas) == len(NIVELES) and all(n in t for n, t in zip(NIVELES, etiquetas))


def test_datos_de_la_figura_son_las_celdas_en_formato_largo(diag, celdas):
    datos = diag.value(f"datos_fig_json('{ID_FIG}')")
    col = datos["columns"]
    assert len(datos["data"]) == 2 * len(NIVELES) * len(TRAMOS)
    for fila in datos["data"]:
        esperado = celdas[(fila[col.index("panel")], fila[col.index("nivel")], fila[col.index("tramo")])]
        assert fila[col.index("valor")] == pytest.approx(esperado[0], rel=1e-6)
        assert (fila[col.index("ic_inferior")] is None) is (esperado[1] is None)
        assert fila[col.index("n")] == esperado[3] and fila[col.index("dias")] == esperado[4]


def _titulo_y_subtitulo(diag):
    return diag.value(f"[figs['{ID_FIG}']._suptitle.get_text(), [t for t in figs['{ID_FIG}'].texts if t is not figs['{ID_FIG}']._suptitle][0].get_text()]")


def test_titulo_es_la_conclusion_de_los_hallazgos_en_una_linea(diag):
    h = _h(diag)
    titulo, subtitulo = _titulo_y_subtitulo(diag)
    assert h["P5.frase_veredicto"] in titulo and "\n" not in titulo
    assert diag.value("hallazgos['P5.p_texto']") in titulo
    assert f"{h['P5.celdas_interaccion_fiables']} de {h['P5.celdas_interaccion']} celdas de interacción fiables" in titulo
    for otro in {"se confirma", "se descarta", "tendencia, no concluyente"} - {h["P5.veredicto"]}:
        assert otro not in titulo
    assert f"{h['P5.n_filas']:,}" in subtitulo and f"{h['P5.n_dias']} días" in subtitulo
    assert f"{diag.value('MIN_DIAS_IC')} días" in subtitulo


def test_titulo_y_subtitulo_no_se_encima_con_nada(diag):
    diag.inject(f'''
def _solapan_p5():
    fig = figs["{ID_FIG}"]
    fig.canvas.draw()
    pintor = fig._get_renderer()
    titulo = fig._suptitle.get_window_extent(pintor)
    subtitulo = [t for t in fig.texts if t is not fig._suptitle][0].get_window_extent(pintor)
    ejes = [a.get_tightbbox(pintor) for a in fig.axes[:2]]
    return [bool(titulo.overlaps(subtitulo)), float(titulo.y0 - subtitulo.y1)] + [bool(subtitulo.overlaps(e)) for e in ejes] + [
        bool(titulo.x1 > fig.bbox.x1), bool(subtitulo.x1 > fig.bbox.x1)]
''')
    titulo_con_subtitulo, separacion, *resto = diag.value("_solapan_p5()")
    assert not titulo_con_subtitulo and separacion >= 0
    assert not any(resto)


# ---------------------------------------------------------------- textos
def test_conclusiones_no_llevan_digitos_en_la_plantilla(diag):
    plantillas = diag.value("{k: v for k, v in conclusiones.items() if k.startswith('P5.')}")
    assert {"P5.hipotesis", "P5.efecto", "P5.desfase", "P5.zonas", "P5.precaucion"} <= set(plantillas)
    for clave, plantilla in plantillas.items():
        assert not re.search(r"\d", re.sub(r"\{[^{}]*\}", "", plantilla)), clave


def test_el_efecto_cita_el_recargo_y_el_alto_en_seco_y_el_agrupado(diag, pago):
    texto = diag.value("rellenar(conclusiones['P5.efecto'])").replace("−", "-")
    for nivel in CON_EXTRA:
        assert f"{pago['agrupado'][nivel][0]:+.0f}" in texto, nivel
        assert f"{pago['rt_pct'][(nivel, 'Seco')][0]:+.0f}" in texto, nivel


def test_la_hipotesis_cita_la_prueba_conjunta_y_el_conteo_de_celdas_fiables(diag, celdas):
    h = _h(diag)
    texto = diag.value("rellenar(conclusiones['P5.hipotesis'])") + diag.value("rellenar(conclusiones['P5.precaucion'])")
    assert diag.value("hallazgos['P5.p_texto']") in texto
    fiables = sum(celdas[("rt_pct", n, t)][3] >= recalculo.MIN_FILAS_CELDA_P5 and celdas[("rt_pct", n, t)][4] >= recalculo.MIN_DIAS_IC_P5
                  for n in CON_EXTRA for t in TRAMOS)
    assert h["P5.celdas_extra_fiables"] == fiables and h["P5.celdas_extra"] == len(CON_EXTRA) * len(TRAMOS)
    assert f"{fiables} de las {len(CON_EXTRA) * len(TRAMOS)}" in texto


def test_el_texto_de_zonas_cita_el_rango_y_las_zonas_extremas(diag, excel):
    por_zona = recalculo.recargo_pct_por_zona_p5(excel)
    texto = diag.value("rellenar(conclusiones['P5.zonas'])").replace("−", "-")
    assert f"{min(por_zona.values()):+.0f}" in texto and f"{max(por_zona.values()):+.0f}" in texto
    assert min(por_zona, key=por_zona.get) in texto and max(por_zona, key=por_zona.get) in texto


def test_el_desfase_cita_las_dos_estimaciones_y_la_persistencia(diag, excel):
    t1, t0, persistencia = recalculo.desfase_p5(excel)
    texto = diag.value("rellenar(conclusiones['P5.desfase'])").replace("−", "-")
    assert f"{t1[0]:+.0f}" in texto and f"{t0[0]:+.0f}" in texto and f"{persistencia:.0%}" in texto


def test_ningun_texto_de_p5_muestra_un_cero_negativo(diag):
    textos = diag.value(f"[figs['{ID_FIG}']._suptitle.get_text()] + [a.get_title(loc='left') for a in figs['{ID_FIG}'].axes] "
                      f"+ [t.get_text() for t in figs['{ID_FIG}'].texts] "
                      f"+ [t.get_text() for a in figs['{ID_FIG}'].axes for t in a.texts + a.get_xticklabels() + a.get_yticklabels()]")
    assert not [t for t in textos if CERO_NEGATIVO.search(t)]
    conclusiones = diag.value("[rellenar(v) for k, v in conclusiones.items() if k.startswith('P5.')]")
    assert not [t for t in conclusiones if CERO_NEGATIVO.search(t)]


def test_parametros_nuevos_estan_en_la_configuracion(diag):
    assert diag.value("MIN_FILAS_CELDA_P5") == recalculo.MIN_FILAS_CELDA_P5
    assert diag.value("[FORMULA_INTERACCION_P5, FORMULA_AGRUPADA_P5]") == [
        "{y} ~ C(nivel) * C(tramo) + C(HOUR) + C(ZONE)", "{y} ~ C(nivel) + C(tramo) + C(HOUR) + C(ZONE)"]
    assert diag.value("hallazgos['cfg.min_filas_celda_p5']") == recalculo.MIN_FILAS_CELDA_P5


# ---------------------------------------------------------------- figura ↔ Excel (spec 8.1.1): lo dibujado frente al recálculo
INTERACCION = [(n, t) for n in CON_EXTRA for t in TRAMOS[1:]]


def _fmt_pct(valor):
    """«+N» sin cero negativo, como se escribe un valor redondeado del texto."""
    texto = f"{valor:+.0f}"
    return f"{abs(valor):+.0f}" if float(texto) == 0 else texto


def test_cada_marcador_es_el_valor_recalculado_de_su_celda(diag, celdas):
    """Valores: los 12 marcadores de cada panel, también los que no llevan IC, son la celda del recálculo."""
    for ax, panel in zip(_leer(diag), ("rt_pct", "ratio")):
        for nivel in NIVELES:
            for tramo in TRAMOS:
                assert ax["celdas"][f"{tramo}|{nivel}"]["y"] == pytest.approx(celdas[(panel, nivel, tramo)][0], rel=1e-6, abs=1e-12)


def test_cada_panel_dibuja_solo_la_linea_de_cero_y_los_topes_de_sus_ic(diag, celdas, despl):
    """Cobertura y marcas: fuera de las líneas, celdas e IC con `gid`, solo hay la línea de cero y dos topes por IC,
    a la altura de los extremos del recálculo; los IC son las únicas colecciones."""
    for indice, panel in enumerate(("rt_pct", "ratio")):
        con_ic = {(n, t): celdas[(panel, n, t)] for n in NIVELES for t in TRAMOS if celdas[(panel, n, t)][1] is not None}
        resto = diag.value(f"lineas_sin_gid_p5(figs['{ID_FIG}'].axes[{indice}])")
        ceros = [ys for _, ys, _ in resto if len(ys) == 2]
        assert ceros == [[0.0, 0.0]], panel
        topes = sorted([xs[0], ys[0]] for xs, ys, _ in resto if len(ys) == 1)
        esperados = sorted([_x(despl, n, t), extremo] for (n, t), (_, inf, sup, _, _) in con_ic.items() for extremo in (inf, sup))
        assert len(topes) == len(esperados) == 2 * len(con_ic), panel
        for (x, y), (xe, ye) in zip(topes, esperados):
            assert x == pytest.approx(xe) and y == pytest.approx(ye, rel=1e-6), panel
        gids = diag.value(f"[c.get_gid() for c in figs['{ID_FIG}'].axes[{indice}].collections]")
        assert sorted(gids) == sorted(f"barra|{t}|{n}" for n, t in con_ic), panel


def test_leyenda_trae_los_cuatro_tramos_y_la_regla_de_minimos_del_recalculo(diag):
    leyenda = diag.value(f"[t.get_text() for t in figs['{ID_FIG}'].legends[0].get_texts()]")
    assert leyenda == [*TRAMOS, f"Menos de {recalculo.MIN_DIAS_IC_P5} días o {recalculo.MIN_FILAS_CELDA_P5} filas: tendencia, sin IC"]


def test_niveles_del_eje_x_llevan_el_rango_observado_en_el_excel(diag, excel):
    """Umbrales y marcas: la etiqueta de cada nivel trae el mínimo y el máximo de earnings que el Excel tiene en ese nivel."""
    rangos = recalculo.rango_por_nivel(excel)
    esperadas = [f"{n}\n({rangos[n][0]:.0f}–{rangos[n][1]:.0f} MXN)" for n in NIVELES]
    for indice in (0, 1):
        assert diag.value(f"[t.get_text() for t in figs['{ID_FIG}'].axes[{indice}].get_xticklabels()]") == esperadas, indice
        assert diag.value(f"figs['{ID_FIG}'].axes[{indice}].get_ylabel()").endswith("frente a seco con pago normal"), indice


def test_titulo_y_subtitulo_citan_la_prueba_del_recalculo_y_los_marcadores_dibujados(diag, excel, pago):
    """Lo que cita el texto: valor p del reajuste, celdas de interacción con marcador lleno, celdas con pago extra
    con marcador vacío y la muestra del Excel (filas con repartidores)."""
    rt = _leer(diag)[0]["celdas"]
    minimo = diag.value("P_MINIMO_TEXTO_P5")
    p_texto = f"p < {minimo:g}" if pago["p_rt"] < minimo else f"p = {pago['p_rt']:.3f}"
    llenas = sum(not rt[f"{t}|{n}"]["vacio"] for n, t in INTERACCION)
    titulo, subtitulo = _titulo_y_subtitulo(diag)
    assert f"({p_texto}; {llenas} de {len(INTERACCION)} celdas de interacción fiables)" in titulo
    extra = [(n, t) for n in CON_EXTRA for t in TRAMOS]
    vacias = sum(rt[f"{t}|{n}"]["vacio"] for n, t in extra)
    assert f"({vacias} de las {len(extra)} celdas con pago extra)" in subtitulo
    assert f"Marcador vacío = menos de {recalculo.MIN_DIAS_IC_P5} días o {recalculo.MIN_FILAS_CELDA_P5} filas" in subtitulo
    con_repartidores = excel["RAW_DATA"][excel["RAW_DATA"].CONNECTED_RT > 0]
    assert f"N = {len(con_repartidores):,} zona-horas, {con_repartidores.DATE.nunique()} días." in subtitulo
    assert f"IC {recalculo.NIVEL_IC_P5:.0%}" in subtitulo


def test_la_lectura_de_lluvia_fuerte_cita_los_puntos_dibujados(diag, celdas):
    """Los números de «Frente a seco con pago normal (la figura)» son los marcadores del panel de repartidores."""
    rt = _leer(diag)[0]["celdas"]
    y = {clave: celda["y"] for clave, celda in rt.items()}
    texto = diag.value("rellenar(conclusiones['P5.hipotesis'])").replace("−", "-")
    assert (f"con lluvia fuerte el recargo llega a {_fmt_pct(y['Fuerte|Recargo'])} % y el nivel alto a {_fmt_pct(y['Fuerte|Alto'])} %"
            in texto)
    assert f"que en seco ({_fmt_pct(y['Seco|Recargo'])} % y {_fmt_pct(y['Seco|Alto'])} %)" in texto
    assert f"la lluvia fuerte ya resta {abs(y['Fuerte|Normal']):.0f} % de repartidores" in texto
    dias = [celdas[("rt_pct", n, "Fuerte")][4] for n in CON_EXTRA]
    con_ic = all(f"Fuerte|{n}" in _leer(diag)[0]["barras"] for n in CON_EXTRA)
    dia_txt = [f"{d} día" if d == 1 else f"{d} días" for d in dias]
    assert f"Las celdas de lluvia fuerte son de {dia_txt[0]} (recargo) y {dia_txt[1]} (nivel alto), {'con' if con_ic else 'sin'} IC." in texto
