"""Afirmaciones de H-A: ratio alto estructural por zona, y su figura."""
import math
import re

import pytest

import recalculo

pytestmark = pytest.mark.e2e

ID_FIG = "ha_pedidos_vs_repartidores"


def cerca(a, b):
    return math.isclose(a, b, rel_tol=1e-9, abs_tol=1e-12)


def _zonas(diag):
    return diag.value("sorted(raw.ZONE.unique())")


# ---- nivel 3 (★): el número coincide con el Excel recalculado con pandas directo
def test_relativos_y_desviacion_por_zona_coinciden(diag, excel):
    r, h = recalculo.ratio_estructural(excel), diag.value("hallazgos_json()")
    assert set(r) == set(_zonas(diag))
    for zona, (ped, rt, desv) in r.items():
        assert cerca(h[f"HA.ped_rel.{zona}"], ped)
        assert cerca(h[f"HA.rt_rel.{zona}"], rt)
        assert cerca(h[f"HA.desviacion.{zona}"], desv)


def test_desviacion_es_ped_rel_entre_rt_rel_menos_uno(diag):
    h = diag.value("hallazgos_json()")
    for zona in _zonas(diag):
        assert cerca(h[f"HA.desviacion.{zona}"], h[f"HA.ped_rel.{zona}"] / h[f"HA.rt_rel.{zona}"] - 1)


def test_desviacion_minima_y_maxima_con_su_zona(diag, excel):
    desv = {z: v[2] for z, v in recalculo.ratio_estructural(excel).items()}
    h = diag.value("hallazgos_json()")
    assert h["HA.zona_desviacion_min"] == min(desv, key=desv.get)
    assert h["HA.zona_desviacion_max"] == max(desv, key=desv.get)
    assert cerca(h["HA.desviacion_min"], min(desv.values()))
    assert cerca(h["HA.desviacion_max"], max(desv.values()))


def test_maxima_desviacion_en_pico_seco_coincide(diag, excel):
    desv = recalculo.desviacion_pico_seca(excel)
    h = diag.value("hallazgos_json()")
    assert cerca(h["HA.max_desv_pico_seca"], max(abs(v) for v in desv.values()))
    assert h["HA.zona_max_desv_pico_seca"] == max(desv, key=lambda z: abs(desv[z]))


def test_se_sostiene_si_alguna_zona_sale_de_la_franja(diag, excel):
    desv = [v[2] for v in recalculo.ratio_estructural(excel).values()]
    h = diag.value("hallazgos_json()")
    assert h["HA.se_sostiene"] is any(abs(v) > recalculo.BANDA_HA for v in desv)
    assert h["cfg.banda_ha"] == recalculo.BANDA_HA
    assert h["cfg.margen_pico_ha"] == recalculo.MARGEN_PICO_HA


# ---- nivel 2: lo dibujado coincide con el Excel y con datos_fig
def _puntos(diag):
    """[(x, y)] de todas las zonas, aplanando una colección por zona."""
    return [tuple(p) for col in diag.value(f"puntos(figs['{ID_FIG}'].axes[0])") for p in col]


def _planos(pares):
    return [v for par in pares for v in par]


def test_dibuja_un_punto_por_zona_en_ped_rel_y_rt_rel(diag, excel):
    esperado = sorted((p, rt) for p, rt, _ in recalculo.ratio_estructural(excel).values())
    dibujado = sorted(_puntos(diag))
    assert len(dibujado) == len(esperado)
    assert _planos(dibujado) == pytest.approx(_planos(esperado), rel=1e-9)


def test_puntos_coinciden_con_datos_fig(diag):
    datos = diag.value(f"datos_fig_json('{ID_FIG}')")
    col = datos["columns"]
    esperado = sorted((f[col.index("ped_rel")], f[col.index("rt_rel")]) for f in datos["data"])
    assert _planos(sorted(_puntos(diag))) == pytest.approx(_planos(esperado), rel=1e-9)


def test_dibuja_la_diagonal_y_las_dos_referencias(diag):
    lineas = diag.value(f"lineas(figs['{ID_FIG}'].axes[0])")
    diagonales = [(xs, ys) for xs, ys in lineas if len(xs) > 2 and xs == ys]
    assert len(diagonales) == 1


def test_franja_son_dos_lineas_a_mas_y_menos_la_banda(diag):
    lineas = diag.value(f"lineas(figs['{ID_FIG}'].axes[0])")
    razones = sorted({round(ys[3] / xs[3], 9) for xs, ys in lineas if len(xs) > 2 and xs != ys})
    b = recalculo.BANDA_HA
    assert razones == pytest.approx(sorted([1 / (1 + b), 1 / (1 - b)]), rel=1e-8)


def test_segmentos_verticales_miden_la_desviacion(diag, excel):
    """La distancia vertical de cada punto a la diagonal es ped_rel ÷ rt_rel − 1 (un solo método)."""
    r = recalculo.ratio_estructural(excel)
    lineas = diag.value(f"lineas(figs['{ID_FIG}'].axes[0])")
    segmentos = {round(xs[0], 9): ys for xs, ys in lineas if len(xs) == 2 and xs[0] == xs[1]}
    for ped, rt, desv in r.values():
        ys = segmentos[round(ped, 9)]
        assert ys == pytest.approx([rt, ped], rel=1e-9)
        assert ped / ys[0] - 1 == pytest.approx(desv, rel=1e-9)


def test_color_por_atributo(diag, excel):
    colores = diag.value(f"[[plt.matplotlib.colors.to_hex(c.get_facecolor()[0]), c.get_offsets().tolist()[0]] "
                       f"for c in figs['{ID_FIG}'].axes[0].collections if isinstance(c, PathCollection)]")
    r = recalculo.ratio_estructural(excel)
    por_zona = {z: next(c for c, (x, y) in colores if math.isclose(x, v[0], rel_tol=1e-9) and math.isclose(y, v[1], rel_tol=1e-9))
                for z, v in r.items()}
    grupos = {k: {por_zona[z] for z in zs} for k, zs in recalculo.ATRIBUTO_COLOR_HA.items()}
    resto = {por_zona[z] for z in r if not any(z in zs for zs in recalculo.ATRIBUTO_COLOR_HA.values())}
    assert all(len(g) == 1 for g in grupos.values()) and len(resto) == 1
    assert len({*grupos["elev"], *grupos["dens"], *resto}) == 3


def test_rotulos_traen_cada_zona_con_su_desviacion(diag, excel):
    texto = "\n".join(diag.value(f"textos(figs['{ID_FIG}'].axes[0])"))
    for zona, (_, _, desv) in recalculo.ratio_estructural(excel).items():
        assert re.search(re.escape(zona) + r".*" + re.escape(f"{desv:+.1%}"), texto)


def test_ejes_logaritmicos_con_los_puntos_dentro(diag):
    escalas = diag.value(f"[figs['{ID_FIG}'].axes[0].get_xscale(), figs['{ID_FIG}'].axes[0].get_yscale()]")
    assert escalas == ["log", "log"]
    ejes = diag.value(f"[figs['{ID_FIG}'].axes[0].get_xlim(), figs['{ID_FIG}'].axes[0].get_ylim()]")
    for x, y in _puntos(diag):
        assert ejes[0][0] < x < ejes[0][1] and ejes[1][0] < y < ejes[1][1]


# ---- figura ↔ Excel (spec 8.1.1): lo que aún no cubren las pruebas de arriba (puntos, franja, segmentos, colores y
# desviación de los rótulos ya se comparan con recalculo.ratio_estructural)
EJE = f"figs['{ID_FIG}'].axes[0]"


def _rotulos(diag):
    """[(zonas que nombra, (x, y) al que apunta, {zona: desviación escrita})] de cada rótulo de zona."""
    salida = []
    for texto, xy in diag.value(f"[[t.get_text(), [float(v) for v in t.xy]] for t in {EJE}.texts if isinstance(t, Annotation)]"):
        lineas = [re.fullmatch(r"(.+?)(?: \(.*\))? · ratio (\S+)", linea).groups() for linea in texto.split("\n")]
        salida.append(([z for z, _ in lineas], tuple(xy), dict(lineas)))
    return salida


def test_cada_zona_se_rotula_una_vez_junto_a_su_punto_del_excel(diag, excel):
    """Valores y cobertura de los rótulos: cada zona del Excel aparece en un solo rótulo, y el rótulo apunta a su punto
    (las zonas casi superpuestas comparten rótulo, en el centro de sus puntos)."""
    r = recalculo.ratio_estructural(excel)
    rotulos = _rotulos(diag)
    assert sorted(z for zonas, _, _ in rotulos for z in zonas) == sorted(r)
    for zonas, xy, _ in rotulos:
        centro = [sum(r[z][i] for z in zonas) / len(zonas) for i in (0, 1)]
        assert xy == pytest.approx(tuple(centro), rel=1e-9)


def test_referencias_de_la_ciudad_en_uno(diag):
    """Umbrales y marcas: las dos referencias de la ciudad (relativo = 1) cruzan el eje entero en x = 1 e y = 1."""
    lineas = diag.value(f"lineas({EJE})")
    assert [[0.0, 1.0], [1.0, 1.0]] in lineas      # horizontal y = 1 (x en fracción del eje)
    assert [[1.0, 1.0], [0.0, 1.0]] in lineas      # vertical x = 1 (y en fracción del eje)


def test_textos_de_ha_citan_el_excel(diag, excel):
    """Lo que cita el texto y filtro: el rango de desviaciones del título, el ρ y la muestra seca del subtítulo salen
    del Excel; los ejes dicen que son horas secas."""
    desv = [v[2] for v in recalculo.ratio_estructural(excel).values()]
    assert f"va de {min(desv):+.1%} a {max(desv):+.1%}" in diag.value(f"figs['{ID_FIG}']._suptitle.get_text()")
    subtitulo = diag.value(f"{EJE}.get_title(loc='left')")
    n, dias = recalculo.muestra_seca_ha(excel)
    assert f"ρ de Spearman {recalculo.spearman_ped_rt(excel):.2f}" in subtitulo
    assert f"±{recalculo.BANDA_HA:.0%} · N = {n:,} zona-horas secas, {dias} días" in subtitulo
    assert "horas secas" in diag.value(f"{EJE}.get_xlabel()")


def test_conclusion_del_ranking_cita_los_rotulos_dibujados(diag):
    """Lo que cita el texto: las zonas extremas de la conclusión y del título llevan la desviación de su rótulo."""
    escrito = {z: d for _, _, desv in _rotulos(diag) for z, d in desv.items()}
    extremos = [min(escrito, key=lambda z: float(escrito[z].rstrip("%"))), max(escrito, key=lambda z: float(escrito[z].rstrip("%")))]
    ranking = diag.value("rellenar(conclusiones['HA.ranking'])")
    assert f"va de {escrito[extremos[0]]} en {extremos[0]} a {escrito[extremos[1]]} en {extremos[1]}" in ranking
    assert f"va de {escrito[extremos[0]]} a {escrito[extremos[1]]}" in diag.value(f"figs['{ID_FIG}']._suptitle.get_text()")


# ---- afirmaciones cualitativas con respaldo
def test_veredicto_sale_de_los_hallazgos_y_coincide_con_el_recalculo(diag, excel):
    esperado = "se confirma" if recalculo.veredicto_ha(excel) else "se descarta"
    h = diag.value("hallazgos_json()")
    assert h["HA.veredicto"] == esperado
    texto = diag.value("rellenar(conclusiones['HA.hipotesis'])")
    otro = "se descarta" if esperado == "se confirma" else "se confirma"
    assert esperado in texto and otro not in texto


def test_conclusiones_no_llevan_digitos_en_la_plantilla(diag):
    plantillas = diag.value("{k: v for k, v in conclusiones.items() if k.startswith('HA.')}")
    assert {"HA.ranking", "HA.hipotesis", "HA.pico"} <= set(plantillas)
    for clave, plantilla in plantillas.items():
        assert not re.search(r"\d", re.sub(r"\{[^{}]*\}", "", plantilla)), clave


def test_texto_del_pico_dice_si_cabe_en_el_margen(diag, excel):
    maximo = max(abs(v) for v in recalculo.desviacion_pico_seca(excel).values())
    texto = diag.value("rellenar(conclusiones['HA.pico'])")
    frase = "dentro del margen" if maximo <= recalculo.MARGEN_PICO_HA else "fuera del margen"
    assert frase in texto
    assert f"{maximo:.1%}" in texto


def test_texto_ranking_cita_las_zonas_fuera_de_la_franja(diag, excel):
    fuera = [z for z, (_, _, d) in recalculo.ratio_estructural(excel).items() if abs(d) > recalculo.BANDA_HA]
    texto = diag.value("rellenar(conclusiones['HA.ranking'])")
    assert all(z in texto for z in fuera)


def test_precauciones_de_14_zonas_y_nivel_socioeconomico(diag):
    texto = diag.value("rellenar(conclusiones['HA.hipotesis'])")
    assert "no prueba" in texto or "no es una prueba" in texto
    h = diag.value("hallazgos_json()")
    assert set(h["HA.zonas_con_nse"]) == {"Independencia", "San Pedro"}
    assert "Independencia" in texto and "San Pedro" in texto


# ---- título y subtítulo de la figura salen de los hallazgos
def test_titulo_de_la_figura_dice_el_veredicto_y_el_rango(diag):
    h = diag.value("hallazgos_json()")
    titulo = diag.value(f"figs['{ID_FIG}']._suptitle.get_text()")
    assert h["HA.veredicto"] in titulo
    assert f"{h['HA.desviacion_min']:+.1%}" in titulo and f"{h['HA.desviacion_max']:+.1%}" in titulo
    otro = "se descarta" if h["HA.veredicto"] == "se confirma" else "se confirma"
    assert otro not in titulo


def test_subtitulo_cita_la_relacion_con_su_respaldo_y_la_muestra(diag, excel):
    h = diag.value("hallazgos_json()")
    subtitulo = diag.value(f"figs['{ID_FIG}'].axes[0].get_title(loc='left')")
    assert cerca(h["HA.rho_ped_rt"], recalculo.spearman_ped_rt(excel))
    asociados = h["HA.rho_ped_rt"] > 0 and h["HA.p_rho_ped_rt"] < 0.05
    assert h["HA.relacion_ped_rt"] == ("tienen más repartidores" if asociados else "no muestran una relación clara con sus repartidores")
    assert h["HA.relacion_ped_rt"] in subtitulo
    assert f"{h['HA.rho_ped_rt']:.2f}" in subtitulo
    assert f"{h['HA.n_zona_horas_secas']:,}" in subtitulo and f"{h['HA.dias_secos']} días" in subtitulo


def test_rotulos_no_muestran_el_borde_de_la_franja_para_zonas_fuera_de_ella(diag, excel):
    """Una zona fuera de la franja nunca se rotula con el valor del borde (p. ej. +10 %)."""
    texto = "\n".join(diag.value(f"textos(figs['{ID_FIG}'].axes[0])"))
    borde = f"{recalculo.BANDA_HA:.1%}"
    for zona, (_, _, desv) in recalculo.ratio_estructural(excel).items():
        rotulo = f"{desv:+.1%}"
        assert re.search(re.escape(zona) + r".*" + re.escape(rotulo), texto)
        if abs(desv) > recalculo.BANDA_HA:
            assert rotulo.lstrip("+-") != borde
            assert abs(float(rotulo.rstrip("%"))) > 100 * recalculo.BANDA_HA


# ---- precaución del plan: las horas fuera de pico dominan la mediana de las 24 horas
def test_horas_fuera_de_pico_coinciden_y_se_citan(diag, excel):
    pct, ped, rt = recalculo.fuera_de_pico_seco(excel)
    h = diag.value("hallazgos_json()")
    assert cerca(h["HA.pct_secas_fuera_pico"], pct)
    assert cerca(h["HA.mediana_pedidos_fuera_pico"], ped) and cerca(h["HA.mediana_repartidores_fuera_pico"], rt)
    texto = diag.value("rellenar(conclusiones['HA.pico'])")
    assert f"{pct:.0%}" in texto and f"{ped:g}" in texto and f"{rt:g}" in texto
    assert "dominan" in texto
