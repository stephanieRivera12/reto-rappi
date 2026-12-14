"""Recálculos de nivel 3 con pandas/statsmodels directos sobre la fixture `excel`.
Cada etapa añade aquí las funciones de sus claves ★; no importan ni llaman al script."""
from pathlib import Path

import numpy as np
import pandas as pd

# ---------------------------------------------------------------------------
# Etapa 0. Los cortes son copias propias de las definiciones de la spec (1.3, 1.4, sección 9),
# a propósito independientes del bloque de configuración del script.
CORTES_LLUVIA = (0.0, 2.5, 7.6)
CORTES_NIVEL = (64.0, 79.5)
FRECUENCIA_PICO = 0.3
RATIO_SALUDABLE = (0.9, 1.2)
TRAMOS = ("Seco", "Ligera", "Moderada", "Fuerte")
NIVELES = ("Normal", "Recargo", "Alto")


def _nivel(earnings):
    return pd.cut(earnings, [0, *CORTES_NIVEL, float("inf")], labels=list(NIVELES)).astype(str)


def _tramo(mm):
    return pd.cut(mm, [-1, *CORTES_LLUVIA, float("inf")], labels=list(TRAMOS)).astype(str)


def horas_pico(excel):
    """Horas cuya fracción de zona-horas con pago extra es ≥ FRECUENCIA_PICO."""
    raw = excel["RAW_DATA"]
    fraccion = (_nivel(raw.EARNINGS) != "Normal").groupby(raw.HOUR).mean()
    return [int(h) for h in fraccion[fraccion >= FRECUENCIA_PICO].index]


def rango_normal(excel):
    """(mínimo, mediana, máximo, n): seco, ratio en [0.9, 1.2], fuera de hora pico."""
    raw = excel["RAW_DATA"]
    ratio = raw.ORDERS / raw.CONNECTED_RT
    sano = ((_tramo(raw.PRECIPITATION_MM) == "Seco") & (ratio >= RATIO_SALUDABLE[0])
            & (ratio <= RATIO_SALUDABLE[1]) & ~raw.HOUR.isin(horas_pico(excel)))
    e = raw.loc[sano, "EARNINGS"]
    return (float(e.min()), float(e.median()), float(e.max()), int(len(e)))


def pago_extra(excel):
    """Serie booleana: la zona-hora paga extra (nivel Recargo o Alto)."""
    return _nivel(excel["RAW_DATA"].EARNINGS) != "Normal"


def mxn_extra(excel):
    """MXN extra de cada zona-hora: (earnings − máximo del rango normal) × pedidos si paga extra; 0 si no."""
    raw = excel["RAW_DATA"]
    return pd.Series(np.where(pago_extra(excel), (raw.EARNINGS - rango_normal(excel)[2]) * raw.ORDERS, 0.0), index=raw.index)


def conteo_niveles(excel):
    """[n Normal, n Recargo, n Alto]."""
    niveles = _nivel(excel["RAW_DATA"].EARNINGS)
    return [int((niveles == n).sum()) for n in NIVELES]


def rango_por_nivel(excel):
    """{nivel: (desde, hasta, típico)} con mínimo, máximo y mediana observados."""
    raw = excel["RAW_DATA"]
    por = raw.groupby(_nivel(raw.EARNINGS)).EARNINGS
    return {n: (float(por.min()[n]), float(por.max()[n]), float(por.median()[n])) for n in NIVELES}


def dias_y_filas_por_tramo(excel):
    """{tramo: (días con al menos una hora del tramo, zona-horas del tramo)}."""
    raw = excel["RAW_DATA"]
    tramo = _tramo(raw.PRECIPITATION_MM)
    return {t: (int(raw.DATE[tramo == t].nunique()), int((tramo == t).sum())) for t in TRAMOS}


def _escribir(hojas, ruta):
    with pd.ExcelWriter(ruta) as w:
        for nombre, hoja in hojas.items():
            hoja.to_excel(w, sheet_name=nombre, index=False)
    return ruta


def con_zona_renombrada(excel, carpeta):
    """Excel con una zona de ZONE_INFO con otro nombre."""
    hojas = {k: v.copy() for k, v in excel.items()}
    hojas["ZONE_INFO"].loc[0, "ZONE"] = "Zona inventada"
    return _escribir(hojas, Path(carpeta) / "zona_renombrada.xlsx")


def con_lluvia_distinta(excel, carpeta):
    """Excel donde una zona registra otra lluvia en una fecha-hora."""
    hojas = {k: v.copy() for k, v in excel.items()}
    raw = hojas["RAW_DATA"]
    i = raw.index[raw.ZONE == raw.ZONE.iloc[0]][0]
    raw.loc[i, "PRECIPITATION_MM"] = raw.loc[i, "PRECIPITATION_MM"] + 5.0
    return _escribir(hojas, Path(carpeta) / "lluvia_distinta.xlsx")


def sin_una_zona_hora(excel, carpeta):
    """Excel al que le falta una combinación zona-hora."""
    hojas = {k: v.copy() for k, v in excel.items()}
    hojas["RAW_DATA"] = hojas["RAW_DATA"].iloc[1:].reset_index(drop=True)
    return _escribir(hojas, Path(carpeta) / "sin_una_fila.xlsx")


def con_earnings_en_el_hueco(excel, carpeta):
    """Excel con un earnings dentro del hueco (61, 67)."""
    hojas = {k: v.copy() for k, v in excel.items()}
    hojas["RAW_DATA"].loc[0, "EARNINGS"] = 64.0
    return _escribir(hojas, Path(carpeta) / "earnings_en_hueco.xlsx")


def con_pagos_normales_mas(excel, mxn):
    """Hojas del Excel con `mxn` sumados al earnings de cada zona-hora con pago Normal (Recargo y Alto sin cambio)."""
    hojas = {k: v.copy() for k, v in excel.items()}
    raw = hojas["RAW_DATA"]
    raw.loc[_nivel(raw.EARNINGS) == "Normal", "EARNINGS"] += mxn
    return hojas


def escribir_excel(hojas, carpeta, nombre):
    """Escribe `hojas` en `carpeta/nombre` y devuelve la ruta."""
    return _escribir(hojas, Path(carpeta) / nombre)


def fraccion_extra_por_hora(excel):
    """Fracción de zona-horas con pago extra en cada hora del día."""
    raw = excel["RAW_DATA"]
    return (_nivel(raw.EARNINGS) != "Normal").groupby(raw.HOUR).mean()


def max_fraccion_extra_fuera_de_pico(excel):
    fraccion = fraccion_extra_por_hora(excel)
    return float(fraccion[~fraccion.index.isin(horas_pico(excel))].max())


# ---------------------------------------------------------------------------
# P1. Saturación: ratio > 1.8, o pedidos con 0 repartidores (copia propia de la definición 1.1).
CORTE_SATURACION = 1.8
MIN_ZONA_HORAS_GRUPO = 20
GRUPOS_HORA = ("Seco, con pago extra", "Seco, sin pago extra", "Con lluvia (cualquier pago)")


def _con_saturacion(excel):
    """RAW_DATA con columnas sat (bool), seco, extra (pago extra) y pico."""
    raw = excel["RAW_DATA"].copy()
    ratio = raw.ORDERS / raw.CONNECTED_RT.where(raw.CONNECTED_RT > 0)
    raw["sat"] = (ratio > CORTE_SATURACION) | ((raw.CONNECTED_RT == 0) & (raw.ORDERS > 0))
    raw["seco"] = _tramo(raw.PRECIPITATION_MM) == "Seco"
    raw["extra"] = _nivel(raw.EARNINGS) != "Normal"
    raw["pico"] = raw.HOUR.isin(horas_pico(excel))
    return raw


def _grupo_de_hora(raw):
    """{grupo: máscara}: las tres curvas del panel A."""
    return {GRUPOS_HORA[0]: raw.seco & raw.extra, GRUPOS_HORA[1]: raw.seco & ~raw.extra,
            GRUPOS_HORA[2]: ~raw.seco}


def saturacion(excel):
    """Totales, % por grupo de hora, % en hora pico seca y por zona, todo con pandas directo.
    Los porcentajes son fracciones (0-1)."""
    raw = _con_saturacion(excel)
    pico_seca = raw.seco & raw.pico
    por_zona = raw[pico_seca & ~raw.extra].groupby("ZONE").sat.mean()
    return {
        "zh": int(raw.sat.sum()),
        "pct": float(raw.sat.mean()),
        "pedidos": int(raw.loc[raw.sat, "ORDERS"].sum()),
        "sin_pago_extra": int((raw.sat & ~raw.extra).sum()),
        "pico_seca_con": (float(raw.sat[pico_seca & raw.extra].mean()), int((pico_seca & raw.extra).sum())),
        "pico_seca_sin": (float(raw.sat[pico_seca & ~raw.extra].mean()), int((pico_seca & ~raw.extra).sum())),
        "pct_zona": {z: float(v) for z, v in por_zona.items()},
        "pedidos_zona": {z: int(v) for z, v in raw[raw.sat].groupby("ZONE").ORDERS.sum().items()},
        "por_hora_grupo": {g: {int(h): float(f.mean()) for h, f in raw.sat[m].groupby(raw.HOUR[m]) if len(f) >= MIN_ZONA_HORAS_GRUPO}
                           for g, m in _grupo_de_hora(raw).items()},
    }


# ---------------------------------------------------------------------------
# H-A. Copias propias de la franja, el margen y los grupos de la hipótesis (plan_analisis, H-A).
BANDA_HA = 0.10
MARGEN_PICO_HA = 0.05
# zona: (grupo de la hipótesis, lado que el mecanismo esperado mueve)
HIPOTESIS_HA = {"Santiago": ("lejana_montana", "repartidores"), "Santa Catarina": ("lejana_montana", "repartidores"),
                "Independencia": ("popular", "pedidos")}
ATRIBUTO_COLOR_HA = {"elev": ("Santiago", "Santa Catarina", "San Pedro", "Cumbres Poniente", "Carretera Nacional"),
                     "dens": ("Centro", "Independencia")}


def _relativos_secos(excel, columna):
    """Mediana por zona de (valor ÷ media de las 14 zonas en el mismo ts) sobre las horas secas."""
    raw = excel["RAW_DATA"]
    seco = raw[_tramo(raw.PRECIPITATION_MM) == "Seco"]
    tabla = seco.pivot_table(index=["DATE", "HOUR"], columns="ZONE", values=columna)
    return tabla.div(tabla.mean(axis=1), axis=0).median()


def ratio_estructural(excel):
    """{zona: (ped_rel, rt_rel, desviación)} con la desviación = ped_rel ÷ rt_rel − 1."""
    ped, rt = _relativos_secos(excel, "ORDERS"), _relativos_secos(excel, "CONNECTED_RT")
    return {z: (float(ped[z]), float(rt[z]), float(ped[z] / rt[z] - 1)) for z in ped.index}


def desviacion_pico_seca(excel):
    """{zona: (Σ pedidos ÷ Σ repartidores de la zona en hora pico seca) ÷ (lo mismo en la ciudad) − 1}."""
    raw = excel["RAW_DATA"]
    pico = raw[(_tramo(raw.PRECIPITATION_MM) == "Seco") & raw.HOUR.isin(horas_pico(excel))]
    ciudad = pico.ORDERS.sum() / pico.CONNECTED_RT.sum()
    por_zona = pico.groupby("ZONE")[["ORDERS", "CONNECTED_RT"]].sum()
    return {z: float(f.ORDERS / f.CONNECTED_RT / ciudad - 1) for z, f in por_zona.iterrows()}


def veredicto_ha(excel):
    """True si las zonas de la hipótesis encabezan el ranking de desviación y mueven el lado esperado."""
    datos = ratio_estructural(excel)
    orden = sorted(datos, key=lambda z: -datos[z][2])
    en_cabeza = all(z in orden[:len(HIPOTESIS_HA)] for z in HIPOTESIS_HA)
    lado = all(datos[z][2] > 0 and (datos[z][1] < 1 if l == "repartidores" else datos[z][0] > 1)
               for z, (_, l) in HIPOTESIS_HA.items())
    return en_cabeza and lado


def spearman_ped_rt(excel):
    """Rho de Spearman entre pedidos relativos y repartidores relativos de las zonas (pandas directo)."""
    datos = ratio_estructural(excel)
    ped = pd.Series({z: v[0] for z, v in datos.items()})
    rt = pd.Series({z: v[1] for z, v in datos.items()})
    return float(ped.corr(rt, method="spearman"))


def fuera_de_pico_seco(excel):
    """(fracción de zona-horas secas fuera de hora pico, mediana de pedidos, mediana de repartidores)."""
    raw = excel["RAW_DATA"]
    seco = raw[_tramo(raw.PRECIPITATION_MM) == "Seco"]
    fuera = seco[~seco.HOUR.isin(horas_pico(excel))]
    return (len(fuera) / len(seco), float(fuera.ORDERS.median()), float(fuera.CONNECTED_RT.median()))


# ---------------------------------------------------------------------------
# P2. Lluvia y mecanismo. Copias propias de las definiciones (spec sección 6, reglas de cálculo).
K_DESFASE = 3
FORMULA_P2 = "ratio ~ C(tramo) + C(nivel) + C(HOUR) + C(ZONE) + C(dow)"   # documentación: el recálculo arma el mismo diseño con dummies


def _datos_p2(excel):
    """RAW_DATA con ts, ratio, tramo, nivel, dow, sat y, frente a la mediana en seco de la misma zona-hora,
    r0/o0/c0, exceso y cambio % de pedidos y de repartidores (NaN si la base es 0)."""
    raw = excel["RAW_DATA"].copy()
    raw["ts"] = pd.to_datetime(raw.DATE) + pd.to_timedelta(raw.HOUR, unit="h")
    raw["ratio"] = raw.ORDERS / raw.CONNECTED_RT.where(raw.CONNECTED_RT > 0)
    raw["tramo"] = _tramo(raw.PRECIPITATION_MM)
    raw["nivel"] = _nivel(raw.EARNINGS)
    raw["dow"] = pd.to_datetime(raw.DATE).dt.day_of_week
    raw["sat"] = (raw.ratio > CORTE_SATURACION) | ((raw.CONNECTED_RT == 0) & (raw.ORDERS > 0))
    seco = raw[raw.tramo == "Seco"]
    claves = pd.MultiIndex.from_frame(raw[["ZONE", "HOUR"]])
    for col, base in (("ratio", "r0"), ("ORDERS", "o0"), ("CONNECTED_RT", "c0")):
        raw[base] = seco.groupby(["ZONE", "HOUR"])[col].median().reindex(claves).to_numpy()
    raw["exceso"] = raw.ratio - raw.r0
    raw["dped"] = (raw.ORDERS / raw.o0.where(raw.o0 > 0) - 1) * 100
    raw["drt"] = (raw.CONNECTED_RT / raw.c0.where(raw.c0 > 0) - 1) * 100
    raw["pico"] = raw.HOUR.isin(horas_pico(excel))
    return raw


def efecto_lluvia(excel):
    """{tramo: (coef, ic_inf, ic_sup, n, dias)} de ratio ~ tramo + nivel + hora + zona + día de la semana,
    con dummies armadas a mano, statsmodels OLS y errores agrupados por fecha."""
    import statsmodels.api as sm
    raw = _datos_p2(excel).dropna(subset=["ratio"])
    X = pd.concat([pd.get_dummies(raw[c].astype(str), prefix=c, drop_first=False)
                   .drop(columns=f"{c}_{ref}") for c, ref in (("tramo", "Seco"), ("nivel", "Normal"))]
                  + [pd.get_dummies(raw[c].astype(str), prefix=c, drop_first=True) for c in ("HOUR", "ZONE", "dow")],
                  axis=1).astype(float)
    ajuste = sm.OLS(raw.ratio, sm.add_constant(X)).fit(
        cov_type="cluster", cov_kwds={"groups": pd.factorize(raw.DATE)[0]})
    intervalos = ajuste.conf_int()
    salida = {}
    for t in TRAMOS[1:]:
        celda = raw[raw.tramo == t]
        salida[t] = (float(ajuste.params[f"tramo_{t}"]), float(intervalos.loc[f"tramo_{t}", 0]),
                     float(intervalos.loc[f"tramo_{t}", 1]), int(len(celda)), int(celda.DATE.nunique()))
    return salida


def exceso_por_tramo(excel):
    """{tramo: (mediana del exceso, n válido, días, % saturadas)}; el % usa el ratio real (0 repartidores con pedidos cuenta)."""
    raw = _datos_p2(excel)
    salida = {}
    for t in TRAMOS:
        celda = raw[raw.tramo == t]
        validos = celda.dropna(subset=["exceso"])
        salida[t] = (float(validos.exceso.median()), int(len(validos)), int(validos.DATE.nunique()), float(celda.sat.mean()))
    return salida


def exceso_dibujable(excel):
    """Serie con el exceso de cada zona-hora (NaN si no se puede calcular), con su tramo."""
    raw = _datos_p2(excel)
    return raw[["tramo", "exceso"]]


def base_y_umbral(excel):
    """(mediana de la base en seco en horas pico con lluvia, umbral de saturación en el eje del exceso)."""
    raw = _datos_p2(excel)
    base = float(raw.loc[(raw.tramo != "Seco") & raw.pico, "r0"].median())
    return base, CORTE_SATURACION - base


def cambios_mecanismo(excel):
    """{tramo: {lado: (media, n, días)}} con lado en pedidos/repartidores, solo pago normal y con lluvia."""
    raw = _datos_p2(excel)
    mec = raw[(raw.tramo != "Seco") & (raw.nivel == "Normal")]
    salida = {}
    for t in TRAMOS[1:]:
        celda = mec[mec.tramo == t]
        salida[t] = {}
        for lado, col in (("pedidos", "dped"), ("repartidores", "drt")):
            validos = celda.dropna(subset=[col])
            salida[t][lado] = (float(validos[col].mean()), int(len(validos)), int(validos.DATE.nunique()))
    return salida


def nan_en_cambio_pct(excel):
    """(filas con cambio % de pedidos NaN, filas con cambio % de repartidores NaN) en todo el mes."""
    raw = _datos_p2(excel)
    return int(raw.dped.isna().sum()), int(raw.drt.isna().sum())


def _filas_desfase(excel):
    """{k: filas con exceso} para k = 0..3 y 'control'. k ≥ 1: la hora de lluvia está k horas antes,
    las k horas siguientes (incluida la actual) son secas y existen en el dato; las búsquedas son por zona y momento."""
    raw = _datos_p2(excel)
    llueve = (raw.tramo != "Seco").astype(float)
    por_momento = pd.Series(llueve.to_numpy(), index=pd.MultiIndex.from_arrays([raw.ZONE, raw.ts]))

    def llueve_hace(k):
        clave = pd.MultiIndex.from_arrays([raw.ZONE, raw.ts - pd.Timedelta(hours=k)])
        return por_momento.reindex(clave).to_numpy()

    seca = (llueve == 0).to_numpy()
    previas = {k: llueve_hace(k) for k in range(1, K_DESFASE + 1)}
    mascaras = {0: ~seca}
    for k in range(1, K_DESFASE + 1):
        m = seca & (previas[k] == 1)
        for j in range(1, k):
            m &= previas[j] == 0
        mascaras[k] = m
    control = seca.copy()
    for k in range(1, K_DESFASE + 1):
        control &= previas[k] == 0
    mascaras["control"] = control
    return {clave: raw[m].dropna(subset=["exceso"]) for clave, m in mascaras.items()}


def desfase(excel):
    """{k: (media del exceso, n, días)} para k = 0..3 y 'control' (filas de `_filas_desfase`)."""
    return {clave: (float(v.exceso.mean()), int(len(v)), int(v.DATE.nunique()))
            for clave, v in _filas_desfase(excel).items()}


def desfase_recomendado(excel):
    """Mayor k en 1..3 cuyo IC por día del exceso queda sobre 0; 0 si ninguno."""
    filas = _filas_desfase(excel)
    con_efecto = []
    for k in range(1, K_DESFASE + 1):
        ic = ic_por_dia_p3(filas[k].exceso, filas[k].DATE)
        if ic is not None and ic[0] > 0:
            con_efecto.append(k)
    return max(con_efecto, default=0)


def spearman_ratio_lluvia(excel):
    """(rho, p, n) de Spearman entre el ratio y los mm/h, en las zona-horas con ratio."""
    from scipy.stats import spearmanr
    raw = _datos_p2(excel).dropna(subset=["ratio"])
    resultado = spearmanr(raw.ratio, raw.PRECIPITATION_MM)
    return float(resultado.statistic), float(resultado.pvalue), int(len(raw))


def veredicto_p2(excel):
    """True si el efecto sube escalonado entre tramos y su IC no cruza 0 en ninguno (dosis-respuesta y controles)."""
    ef = efecto_lluvia(excel)
    valores = [ef[t][0] for t in TRAMOS[1:]]
    escalonado = all(a < b for a, b in zip(valores, valores[1:]))
    return escalonado and all(ef[t][1] > 0 for t in TRAMOS[1:])


def lados_p2(excel):
    """(pedidos suben, repartidores bajan) en todos los tramos con lluvia, por el signo de la media."""
    mec = cambios_mecanismo(excel)
    return (all(mec[t]["pedidos"][0] > 0 for t in TRAMOS[1:]),
            all(mec[t]["repartidores"][0] < 0 for t in TRAMOS[1:]))


# ---------------------------------------------------------------------------
# P3. Zonas vulnerables. Copias propias de las definiciones (spec sección 6 y decisión 2 de la sección 9).
SEMILLA_P3, N_BOOTSTRAP_P3, MIN_DIAS_IC_P3 = 42, 2000, 5
N_HORAS_PICO_ZONA_P3 = 6
N_SECUNDARIAS_P3, DIST_MAX_SECUNDARIA_KM_P3 = 2, 20.0
MIN_FILAS_CELDA_BASE_P3 = 5
RADIO_TIERRA_KM_P3 = 6371.0
Z_95 = 1.959963984540054                       # cuantil normal del 97.5 %
CON_LLUVIA_FUERTE = ("Moderada", "Fuerte")


def ic_por_dia_p3(valores, fechas):
    """(inferior, superior) del bootstrap por día de la media; None con menos de MIN_DIAS_IC_P3 días."""
    por_dia = valores.groupby(fechas).agg(["sum", "count"])
    if len(por_dia) < MIN_DIAS_IC_P3:
        return None
    idx = np.random.default_rng(SEMILLA_P3).integers(0, len(por_dia), (N_BOOTSTRAP_P3, len(por_dia)))
    medias = por_dia["sum"].to_numpy()[idx].sum(1) / por_dia["count"].to_numpy()[idx].sum(1)
    inferior, superior = np.percentile(medias, [2.5, 97.5])
    return float(inferior), float(superior)


def _lluvia_moderada_fuerte(excel):
    """Zona-horas con lluvia moderada o fuerte y exceso calculable, con la mediana del exceso de las OTRAS zonas
    de la misma ts (quita la propia zona con np.delete) y la diferencia frente a ella."""
    raw = _datos_p2(excel)
    ll = raw[raw.tramo.isin(CON_LLUVIA_FUERTE)].dropna(subset=["exceso"]).copy()
    partes = []
    for _, grupo in ll.groupby("ts"):
        v = grupo.exceso.to_numpy()
        partes.append(pd.Series([np.median(np.delete(v, i)) for i in range(len(v))], index=grupo.index))
    ll["resto"] = pd.concat(partes)
    ll["dif"] = ll.exceso - ll.resto
    return ll


def sensibilidad_p3(excel):
    """{zona: {seco, lluvia, aumento, dif, ic, n, dias, grupo, vulnerable}} y la fila 'Ciudad' (seco, lluvia, aumento)."""
    ll = _lluvia_moderada_fuerte(excel)
    salida = {}
    for zona, g in ll.groupby("ZONE"):
        ic = ic_por_dia_p3(g.dif, g.DATE)
        aumento = float(g.exceso.mean())
        salida[zona] = {"seco": float(g.r0.mean()), "lluvia": float(g.ratio.mean()), "aumento": aumento,
                        "dif": float(g.dif.mean()), "ic": ic, "n": int(len(g)), "dias": int(g.DATE.nunique()),
                        "grupo": "mas_sensible" if ic is not None and ic[0] > 0 else "como_el_resto",
                        "vulnerable": bool(g.r0.mean() + aumento >= CORTE_SATURACION)}
    ciudad = {"seco": float(ll.r0.mean()), "lluvia": float(ll.ratio.mean()), "aumento": float(ll.exceso.mean())}
    return salida, ciudad


def cambios_por_zona_p3(excel):
    """{zona: {lado: (media, ic, n, dias)}} del cambio % de pedidos y de repartidores con lluvia moderada o fuerte y pago normal."""
    raw = _datos_p2(excel)
    mec = raw[raw.tramo.isin(CON_LLUVIA_FUERTE) & (raw.nivel == "Normal")]
    salida = {}
    for zona, g in mec.groupby("ZONE"):
        salida[zona] = {}
        for lado, col in (("pedidos", "dped"), ("repartidores", "drt")):
            v = g.dropna(subset=[col])
            salida[zona][lado] = (float(v[col].mean()), ic_por_dia_p3(v[col], v.DATE), int(len(v)), int(v.DATE.nunique()))
    return salida


def _horas_pico_p3(filas):
    """Las N_HORAS_PICO_ZONA_P3 horas con más pedidos medios en seco (empate: la hora menor primero)."""
    medias = filas[filas.tramo == "Seco"].groupby("HOUR").ORDERS.mean()
    return tuple(sorted(int(h) for h in medias.sort_values(ascending=False, kind="stable").head(N_HORAS_PICO_ZONA_P3).index))


def _ajustar_ratio_con_lluvia(filas, horas_pico):
    """OLS ratio ~ mm/h + mm/h × pico + dummies de hora, errores agrupados por fecha; devuelve (ajuste, filas usadas)."""
    import statsmodels.api as sm
    filas = filas.dropna(subset=["ratio"])
    horas = pd.get_dummies(filas.HOUR, prefix="h", drop_first=True).astype(float)
    lluvia = pd.DataFrame({"mm": filas.PRECIPITATION_MM, "mm_pico": filas.PRECIPITATION_MM * filas.HOUR.isin(horas_pico)})
    X = sm.add_constant(pd.concat([lluvia, horas], axis=1))
    return sm.OLS(filas.ratio, X).fit(cov_type="cluster", cov_kwds={"groups": pd.factorize(filas.DATE)[0]}), filas


def _combinacion(ajuste, pesos):
    """(valor, inferior, superior) de una combinación lineal de coeficientes con IC normal al 95 %."""
    w = pd.Series(0.0, index=ajuste.params.index)
    for nombre, peso in pesos.items():
        w[nombre] = peso
    valor = float(w @ ajuste.params)
    error = float(np.sqrt(w @ ajuste.cov_params() @ w))
    return valor, valor - Z_95 * error, valor + Z_95 * error


def umbral_quiebre_p3(filas, maximo_mm):
    """{base, horas_pico, pendiente_pico, pendiente_fuera_pico, diferencia_pico (cada pendiente: (valor, inf, sup, n, dias)),
    lluvia_satura_pico, umbral: (valor, inf, sup) | None, motivo}. Umbral = (1.8 − media de la base en las horas pico) ÷ pendiente
    de hora pico, IC por método delta; solo si el IC de esa pendiente queda sobre 0 y el umbral con su IC cae en [0, maximo_mm]."""
    normales = filas[filas.nivel == "Normal"].dropna(subset=["ratio"])   # solo pago normal, como el ratio esperado
    horas_pico = _horas_pico_p3(normales)
    ajuste, usadas = _ajustar_ratio_con_lluvia(normales, horas_pico)
    p = ajuste.params
    base = {h: float(p["const"] + (p[f"h_{h}"] if h > 0 else 0.0)) for h in range(24)}
    n, dias = int(len(usadas)), int(usadas.DATE.nunique())
    fuera = (*_combinacion(ajuste, {"mm": 1.0}), n, dias)
    pico = (*_combinacion(ajuste, {"mm": 1.0, "mm_pico": 1.0}), n, dias)
    diferencia = (*_combinacion(ajuste, {"mm_pico": 1.0}), n, dias)
    pesos = pd.Series(0.0, index=p.index)
    pesos["const"] = 1.0
    for h in horas_pico:
        if h > 0:
            pesos[f"h_{h}"] += 1.0 / len(horas_pico)
    brecha = CORTE_SATURACION - float(pesos @ p)
    salida = {"base": base, "horas_pico": horas_pico, "pendiente_pico": pico, "pendiente_fuera_pico": fuera,
              "diferencia_pico": diferencia, "lluvia_satura_pico": brecha / pico[0] if pico[0] > 0 else None,
              "umbral": None, "motivo": "pendiente"}
    if pico[1] <= 0 or dias < MIN_DIAS_IC_P3:
        return salida
    umbral = brecha / pico[0]
    gradiente = -pesos / pico[0]
    gradiente["mm"] = gradiente["mm_pico"] = -brecha / pico[0] ** 2
    se = float(np.sqrt(gradiente @ ajuste.cov_params() @ gradiente))
    inferior, superior = umbral - Z_95 * se, umbral + Z_95 * se
    if brecha <= 0:
        salida["motivo"] = "ya_saturada"
    elif inferior < 0:
        salida["motivo"] = "cerca_corte"
    elif superior > maximo_mm:
        salida["motivo"] = "mas_lluvia"
    else:
        salida["umbral"], salida["motivo"] = (umbral, inferior, superior), None
    return salida


def umbrales_p3(excel):
    """({zona: resultado de umbral_quiebre_p3}, resultado con todas las zonas, tipo_umbral)."""
    raw = _datos_p2(excel)
    maximo = float(raw.PRECIPITATION_MM.max())
    por_zona = {z: umbral_quiebre_p3(g, maximo) for z, g in raw.groupby("ZONE")}
    unico = umbral_quiebre_p3(raw, maximo)
    grupos = {z: v["grupo"] for z, v in sensibilidad_p3(excel)[0].items()}
    if all(v["umbral"] is not None for v in por_zona.values()):
        tipo = "por_zona"
    elif "mas_sensible" not in grupos.values() and unico["umbral"] is not None:
        tipo = "unico"
    else:
        tipo = "grupo_sensibilidad"
    return por_zona, unico, tipo


PERCENTILES_VARIACION_P3 = {"p80": 80, "p90": 90}
ANCHO_BIN_VARIACION_P3 = 5.0


def histograma_variacion_p3(variacion):
    """[(desde, zona-horas)] de la variación en barras de ANCHO_BIN_VARIACION_P3 que empiezan en un múltiplo del ancho."""
    v = variacion["filas"].variacion
    ancho = ANCHO_BIN_VARIACION_P3
    bordes = np.arange(np.floor(v.min() / ancho) * ancho, np.ceil(v.max() / ancho) * ancho + ancho, ancho)
    conteos, _ = np.histogram(v, bins=bordes)
    return [(float(b), int(c)) for b, c in zip(bordes[:-1], conteos)]


def _percentil_con_ic_por_dia(valores, fechas, percentil):
    """(percentil, (inferior, superior) | None): bootstrap de días completos, como el IC de la media pero con el percentil."""
    valor = float(np.percentile(valores, percentil))
    dias = [valores[fechas == f].to_numpy() for f in sorted(fechas.unique())]
    if len(dias) < MIN_DIAS_IC_P3:
        return valor, None
    sorteo = np.random.default_rng(SEMILLA_P3).integers(0, len(dias), (N_BOOTSTRAP_P3, len(dias)))
    remuestras = [np.percentile(np.concatenate([dias[i] for i in fila]), percentil) for fila in sorteo]
    inferior, superior = np.percentile(remuestras, [2.5, 97.5])
    return valor, (float(inferior), float(superior))


def variacion_proyeccion_p3(excel, por_zona):
    """Situación de alerta (pago normal, lluvia > 0 y ratio proyectado ≥ 1.8 con la función recalculada de la zona) y la variación
    100 × (ratio real ÷ proyectado − 1): {n, dias, mediana, filas, p80: (valor, ic), p90: (valor, ic), objetivo: {p80, p90}}."""
    raw = _datos_p2(excel)
    filas = raw[(raw.nivel == "Normal")].dropna(subset=["ratio"]).copy()
    proyectado = []
    for zona, hora, mm in zip(filas.ZONE, filas.HOUR, filas.PRECIPITATION_MM):
        f = por_zona[zona]
        pendiente = f["pendiente_pico"][0] if hora in f["horas_pico"] else f["pendiente_fuera_pico"][0]
        proyectado.append(f["base"][int(hora)] + pendiente * mm)
    filas["proyectado"] = proyectado
    alerta = filas[(filas.PRECIPITATION_MM > 0) & (filas.proyectado >= CORTE_SATURACION)].copy()
    alerta["variacion"] = 100 * (alerta.ratio / alerta.proyectado - 1)
    salida = {"n": int(len(alerta)), "dias": int(alerta.DATE.nunique()), "mediana": float(alerta.variacion.median()),
              "filas": alerta, "objetivo": {}}
    for etiqueta, percentil in PERCENTILES_VARIACION_P3.items():
        salida[etiqueta] = _percentil_con_ic_por_dia(alerta.variacion, alerta.DATE, percentil)
        salida["objetivo"][etiqueta] = CORTE_SATURACION / (1 + salida[etiqueta][0] / 100)
    return salida


def celda_base_p3(excel, zona, hora):
    """(mediana del ratio, n, días) de la zona-hora en seco con pago normal."""
    raw = _datos_p2(excel)
    celda = raw[(raw.ZONE == zona) & (raw.HOUR == hora) & (raw.tramo == "Seco") & (raw.nivel == "Normal")].dropna(subset=["ratio"])
    return float(celda.ratio.median()), int(len(celda)), int(celda.DATE.nunique())


def celdas_base_con_pocas_filas_p3(excel):
    """Celdas (zona, hora) con menos de MIN_FILAS_CELDA_BASE_P3 filas base (incluye las que faltan)."""
    raw = _datos_p2(excel)
    base = raw[(raw.tramo == "Seco") & (raw.nivel == "Normal")].dropna(subset=["ratio"]).groupby(["ZONE", "HOUR"]).size()
    todas = pd.MultiIndex.from_product([sorted(raw.ZONE.unique()), range(24)])
    return [c for c in todas if base.get(c, 0) < MIN_FILAS_CELDA_BASE_P3]


def _haversine_km(lat1, lon1, lat2, lon2):
    f1, f2, df, dl = map(np.radians, (lat1, lat2, lat2 - lat1, lon2 - lon1))
    a = np.sin(df / 2) ** 2 + np.cos(f1) * np.cos(f2) * np.sin(dl / 2) ** 2
    return float(2 * RADIO_TIERRA_KM_P3 * np.arcsin(np.sqrt(a)))


def secundarias_p3(excel, grupos):
    """{zona: tuple de zonas}: las N más cercanas del mismo grupo y a ≤ DIST_MAX km (haversine entre centroides)."""
    info = excel["ZONE_INFO"].set_index("ZONE")
    salida = {}
    for zona in grupos:
        candidatos = sorted(
            (_haversine_km(info.at[zona, "LATITUDE_CENTER"], info.at[zona, "LONGITUDE_CENTER"],
                           info.at[o, "LATITUDE_CENTER"], info.at[o, "LONGITUDE_CENTER"]), o)
            for o in grupos if o != zona and grupos[o] == grupos[zona])
        salida[zona] = tuple(o for dist, o in candidatos if dist <= DIST_MAX_SECUNDARIA_KM_P3)[:N_SECUNDARIAS_P3]
    return salida


# ---------------------------------------------------------------------------
# P4. Calibración del earnings. Copias propias de las definiciones (plan 1.5, spec sección 6, P4).
CORTE_INEFICIENTE_P4, CORTE_SATURACION_P4 = 1.2, 1.8
MIN_DIAS_PATRON_P4 = 2
VENTANA_INERCIA_DIAS_P4 = 3
DIAS_FIJOS_P4 = (1, 15, 30)
DOW_FIN_DE_SEMANA_P4 = (5, 6)
K_RESPUESTA_TARDIA_P4 = 3
CORR_MIN_RESPUESTA_TARDIA_P4 = 0.3
FRACCION_DIA_ENTERO_P4 = 0.5


def clasificar_p4(excel):
    """RAW_DATA con tramo, nivel, ratio, sat, extra, esperado y clase de cada zona-hora. El efecto de la lluvia sale del
    reajuste de la regresión de P2 (`efecto_lluvia`), no del script. El MXN extra usa el máximo del rango normal estimado."""
    raw = _datos_p2(excel)
    efectos = {"Seco": 0.0, **{t: v[0] for t, v in efecto_lluvia(excel).items()}}
    base = (raw[(raw.tramo == "Seco") & (raw.nivel == "Normal")].groupby(["ZONE", "HOUR"]).ratio.median())
    claves = pd.MultiIndex.from_frame(raw[["ZONE", "HOUR"]])
    raw["esperado"] = base.reindex(claves).to_numpy() + raw.tramo.map(efectos).to_numpy()
    extra = raw.nivel != "Normal"
    raw["extra"] = mxn_extra(excel).to_numpy()
    raw["clase"] = np.select([extra & (raw.esperado <= CORTE_INEFICIENTE_P4), extra, raw.sat],
                             ["Ineficiente", "Justificado", "Sub-inversión"], "Calibrada")
    raw["fecha"] = pd.to_datetime(raw.DATE)
    return raw


def calibracion(excel):
    """Totales ★ de P4: MXN, porcentajes, días con MXN ineficiente y zona-horas en sub-inversión, más la regla anterior."""
    c = clasificar_p4(excel)
    inef = c[c.clase == "Ineficiente"]
    total = float(c.extra.sum())
    vieja = c[(c.nivel != "Normal") & (c.ratio <= CORTE_INEFICIENTE_P4)]
    return {
        "mxn_extra_total": total,
        "mxn_ineficiente": float(inef.extra.sum()),
        "mxn_ineficiente_nivel": {n: float(inef.loc[inef.nivel == n, "extra"].sum()) for n in ("Recargo", "Alto")},
        "mxn_justificado": float(c.loc[c.clase == "Justificado", "extra"].sum()),
        "pct_ineficiente": float(inef.extra.sum()) / total,
        "pct_regla_anterior": float(vieja.extra.sum()) / total,
        "dias_ineficiente": int((inef.groupby("fecha").extra.sum() > 0).sum()),
        "zh_subinversion": int((c.clase == "Sub-inversión").sum()),
        "zh_por_clase": {k: int(v) for k, v in c.clase.value_counts().items()},
    }


def dias_p4(excel):
    """DataFrame por fecha: MXN ineficiente (recargo y alto) y justificado, zona-horas en sub-inversión,
    tramo máximo del día (por mm/h máximos), día de la semana y día del mes."""
    c = clasificar_p4(excel)
    fechas = pd.DatetimeIndex(sorted(c.fecha.unique()))
    dia = pd.DataFrame(index=fechas)
    dia["ineficiente_recargo"] = c[(c.clase == "Ineficiente") & (c.nivel == "Recargo")].groupby("fecha").extra.sum()
    dia["ineficiente_alto"] = c[(c.clase == "Ineficiente") & (c.nivel == "Alto")].groupby("fecha").extra.sum()
    dia["justificado"] = c[c.clase == "Justificado"].groupby("fecha").extra.sum()
    dia["zh_subinversion"] = c[c.clase == "Sub-inversión"].groupby("fecha").size()
    dia = dia.fillna(0)
    dia["tramo_max"] = _tramo(c.groupby("fecha").PRECIPITATION_MM.max()).reindex(fechas)
    dia["dow"] = fechas.day_of_week
    dia["dia_mes"] = fechas.day
    return dia


def calendario_p4(excel):
    """(MXN ineficientes, zona-horas en sub-inversión): matrices fecha × hora (0..23) sumadas de las zonas."""
    c = clasificar_p4(excel)
    fechas, horas = sorted(c.fecha.unique()), range(24)
    mxn = (c[c.clase == "Ineficiente"].pivot_table(index="fecha", columns="HOUR", values="extra", aggfunc="sum")
           .reindex(index=fechas, columns=horas).fillna(0.0))
    sub = (c[c.clase == "Sub-inversión"].pivot_table(index="fecha", columns="HOUR", values="ZONE", aggfunc="size")
           .reindex(index=fechas, columns=horas).fillna(0.0))
    return mxn, sub


def patrones_p4(excel):
    """Inercia, calendario y respuesta tardía, cada uno con su conteo o correlación y su veredicto."""
    dia = dias_p4(excel)
    inef = (dia.ineficiente_recargo + dia.ineficiente_alto) > 0
    lluvia = dia.tramo_max != "Seco"
    inercia = [f for f in dia.index[inef]
               if dia.at[f, "tramo_max"] == "Seco"
               and any(bool(lluvia.get(f - pd.Timedelta(days=k), False)) for k in range(1, VENTANA_INERCIA_DIAS_P4 + 1))]
    fijo = dia.dia_mes.isin(DIAS_FIJOS_P4) | dia.dow.isin(DOW_FIN_DE_SEMANA_P4)
    en_calendario = int((inef & fijo).sum())
    pct_ineficientes, pct_base = en_calendario / int(inef.sum()), float(fijo.mean())

    c = clasificar_p4(excel)
    c["dev_pago"] = c.EARNINGS - c.groupby(["ZONE", "HOUR"]).EARNINGS.transform("median")
    c["dev_ratio"] = c.ratio - c.groupby(["ZONE", "HOUR"]).ratio.transform("median")
    corr = {}
    for k in range(K_RESPUESTA_TARDIA_P4 + 1):
        previo = c[["ZONE", "ts", "dev_ratio"]].assign(ts=c.ts + pd.Timedelta(hours=k)).rename(columns={"dev_ratio": "previo"})
        unido = c[["ZONE", "ts", "dev_pago"]].merge(previo, on=["ZONE", "ts"]).dropna()
        corr[k] = float(unido.dev_pago.corr(unido.previo))
    mejor_k = max(range(1, K_RESPUESTA_TARDIA_P4 + 1), key=corr.get)
    return {
        "inercia": (len(inercia), "indicio" if len(inercia) >= MIN_DIAS_PATRON_P4 else "no se observa"),
        "inercia_fechas": [f.strftime("%Y-%m-%d") for f in inercia],
        "calendario": (en_calendario, pct_ineficientes, pct_base,
                       "indicio" if en_calendario >= MIN_DIAS_PATRON_P4 and pct_ineficientes > pct_base else "no se observa"),
        "respuesta_tardia": (corr[mejor_k], mejor_k, corr[0],
                             "indicio" if corr[mejor_k] >= CORR_MIN_RESPUESTA_TARDIA_P4 and corr[mejor_k] > corr[0] else "no se observa"),
        "corr": corr,
    }


def concentracion_p4(excel):
    """(mediana de horas con MXN ineficiente por día afectado, 'ciertas horas' | 'días enteros')."""
    mxn, _ = calendario_p4(excel)
    activos = mxn[mxn.sum(axis=1) > 0]
    mediana = float((activos > 0).sum(axis=1).median())
    return mediana, ("días enteros" if mediana >= FRACCION_DIA_ENTERO_P4 * 24 else "ciertas horas")


# ---------------------------------------------------------------------------
# P5. Copias propias de los parámetros de la sección.
NIVEL_IC_P5 = 0.95
MIN_DIAS_IC_P5 = 5
MIN_FILAS_CELDA_P5 = 20


def _dummies_p5(raw, interaccion):
    """Matriz de diseño armada a mano: nivel y tramo (referencia Normal y Seco), su interacción opcional, hora y zona."""
    nivel = pd.get_dummies(raw.nivel).drop(columns="Normal").astype(float).add_prefix("nivel_")
    tramo = pd.get_dummies(raw.tramo).drop(columns="Seco").astype(float).add_prefix("tramo_")
    partes = [nivel, tramo]
    if interaccion:
        partes.append(pd.DataFrame({f"{a}:{b}": nivel[a] * tramo[b] for a in nivel for b in tramo}))
    partes += [pd.get_dummies(raw[c].astype(str), prefix=c, drop_first=True).astype(float) for c in ("HOUR", "ZONE")]
    import statsmodels.api as sm
    return sm.add_constant(pd.concat(partes, axis=1))


def _ajustar_p5(y, X, raw):
    import statsmodels.api as sm
    return sm.OLS(y, X).fit(cov_type="cluster", cov_kwds={"groups": pd.factorize(raw.DATE)[0]})


def _celda_p5(ajuste, pesos, celda, en_pct):
    """(valor, ic_inf, ic_sup, n, dias) de una combinación lineal; IC por método delta si es en %; sin IC en celdas poco fiables."""
    from scipy import stats
    w = pd.Series(0.0, index=ajuste.params.index)
    for nombre, peso in pesos.items():
        if nombre in w.index:
            w[nombre] = peso
    b = float(w @ ajuste.params)
    se = float(np.sqrt(w @ ajuste.cov_params() @ w))
    valor, error = (100 * (np.exp(b) - 1), 100 * np.exp(b) * se) if en_pct else (b, se)
    n, dias = int(len(celda)), int(celda.DATE.nunique())
    if not pesos or dias < MIN_DIAS_IC_P5 or n < MIN_FILAS_CELDA_P5:   # la celda de referencia no tiene IC
        return (float(valor), None, None, n, dias)
    z = float(stats.norm.ppf(1 - (1 - NIVEL_IC_P5) / 2))
    return (float(valor), float(valor - z * error), float(valor + z * error), n, dias)


def _datos_p5(excel):
    raw = excel["RAW_DATA"].copy()
    raw["tramo"] = _tramo(raw.PRECIPITATION_MM)
    raw["nivel"] = _nivel(raw.EARNINGS)
    raw["ratio"] = raw.ORDERS / raw.CONNECTED_RT.where(raw.CONNECTED_RT > 0)
    raw["log_rt"] = np.log(raw.CONNECTED_RT.where(raw.CONNECTED_RT > 0))
    return raw


def efecto_pago(excel):
    """Reajuste de P5 con statsmodels OLS y dummies a mano, errores agrupados por fecha.
    {'rt_pct': {(nivel, tramo): celda}, 'ratio': {...}, 'agrupado': {nivel: celda}, 'p_rt', 'p_ratio', 'n'}.
    Cada celda = (valor, ic_inf, ic_sup, n, dias) del efecto del nivel frente a Normal dentro del tramo."""
    from scipy import stats
    raw = _datos_p5(excel)
    salida = {"rt_pct": {}, "ratio": {}, "agrupado": {}}
    for y, clave, en_pct in (("log_rt", "rt_pct", True), ("ratio", "ratio", False)):
        datos = raw.dropna(subset=[y])
        ajuste = _ajustar_p5(datos[y], _dummies_p5(datos, True), datos)
        for nivel in NIVELES[1:]:
            for tramo in TRAMOS:
                pesos = {f"nivel_{nivel}": 1.0, **({f"nivel_{nivel}:tramo_{tramo}": 1.0} if tramo != "Seco" else {})}
                celda = datos[(datos.nivel == nivel) & (datos.tramo == tramo)]
                salida[clave][(nivel, tramo)] = _celda_p5(ajuste, pesos, celda, en_pct)
        # prueba conjunta de la interacción: chi² de Wald con la covarianza agrupada
        nombres = [c for c in ajuste.params.index if ":" in c]
        b, V = ajuste.params[nombres].to_numpy(), ajuste.cov_params().loc[nombres, nombres].to_numpy()
        salida["p_" + ("rt" if y == "log_rt" else "ratio")] = float(stats.chi2.sf(b @ np.linalg.solve(V, b), len(nombres)))
        if y == "log_rt":
            salida["n"] = int(len(datos))
            sin = _ajustar_p5(datos[y], _dummies_p5(datos, False), datos)
            for nivel in NIVELES[1:]:
                salida["agrupado"][nivel] = _celda_p5(sin, {f"nivel_{nivel}": 1.0}, datos[datos.nivel == nivel], True)
    return salida


def celdas_relativas_p5(excel):
    """{(panel, nivel, tramo): celda} frente a seco con pago normal (nivel + tramo + interacción), los 12 de cada panel."""
    raw = _datos_p5(excel)
    salida = {}
    for y, panel, en_pct in (("log_rt", "rt_pct", True), ("ratio", "ratio", False)):
        datos = raw.dropna(subset=[y])
        ajuste = _ajustar_p5(datos[y], _dummies_p5(datos, True), datos)
        for nivel in NIVELES:
            for tramo in TRAMOS:
                pesos = {}
                if nivel != "Normal":
                    pesos[f"nivel_{nivel}"] = 1.0
                if tramo != "Seco":
                    pesos[f"tramo_{tramo}"] = 1.0
                if nivel != "Normal" and tramo != "Seco":
                    pesos[f"nivel_{nivel}:tramo_{tramo}"] = 1.0
                celda = datos[(datos.nivel == nivel) & (datos.tramo == tramo)]
                salida[(panel, nivel, tramo)] = _celda_p5(ajuste, pesos, celda, en_pct)
    return salida


def desfase_p5(excel):
    """(celda con t+1, celda con t, persistencia): efecto en % de tener pago extra en t sobre los repartidores en t+1 (y en t),
    sobre las zona-horas cuya hora siguiente existe; controla tramo y hora de t y zona."""
    raw = _datos_p5(excel)
    raw["ts"] = pd.to_datetime(raw.DATE) + pd.to_timedelta(raw.HOUR, unit="h")
    siguiente = raw[["ZONE", "ts", "log_rt", "nivel"]].assign(ts=raw.ts - pd.Timedelta(hours=1)).rename(
        columns={"log_rt": "log_rt_sig", "nivel": "nivel_sig"})
    par = raw.merge(siguiente, on=["ZONE", "ts"]).dropna(subset=["log_rt", "log_rt_sig"])
    par["extra"] = (par.nivel != "Normal").astype(float)
    X = pd.concat([par[["extra"]], pd.get_dummies(par.tramo).drop(columns="Seco").astype(float).add_prefix("tramo_"),
                   pd.get_dummies(par.HOUR.astype(str), prefix="HOUR", drop_first=True).astype(float),
                   pd.get_dummies(par.ZONE.astype(str), prefix="ZONE", drop_first=True).astype(float)], axis=1)
    import statsmodels.api as sm
    X = sm.add_constant(X)
    celda_extra = par[par.extra == 1]
    celdas = [_celda_p5(_ajustar_p5(par[y], X, par), {"extra": 1.0}, celda_extra, True) for y in ("log_rt_sig", "log_rt")]
    persistencia = float((celda_extra.nivel_sig != "Normal").mean())
    return celdas[0], celdas[1], persistencia


def recargo_pct_por_zona_p5(excel):
    """{zona: % de repartidores de las horas con Recargo frente a las horas con pago Normal de la misma zona-hora}
    en horas pico secas; las zona-horas de Recargo sin base Normal no entran."""
    raw = _datos_p5(excel)
    raw = raw[(raw.tramo == "Seco") & raw.HOUR.isin(horas_pico(excel))]
    base = raw[raw.nivel == "Normal"].groupby(["ZONE", "HOUR"]).CONNECTED_RT.mean().rename("base")
    rec = raw[raw.nivel == "Recargo"].join(base, on=["ZONE", "HOUR"]).dropna(subset=["base"])
    return {z: float(g.CONNECTED_RT.sum() / g.base.sum() - 1) * 100 for z, g in rec.groupby("ZONE")}


def zonas_sensibles(excel):
    """Zonas «más sensibles» de P3: las que `sensibilidad_p3` clasifica con la diferencia frente al resto sobre 0 en todo su IC."""
    return {zona for zona, v in sensibilidad_p3(excel)[0].items() if v["grupo"] == "mas_sensible"}


# ---------------------------------------------------------------------------
# Figura ↔ Excel de P2 y P3 (spec 8.1.1): lo que dibujan sus figuras y no traen las funciones de arriba.
LADOS_P2 = (("pedidos", "dped"), ("repartidores", "drt"))


def cajas_exceso_p2(excel):
    """{tramo: (cuartil 1, mediana, cuartil 3)} del exceso sin recortar de cada zona-hora: las cajas de la dosis-respuesta."""
    exceso = exceso_dibujable(excel).dropna(subset=["exceso"])
    return {t: tuple(float(q) for q in np.percentile(exceso.exceso[exceso.tramo == t], [25, 50, 75])) for t in TRAMOS}


def ic_mecanismo_p2(excel):
    """{tramo: {lado: IC por día | None}} del cambio % medio de pedidos y de repartidores (con lluvia, pago normal)."""
    raw = _datos_p2(excel)
    mec = raw[(raw.tramo != "Seco") & (raw.nivel == "Normal")]
    salida = {}
    for t in TRAMOS[1:]:
        validos = {lado: mec[mec.tramo == t].dropna(subset=[col]) for lado, col in LADOS_P2}
        salida[t] = {lado: ic_por_dia_p3(validos[lado][col], validos[lado].DATE) for lado, col in LADOS_P2}
    return salida


def ic_desfase_p2(excel):
    """{k: IC por día | None} del exceso medio para k = 0..3 y 'control' (filas de `_filas_desfase`)."""
    return {clave: ic_por_dia_p3(v.exceso, v.DATE) for clave, v in _filas_desfase(excel).items()}


def muestra_por_que_p3(excel):
    """(zona-horas, días) con lluvia moderada o fuerte y pago normal: la muestra de la figura «por qué»."""
    raw = _datos_p2(excel)
    filas = raw[raw.tramo.isin(CON_LLUVIA_FUERTE) & (raw.nivel == "Normal")]
    return int(len(filas)), int(filas.DATE.nunique())


# ---------------------------------------------------------------------------
# P4 · figuras. Copia propia de la spec (sección 6): la franja resalta los días desde 30 zona-horas en sub-inversión.
RESALTE_SUBINVERSION_P4 = 30


# ---------------------------------------------------------------------------
# Etapa 0, P1 y H-A · figuras (bloques «figura ↔ Excel», spec 8.1.1).
def histograma_earnings_e0(excel, n_barras):
    """(conteos, bordes) del earnings de todas las zona-horas en `n_barras` intervalos iguales entre su mínimo y su máximo."""
    return np.histogram(excel["RAW_DATA"].EARNINGS, bins=n_barras)


def puntos_por_nivel_e0(excel):
    """{nivel: [(hora, earnings)] ordenados} de las zona-horas de cada nivel de pago, en el orden de NIVELES."""
    raw = excel["RAW_DATA"]
    nivel = _nivel(raw.EARNINGS)
    return {n: sorted(zip(raw.HOUR[nivel == n].astype(int).tolist(), raw.EARNINGS[nivel == n].tolist())) for n in NIVELES}


def pago_extra_en_pico_e0(excel):
    """Fracción de las zona-horas en hora pico que lleva pago extra."""
    return float(pago_extra(excel)[excel["RAW_DATA"].HOUR.isin(horas_pico(excel))].mean())


def saturadas_en_pico_p1(excel):
    """Fracción de las zona-horas saturadas que cae en hora pico."""
    raw = _con_saturacion(excel)
    return float(raw.pico[raw.sat].mean())


def ic_saturacion_por_zona_p1(excel):
    """{zona: (inferior, superior)} del IC por día de la fracción saturada en hora pico seca sin pago extra."""
    raw = _con_saturacion(excel)
    filas = raw[raw.seco & raw.pico & ~raw.extra]
    return {z: ic_por_dia_p3(f.sat.astype(float), f.DATE) for z, f in filas.groupby("ZONE")}


def muestra_seca_ha(excel):
    """(zona-horas secas, días con alguna hora seca): la muestra de la figura del H-A."""
    raw = excel["RAW_DATA"]
    seco = raw[_tramo(raw.PRECIPITATION_MM) == "Seco"]
    return int(len(seco)), int(seco.DATE.nunique())


# ---------------------------------------------------------------------------
# Reporte (spec 8.1.2): franja «Línea base» y KPI con sus mini-series diarias. Copia propia del paso de la escala del earnings.
PASO_ESCALA_EARNINGS_REPORTE = 5.0


def linea_base_reporte(excel):
    """Franja «Línea base»: datos analizados, horas del día y escala del earnings con la posición del rango normal (en % de la escala)."""
    raw = excel["RAW_DATA"]
    paso = PASO_ESCALA_EARNINGS_REPORTE
    escala = (float(np.floor(raw.EARNINGS.min() / paso) * paso), float(np.ceil(raw.EARNINGS.max() / paso) * paso))
    minimo, mediana, maximo, n = rango_normal(excel)
    posicion = {nombre: (v - escala[0]) / (escala[1] - escala[0]) * 100
                for nombre, v in (("minimo", minimo), ("mediana", mediana), ("maximo", maximo))}
    return {"filas": int(len(raw)), "zonas": int(raw.ZONE.nunique()), "dias": int(raw.DATE.nunique()),
            "horas_dia": sorted(int(h) for h in raw.HOUR.unique()), "horas_pico": horas_pico(excel),
            "rango": (minimo, mediana, maximo, n), "escala": escala, "posicion": posicion}


def series_reporte(excel):
    """Series diarias de los KPI: zona-horas saturadas, fracción de ellas en hora pico, MXN ineficientes y mm/h máximos."""
    raw = _con_saturacion(excel)
    fecha = pd.to_datetime(raw.DATE)
    saturadas = raw.sat.groupby(fecha).sum()
    en_pico = (raw.sat & raw.pico).groupby(fecha).sum()
    dias = dias_p4(excel)
    return {"fechas": [f.date().isoformat() for f in saturadas.index],
            "saturadas": [int(v) for v in saturadas],
            "pct_pico": [float(p / s) if s else 0.0 for p, s in zip(en_pico, saturadas)],
            "mxn_ineficiente": [float(v) for v in (dias.ineficiente_recargo + dias.ineficiente_alto).reindex(saturadas.index)],
            "mm_max": [float(v) for v in raw.PRECIPITATION_MM.groupby(fecha).max()]}


def kpis_reporte(excel):
    """Valores de las cuatro tarjetas KPI."""
    sat = saturacion(excel)
    raw = _con_saturacion(excel)
    cal = calibracion(excel)
    return {"zh": sat["zh"], "pct": sat["pct"], "pedidos": sat["pedidos"],
            "pct_en_pico": float(raw.pico[raw.sat].mean()), "dias_con_saturacion": int(raw.DATE[raw.sat].nunique()),
            "n_horas_pico": len(horas_pico(excel)), "dias": int(raw.DATE.nunique()),
            "mxn_ineficiente": cal["mxn_ineficiente"], "pct_ineficiente": cal["pct_ineficiente"], "mxn_extra_total": cal["mxn_extra_total"],
            "efecto_fuerte": efecto_lluvia(excel)["Fuerte"][:3]}


# ---------------------------------------------------------------------------
# Reporte · tablas de definiciones (copias propias de 1.1 y 1.3 del plan de análisis).
CORTES_RATIO = (0.5, 0.9, 1.2, 1.8)
CATEGORIAS_RATIO = ("Sobre-oferta", "Holgura", "Saludable", "Zona de riesgo", "Saturación")


def tabla_categorias_ratio(excel):
    """{categoría: (zona-horas, pedidos)}; Saludable incluye 0.9 y 1.2, Saturación es la de P1."""
    raw = _con_saturacion(excel)
    ratio = raw.ORDERS / raw.CONNECTED_RT.where(raw.CONNECTED_RT > 0)
    mascaras = {
        "Saturación": raw.sat,
        "Zona de riesgo": ~raw.sat & (ratio > RATIO_SALUDABLE[1]),
        "Saludable": ratio.between(*RATIO_SALUDABLE),
        "Holgura": (ratio >= CORTES_RATIO[0]) & (ratio < RATIO_SALUDABLE[0]),
        "Sobre-oferta": ratio < CORTES_RATIO[0],
    }
    return {c: (int(mascaras[c].sum()), int(raw.ORDERS[mascaras[c]].sum())) for c in CATEGORIAS_RATIO}


def tabla_tramos_lluvia(excel):
    """{tramo: (zona-horas, horas de reloj, días, fracción saturada)}."""
    raw = _con_saturacion(excel)
    tramo = _tramo(raw.PRECIPITATION_MM)
    return {t: (int((tramo == t).sum()), int(raw[tramo == t][["DATE", "HOUR"]].drop_duplicates().shape[0]),
                int(raw.DATE[tramo == t].nunique()), float(raw.sat[tramo == t].mean())) for t in TRAMOS}
