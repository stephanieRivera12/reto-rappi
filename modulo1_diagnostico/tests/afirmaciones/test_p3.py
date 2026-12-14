"""Afirmaciones de P3: sensibilidad y vulnerabilidad por zona, umbral de quiebre, ratio esperado y zonas secundarias."""
import math
import random
import re

import pytest

import recalculo

pytestmark = pytest.mark.e2e

ID_SENS, ID_PORQUE = "p3_sensibilidad_zonas", "p3_por_que_zonas"
CERO_NEGATIVO = re.compile(r"(?<![\d.])[-−]0(?:\.0+)?(?![\d.])")


def cerca(a, b):
    return math.isclose(a, b, rel_tol=1e-9, abs_tol=1e-12)


def cerca_reg(a, b):
    """Coeficientes de regresión: rel_tol 1e-6."""
    return math.isclose(a, b, rel_tol=1e-6, abs_tol=1e-12)


def fmt(valor, formato="+.2f"):
    """Formato del texto con el cero negativo normalizado, como `formatear` del script."""
    texto = format(valor, formato)
    return format(abs(valor), formato) if float(texto.rstrip("% ")) == 0 else texto


def _h(diag):
    return diag.value("hallazgos_json()")


@pytest.fixture(scope="module")
def sens(excel):
    return recalculo.sensibilidad_p3(excel)


@pytest.fixture(scope="module")
def umbrales(excel):
    return recalculo.umbrales_p3(excel)


@pytest.fixture(scope="module")
def cambios(excel):
    return recalculo.cambios_por_zona_p3(excel)


def _sensibles(sens):
    return {z for z, v in sens[0].items() if v["grupo"] == "mas_sensible"}


def _zonas(excel):
    return sorted(excel["RAW_DATA"].ZONE.unique())


# ---------------------------------------------------------------- nivel 3 (★)
def test_zonas_son_las_del_excel(diag, excel):
    zonas = diag.value("hallazgos['P3.zonas']")
    assert isinstance(zonas, list) or isinstance(zonas, tuple)
    assert sorted(zonas) == _zonas(excel) and len(zonas) == 14


def test_aumento_y_diferencia_frente_al_resto_coinciden(diag, excel, sens):
    h = _h(diag)
    for zona, r in sens[0].items():
        aumento, dif = h[f"P3.aumento.{zona}"], h[f"P3.diferencia_vs_resto.{zona}"]
        assert cerca(aumento["valor"], r["aumento"]) and cerca(dif["valor"], r["dif"])
        assert dif["n"] == r["n"] and dif["dias"] == r["dias"] and aumento["n"] == r["n"]
        assert dif["ic_inferior"] <= dif["valor"] <= dif["ic_superior"]
        assert aumento["ic_inferior"] <= aumento["valor"] <= aumento["ic_superior"]
        assert cerca(dif["ic_inferior"], r["ic"][0]) and cerca(dif["ic_superior"], r["ic"][1])


def test_la_diferencia_usa_la_mediana_de_las_otras_13_no_la_media(diag, excel, sens):
    """Con la media del resto las diferencias salen distintas: el recálculo y el script usan la mediana."""
    ll = recalculo._lluvia_moderada_fuerte(excel)
    media_otras = (ll.groupby("ts").exceso.transform("sum") - ll.exceso) / (ll.groupby("ts").exceso.transform("size") - 1)
    con_media = (ll.exceso - media_otras).groupby(ll.ZONE).mean()
    h = _h(diag)
    assert any(not math.isclose(con_media[z], h[f"P3.diferencia_vs_resto.{z}"]["valor"], rel_tol=1e-6)
               for z in sens[0])


def test_grupo_de_cada_zona_y_zonas_sensibles_coinciden(diag, excel, sens):
    h = _h(diag)
    for zona, r in sens[0].items():
        assert h[f"P3.grupo.{zona}"] == r["grupo"]
    assert set(h["P3.zonas_sensibles"]) == _sensibles(sens)
    assert len(h["P3.zonas_sensibles"]) == len(_sensibles(sens)) > 0


def test_vulnerable_es_nivel_seco_mas_aumento_sobre_el_corte(diag, sens):
    h = _h(diag)
    for zona, r in sens[0].items():
        assert h[f"P3.vulnerable.{zona}"] is r["vulnerable"]
        assert cerca(h[f"P3.ratio_seco.{zona}"], r["seco"]) and cerca(h[f"P3.ratio_lluvia.{zona}"], r["lluvia"])
    assert set(h["P3.zonas_vulnerables"]) == {z for z, r in sens[0].items() if r["vulnerable"]}


def test_cambio_de_pedidos_y_repartidores_por_zona_coincide(diag, cambios):
    h = _h(diag)
    minimo = diag.value("MIN_DIAS_IC")
    for zona, lados in cambios.items():
        for lado, clave in (("pedidos", "cambio_pedidos_pct"), ("repartidores", "cambio_repartidores_pct")):
            media, ic, n, dias = lados[lado]
            est = h[f"P3.{clave}.{zona}"]
            assert cerca(est["valor"], media) and est["n"] == n and est["dias"] == dias
            if dias < minimo:
                assert est["ic_inferior"] is None and est["ic_superior"] is None
            else:
                assert est["ic_inferior"] <= est["valor"] <= est["ic_superior"]
                assert cerca(est["ic_inferior"], ic[0]) and cerca(est["ic_superior"], ic[1])


def test_tipo_de_umbral_sigue_la_regla(diag, umbrales):
    por_zona, unico, tipo = umbrales
    h = _h(diag)
    assert h["P3.tipo_umbral"] == tipo
    assert h["P3.tipo_umbral"] in ("por_zona", "unico", "grupo_sensibilidad")
    if tipo == "por_zona":
        assert all(h[f"P3.umbral_mm_h.{z}"] is not None for z in por_zona)


def _comparar_estimacion(est, esperado):
    valor, inferior, superior = esperado[:3]
    assert cerca_reg(est["valor"], valor)
    assert cerca_reg(est["ic_inferior"], inferior) and cerca_reg(est["ic_superior"], superior)


def test_umbral_pendiente_y_base_por_zona_coinciden_con_el_reajuste(diag, umbrales):
    por_zona, unico, _ = umbrales
    h = _h(diag)
    for zona, r in por_zona.items():
        _comparar_estimacion(h[f"P3.pendiente_mm_h.{zona}"], r["pendiente"])
        assert h[f"P3.pendiente_mm_h.{zona}"]["n"] == r["pendiente"][3] and h[f"P3.pendiente_mm_h.{zona}"]["dias"] == r["pendiente"][4]
        base = h[f"P3.base_por_hora.{zona}"]
        assert sorted(int(k) for k in base) == list(range(24))
        assert all(cerca_reg(base[str(k)], v) for k, v in r["base"].items())
        if r["umbral"] is None:
            assert h[f"P3.umbral_mm_h.{zona}"] is None
        else:
            _comparar_estimacion(h[f"P3.umbral_mm_h.{zona}"], r["umbral"])
    if unico["umbral"] is None:
        assert h["P3.umbral_unico_mm_h"] is None
    else:
        _comparar_estimacion(h["P3.umbral_unico_mm_h"], unico["umbral"])


def test_un_umbral_estimable_cae_dentro_de_lo_observado_y_su_pendiente_es_positiva(diag):
    h = _h(diag)
    maximo = diag.value("float(d.PRECIPITATION_MM.max())")
    for zona in h["P3.zonas"]:
        umbral = h[f"P3.umbral_mm_h.{zona}"]
        if umbral is not None:
            assert 0 <= umbral["ic_inferior"] <= umbral["valor"] <= umbral["ic_superior"] <= maximo
            assert h[f"P3.pendiente_mm_h.{zona}"]["ic_inferior"] > 0


def _celdas_al_azar(excel, cuantas=3):
    zonas, horas = _zonas(excel), range(24)
    rng = random.Random(2026)
    return [(rng.choice(zonas), rng.choice(horas), rng.choice(recalculo.TRAMOS)) for _ in range(cuantas)]


def _valor_esperado(excel, sens, efectos, zona, hora, tramo):
    base, n, dias = recalculo.celda_base_p3(excel, zona, hora)
    efecto = 0.0 if tramo == "Seco" else efectos[tramo][0]
    dif = sens[0][zona]["dif"] if sens[0][zona]["grupo"] == "mas_sensible" and tramo in recalculo.CON_LLUVIA_FUERTE else 0.0
    return base + efecto + dif, n, dias


def _ratio_esperado(diag, zona, hora, tramo):
    return diag.value(f"_json_seguro(hallazgos['P3.ratio_esperado.{zona}'][({hora}, '{tramo.lower()}')])")


def test_ratio_esperado_cubre_24_horas_por_4_tramos_en_las_14_zonas(diag):
    resumen = diag.value("{z: sorted(hallazgos['P3.ratio_esperado.' + z]) for z in hallazgos['P3.zonas']}")
    esperado = sorted((hora, tramo) for hora in range(24) for tramo in ("seco", "ligera", "moderada", "fuerte"))
    assert len(resumen) == 14
    for zona, celdas in resumen.items():
        assert [tuple(c) for c in celdas] == esperado, zona


@pytest.mark.parametrize("indice", range(3))
def test_tres_celdas_de_ratio_esperado_al_azar_coinciden(diag, excel, sens, indice):
    efectos = recalculo.efecto_lluvia(excel)
    zona, hora, tramo = _celdas_al_azar(excel)[indice]
    valor, n, dias = _valor_esperado(excel, sens, efectos, zona, hora, tramo)
    est = _ratio_esperado(diag, zona, hora, tramo)
    assert cerca_reg(est["valor"], valor) and est["n"] == n and est["dias"] == dias
    assert est["ic_inferior"] is None and est["ic_superior"] is None


@pytest.mark.parametrize("zona_sensible, tramo", [(True, "Fuerte"), (True, "Moderada"), (True, "Ligera"), (False, "Moderada")])
def test_la_diferencia_se_suma_solo_a_zonas_mas_sensibles_con_lluvia_moderada_o_fuerte(diag, excel, sens, zona_sensible, tramo):
    efectos = recalculo.efecto_lluvia(excel)
    zonas = sorted(_sensibles(sens)) if zona_sensible else sorted(set(_zonas(excel)) - _sensibles(sens))
    zona, hora = zonas[0], 13
    valor, n, dias = _valor_esperado(excel, sens, efectos, zona, hora, tramo)
    est = _ratio_esperado(diag, zona, hora, tramo)
    assert cerca_reg(est["valor"], valor) and est["n"] == n and est["dias"] == dias
    seco = _ratio_esperado(diag, zona, hora, "Seco")["valor"]
    suma = efectos[tramo][0] + (sens[0][zona]["dif"] if zona_sensible and tramo != "Ligera" else 0.0)
    assert cerca_reg(est["valor"] - seco, suma)


def test_ninguna_celda_base_tiene_menos_de_5_filas(excel):
    assert recalculo.celdas_base_con_pocas_filas_p3(excel) == []


def test_zonas_secundarias_son_las_mas_cercanas_del_mismo_grupo(diag, excel, sens):
    grupos = {z: v["grupo"] for z, v in sens[0].items()}
    esperado = recalculo.secundarias_p3(excel, grupos)
    h = _h(diag)
    for zona, vecinas in esperado.items():
        assert tuple(h[f"P3.zonas_secundarias.{zona}"]) == vecinas
        assert all(grupos[v] == grupos[zona] and v != zona for v in vecinas)
        assert len(vecinas) <= diag.value("N_SECUNDARIAS")


def test_el_contrato_acepta_lo_registrado_para_p3(diag):
    """Con P5 ya registrado el contrato acepta el conjunto completo (necesita las etapas etapa0, p2, p3 y p5 en una ejecución parcial)."""
    diag.inject('''
def _comprobar_contrato_p3():
    from contrato_modulo2.construccion import HallazgoFaltante, construir_parametros
    try:
        parametros = construir_parametros(hallazgos)
    except HallazgoFaltante as error:
        return str(error)
    return "completo" if len(parametros.zonas) == len(hallazgos["P3.zonas"]) else "zonas incompletas"
''')
    resultado = diag.value("_comprobar_contrato_p3()")
    assert resultado == "completo", resultado


# ---------------------------------------------------------------- nivel 2: lo dibujado
def _eje(id_fig):
    return f"figs['{id_fig}'].axes[0]"


def _filas_sensibilidad(sens):
    """[('Ciudad', seco, lluvia, None)] + zonas por diferencia ascendente (las más sensibles arriba)."""
    zonas = sorted(sens[0], key=lambda z: sens[0][z]["dif"])
    return [("Ciudad", sens[1]["seco"], sens[1]["lluvia"])] + [(z, sens[0][z]["seco"], sens[0][z]["lluvia"]) for z in zonas]


# ---- figura ↔ Excel (spec 8.1.1) · p3_sensibilidad_zonas
# Valores: flechas seco → lluvia, aumento y diferencia con su IC · Cobertura: Ciudad + las 14 zonas; «sin IC» solo con menos
# días que el mínimo · Orden: por diferencia frente al resto, la más sensible arriba · Filtro: zona-horas con lluvia moderada
# o fuerte · Umbrales y marcas: línea de 1.8 con su franja, separación de Ciudad y color y negrita por grupo · Texto: título
# (zonas más sensibles) y subtítulo (N y días), todo contra el recálculo.
def test_flechas_van_del_ratio_en_seco_al_ratio_con_lluvia_en_orden_de_sensibilidad(diag, sens):
    flechas = sorted(diag.value(f"flechas({_eje(ID_SENS)})"), key=lambda f: f[0][1])
    filas = _filas_sensibilidad(sens)
    assert len(flechas) == 15
    for y, ((cola, punta), (_, seco, lluvia)) in enumerate(zip(flechas, filas)):
        assert cola[0] == pytest.approx(seco, rel=1e-9) and punta[0] == pytest.approx(lluvia, rel=1e-9)
        assert cola[1] == y and punta[1] == y
    etiquetas = diag.value(f"[t.get_text() for t in {_eje(ID_SENS)}.get_yticklabels()]")
    assert etiquetas == [f[0] for f in filas]


def test_flechas_coinciden_con_los_datos_de_la_figura(diag):
    datos = diag.value(f"datos_fig_json('{ID_SENS}')")
    col = datos["columns"]
    filas = {f[col.index("y")]: (f[col.index("ratio_seco")], f[col.index("ratio_lluvia")]) for f in datos["data"]}
    for cola, punta in diag.value(f"flechas({_eje(ID_SENS)})"):
        assert (cola[0], punta[0]) == pytest.approx(filas[cola[1]], rel=1e-9)


def test_columna_derecha_trae_el_aumento_y_la_diferencia_con_su_ic(diag, sens):
    x_aumento, x_dif = diag.value("[X_TEXTO_P3, X_TEXTO_P3 + DESPL_COLUMNA_P3]")
    textos = diag.value(f"[[t.get_text(), *t.get_position()] for t in {_eje(ID_SENS)}.texts "
                      f"if t.get_text() and not isinstance(t, plt.matplotlib.text.Annotation)]")
    por_celda = {(round(x, 9), y): t for t, x, y in textos}
    for y, (zona, seco, lluvia) in enumerate(_filas_sensibilidad(sens)):
        aumento = fmt(lluvia - seco)
        assert por_celda[(round(x_aumento, 9), y)] == aumento, zona
        if zona == "Ciudad":
            assert por_celda[(round(x_dif, 9), y)] == "—"
        else:
            r = sens[0][zona]
            ic = f"[{fmt(r['ic'][0])}, {fmt(r['ic'][1])}]" if r["ic"] is not None else "(sin IC)"
            assert por_celda[(round(x_dif, 9), y)] == f"{fmt(r['dif'])}  {ic}", zona


def test_los_ratios_dibujados_caben_en_el_eje(diag, sens):
    lim = diag.value(f"{_eje(ID_SENS)}.get_xlim()")
    for _, seco, lluvia in _filas_sensibilidad(sens):
        assert lim[0] < seco < lim[1] and lim[0] < lluvia < lim[1]


def test_linea_roja_y_su_franja_en_el_corte_de_saturacion_y_ciudad_separada(diag):
    rojas = diag.value(f"[list(l.get_xdata()) for l in {_eje(ID_SENS)}.lines if l.get_color() == '{'#ec4647'}']")
    assert len(rojas) == 1 and rojas[0] == pytest.approx([recalculo.CORTE_SATURACION] * 2)
    franjas = diag.value(f"[[p.get_x(), p.get_x() + p.get_width()] for p in {_eje(ID_SENS)}.patches]")
    assert len(franjas) == 1 and franjas[0] == pytest.approx([recalculo.CORTE_SATURACION, diag.value("LIMITES_X_P3[1]")])
    horizontales = [ys for xs, ys in diag.value(f"lineas({_eje(ID_SENS)})") if xs == [0.0, 1.0]]
    assert horizontales == [[0.5, 0.5]], "una sola línea separa la fila Ciudad (y = 0) de las zonas"


def test_flechas_y_columnas_se_destacan_por_el_grupo_del_excel(diag, sens):
    """Ciudad en tinta; más sensibles en azul fuerte y en negrita; el resto en gris y sin negrita."""
    tinta, azul, gris = diag.value("[TINTA, C_TRAMO['Fuerte'], C_TRAMO['Seco']]")
    filas = _filas_sensibilidad(sens)
    grupo = {z: v["grupo"] for z, v in sens[0].items()}
    esperado_color = [tinta] + [azul if grupo[z] == "mas_sensible" else gris for z, *_ in filas[1:]]
    assert [c for _, c in diag.value(f"colores_flechas_p3({_eje(ID_SENS)})")] == esperado_color
    x_aumento = diag.value("X_TEXTO_P3")
    pesos = dict(diag.value(f"[[t.get_position()[1], t.get_fontweight()] for t in {_eje(ID_SENS)}.texts "
                            f"if not isinstance(t, plt.matplotlib.text.Annotation) and t.get_position()[0] == {x_aumento}]"))
    assert [pesos[y] for y in range(len(filas))] == ["bold"] + ["bold" if grupo[z] == "mas_sensible" else "normal" for z, *_ in filas[1:]]


def test_sensibilidad_solo_usa_las_horas_con_lluvia_moderada_o_fuerte(diag, excel):
    """Filtro: la punta de Ciudad es la media con lluvia moderada o fuerte; con cualquier lluvia saldría otra."""
    raw = recalculo._datos_p2(excel)
    cualquiera = raw[raw.tramo != "Seco"].dropna(subset=["exceso"])
    _, punta = next(f for f in diag.value(f"flechas({_eje(ID_SENS)})") if f[0][1] == 0)
    assert not math.isclose(punta[0], float(cualquiera.ratio.mean()), rel_tol=1e-6)


def test_titulo_y_subtitulo_de_la_sensibilidad_salen_de_los_hallazgos(diag, excel, sens):
    h = _h(diag)
    titulo = diag.value(f"figs['{ID_SENS}']._suptitle.get_text()")
    subtitulo = diag.value(f"{_eje(ID_SENS)}.get_title(loc='left')")
    sensibles = _sensibles(sens)
    esperado = "se confirma" if sensibles else "se descarta"
    otro = "se descarta" if sensibles else "se confirma"
    assert esperado in titulo and otro not in titulo
    assert all(z in titulo for z in sensibles) and not any(z in titulo for z in set(sens[0]) - sensibles)
    dias = h["P3.dias_lluvia"]
    assert dias == sens[0]["Centro"]["dias"]
    ll = recalculo._lluvia_moderada_fuerte(excel)
    assert f"N = {len(ll):,} zona-horas, {ll.DATE.nunique()} días" in subtitulo
    assert h["P3.n_zona_horas_lluvia"] == sum(r["n"] for r in sens[0].values())
    leyenda = "\n".join(diag.value(f"[t.get_text() for t in {_eje(ID_SENS)}.get_legend().get_texts()]"))
    assert "Más sensible" in leyenda and "Como el resto" in leyenda


# ---- figura ↔ Excel (spec 8.1.1) · p3_por_que_zonas
# Valores: puntos de pedidos y repartidores, barra gris que los une e IC · Cobertura: las 14 zonas; sin IC (punto vacío)
# justo los lados con menos días que el mínimo · Orden: por cambio de repartidores · Filtro: lluvia moderada o fuerte con
# pago normal · Umbrales y marcas: línea de cero y negrita de las más sensibles · Texto: título (brechas) y subtítulo (N y días).
def _puntos_por_que(diag, color):
    """[(x, y)] de los puntos 'o' del color dado, ordenados por y."""
    return sorted((tuple(p) for p in diag.value(
        f"[[float(l.get_xdata()[0]), float(l.get_ydata()[0])] for l in {_eje(ID_PORQUE)}.lines "
        f"if l.get_marker() == 'o' and l.get_color() == {color!r}]")), key=lambda p: p[1])


def test_por_que_dibuja_pedidos_y_repartidores_de_cada_zona_en_orden(diag, cambios):
    c_ped, c_rt = diag.value("[C_PED, C_RT]")
    orden = sorted(cambios, key=lambda z: cambios[z]["repartidores"][0], reverse=True)   # y = 0 abajo: el cambio menos negativo
    pedidos, repartidores = _puntos_por_que(diag, c_ped), _puntos_por_que(diag, c_rt)
    assert len(pedidos) == len(repartidores) == 14
    for y, zona in enumerate(orden):
        assert pedidos[y] == pytest.approx((cambios[zona]["pedidos"][0], y), rel=1e-9)
        assert repartidores[y] == pytest.approx((cambios[zona]["repartidores"][0], y), rel=1e-9)
    etiquetas = diag.value(f"[t.get_text() for t in {_eje(ID_PORQUE)}.get_yticklabels()]")
    assert [e.split(" (")[0] for e in etiquetas] == orden


def test_por_que_marca_en_negrita_solo_las_zonas_mas_sensibles_y_pone_su_atributo(diag, sens):
    sensibles = _sensibles(sens)
    marcas = diag.value(f"[[t.get_text(), t.get_fontweight()] for t in {_eje(ID_PORQUE)}.get_yticklabels()]")
    for texto, peso in marcas:
        zona = texto.split(" (")[0]
        assert (peso == "bold") is (zona in sensibles), zona
    atributos = diag.value("ATRIBUTOS_HA.etiqueta.to_dict()")
    for texto, _ in marcas:
        zona = texto.split(" (")[0]
        assert texto == (f"{zona} ({atributos[zona]})" if atributos[zona] else zona)


def test_por_que_dibuja_los_ic_del_excel_y_vacios_los_lados_sin_ic(diag, cambios):
    segmentos = diag.value(f"[s.tolist() for c in {_eje(ID_PORQUE)}.collections "
                         f"if isinstance(c, plt.matplotlib.collections.LineCollection) for s in c.get_segments()]")
    dibujados = sorted((round(min(s[0][0], s[1][0]), 6), round(max(s[0][0], s[1][0]), 6)) for s in segmentos)
    lados = [cambios[z][lado] for z in cambios for lado in ("pedidos", "repartidores")]
    assert dibujados == sorted((round(ic[0], 6), round(ic[1], 6)) for _, ic, _, _ in lados if ic is not None)
    vacios = diag.value(f"sorted(float(l.get_xdata()[0]) for l in {_eje(ID_PORQUE)}.lines "
                      f"if l.get_marker() == 'o' and plt.matplotlib.colors.to_hex(l.get_markerfacecolor()) == '#ffffff')")
    sin_ic = sorted(media for media, ic, _, dias in lados if dias < recalculo.MIN_DIAS_IC_P3)
    assert vacios == pytest.approx(sin_ic, rel=1e-9)


def test_por_que_une_pedidos_y_repartidores_con_una_barra_gris_y_marca_el_cero(diag, cambios):
    orden = sorted(cambios, key=lambda z: cambios[z]["repartidores"][0], reverse=True)
    barras = sorted((ys[0], xs) for xs, ys in diag.value(f"lineas({_eje(ID_PORQUE)})")
                    if len(xs) == 2 and ys[0] == ys[1])
    assert [y for y, _ in barras] == list(range(len(orden)))
    for (_, xs), zona in zip(barras, orden):
        assert xs == pytest.approx([cambios[zona]["repartidores"][0], cambios[zona]["pedidos"][0]], rel=1e-9)
    verticales = [xs for xs, ys in diag.value(f"lineas({_eje(ID_PORQUE)})") if ys == [0.0, 1.0]]
    assert verticales == [[0.0, 0.0]]


def test_titulo_del_por_que_dice_que_lado_separa_a_las_sensibles(diag, excel, sens, cambios):
    h = _h(diag)
    sensibles = _sensibles(sens)
    resto = set(sens[0]) - sensibles

    def media(zonas, lado):
        return sum(cambios[z][lado][0] for z in zonas) / len(zonas)
    brecha_rt = media(sensibles, "repartidores") - media(resto, "repartidores")
    brecha_ped = media(sensibles, "pedidos") - media(resto, "pedidos")
    assert cerca(h["P3.brecha_repartidores_pp"], brecha_rt) and cerca(h["P3.brecha_pedidos_pp"], brecha_ped)
    assert h["P3.lado_que_separa"] == ("repartidores" if abs(brecha_rt) > abs(brecha_ped) else "pedidos")
    titulo = diag.value(f"figs['{ID_PORQUE}']._suptitle.get_text()")
    assert h["P3.lado_que_separa"] in titulo
    assert fmt(media(sensibles, "repartidores"), "+.0f") in titulo and fmt(media(resto, "repartidores"), "+.0f") in titulo
    subtitulo = diag.value(f"{_eje(ID_PORQUE)}.get_title(loc='left')")
    n, dias = recalculo.muestra_por_que_p3(excel)
    assert f"N = {n:,} zona-horas, {dias} días;" in subtitulo


def test_por_que_avisa_de_las_zonas_con_menos_dias_que_el_minimo_y_las_dibuja_sin_ic(diag, cambios):
    minimo = diag.value("MIN_DIAS_IC")
    sin_ic = {z for z, lados in cambios.items() if min(lados["pedidos"][3], lados["repartidores"][3]) < minimo}
    h = _h(diag)
    assert set(h["P3.por_que.zonas_sin_ic"]) == sin_ic
    titulo = diag.value(f"figs['{ID_PORQUE}']._suptitle.get_text()")
    subtitulo = diag.value(f"{_eje(ID_PORQUE)}.get_title(loc='left')")
    assert "sin IC" not in titulo and "\n" not in titulo
    assert ("sin IC" in subtitulo) is bool(sin_ic)
    assert h["P3.por_que.nota_ic"] in subtitulo
    assert ("sin IC" in diag.value("rellenar(conclusiones['P3.por_que'])")) is bool(sin_ic)
    vacios = diag.value(f"[plt.matplotlib.colors.to_hex(l.get_markerfacecolor()) for l in {_eje(ID_PORQUE)}.lines if l.get_marker() == 'o']")
    assert sum(1 for c in vacios if c == "#ffffff") == 2 * len(sin_ic)


# ---------------------------------------------------------------- textos y veredicto
def test_veredictos_salen_de_los_hallazgos_y_de_las_zonas_sensibles(diag, sens, excel):
    h = _h(diag)
    sensibles = _sensibles(sens)
    assert h["P3.veredicto_desigual"] == ("se confirma" if sensibles else "se descarta")
    elevadas = {z for z in sensibles if z in recalculo.ATRIBUTO_COLOR_HA["elev"]}
    assert h["P3.veredicto_atributos"] == ("se confirma" if sensibles and elevadas == sensibles else "se descarta")
    texto = diag.value("rellenar(conclusiones['P3.hipotesis'])")
    for veredicto in (h["P3.veredicto_desigual"], h["P3.veredicto_atributos"]):
        assert veredicto in texto
    assert all(z in texto for z in sensibles)


def test_las_conclusiones_citan_sus_hallazgos(diag, sens):
    h = _h(diag)
    sensibilidad = diag.value("rellenar(conclusiones['P3.sensibilidad'])")
    for zona in _sensibles(sens):
        assert zona in sensibilidad and fmt(sens[0][zona]["dif"]) in sensibilidad
    assert f"{h['P3.dias_lluvia']}" in sensibilidad
    vulnerables = {z for z, r in sens[0].items() if r["vulnerable"]}
    texto = diag.value("rellenar(conclusiones['P3.vulnerabilidad'])")
    assert all(z in texto for z in vulnerables)
    por_que = diag.value("rellenar(conclusiones['P3.por_que'])")
    assert h["P3.lado_que_separa"] in por_que
    umbral = diag.value("rellenar(conclusiones['P3.umbral'])")
    assert h["P3.tipo_umbral"].replace("_", " ") in umbral or h["P3.tipo_umbral"] in umbral
    assert f"{h['P3.n_umbral_estimable']}" in umbral


def test_el_texto_dice_cuantas_zonas_tienen_umbral_estimable(diag, umbrales):
    por_zona, _, _ = umbrales
    h = _h(diag)
    assert h["P3.n_umbral_estimable"] == sum(v["umbral"] is not None for v in por_zona.values())
    assert set(h["P3.zonas_sin_umbral"]) == {z for z, v in por_zona.items() if v["umbral"] is None}


def test_conclusiones_no_llevan_digitos_en_la_plantilla(diag):
    plantillas = diag.value("{k: v for k, v in conclusiones.items() if k.startswith('P3.')}")
    assert {"P3.hipotesis", "P3.sensibilidad", "P3.vulnerabilidad", "P3.por_que", "P3.umbral", "P3.modulo"} <= set(plantillas)
    for clave, plantilla in plantillas.items():
        assert not re.search(r"\d", re.sub(r"\{[^{}]*\}", "", plantilla)), clave


def test_ningun_texto_de_p3_muestra_un_cero_negativo(diag):
    for id_fig in (ID_SENS, ID_PORQUE):
        eje = _eje(id_fig)
        textos = diag.value(f"[figs['{id_fig}']._suptitle.get_text(), {eje}.get_title(loc='left')] + textos({eje}) "
                          f"+ [t.get_text() for t in {eje}.get_yticklabels()] + [t.get_text() for t in {eje}.get_legend().get_texts()]")
        assert not [t for t in textos if CERO_NEGATIVO.search(t)], id_fig
    conclusiones = diag.value("[rellenar(v) for k, v in conclusiones.items() if k.startswith('P3.')]")
    assert not [t for t in conclusiones if CERO_NEGATIVO.search(t)]


def test_parametros_nuevos_estan_en_la_configuracion(diag):
    h = _h(diag)
    assert h["cfg.n_horas_pico_zona"] == recalculo.N_HORAS_PICO_ZONA_P3
    assert h["cfg.n_secundarias"] == recalculo.N_SECUNDARIAS_P3
    assert h["cfg.dist_max_secundaria_km"] == recalculo.DIST_MAX_SECUNDARIA_KM_P3
    assert h["cfg.min_filas_celda_base"] == recalculo.MIN_FILAS_CELDA_BASE_P3
    assert diag.value("MIN_FILAS_CELDA_BASE > 0 and RADIO_TIERRA_KM > 0 and len(LIMITES_X_P3) == 2")


# ---- cada frase cualitativa se apoya en un hallazgo
def test_la_muestra_de_dias_se_dice_segun_el_minimo_para_el_ic(diag, sens):
    minimo = diag.value("MIN_DIAS_IC")
    dias = sens[0]["Centro"]["dias"]
    esperado = "no alcanza el mínimo" if dias < minimo else "supera el mínimo"
    for clave in ("P3.sensibilidad", "P3.umbral"):
        texto = diag.value(f"rellenar(conclusiones['{clave}'])")
        assert esperado in texto, clave
        assert ("no alcanza el mínimo" in texto) is (dias < minimo)
        assert "puede no ser" not in texto and "salen anchos" not in texto


def test_el_ancho_medio_del_ic_de_la_diferencia_se_cita_y_coincide(diag, sens):
    anchos = [r["ic"][1] - r["ic"][0] for r in sens[0].values()]
    esperado = sum(anchos) / len(anchos)
    assert cerca_reg(_h(diag)["P3.ancho_ic_diferencia"], esperado)
    assert f"{esperado:.2f}" in diag.value("rellenar(conclusiones['P3.sensibilidad'])")


def test_arranca_mas_cerca_compara_el_nivel_en_seco_con_la_mediana_de_las_demas(diag, sens):
    import statistics
    h = _h(diag)
    for zona, r in sens[0].items():
        otras = statistics.median(v["seco"] for z, v in sens[0].items() if z != zona)
        assert h[f"P3.arranca_mas_cerca.{zona}"] is (r["seco"] > otras), zona
    vulnerables_no_sensibles = [z for z, r in sens[0].items() if r["vulnerable"] and r["grupo"] != "mas_sensible"]
    assert set(h["P3.vulnerables_no_sensibles"]) == set(vulnerables_no_sensibles)
    texto = diag.value("rellenar(conclusiones['P3.vulnerabilidad'])")
    for zona in vulnerables_no_sensibles:
        assert ("más cerca del corte: su nivel en seco" in texto) or ("no arranca" in texto)
    assert ("sube como el resto" not in texto)

