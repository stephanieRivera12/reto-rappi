"""Infraestructura de las pruebas de afirmaciones: ejecución del script y lectura de su estado."""
import contextlib
import importlib.util
import io
import json
import os
import subprocess
import sys
from pathlib import Path

import pandas as pd
import pytest

MODULO = Path(__file__).resolve().parents[2]
RUTA_SCRIPT = MODULO / "diagnostico.py"
RUTA_LECTURA = Path(__file__).resolve().parent / "lectura_figuras.py"
RUTA_EXCEL = MODULO.parent / "rappi_delivery_case_data.xlsx"
VAR_ETAPAS = "RAPPI_ETAPAS"   # etapas separadas por comas (p. ej. «etapa0,ha»): ejecución parcial para iterar
TIMEOUT = 600
IDS_FIGURAS = (
    "e0_histograma_earnings", "e0_dispersion_earnings_hora", "p1_horas_y_zonas",
    "ha_pedidos_vs_repartidores", "p2_1_dosis_respuesta", "p2_2_mecanismo", "p2_4_desfase",
    "p3_sensibilidad_zonas", "p3_por_que_zonas", "p3_pico_vs_fuera_pico", "p3_variacion_proyeccion", "p4_dia_a_dia", "p4_calendario_clase",
    "p5_interaccion_pago_lluvia",
)


def importar_script(nombre="diagnostico_bajo_prueba"):
    """Carga `diagnostico.py` como módulo nuevo (sin ejecutar el análisis)."""
    spec = importlib.util.spec_from_file_location(nombre, RUTA_SCRIPT)
    modulo = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(modulo)
    return modulo


class Ejecucion:
    """El script ya ejecutado. `value(expr)` evalúa `expr` en su espacio de nombres y devuelve
    el resultado pasado por JSON (datos simples); `inject(codigo)` ejecuta código en ese espacio."""

    def __init__(self, modulo):
        self.modulo = modulo
        self.espacio = vars(modulo)

    def value(self, expresion):
        return json.loads(json.dumps(eval(expresion, self.espacio)))

    def inject(self, codigo):
        exec(codigo, self.espacio)


def correr_script(*argumentos, env=None, cwd=None):
    """Ejecuta el script en un proceso nuevo; devuelve el `CompletedProcess` (sin lanzar si falla)."""
    entorno = {**os.environ, **(env or {})}
    entorno.pop(VAR_ETAPAS, None) if VAR_ETAPAS not in (env or {}) else None
    return subprocess.run([sys.executable, str(RUTA_SCRIPT), *argumentos], env=entorno, cwd=cwd,
                          capture_output=True, text=True, timeout=TIMEOUT)


@pytest.fixture(scope="session")
def diag():
    modulo = importar_script()
    with contextlib.redirect_stdout(io.StringIO()):
        modulo.ejecutar(modulo.etapas_pedidas(os.environ.get(VAR_ETAPAS)))
    ejecucion = Ejecucion(modulo)
    ejecucion.inject(RUTA_LECTURA.read_text(encoding="utf-8"))
    yield ejecucion


@pytest.fixture(scope="session")
def excel():
    return pd.read_excel(RUTA_EXCEL, sheet_name=None)
