"""E2E de casos frontera del agente: configuración inválida, fechas fuera del dataset, textos límite."""

import pytest

from escenario_agente import (
    DESDE_DEMO,
    DESDE_REAPERTURA,
    EN_REPETICION,
    EVENTO_SILENCIADO,
    HASTA_DEMO,
    HASTA_REAPERTURA,
    ORIGEN_ALUCINACION,
    ORIGEN_FALLO_LLM,
    ORIGEN_LLM,
    SALIDA_INVALIDA,
    SALIDA_OK,
    revisiones_con_salida,
)
from agente_telegram.dominio.formato import nombre_visible
from insumos_agente import RUTA_EXCEL_REAL
from motor_alertas.adaptadores.excel_zonas import ExcelZonas
from servicios_falsos_agente import (
    MARCA_LLM,
    lo_escribio_el_llm,
    cortado_por_tokens,
    muy_largo,
    que_se_comporte,
    textos_enviados,
)

pytestmark = pytest.mark.e2e

LIMITE_TELEGRAM = 4096
FECHA_FUERA_DEL_DATASET = "2024-04-15"
FECHA_SIN_ALERTAS = "2024-03-05"
CONFIGURACIONES_INVALIDAS = (
    pytest.param({"GEMINI_API_KEY": ""}, "GEMINI_API_KEY", id="clave-vacia"),
    pytest.param({"TELEGRAM_BOT_TOKEN": "   "}, "TELEGRAM_BOT_TOKEN", id="token-en-blanco"),
    pytest.param({"TELEGRAM_CHAT_ID": ""}, "TELEGRAM_CHAT_ID", id="chat-vacio"),
    pytest.param({"HORA_RESUMEN": "24"}, "HORA_RESUMEN", id="hora-resumen-24"),
    pytest.param({"BACKOFF_BASE_S": "2", "BACKOFF_MAX_S": "1"}, "BACKOFF_MAX_S", id="backoff-max-menor-que-base"),
    pytest.param({"VENTANA_MEMORIA_MIN": "-1"}, "VENTANA_MEMORIA_MIN", id="ventana-negativa"),
    pytest.param({"REINTENTOS_LLM": "6"}, "REINTENTOS_LLM", id="reintentos-llm-de-mas"),
)


def _sin_ruido(proceso) -> bool:
    """Una sola línea de error, sin traza."""
    return "Traceback" not in proceso.stderr and len(proceso.stderr.strip().splitlines()) == 1


@pytest.mark.parametrize(("cambios", "variable"), CONFIGURACIONES_INVALIDAS)
def test_configuracion_invalida_sale_con_2_y_nombra_la_variable(escenario, telegram, cambios, variable):
    proceso = escenario.correr("probar", **cambios)

    assert proceso.returncode == SALIDA_INVALIDA
    assert variable in proceso.stderr
    assert _sin_ruido(proceso)
    assert telegram.llamadas == 0


def test_resumen_fuera_del_dataset_en_repeticion_sale_con_2(escenario, telegram):
    proceso = escenario.correr("resumen", "--fecha", FECHA_FUERA_DEL_DATASET, **EN_REPETICION)

    assert proceso.returncode == SALIDA_INVALIDA
    assert "--fecha" in proceso.stderr
    assert _sin_ruido(proceso)
    assert telegram.llamadas == 0


def test_resumen_sin_alertas_acepta_el_cero_que_escribe_el_llm(escenario, telegram):
    proceso = escenario.correr("resumen", "--fecha", FECHA_SIN_ALERTAS, **EN_REPETICION)

    assert proceso.returncode == SALIDA_OK, proceso.stderr
    assert escenario.origenes(escenario.log_repeticion) == [ORIGEN_LLM]
    assert textos_enviados(telegram)[0].startswith(MARCA_LLM)


def test_llm_cortado_por_tokens_publica_la_accion_de_respaldo_con_todas_las_zonas(escenario, gemini, telegram):
    que_se_comporte(gemini, cortado_por_tokens)

    proceso = escenario.correr("repetir", "--desde", DESDE_DEMO, "--hasta", HASTA_DEMO)

    assert proceso.returncode == SALIDA_OK, proceso.stderr
    assert set(escenario.origenes(escenario.log_repeticion)) == {ORIGEN_FALLO_LLM}
    primero = textos_enviados(telegram)[0]
    assert not lo_escribio_el_llm(primero)
    assert all(nombre_visible(zona.nombre) in primero for zona in ExcelZonas(RUTA_EXCEL_REAL).leer())


def test_texto_de_mas_de_4096_sale_en_varios_mensajes(escenario, gemini, telegram):
    que_se_comporte(gemini, muy_largo)

    proceso = escenario.correr("revisar", **EN_REPETICION)

    assert proceso.returncode == SALIDA_OK, proceso.stderr
    trozos = textos_enviados(telegram)
    assert len(trozos) > 1
    assert all(len(trozo) <= LIMITE_TELEGRAM for trozo in trozos)
    assert lo_escribio_el_llm(trozos[0])
    assert escenario.origenes(escenario.log_repeticion) == [ORIGEN_LLM]


def test_ventana_de_memoria_0_no_silencia_nada(escenario):
    proceso = escenario.correr(
        "repetir", "--desde", DESDE_REAPERTURA, "--hasta", HASTA_REAPERTURA, VENTANA_MEMORIA_MIN="0"
    )

    assert proceso.returncode == SALIDA_OK, proceso.stderr
    assert escenario.eventos(escenario.log_repeticion, EVENTO_SILENCIADO) == []
    assert len(escenario.avisos_enviados(escenario.log_repeticion)) == revisiones_con_salida(proceso)
