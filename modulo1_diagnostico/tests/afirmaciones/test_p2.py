"""Afirmaciones de P2: efecto de la lluvia, mecanismo y desfase, y sus tres figuras."""
import math
import re

import pandas as pd
import pytest

import recalculo

pytestmark = pytest.mark.e2e

ID_DOSIS, ID_MEC, ID_DESFASE = "p2_1_dosis_respuesta", "p2_2_mecanismo", "p2_4_desfase"
CON_LLUVIA = recalculo.TRAMOS[1:]
ROJO = "#ec4647"


def cerca(a, b):
    return math.isclose(a, b, rel_tol=1e-9, abs_tol=1e-12)


def cerca_reg(a, b):
    """Coeficientes de regresión: rel_tol 1e-6."""
    return math.isclose(a, b, rel_tol=1e-6, abs_tol=1e-12)


def _h(diag):
    return diag.value("hallazgos_json()")


def fmt(valor, formato="+.2f"):
    """Formato del texto con el cero negativo normalizado, como `formatear` del script."""
    texto = format(valor, formato)
    return format(abs(valor), formato) if float(texto.rstrip("% ")) == 0 else texto


# Recálculos directos del Excel que comparan las figuras (spec 8.1.1), una vez por módulo
@pytest.fixture(scope="module")
def efectos(excel):
    return recalculo.efecto_lluvia(excel)


@pytest.fixture(scope="module")
def exceso_tramo(excel):
    return recalculo.exceso_por_tramo(excel)


@pytest.fixture(scope="module")
def cambios_mec(excel):
    return recalculo.cambios_mecanismo(excel)


@pytest.fixture(scope="module")
def ic_mec(excel):
    return recalculo.ic_mecanismo_p2(excel)


@pytest.fixture(scope="module")
def desf(excel):
    return recalculo.desfase(excel)


@pytest.fixture(scope="module")
def ic_desf(excel):
    return recalculo.ic_desfase_p2(excel)


def _con_ic(dias):
    """Regla de mínimos: el IC se dibuja solo con al menos MIN_DIAS_IC_P3 días distintos."""
    return dias >= recalculo.MIN_DIAS_IC_P3


# ---------------------------------------------------------------- nivel 3 (★)
@pytest.mark.parametrize("tramo", CON_LLUVIA)
def test_efecto_de_la_regresion_coincide_con_el_reajuste(diag, excel, tramo):
    coef, inf, sup, n, dias = recalculo.efecto_lluvia(excel)[tramo]
    est = _h(diag)[f"P2.efecto_lluvia.{tramo.lower()}"]
    assert cerca_reg(est["valor"], coef)
    assert cerca_reg(est["ic_inferior"], inf) and cerca_reg(est["ic_superior"], sup)
    assert est["n"] == n and est["dias"] == dias
    assert est["significativo"] is (not (inf <= 0 <= sup))


@pytest.mark.parametrize("tramo", CON_LLUVIA)
def test_concluyente_es_que_el_ic_no_cruza_cero(diag, excel, tramo):
    _, inf, sup, _, _ = recalculo.efecto_lluvia(excel)[tramo]
    assert _h(diag)[f"P2.concluyente.{tramo.lower()}"] is (not (inf <= 0 <= sup))


def test_no_hay_efecto_para_seco(diag):
    h = _h(diag)
    assert "P2.efecto_lluvia.seco" not in h and "P2.concluyente.seco" not in h


@pytest.mark.parametrize("tramo", recalculo.TRAMOS)
def test_mediana_del_exceso_y_saturadas_coinciden(diag, excel, tramo):
    mediana, n, dias, pct = recalculo.exceso_por_tramo(excel)[tramo]
    h, t = _h(diag), tramo.lower()
    assert cerca(h[f"P2.mediana_exceso.{t}"], mediana)
    assert cerca(h[f"P2.pct_saturadas.{t}"], pct)
    assert h[f"P2.n_exceso.{t}"] == n and h[f"P2.dias_exceso.{t}"] == dias


def test_base_y_umbral_salen_de_los_datos(diag, excel):
    base, umbral = recalculo.base_y_umbral(excel)
    h = _h(diag)
    assert cerca(h["P2.base_pico_lluvia"], base)
    assert cerca(h["P2.umbral_exceso"], umbral)
    assert cerca(h["P2.base_pico_lluvia"] + h["P2.umbral_exceso"], h["cfg.corte_saturacion"])


@pytest.mark.parametrize("tramo", CON_LLUVIA)
@pytest.mark.parametrize("lado, clave", [("pedidos", "cambio_pedidos_pct"), ("repartidores", "cambio_repartidores_pct")])
def test_cambio_pct_coincide_y_su_ic_se_decide_por_dias(diag, excel, tramo, lado, clave):
    media, n, dias = recalculo.cambios_mecanismo(excel)[tramo][lado]
    est = _h(diag)[f"P2.{clave}.{tramo.lower()}"]
    assert cerca(est["valor"], media)
    assert est["n"] == n and est["dias"] == dias
    if dias < diag.value("MIN_DIAS_IC"):
        assert est["ic_inferior"] is None and est["ic_superior"] is None
    else:
        assert est["ic_inferior"] <= est["valor"] <= est["ic_superior"]


def test_cambio_pct_es_nan_y_nunca_infinito_con_base_cero(diag, excel):
    nan_ped, nan_rt = recalculo.nan_en_cambio_pct(excel)
    assert nan_ped > 0, "el Excel real tiene zona-horas secas con base de pedidos 0"
    assert diag.value("int(d.dped.isna().sum())") == nan_ped
    assert diag.value("int(d.drt.isna().sum())") == nan_rt
    assert diag.value("bool(np.isinf(d[['dped', 'drt']].to_numpy(dtype=float)).any())") is False


@pytest.mark.parametrize("k", [0, 1, 2, 3])
def test_desfase_coincide_con_la_busqueda_por_zona_y_momento(diag, excel, k):
    media, n, dias = recalculo.desfase(excel)[k]
    est = _h(diag)[f"P2.desfase.exceso.{k}"]
    assert cerca(est["valor"], media)
    assert est["n"] == n and est["dias"] == dias
    if est["ic_inferior"] is not None:
        assert est["ic_inferior"] <= est["valor"] <= est["ic_superior"]


def test_control_del_desfase_coincide(diag, excel):
    media, n, dias = recalculo.desfase(excel)["control"]
    est = _h(diag)["P2.desfase.control"]
    assert cerca(est["valor"], media) and est["n"] == n and est["dias"] == dias


def test_desfase_exige_horas_secas_hasta_t_mas_k(diag, excel):
    """Un método que mirara solo la hora t+k (sin exigir t+1…t+k secas) daría más horas para k ≥ 2."""
    raw = recalculo._datos_p2(excel).sort_values(["ZONE", "ts"])
    llueve = raw.tramo != "Seco"
    previa2 = llueve.groupby(raw.ZONE).shift(2)
    previa_ts = raw.ts.groupby(raw.ZONE).shift(2)
    solo_t_mas_k = int(((~llueve) & (previa2 == True) & (previa_ts == raw.ts - pd.Timedelta(hours=2))).sum())
    n2 = _h(diag)["P2.desfase.exceso.2"]["n"]
    assert n2 < solo_t_mas_k, "con la regla de la spec k=2 debe excluir las horas con lluvia en t+1"


def test_desfase_recomendado_es_el_mayor_k_con_ic_inferior_positivo(diag):
    h = _h(diag)
    con_efecto = [k for k in (1, 2, 3)
                  if h[f"P2.desfase.exceso.{k}"]["ic_inferior"] is not None and h[f"P2.desfase.exceso.{k}"]["ic_inferior"] > 0]
    assert h["P2.desfase_recomendado_h"] == (max(con_efecto) if con_efecto else 0)
    assert h["P2.desfase_recomendado_h"] in (0, 1, 2, 3)


def test_spearman_coincide(diag, excel):
    rho, p, n = recalculo.spearman_ratio_lluvia(excel)
    h = _h(diag)
    assert cerca(h["P2.spearman.rho"], rho) and cerca(h["P2.spearman.p"], p) and h["P2.spearman.n"] == n


# ---------------------------------------------------------------- nivel 2: lo dibujado
def _eje(diag, id_fig):
    return f"figs['{id_fig}'].axes[0]"


def _rombos(diag, id_fig):
    """[(x, y)] de las líneas con marcador de rombo, ordenados por x."""
    return sorted(tuple(p) for p in diag.value(
        f"[[float(l.get_xdata()[0]), float(l.get_ydata()[0])] for l in {_eje(diag, id_fig)}.lines if l.get_marker() == 'D']"))


def _intervalos(diag, id_fig):
    """[(x, inferior, superior)] de las barras de error, ordenados por x."""
    segmentos = diag.value(
        f"[s.tolist() for c in {_eje(diag, id_fig)}.collections if isinstance(c, plt.matplotlib.collections.LineCollection) "
        f"for s in c.get_segments()]")
    return sorted((s[0][0], min(s[0][1], s[1][1]), max(s[0][1], s[1][1])) for s in segmentos)


def _nubes(diag, id_fig):
    """Una lista (x medio, ys ordenadas) por cada colección de puntos no vacía, en orden de dibujo."""
    nubes = diag.value(f"[np.asarray(c.get_offsets()).tolist() for c in {_eje(diag, id_fig)}.collections "
                     f"if isinstance(c, PathCollection) and len(c.get_offsets())]")
    return [(sum(x for x, _ in n) / len(n), sorted(y for _, y in n)) for n in nubes]


def _recortado(serie, limites):
    return sorted(min(max(v, limites[0]), limites[1]) for v in serie.dropna())


def _lineas_del_ancho_del_eje(diag, id_fig):
    """ys de las líneas horizontales que cruzan todo el eje (axhline: x en fracción del eje, de 0 a 1)."""
    return [ys for xs, ys in diag.value(f"lineas({_eje(diag, id_fig)})") if xs == [0.0, 1.0]]


# ---- figura ↔ Excel (spec 8.1.1) · p2_1_dosis_respuesta
# Valores: puntos (test_dosis_dibuja_el_exceso_de_cada_zona_hora), cajas, rombos e IC · Cobertura: 4 tramos, IC solo con
# el mínimo de días · Orden: tramos de seco a fuerte · Filtro: todas las zona-horas con exceso · Umbrales: línea roja, su
# franja y el cero · Texto: etiquetas, subtítulo, título y rótulos del margen, todo contra el recálculo.
def test_dosis_rombos_y_sus_ic_son_el_efecto_de_la_regresion_del_excel(diag, efectos):
    """Seco es la referencia (rombo en 0); cada tramo con lluvia, el coeficiente reajustado y su IC por fecha, en orden."""
    rombos = _rombos(diag, ID_DOSIS)
    despl = diag.value("DESPL_ROMBO_P2")
    assert rombos[0] == pytest.approx((0.0, 0.0), abs=1e-12)
    assert [x for x, _ in rombos[1:]] == pytest.approx([i + despl for i in range(1, len(recalculo.TRAMOS))])
    assert [y for _, y in rombos[1:]] == pytest.approx([efectos[t][0] for t in CON_LLUVIA], rel=1e-6)
    con_ic = [t for t in CON_LLUVIA if _con_ic(efectos[t][4])]
    ic = _intervalos(diag, ID_DOSIS)
    assert len(ic) == len(con_ic)
    for (_, inf, sup), t in zip(ic, con_ic):
        assert inf == pytest.approx(efectos[t][1], rel=1e-6) and sup == pytest.approx(efectos[t][2], rel=1e-6)


def test_dosis_cajas_son_la_mediana_y_los_cuartiles_del_exceso_del_excel(diag, excel, exceso_tramo):
    cajas = diag.value(f"cajas_p2({_eje(diag, ID_DOSIS)})")
    esperado = recalculo.cajas_exceso_p2(excel)
    assert len(cajas) == len(recalculo.TRAMOS)
    for i, (caja, tramo) in enumerate(zip(cajas, recalculo.TRAMOS)):
        assert caja[0] == pytest.approx(i)
        assert caja[1:] == pytest.approx(list(esperado[tramo]), rel=1e-9, abs=1e-12)
        assert caja[2] == pytest.approx(exceso_tramo[tramo][0], rel=1e-9, abs=1e-12)     # la mediana de la caja es la citada


def test_dosis_linea_roja_y_su_franja_en_el_umbral_del_excel_y_linea_de_cero(diag, excel):
    _, umbral = recalculo.base_y_umbral(excel)
    eje = _eje(diag, ID_DOSIS)
    rojas = diag.value(f"[list(l.get_ydata()) for l in {eje}.lines if l.get_color() == '{ROJO}']")
    assert len(rojas) == 1
    assert rojas[0] == pytest.approx([umbral] * 2, rel=1e-9)
    franjas = diag.value(f"[[p.get_y(), p.get_y() + p.get_height()] for p in {eje}.patches]")
    assert len(franjas) == 1 and franjas[0] == pytest.approx([umbral, diag.value("LIMITES_EXCESO_P2[1]")], rel=1e-9)
    assert [0.0, 0.0] in _lineas_del_ancho_del_eje(diag, ID_DOSIS)


def test_dosis_dibuja_el_exceso_de_cada_zona_hora(diag, excel):
    limites = diag.value("LIMITES_EXCESO_P2")
    exceso = recalculo.exceso_dibujable(excel)
    nubes = _nubes(diag, ID_DOSIS)
    assert len(nubes) == 4
    for i, tramo in enumerate(recalculo.TRAMOS):
        esperado = _recortado(exceso.exceso[exceso.tramo == tramo], limites)
        assert nubes[i][0] == pytest.approx(i, abs=0.3)
        assert nubes[i][1] == pytest.approx(esperado, rel=1e-9)


def test_dosis_puntos_coinciden_con_datos_fig_y_fuera_del_eje_se_cuenta(diag):
    datos = diag.value(f"datos_fig_json('{ID_DOSIS}')")
    col = datos["columns"]
    limites = diag.value("LIMITES_EXCESO_P2")
    for i, tramo in enumerate(recalculo.TRAMOS):
        dibujado = sorted(f[col.index("exceso_dibujado")] for f in datos["data"] if f[col.index("tramo")] == tramo
                          and f[col.index("exceso_dibujado")] is not None)
        assert _nubes(diag, ID_DOSIS)[i][1] == pytest.approx(dibujado, rel=1e-9)
    fuera = sum(1 for f in datos["data"] if f[col.index("exceso")] is not None
                and not limites[0] <= f[col.index("exceso")] <= limites[1])
    assert _h(diag)["P2.puntos_fuera_eje"] == fuera


def test_dosis_etiquetas_por_tramo_traen_muestra_mediana_saturadas_y_efecto_del_excel(diag, exceso_tramo, efectos):
    etiquetas = diag.value(f"[t.get_text() for t in {_eje(diag, ID_DOSIS)}.get_xticklabels()]")
    _, ligera, moderada = recalculo.CORTES_LLUVIA
    mm = {"Seco": "0", "Ligera": f"≤ {ligera:g}", "Moderada": f"{ligera:g}–{moderada:g}", "Fuerte": f"> {moderada:g}"}
    assert len(etiquetas) == len(recalculo.TRAMOS)
    for etq, tramo in zip(etiquetas, recalculo.TRAMOS):
        mediana, n, dias, pct = exceso_tramo[tramo]
        assert etq.startswith(f"{tramo}\n{mm[tramo]} mm/h · ")
        assert f"N={n:,}" in etq and f"{dias} días" in etq
        assert f"mediana del exceso {fmt(mediana)}" in etq
        assert f"{pct:.0%} saturadas" in etq
        if tramo != "Seco":
            valor, inf, sup = efectos[tramo][:3]
            assert f"efecto {fmt(valor)} [{fmt(inf)}, {fmt(sup)}]" in etq
            assert etq.endswith("\nno concluyente" if inf <= 0 <= sup else "\nconcluyente")


# ---- figura ↔ Excel (spec 8.1.1) · p2_2_mecanismo
# Valores: nubes (test_mecanismo_dibuja_los_cambios_pct_de_las_horas_con_pago_normal), rombos, IC y rótulos de la media ·
# Cobertura: 3 tramos con lluvia × 2 lados; sin IC (rombo vacío) justo los lados con menos días que el mínimo · Orden: tramos
# de ligera a fuerte, pedidos a la izquierda · Filtro: solo pago normal · Umbrales: línea de cero · Texto: etiquetas y título.
def _rombos_vacios(diag, id_fig):
    """[(x, y)] de los rombos sin relleno (sin IC), ordenados por x."""
    return sorted(tuple(p) for p in diag.value(
        f"[[float(l.get_xdata()[0]), float(l.get_ydata()[0])] for l in {_eje(diag, id_fig)}.lines "
        f"if l.get_marker() == 'D' and plt.matplotlib.colors.to_hex(l.get_markerfacecolor()) == '#ffffff']"))


def _lados_mecanismo(diag, cambios_mec, ic_mec):
    """[(x, media, n, días, IC | None)] de cada lado de cada tramo con lluvia, en el orden de x de la figura."""
    despl = diag.value("DESPL_NUBES_MEC_P2")
    return [(i + signo * despl, *cambios_mec[t][lado], ic_mec[t][lado])
            for i, t in enumerate(CON_LLUVIA) for signo, (lado, _) in zip((-1, 1), recalculo.LADOS_P2)]


def test_mecanismo_rombos_y_sus_ic_son_las_medias_del_excel(diag, cambios_mec, ic_mec):
    lados = _lados_mecanismo(diag, cambios_mec, ic_mec)
    rombos = _rombos(diag, ID_MEC)
    assert [x for x, _ in rombos] == pytest.approx([x for x, *_ in lados])
    assert [y for _, y in rombos] == pytest.approx([media for _, media, *_ in lados], rel=1e-9)
    con_ic = [lado for lado in lados if _con_ic(lado[3])]
    ic = _intervalos(diag, ID_MEC)
    assert len(ic) == len(con_ic) < len(lados), "los lados con menos días que el mínimo van sin IC"
    for (x, inf, sup), (x_esp, *_, ic_esp) in zip(ic, con_ic):
        assert x == pytest.approx(x_esp) and [inf, sup] == pytest.approx(list(ic_esp), rel=1e-9)
    assert [x for x, _ in _rombos_vacios(diag, ID_MEC)] == pytest.approx([lado[0] for lado in lados if not _con_ic(lado[3])])


def test_mecanismo_solo_usa_las_horas_con_pago_normal(diag, excel):
    """Filtro: con todos los niveles de pago las medias serían otras."""
    raw = recalculo._datos_p2(excel)
    todos = raw[raw.tramo != "Seco"]
    sin_filtro = [float(todos.loc[todos.tramo == t, col].mean()) for t in CON_LLUVIA for _, col in recalculo.LADOS_P2]
    dibujadas = [y for _, y in _rombos(diag, ID_MEC)]
    assert not any(math.isclose(a, b, rel_tol=1e-6) for a, b in zip(dibujadas, sin_filtro))


def test_mecanismo_rotula_cada_media_del_excel_y_marca_el_cero(diag, cambios_mec, ic_mec):
    lados = _lados_mecanismo(diag, cambios_mec, ic_mec)
    rotulos = sorted(diag.value(f"[[*t.get_position(), t.get_text()] for t in {_eje(diag, ID_MEC)}.texts]"))
    assert [texto for *_, texto in rotulos] == [f"{fmt(media, '+.0f')} %" for _, media, *_ in lados]
    assert [y for _, y, _ in rotulos] == pytest.approx([media for _, media, *_ in lados], rel=1e-9)
    assert [0.0, 0.0] in _lineas_del_ancho_del_eje(diag, ID_MEC)


def test_mecanismo_dibuja_los_cambios_pct_de_las_horas_con_pago_normal(diag, excel):
    raw = recalculo._datos_p2(excel)
    mec = raw[(raw.tramo != "Seco") & (raw.nivel == "Normal")]
    limites = diag.value("LIMITES_CAMBIO_P2")
    nubes = _nubes(diag, ID_MEC)
    assert len(nubes) == 6
    pos = 0
    for tramo in CON_LLUVIA:
        for col in ("dped", "drt"):
            assert nubes[pos][1] == pytest.approx(_recortado(mec.loc[mec.tramo == tramo, col], limites), rel=1e-9)
            pos += 1


def test_mecanismo_etiquetas_con_n_y_dias_de_cada_lado_del_excel(diag, cambios_mec):
    etiquetas = diag.value(f"[t.get_text() for t in {_eje(diag, ID_MEC)}.get_xticklabels()]")
    assert len(etiquetas) == len(CON_LLUVIA)
    for etq, tramo in zip(etiquetas, CON_LLUVIA):
        lados = "".join(f"\n{lado} N={cambios_mec[tramo][lado][1]:,} · {cambios_mec[tramo][lado][2]} días" for lado, _ in recalculo.LADOS_P2)
        assert etq == tramo + lados


# ---- figura ↔ Excel (spec 8.1.1) · p2_4_desfase
# Valores: nubes, rombos, IC, línea de medias y control · Cobertura: k = 0…3 con su N; IC solo con el mínimo de días ·
# Orden: k creciente · Filtro: para k ≥ 1, horas ya secas desde la lluvia (búsqueda por zona y momento) · Umbrales: línea de
# control · Texto: rótulos de media y N, leyenda, título y subtítulo.
K_DESFASE = tuple(range(recalculo.K_DESFASE + 1))


def test_desfase_dibuja_media_por_k_con_linea_y_control_del_excel(diag, desf):
    medias = [desf[k][0] for k in K_DESFASE]
    rombos = _rombos(diag, ID_DESFASE)
    despl = diag.value("DESPL_ROMBO_P2")
    assert [x for x, _ in rombos] == pytest.approx([k + despl for k in K_DESFASE])
    assert [y for _, y in rombos] == pytest.approx(medias, rel=1e-9, abs=1e-12)
    unidas = diag.value(f"[list(l.get_ydata()) for l in {_eje(diag, ID_DESFASE)}.lines if len(l.get_ydata()) == 4 and l.get_marker() in ('None', None, '')]")
    assert any(u == pytest.approx(medias, rel=1e-9, abs=1e-12) for u in unidas)
    control = diag.value(f"[list(l.get_ydata()) for l in {_eje(diag, ID_DESFASE)}.lines if l.get_linestyle() == '--']")
    assert len(control) == 1 and control[0] == pytest.approx([desf["control"][0]] * 2, rel=1e-9)


def test_desfase_ic_de_cada_k_es_el_bootstrap_por_dia_del_excel(diag, desf, ic_desf):
    con_ic = [k for k in K_DESFASE if _con_ic(desf[k][2])]
    ic = _intervalos(diag, ID_DESFASE)
    assert len(ic) == len(con_ic)
    for (_, inf, sup), k in zip(ic, con_ic):
        assert [inf, sup] == pytest.approx(list(ic_desf[k]), rel=1e-9, abs=1e-12)
    assert len(_rombos_vacios(diag, ID_DESFASE)) == len(K_DESFASE) - len(con_ic)


def test_desfase_nubes_y_rotulos_son_las_horas_del_excel(diag, excel, desf):
    filas = recalculo._filas_desfase(excel)
    nubes = _nubes(diag, ID_DESFASE)
    jitter = diag.value("JITTER_DESFASE_P2")
    assert len(nubes) == len(K_DESFASE)
    for k, (x, ys) in zip(K_DESFASE, nubes):
        assert x == pytest.approx(k, abs=jitter)
        assert ys == pytest.approx(sorted(filas[k].exceso), rel=1e-9, abs=1e-12)
    rotulos = diag.value(f"textos({_eje(diag, ID_DESFASE)})")
    assert rotulos == [f"media {fmt(desf[k][0])}\nN={desf[k][1]:,}" for k in K_DESFASE]


def test_desfase_dibuja_el_exceso_de_cada_hora_y_su_n(diag):
    h = _h(diag)
    datos = diag.value(f"datos_fig_json('{ID_DESFASE}')")
    col = datos["columns"]
    for i, nube in enumerate(_nubes(diag, ID_DESFASE)):
        esperado = sorted(f[col.index("exceso")] for f in datos["data"] if f[col.index("k")] == i)
        assert nube[1] == pytest.approx(esperado, rel=1e-9)
        assert len(esperado) == h[f"P2.desfase.exceso.{i}"]["n"]


# ---------------------------------------------------------------- textos, títulos y veredicto
def test_veredicto_sale_de_los_hallazgos_y_coincide_con_el_recalculo(diag, excel):
    esperado = "se confirma" if recalculo.veredicto_p2(excel) else "se descarta"
    h = _h(diag)
    assert h["P2.veredicto"] == esperado
    texto = diag.value("rellenar(conclusiones['P2.hipotesis'])")
    otro = "se descarta" if esperado == "se confirma" else "se confirma"
    assert esperado in texto and otro not in texto


def _con_ic_cruza_cero_o_signo(est, signo):
    """Con IC, no debe cruzar 0 en el sentido esperado; sin IC solo cuenta el signo (tendencia)."""
    if est["ic_inferior"] is None:
        return est["valor"] * signo > 0
    return est["ic_inferior"] > 0 if signo > 0 else est["ic_superior"] < 0


def test_lados_del_mecanismo_exigen_ic_donde_lo_hay_y_signo_donde_no(diag, excel):
    ped, rt = recalculo.lados_p2(excel)       # signos de las medias recalculadas
    h = _h(diag)
    ped_ic = all(_con_ic_cruza_cero_o_signo(h[f"P2.cambio_pedidos_pct.{t.lower()}"], 1) for t in CON_LLUVIA)
    rt_ic = all(_con_ic_cruza_cero_o_signo(h[f"P2.cambio_repartidores_pct.{t.lower()}"], -1) for t in CON_LLUVIA)
    assert h["P2.pedidos_suben"] is (ped and ped_ic) and h["P2.repartidores_bajan"] is (rt and rt_ic)
    assert h["P2.mecanismo_ambos_lados"] is (h["P2.pedidos_suben"] and h["P2.repartidores_bajan"])
    texto = diag.value("rellenar(conclusiones['P2.mecanismo'])")
    assert ("los dos lados" in texto) is h["P2.mecanismo_ambos_lados"]


def test_tramos_con_y_sin_ic_del_mecanismo_se_separan_por_dias(diag):
    h = _h(diag)
    minimo = diag.value("MIN_DIAS_IC")
    sin_ic = {t.lower() for t in CON_LLUVIA
              if min(h[f"P2.cambio_{c}_pct.{t.lower()}"]["dias"] for c in ("pedidos", "repartidores")) < minimo}
    assert set(h["P2.tramos_mecanismo_sin_ic"]) == sin_ic
    assert set(h["P2.tramos_mecanismo_con_ic"]) == {t.lower() for t in CON_LLUVIA} - sin_ic
    assert sin_ic, "el Excel real tiene tramos con menos días que el mínimo: el aviso de tendencia debe existir"


def test_mecanismo_dice_tendencia_en_titulo_y_texto_para_los_tramos_sin_ic(diag):
    h = _h(diag)
    titulo = diag.value(f"figs['{ID_MEC}']._suptitle.get_text()")
    assert ("tendencia sin IC" in titulo) is ("fuerte" in h["P2.tramos_mecanismo_sin_ic"])
    subtitulo = diag.value(f"{_eje(diag, ID_MEC)}.get_title(loc='left')")
    for t in h["P2.tramos_mecanismo_con_ic"]:
        assert t in subtitulo
    texto = diag.value("rellenar(conclusiones['P2.mecanismo'])") + diag.value("rellenar(conclusiones['P2.hipotesis'])")
    for t in h["P2.tramos_mecanismo_sin_ic"]:
        assert t in texto
    assert "tendencia" in texto


def test_veredicto_dice_que_cubre_dosis_y_controles_y_el_mecanismo_va_aparte(diag):
    texto = diag.value("rellenar(conclusiones['P2.hipotesis'])")
    assert "cubre la dosis-respuesta y los controles" in texto
    assert "el mecanismo se informa aparte" in texto


def test_puntos_fuera_del_eje_del_mecanismo_se_cuentan_y_se_avisa(diag, excel):
    raw = recalculo._datos_p2(excel)
    mec = raw[(raw.tramo != "Seco") & (raw.nivel == "Normal")]
    lim = diag.value("LIMITES_CAMBIO_P2")
    esperado = sum(int(((mec[c].dropna() < lim[0]) | (mec[c].dropna() > lim[1])).sum()) for c in ("dped", "drt"))
    assert _h(diag)["P2.puntos_fuera_eje_mecanismo"] == esperado
    subtitulo = diag.value(f"{_eje(diag, ID_MEC)}.get_title(loc='left')")
    assert (f"{esperado} puntos fuera del eje" in subtitulo) is bool(esperado)


@pytest.mark.parametrize("n", [0, 7])
def test_aviso_de_puntos_fuera_del_eje_solo_aparece_si_hay(diag, n):
    frase = diag.value(f"frase_fuera_eje({n})")
    assert (f"{n} puntos fuera del eje se dibujan en el borde" in frase) is bool(n)
    assert (frase == "") is (n == 0)


CERO_NEGATIVO = re.compile(r"(?<![\d.])[-\u2212]0(?:\.0+)?(?![\d.])")


def test_ningun_texto_de_p2_muestra_un_cero_negativo(diag):
    for id_fig in (ID_DOSIS, ID_MEC, ID_DESFASE):
        eje = _eje(diag, id_fig)
        textos = diag.value(f"[figs['{id_fig}']._suptitle.get_text(), {eje}.get_title(loc='left')] + textos({eje}) "
                          f"+ [t.get_text() for t in {eje}.get_xticklabels()] + [t.get_text() for t in {eje}.get_legend().get_texts()]")
        assert not [t for t in textos if CERO_NEGATIVO.search(t)], id_fig
    conclusiones = diag.value("[rellenar(v) for k, v in conclusiones.items() if k.startswith('P2.')]")
    assert not [t for t in conclusiones if CERO_NEGATIVO.search(t)]


@pytest.mark.parametrize("valor", [-0.0002, -0.004, 0.0, -0.0])
def test_formatear_normaliza_el_cero_negativo(diag, valor):
    assert diag.value(f"formatear({valor!r}, '+.2f')") == "+0.00"
    assert diag.value("formatear(-0.03, '+.2f')") == "-0.03"


def test_conclusiones_no_llevan_digitos_en_la_plantilla(diag):
    plantillas = diag.value("{k: v for k, v in conclusiones.items() if k.startswith('P2.')}")
    assert {"P2.hipotesis", "P2.dosis", "P2.mecanismo", "P2.desfase", "P2.spearman"} <= set(plantillas)
    for clave, plantilla in plantillas.items():
        assert not re.search(r"\d", re.sub(r"\{[^{}]*\}", "", plantilla)), clave


def test_las_conclusiones_citan_sus_hallazgos(diag):
    h = _h(diag)
    dosis = diag.value("rellenar(conclusiones['P2.dosis'])")
    for t in CON_LLUVIA:
        assert f"{h[f'P2.efecto_lluvia.{t.lower()}']['valor']:+.2f}" in dosis
    assert f"{h['P2.umbral_exceso']:+.2f}" in dosis and f"{h['P2.base_pico_lluvia']:.2f}" in dosis
    desfase = diag.value("rellenar(conclusiones['P2.desfase'])")
    assert f"{h['P2.desfase_recomendado_h']}" in desfase
    spearman = diag.value("rellenar(conclusiones['P2.spearman'])")
    assert f"{h['P2.spearman.rho']:.2f}" in spearman and "no es una conclusión" in spearman


def test_titulo_de_la_dosis_dice_el_veredicto_y_los_efectos_del_excel(diag, excel, efectos):
    titulo = diag.value(f"figs['{ID_DOSIS}']._suptitle.get_text()")
    veredicto, otro = ("se confirma", "se descarta") if recalculo.veredicto_p2(excel) else ("se descarta", "se confirma")
    assert titulo.startswith(f"P2: {veredicto} ") and otro not in titulo
    assert f"({fmt(efectos['Ligera'][0])} con lluvia ligera, {fmt(efectos['Fuerte'][0])} con fuerte)" in titulo


def test_subtitulo_de_la_dosis_trae_los_puntos_fuera_del_eje_y_los_concluyentes_del_excel(diag, excel, efectos):
    limites = diag.value("LIMITES_EXCESO_P2")
    exceso = recalculo.exceso_dibujable(excel).exceso.dropna()
    fuera = int(((exceso < limites[0]) | (exceso > limites[1])).sum())
    subtitulo = diag.value(f"{_eje(diag, ID_DOSIS)}.get_title(loc='left')")
    assert (f"; {fuera} puntos fuera del eje se dibujan en el borde." in subtitulo) is bool(fuera)
    concluyentes = [t.lower() for t in CON_LLUVIA if not efectos[t][1] <= 0 <= efectos[t][2]]
    assert f"Efecto concluyente en: {', '.join(concluyentes) if concluyentes else 'ninguno'}." in subtitulo


def test_titulo_del_mecanismo_dice_los_cambios_de_la_lluvia_mas_fuerte(diag, cambios_mec):
    h = _h(diag)
    titulo = diag.value(f"figs['{ID_MEC}']._suptitle.get_text()")
    fuerte = cambios_mec["Fuerte"]
    calidad = "con IC" if all(_con_ic(fuerte[lado][2]) for lado, _ in recalculo.LADOS_P2) else "tendencia sin IC"
    assert titulo.endswith(f"({fmt(fuerte['pedidos'][0], '+.0f')} % y {fmt(fuerte['repartidores'][0], '+.0f')} % con lluvia fuerte, {calidad})")
    assert ("los pedidos suben" in titulo) is h["P2.pedidos_suben"]
    assert ("los repartidores bajan" in titulo) is h["P2.repartidores_bajan"]


def test_titulo_del_desfase_dice_hasta_cuando_dura_con_el_excel(diag, excel, desf):
    titulo = diag.value(f"figs['{ID_DESFASE}']._suptitle.get_text()")
    k = recalculo.desfase_recomendado(excel)
    assert (f"hasta {k} h después" in titulo) if k else ("termina cuando para la lluvia" in titulo)
    assert f"{fmt(desf[0][0])} con lluvia" in titulo and f"{fmt(desf[1][0])} una hora después" in titulo
    subtitulo = diag.value(f"{_eje(diag, ID_DESFASE)}.get_title(loc='left')")
    leyenda = diag.value(f"[t.get_text() for t in {_eje(diag, ID_DESFASE)}.get_legend().get_texts()]")
    media, n, _ = desf["control"]
    assert leyenda == [f"Control: horas secas sin lluvia previa ({fmt(media)}, N={n:,})"]
    assert f"{desf[0][2]} días con lluvia" in subtitulo


def test_parametros_nuevos_estan_en_la_configuracion(diag):
    h = _h(diag)
    assert h["cfg.k_desfase_max"] == 3
    assert diag.value("JITTER_P2 > 0 and JITTER_MEC_P2 > 0 and JITTER_DESFASE_P2 > 0")


@pytest.mark.parametrize("valor, inf, sup, signo, esperado", [
    (5.0, -1.0, 11.0, 1, False),      # con IC que cruza 0, el signo de la media no basta
    (5.0, 1.0, 9.0, 1, True),
    (-5.0, -9.0, 2.0, -1, False),
    (-5.0, -9.0, -1.0, -1, True),
    (5.0, None, None, 1, True),       # sin IC (pocos días): tendencia por el signo
    (5.0, None, None, -1, False),
])
def test_un_lado_se_mueve_si_su_ic_no_cruza_cero_o_si_sin_ic_el_signo_coincide(diag, valor, inf, sup, signo, esperado):
    est = f"Estimacion({valor}, {inf}, {sup}, n=10, dias=6)" if inf is not None else f"Estimacion({valor}, None, None, n=10, dias=3)"
    assert diag.value(f"lado_se_mueve({est}, {signo})") is esperado


# ---- dosis-respuesta: rótulos en el margen derecho, eje en lenguaje llano y leyenda solo con el rombo
def _anotaciones_dosis(diag):
    """[(texto, xy, coordenadas, annotation_clip)] de las anotaciones del eje."""
    return diag.value(f"[[t.get_text(), list(t.xy), list(t.xycoords), t.get_annotation_clip()] for t in {_eje(diag, ID_DOSIS)}.texts "
                    f"if isinstance(t, plt.matplotlib.text.Annotation)]")


def test_dosis_rotula_la_linea_roja_y_la_de_cero_en_el_margen_derecho(diag, excel):
    base, umbral = recalculo.base_y_umbral(excel)
    anotaciones = _anotaciones_dosis(diag)
    roja = [a for a in anotaciones if f"base en seco {base:.2f}" in a[0]]
    cero = [a for a in anotaciones if "0 = igual" in a[0]]
    assert len(roja) == 1 and len(cero) == 1
    texto, xy, coord, recorte = roja[0]
    assert f"{fmt(umbral)} de exceso" in texto and f"ratio {recalculo.CORTE_SATURACION:g}" in texto
    assert xy == pytest.approx([1.0, umbral], rel=1e-9)
    assert coord == ["axes fraction", "data"] and recorte is False      # fuera del eje, a la altura de su línea
    assert cero[0][1] == pytest.approx([1.0, 0.0]) and cero[0][2] == ["axes fraction", "data"] and cero[0][3] is False
    assert "que en seco" in cero[0][0]


def test_dosis_linea_roja_ya_no_esta_en_la_leyenda(diag):
    leyenda = diag.value(f"[t.get_text() for t in {_eje(diag, ID_DOSIS)}.get_legend().get_texts()]")
    assert len(leyenda) == 1 and "Efecto de la lluvia" in leyenda[0] and "Saturación" not in leyenda[0]
    assert diag.value(f"len({_eje(diag, ID_DOSIS)}.get_legend().get_lines())") == 1


def test_dosis_eje_vertical_en_lenguaje_llano_y_subtitulo_aclara_las_saturadas(diag):
    assert "0 = sin cambio" in diag.value(f"{_eje(diag, ID_DOSIS)}.get_ylabel()")
    subtitulo = diag.value(f"{_eje(diag, ID_DOSIS)}.get_title(loc='left')")
    assert "el % de saturadas usa el ratio real de cada zona-hora" in subtitulo.lower()
    assert "Efecto concluyente en:" in subtitulo
