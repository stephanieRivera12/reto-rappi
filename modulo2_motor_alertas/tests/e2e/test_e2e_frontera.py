"""E2E de casos frontera: configuración y entradas inválidas salen con 2 y sin base a medias."""

import pytest

pytestmark = pytest.mark.e2e

SALIDA_INVALIDA = 2
ZONA_CON_POLIGONO_ROTO = "Centro"
COLUMNA_NOMBRE = 1
COLUMNA_WKT = 2
WKT_BASURA = "esto no es un poligono"
TABLAS_DE_REFERENCIA = ("zonas", "base_ratio", "zonas_secundarias", "parametros_modulo1")
SQL_FILAS = "SELECT COUNT(*) FROM {tabla}"
CONFIGURACIONES_INVALIDAS = (
    pytest.param({"HORIZONTE_H": "4"}, "HORIZONTE_H", id="horizonte-fuera-de-rango"),
    pytest.param({"RUTA_BD": "../x.db"}, "RUTA_BD", id="ruta-fuera-del-repo"),
    pytest.param(
        {"MODO": "repeticion", "FECHA_REPETICION": "2024-04-01T00"},
        "FECHA_REPETICION",
        id="fecha-fuera-de-marzo",
    ),
    pytest.param({"NIVELES_RIESGO": '{"BAJO": true'}, "NIVELES_RIESGO", id="niveles-json-mal-formado"),
    pytest.param(
        {"NIVELES_RIESGO": '{"BAJO": true, "MEDIO": true, "ALTO": true, "CRITICO": true, "EXTREMO": true}'},
        "NIVELES_RIESGO",
        id="niveles-con-nivel-desconocido",
    ),
    pytest.param(
        {"NIVELES_RIESGO": '{"BAJO": "si", "MEDIO": true, "ALTO": true, "CRITICO": true}'},
        "NIVELES_RIESGO",
        id="niveles-con-valor-no-booleano",
    ),
)


def _sin_base_a_medias(escenario) -> bool:
    """No hay base, o la que hay (esquema creado) no tiene ninguna fila de referencia cargada."""
    if not escenario.bd.exists():
        return True
    filas = (escenario.consultar(escenario.bd, SQL_FILAS.format(tabla=t))[0][0] for t in TABLAS_DE_REFERENCIA)
    return not any(filas)


@pytest.mark.parametrize(("cambios", "variable"), CONFIGURACIONES_INVALIDAS)
def test_configuracion_invalida_sale_con_2_y_nombra_la_variable(escenario, cambios, variable):
    proceso = escenario.correr("revisar", **cambios)
    assert proceso.returncode == SALIDA_INVALIDA
    assert variable in proceso.stderr
    assert "Traceback" not in proceso.stderr
    assert _sin_base_a_medias(escenario)


def test_json_del_modulo_1_sin_zonas_sale_con_2_sin_base_a_medias(escenario):
    ruta = escenario.copiar_json(lambda datos: datos.pop("zonas"))
    escenario.apuntar_a(RUTA_PARAMETROS_MODULO1=ruta)
    proceso = escenario.correr("revisar")
    assert proceso.returncode == SALIDA_INVALIDA
    assert "Traceback" not in proceso.stderr
    assert _sin_base_a_medias(escenario)


def _ensuciar_poligono(libro) -> None:
    for fila in libro["ZONE_POLYGONS"].iter_rows(min_row=2):
        if fila[COLUMNA_NOMBRE].value == ZONA_CON_POLIGONO_ROTO:
            fila[COLUMNA_WKT].value = WKT_BASURA


def test_excel_con_wkt_basura_sale_con_2_nombrando_la_zona(escenario):
    escenario.apuntar_a(RAPPI_EXCEL=escenario.copiar_excel_de_zonas(_ensuciar_poligono))
    proceso = escenario.correr("revisar")
    assert proceso.returncode == SALIDA_INVALIDA
    assert ZONA_CON_POLIGONO_ROTO in proceso.stderr
    assert "Traceback" not in proceso.stderr
    assert _sin_base_a_medias(escenario)
