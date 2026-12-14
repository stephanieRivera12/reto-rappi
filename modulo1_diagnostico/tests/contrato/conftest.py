import shutil
import uuid
from collections.abc import Iterator
from pathlib import Path
from typing import Any

import pytest

from contrato_modulo2 import constantes
from contrato_modulo2.construccion import a_diccionario, construir_parametros
from contrato_modulo2.tipos import Estimacion

ZONAS = ("Centro", "San Nicolás")
HORAS = range(24)
TRAMOS = ("seco", "ligera", "moderada", "fuerte")


def _est(valor: float, significativo: bool | None = None) -> Estimacion:
    return Estimacion(valor, valor - 0.1, valor + 0.1, 120, 14, significativo=significativo)


def _hallazgos_zona(zona: str, con_funcion: bool) -> dict[str, object]:
    return {
        f"P3.grupo.{zona}": "mas_sensible" if con_funcion else "como_el_resto",
        f"P3.diferencia_vs_resto.{zona}": _est(0.2),
        f"P3.vulnerable.{zona}": con_funcion,
        f"P3.umbral_mm_h.{zona}": _est(2.0) if con_funcion else None,
        f"P3.base_por_hora.{zona}": {h: 1.0 for h in HORAS} if con_funcion else None,
        f"P3.horas_pico.{zona}": (12, 13, 19, 20) if con_funcion else None,
        f"P3.pendiente_pico_mm_h.{zona}": _est(0.12) if con_funcion else None,
        f"P3.pendiente_fuera_pico_mm_h.{zona}": _est(-0.05) if con_funcion else None,
        f"P3.ratio_esperado.{zona}": {(h, t): _est(1.0) for h in HORAS for t in TRAMOS},
        f"P3.zonas_secundarias.{zona}": tuple(z for z in ZONAS if z != zona),
    }


@pytest.fixture
def hallazgos_ejemplo() -> dict[str, object]:
    h: dict[str, object] = {
        "cfg.cortes_ratio": (0.5, 0.9, 1.2, 1.8),
        "cfg.cortes_lluvia_mm_h": (2.5, 7.6),
        "E0.rango_normal.minimo": 49.0,
        "E0.rango_normal.mediana": 52.6,
        "E0.rango_normal.maximo": 60.0,
        "E0.rango_normal.n": 1546,
        "E0.horas_pico": (12, 13, 19, 20),
        "P2.desfase_recomendado_h": 1,
        "P3.zonas": ZONAS,
        "P3.tipo_umbral": "por_zona",
        "P3.umbral_unico_mm_h": None,
    }
    niveles = {"normal": (30.0, 60.0, 52.6, 8507), "recargo": (60.0, 90.0, 70.0, 1319),
               "alto": (90.0, 150.0, 110.0, 254)}
    for nivel, (desde, hasta, tipico, n) in niveles.items():
        h |= {f"E0.nivel.{nivel}.desde": desde, f"E0.nivel.{nivel}.hasta": hasta,
              f"E0.nivel.{nivel}.tipico": tipico, f"E0.nivel.{nivel}.n": n}
    for tramo in TRAMOS[1:]:
        h[f"P2.efecto_lluvia.{tramo}"] = _est(0.8)
    for nivel in ("recargo", "alto"):
        h[f"P5.efecto_rt_pct_agrupado.{nivel}"] = _est(10.0, significativo=True)
        for tramo in TRAMOS:
            h[f"P5.efecto_rt_pct.{nivel}.{tramo}"] = _est(10.0, significativo=True)
    for percentil, valor in (("p80", 19.0), ("p90", 35.0)):
        h[f"P3.variacion_proyeccion_pct.{percentil}"] = _est(valor)
    h |= _hallazgos_zona("Centro", con_funcion=True)
    h |= _hallazgos_zona("San Nicolás", con_funcion=False)
    return h


@pytest.fixture
def datos_validos(hallazgos_ejemplo: dict[str, object]) -> dict[str, Any]:
    return a_diccionario(construir_parametros(hallazgos_ejemplo))


@pytest.fixture
def salida_tmp() -> Iterator[Path]:
    carpeta = constantes.DIRECTORIO_SALIDA / f"prueba_{uuid.uuid4().hex}"
    carpeta.mkdir()
    yield carpeta
    shutil.rmtree(carpeta, ignore_errors=True)
