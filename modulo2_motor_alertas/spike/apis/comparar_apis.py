"""Investigación 2a: qué weather API usar para las 14 zonas de Monterrey.

Comprueba con datos reales lo que la documentación de cada API promete:

1. Polígonos: lee ZONE_POLYGONS, repara los que el Excel truncó y valida los centroides.
2. Open-Meteo forecast: una sola llamada para las 14 zonas; mapea la celda que devuelve
   el API a su zona con point-in-polygon.
3. WeatherAPI.com y OpenWeatherMap: mismas pruebas si hay API key en el entorno
   (WEATHERAPI_KEY, OWM_API_KEY); si no, lo reporta y sigue.
4. Open-Meteo archive: compara la lluvia real de marzo 2024 con la del dataset.

Uso:
    .venv/bin/python modulo2_motor_alertas/spike/apis/comparar_apis.py

Escribe resultados.json junto a este archivo. Solo usa la biblioteca estándar, pandas
y matplotlib (point-in-polygon con matplotlib.path, ya presente en el proyecto).
"""

from __future__ import annotations

import json
import os
import urllib.error
import urllib.parse
import urllib.request
from dataclasses import dataclass
from pathlib import Path

import pandas as pd
from matplotlib.path import Path as Trazo

RAIZ = Path(__file__).resolve().parents[3]
EXCEL = Path(os.environ.get("RAPPI_EXCEL", RAIZ / "rappi_delivery_case_data.xlsx"))
SALIDA = Path(__file__).with_name("resultados.json")

ZONA_HORARIA = "America/Monterrey"
LIMITE_CELDA_EXCEL = 32_767  # máximo de caracteres por celda en Excel
TIEMPO_ESPERA_S = 30

URL_OPEN_METEO = "https://api.open-meteo.com/v1/forecast"
URL_OPEN_METEO_ARCHIVO = "https://archive-api.open-meteo.com/v1/archive"
URL_WEATHERAPI = "https://api.weatherapi.com/v1/forecast.json"
URL_OWM_FORECAST = "https://api.openweathermap.org/data/2.5/forecast"
URL_OWM_ONECALL = "https://api.openweathermap.org/data/3.0/onecall"

Anillo = list[tuple[float, float]]


# --------------------------------------------------------------------------- polígonos
@dataclass(frozen=True)
class Zona:
    nombre: str
    anillos: list[Anillo]  # el primero es el contorno; el resto, huecos
    truncado: bool

    def contiene(self, lon: float, lat: float) -> bool:
        punto = (lon, lat)
        dentro = Trazo(self.anillos[0]).contains_point(punto)
        return dentro and not any(Trazo(h).contains_point(punto) for h in self.anillos[1:])


def _coordenadas(texto: str) -> Anillo:
    puntos = []
    for par in texto.split(","):
        partes = par.split()
        if len(partes) == 2:  # descarta el último par si quedó cortado
            puntos.append((float(partes[0]), float(partes[1])))
    if puntos[0] != puntos[-1]:
        puntos.append(puntos[0])  # cierra el anillo
    return puntos


def leer_wkt(wkt: str) -> list[Anillo]:
    """Lee un POLYGON WKT, aunque venga truncado (sin los paréntesis de cierre)."""
    cuerpo = wkt[wkt.index("((") + 2 :].rstrip(")")
    return [_coordenadas(anillo.strip("() ")) for anillo in cuerpo.split("),")]


def cargar_zonas() -> dict[str, Zona]:
    hoja = pd.read_excel(EXCEL, sheet_name="ZONE_POLYGONS")
    return {
        fila.ZONE_NAME: Zona(
            nombre=fila.ZONE_NAME,
            anillos=leer_wkt(fila.GEOMETRY_WKT),
            truncado=not fila.GEOMETRY_WKT.endswith("))"),
        )
        for fila in hoja.itertuples()
    }


def zona_de(zonas: dict[str, Zona], lon: float, lat: float) -> str | None:
    return next((z.nombre for z in zonas.values() if z.contiene(lon, lat)), None)


def revisar_poligonos(zonas: dict[str, Zona], centroides: pd.DataFrame) -> list[dict]:
    hoja = pd.read_excel(EXCEL, sheet_name="ZONE_POLYGONS")
    largo = dict(zip(hoja.ZONE_NAME, hoja.GEOMETRY_WKT.str.len()))
    return [
        {
            "zona": c.ZONE,
            "caracteres_wkt": int(largo[c.ZONE]),
            "truncado_por_excel": zonas[c.ZONE].truncado,
            "anillos": len(zonas[c.ZONE].anillos),
            "centroide_cae_en": zona_de(zonas, c.LONGITUDE_CENTER, c.LATITUDE_CENTER),
        }
        for c in centroides.itertuples()
    ]


# --------------------------------------------------------------------------- HTTP
def pedir_json(url: str, parametros: dict) -> tuple[int, object]:
    completa = f"{url}?{urllib.parse.urlencode(parametros)}"
    try:
        with urllib.request.urlopen(completa, timeout=TIEMPO_ESPERA_S) as respuesta:
            return respuesta.status, json.load(respuesta)
    except urllib.error.HTTPError as error:
        return error.code, error.read().decode(errors="replace")[:300]
    except (urllib.error.URLError, TimeoutError) as error:
        return 0, str(error)


# --------------------------------------------------------------------------- Open-Meteo
def probar_open_meteo(zonas: dict[str, Zona], centroides: pd.DataFrame) -> dict:
    estado, datos = pedir_json(
        URL_OPEN_METEO,
        {
            "latitude": ",".join(map(str, centroides.LATITUDE_CENTER)),
            "longitude": ",".join(map(str, centroides.LONGITUDE_CENTER)),
            "hourly": "precipitation,precipitation_probability",
            "timezone": ZONA_HORARIA,
            "forecast_hours": 6,
        },
    )
    if estado != 200:
        return {"estado_http": estado, "error": datos}

    filas = []
    for centro, lugar in zip(centroides.itertuples(), datos):
        horas = lugar["hourly"]
        filas.append(
            {
                "zona_pedida": centro.ZONE,
                "celda_lat": lugar["latitude"],
                "celda_lon": lugar["longitude"],
                "elevacion_m": lugar["elevation"],
                "celda_cae_en": zona_de(zonas, lugar["longitude"], lugar["latitude"]),
                "mm_h_proximas_6h": horas["precipitation"],
                "prob_pct_proximas_6h": horas["precipitation_probability"],
            }
        )
    return {
        "estado_http": estado,
        "llamadas_http": 1,
        "unidad": datos[0]["hourly_units"]["precipitation"] + " (suma de la hora anterior)",
        "primera_hora": datos[0]["hourly"]["time"][0],
        "celdas_distintas": len({(f["celda_lat"], f["celda_lon"]) for f in filas}),
        "zonas_mal_asignadas": [
            f["zona_pedida"] for f in filas if f["celda_cae_en"] != f["zona_pedida"]
        ],
        "zonas": filas,
    }


def comparar_con_historico(centroides: pd.DataFrame) -> dict:
    """¿La lluvia del dataset es la real de Monterrey en marzo 2024?"""
    crudo = pd.read_excel(EXCEL, sheet_name="RAW_DATA")
    por_zona = crudo.groupby(["DATE", "HOUR"]).PRECIPITATION_MM.nunique().max()
    dataset = crudo.groupby(["DATE", "HOUR"]).PRECIPITATION_MM.first().reset_index()
    dataset["hora"] = pd.to_datetime(dataset.DATE) + pd.to_timedelta(dataset.HOUR, "h")

    centro = centroides.set_index("ZONE").loc["Centro"]
    estado, datos = pedir_json(
        URL_OPEN_METEO_ARCHIVO,
        {
            "latitude": centro.LATITUDE_CENTER,
            "longitude": centro.LONGITUDE_CENTER,
            "start_date": dataset.DATE.min(),
            "end_date": dataset.DATE.max(),
            "hourly": "precipitation",
            "timezone": ZONA_HORARIA,
        },
    )
    if estado != 200:
        return {"estado_http": estado, "error": datos}

    real = pd.DataFrame(
        {"hora": pd.to_datetime(datos["hourly"]["time"]), "real": datos["hourly"]["precipitation"]}
    )
    juntos = dataset.merge(real, on="hora")
    llueve_dataset, llueve_real = juntos.PRECIPITATION_MM > 0, juntos.real > 0
    return {
        "valores_distintos_por_hora_entre_zonas": int(por_zona),
        "horas_comparadas": len(juntos),
        "horas_con_lluvia_dataset": int(llueve_dataset.sum()),
        "horas_con_lluvia_real": int(llueve_real.sum()),
        "horas_con_lluvia_en_ambos": int((llueve_dataset & llueve_real).sum()),
        "mm_totales_dataset": round(float(juntos.PRECIPITATION_MM.sum()), 1),
        "mm_totales_real": round(float(juntos.real.sum()), 1),
        "max_mm_h_dataset": float(juntos.PRECIPITATION_MM.max()),
        "max_mm_h_real": float(juntos.real.max()),
        "correlacion": round(float(juntos.PRECIPITATION_MM.corr(juntos.real)), 3),
    }


# --------------------------------------------------------------------------- APIs con key
def probar_weatherapi(zonas: dict[str, Zona], centroides: pd.DataFrame) -> dict:
    clave = os.environ.get("WEATHERAPI_KEY")
    if not clave:
        return {"probado": False, "motivo": "sin WEATHERAPI_KEY en el entorno"}
    filas = []
    for c in centroides.itertuples():  # el plan gratis no tiene bulk: 1 llamada por zona
        estado, datos = pedir_json(
            URL_WEATHERAPI,
            {"key": clave, "q": f"{c.LATITUDE_CENTER},{c.LONGITUDE_CENTER}", "days": 1},
        )
        if estado != 200:
            return {"probado": True, "estado_http": estado, "error": datos}
        lugar = datos["location"]
        filas.append(
            {
                "zona_pedida": c.ZONE,
                "lugar_devuelto": lugar["name"],
                "lat": lugar["lat"],
                "lon": lugar["lon"],
                "cae_en": zona_de(zonas, lugar["lon"], lugar["lat"]),
                "mm_primeras_horas": [h["precip_mm"] for h in datos["forecast"]["forecastday"][0]["hour"][:6]],
            }
        )
    return {
        "probado": True,
        "llamadas_http": len(filas),
        "lugares_distintos": len({f["lugar_devuelto"] for f in filas}),
        "zonas": filas,
    }


def probar_openweathermap(centroides: pd.DataFrame) -> dict:
    clave = os.environ.get("OWM_API_KEY")
    if not clave:
        return {"probado": False, "motivo": "sin OWM_API_KEY en el entorno"}
    centro = centroides.iloc[0]
    base = {"lat": centro.LATITUDE_CENTER, "lon": centro.LONGITUDE_CENTER, "appid": clave}
    estado_5d, datos_5d = pedir_json(URL_OWM_FORECAST, {**base, "units": "metric", "cnt": 3})
    estado_oc, _ = pedir_json(URL_OWM_ONECALL, {**base, "exclude": "daily,alerts"})
    pasos_h = None
    if estado_5d == 200 and len(datos_5d["list"]) > 1:
        pasos_h = (datos_5d["list"][1]["dt"] - datos_5d["list"][0]["dt"]) / 3600
    return {
        "probado": True,
        "forecast_5d_estado_http": estado_5d,
        "forecast_5d_horas_entre_pasos": pasos_h,
        "onecall_3_estado_http": estado_oc,  # 401 si la cuenta no tiene la suscripción One Call
    }


# --------------------------------------------------------------------------- reporte
def imprimir(resultados: dict) -> None:
    print("\n== Polígonos ==")
    for p in resultados["poligonos"]:
        marca = "TRUNCADO" if p["truncado_por_excel"] else "ok"
        print(f"  {p['zona']:<22} {p['caracteres_wkt']:>6} car.  {marca:<8}  centroide → {p['centroide_cae_en']}")

    om = resultados["open_meteo"]
    print("\n== Open-Meteo forecast ==")
    if "error" in om:
        print(f"  ERROR {om['estado_http']}: {om['error']}")
    else:
        print(f"  1 llamada, {om['celdas_distintas']} celdas distintas, unidad {om['unidad']}")
        for z in om["zonas"]:
            print(f"  {z['zona_pedida']:<22} celda→{str(z['celda_cae_en']):<22} {z['elevacion_m']:>4.0f} m  mm/h {z['mm_h_proximas_6h']}")
        print(f"  Zonas cuya celda cae en otra zona: {om['zonas_mal_asignadas'] or 'ninguna'}")

    print("\n== Dataset vs lluvia real (Open-Meteo archive, Centro) ==")
    for clave, valor in resultados["historico"].items():
        print(f"  {clave}: {valor}")

    print("\n== WeatherAPI.com ==", json.dumps(resultados["weatherapi"], ensure_ascii=False)[:400])
    print("== OpenWeatherMap ==", json.dumps(resultados["openweathermap"], ensure_ascii=False))


def main() -> None:
    zonas = cargar_zonas()
    centroides = pd.read_excel(EXCEL, sheet_name="ZONE_INFO")
    resultados = {
        "poligonos": revisar_poligonos(zonas, centroides),
        "open_meteo": probar_open_meteo(zonas, centroides),
        "historico": comparar_con_historico(centroides),
        "weatherapi": probar_weatherapi(zonas, centroides),
        "openweathermap": probar_openweathermap(centroides),
    }
    imprimir(resultados)
    SALIDA.write_text(json.dumps(resultados, ensure_ascii=False, indent=2))
    print(f"\nResultados en {SALIDA.relative_to(RAIZ)}")


if __name__ == "__main__":
    main()
