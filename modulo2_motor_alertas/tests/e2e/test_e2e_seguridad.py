"""E2E de seguridad: secretos fuera de las salidas, nombres con comillas y dependencias."""

import json
import subprocess
import sys
from pathlib import Path

import pytest
from insumos import JSON_ANIDADO, JSON_ENTERO_GIGANTE, RAIZ_REPOSITORIO

pytestmark = pytest.mark.e2e

SECRETO = "secreto-de-prueba"
VARIABLES_SECRETAS = ("TELEGRAM_BOT_TOKEN", "TELEGRAM_CHAT_ID", "LLM_API_KEY")
ZONA_ORIGINAL = "Centro"
ZONA_CON_COMILLAS = "Zona \"Comillas\" O'Brien"
COLUMNA_DE_NOMBRE_POR_HOJA = {"ZONE_INFO": 0, "ZONE_POLYGONS": 1}
SQL_NOMBRES = "SELECT nombre FROM zonas"
# pip-audit del mismo entorno que corre las pruebas (equivale a `uv run pip-audit`).
PIP_AUDIT = Path(sys.executable).parent / "pip-audit"
TIEMPO_PIP_AUDIT_S = 300
MARCAS_DE_RED_CAIDA = ("ProxyError", "ConnectionError", "Max retries exceeded")
ULTIMOS_CARACTERES = 400
SIN_RED = "No se pudo consultar la base de vulnerabilidades (sin red): {detalle}"
SALIDA_INVALIDA = 2
NIVELES_CON_INYECCION = (
    '{"BAJO\'); DROP TABLE alertas;--": true, "BAJO": true, "MEDIO": true, "ALTO": true, "CRITICO": true}'
)
SQL_TABLA_ALERTAS = "SELECT name FROM sqlite_master WHERE type = 'table' AND name = 'alertas'"
SQL_ALERTAS = "SELECT * FROM alertas ORDER BY id"


def _renombrar_en_json(datos: dict) -> None:
    texto = json.dumps(datos, ensure_ascii=False).replace(
        json.dumps(ZONA_ORIGINAL), json.dumps(ZONA_CON_COMILLAS, ensure_ascii=False)
    )
    datos.clear()
    datos.update(json.loads(texto))


def _renombrar_en_excel(libro) -> None:
    for hoja, columna in COLUMNA_DE_NOMBRE_POR_HOJA.items():
        for fila in libro[hoja].iter_rows(min_row=2):
            if fila[columna].value == ZONA_ORIGINAL:
                fila[columna].value = ZONA_CON_COMILLAS


def test_los_secretos_del_entorno_no_salen_por_stdout_stderr_ni_log(escenario, clima):
    secretos = {variable: f"{SECRETO}-{variable}" for variable in VARIABLES_SECRETAS}
    revision = escenario.correr("revisar", OPEN_METEO_URL=clima.url, **secretos)
    repeticion = escenario.correr("repetir", "--desde", "2024-03-12T17", "--hasta", "2024-03-12T22", **secretos)
    salidas = revision.stdout + revision.stderr + repeticion.stdout + repeticion.stderr
    salidas += escenario.log.read_text(encoding="utf-8")
    salidas += escenario.log_repeticion.read_text(encoding="utf-8")
    assert revision.returncode == 0 and repeticion.returncode == 0
    assert SECRETO not in salidas


def test_zona_con_comillas_se_guarda_se_lee_y_se_avisa(escenario, clima):
    escenario.apuntar_a(
        RUTA_PARAMETROS_MODULO1=escenario.copiar_json(_renombrar_en_json),
        RAPPI_EXCEL=escenario.copiar_excel_de_zonas(_renombrar_en_excel),
    )
    proceso = escenario.correr("revisar", OPEN_METEO_URL=clima.url)
    assert proceso.returncode == 0, proceso.stderr
    assert f"Zona: {ZONA_CON_COMILLAS}" in proceso.stdout
    assert (ZONA_CON_COMILLAS,) in escenario.consultar(escenario.bd, SQL_NOMBRES)
    segunda = escenario.correr("revisar", OPEN_METEO_URL=clima.url)
    assert segunda.returncode == 0, segunda.stderr


def test_niveles_riesgo_con_inyeccion_sql_sale_con_2_y_la_tabla_alertas_sigue(escenario, clima):
    escenario.correr("revisar", OPEN_METEO_URL=clima.url)
    alertas = escenario.consultar(escenario.bd, SQL_ALERTAS)
    proceso = escenario.correr("revisar", OPEN_METEO_URL=clima.url, NIVELES_RIESGO=NIVELES_CON_INYECCION)
    assert proceso.returncode == SALIDA_INVALIDA
    assert escenario.consultar(escenario.bd, SQL_TABLA_ALERTAS) == [("alertas",)]
    assert alertas and escenario.consultar(escenario.bd, SQL_ALERTAS) == alertas


# Un JSON anidado así desbordaba la pila del decodificador y salía con traza y código 1.
@pytest.mark.parametrize(
    "valor",
    [
        pytest.param(JSON_ANIDADO, id="anidado-que-desborda-la-pila"),
        pytest.param(JSON_ENTERO_GIGANTE, id="entero-de-mas-de-4300-digitos"),
    ],
)
def test_niveles_riesgo_inmanejable_sale_con_2_sin_traza(escenario, valor):
    proceso = escenario.correr("revisar", NIVELES_RIESGO=valor)
    assert proceso.returncode == SALIDA_INVALIDA
    assert "NIVELES_RIESGO" in proceso.stderr
    assert "Traceback" not in proceso.stderr


def test_pip_audit_no_encuentra_vulnerabilidades():
    proceso = subprocess.run(
        [str(PIP_AUDIT)], cwd=RAIZ_REPOSITORIO, capture_output=True, text=True, timeout=TIEMPO_PIP_AUDIT_S
    )
    if any(marca in proceso.stderr for marca in MARCAS_DE_RED_CAIDA):
        pytest.skip(SIN_RED.format(detalle=proceso.stderr.strip()[-ULTIMOS_CARACTERES:]))
    assert proceso.returncode == 0, proceso.stdout + proceso.stderr
