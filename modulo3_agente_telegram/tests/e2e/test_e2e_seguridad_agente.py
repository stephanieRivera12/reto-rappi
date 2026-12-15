"""E2E de seguridad del agente: secretos fuera de salidas, registro y base; texto plano; URLs; comillas."""

import pytest

from escenario_agente import (
    DESDE_DEMO,
    EN_REPETICION,
    FECHA_DEMO,
    HASTA_DEMO,
    ORIGEN_LLM,
    SALIDA_INVALIDA,
    SALIDA_OK,
)
from insumos_agente import CLAVE_PRUEBA, TOKEN_PRUEBA
from servicios_falsos_agente import (
    MARCA_LLM,
    con_formato,
    que_rechace_mostrando,
    que_se_comporte,
    rechaza_mostrando,
    textos_enviados,
)

pytestmark = pytest.mark.e2e

# Parte del token sin el número del bot: la que lo hace secreto.
SECRETO_DEL_TOKEN = TOKEN_PRUEBA.split(":", 1)[1]
SECRETOS = (TOKEN_PRUEBA, SECRETO_DEL_TOKEN, CLAVE_PRUEBA)
MARCAS_DE_FORMATO = "<b>Aviso</b> *urgente*"
MARCAS_ESCAPADAS = "&lt;b&gt;Aviso&lt;/b&gt; *urgente*"
FORMATO_HTML = "HTML"
CLAVE_PARSE_MODE = "parse_mode"
ZONA_ORIGINAL = "Santiago"
ZONA_CON_COMILLAS = 'Santiago "Sur"'
SQL_ALUCINACIONES = "SELECT COUNT(*) FROM alucinaciones"
URLS_INVALIDAS = (
    pytest.param({"TELEGRAM_URL": "http://ejemplo.com"}, "TELEGRAM_URL", id="telegram-http-externo"),
    pytest.param({"GEMINI_URL": "http://ejemplo.com"}, "GEMINI_URL", id="gemini-http-externo"),
    pytest.param({"TELEGRAM_URL": "file:///etc/passwd"}, "TELEGRAM_URL", id="telegram-file"),
)


def _rastro(escenario, procesos) -> str:
    """Todo lo que el agente dejó visible: salidas, registros JSONL y cada tabla de las dos bases."""
    salidas = (p.stdout + p.stderr for p in procesos)
    registros = (r.read_text(encoding="utf-8") for r in (escenario.log, escenario.log_repeticion) if r.exists())
    bases = (escenario.volcado(b) for b in (escenario.bd, escenario.bd_repeticion) if b.exists())
    return "\n".join([*salidas, *registros, *bases])


def test_secretos_no_salen_tras_una_corrida_con_fallos(escenario, gemini, telegram):
    que_se_comporte(gemini, rechaza_mostrando(CLAVE_PRUEBA))
    que_rechace_mostrando(telegram, TOKEN_PRUEBA)
    depuracion = {"NIVEL_LOG": "DEBUG"}

    procesos = [
        escenario.correr("revisar", **EN_REPETICION, **depuracion),
        escenario.correr("resumen", "--fecha", FECHA_DEMO, **EN_REPETICION, **depuracion),
        escenario.correr("repetir", "--desde", DESDE_DEMO, "--hasta", HASTA_DEMO, **depuracion),
        escenario.correr("probar", **depuracion),
    ]

    assert all("Traceback" not in p.stderr for p in procesos)
    assert telegram.llamadas > 0 and gemini.llamadas > 0
    rastro = _rastro(escenario, procesos)
    assert [s for s in SECRETOS if s in rastro] == []


def test_html_del_llm_llega_escapado(escenario, gemini, telegram):
    que_se_comporte(gemini, con_formato)

    proceso = escenario.correr("revisar", **EN_REPETICION)

    assert proceso.returncode == SALIDA_OK, proceso.stderr
    cuerpos = [p.json() for p in telegram.peticiones]
    assert cuerpos and all(cuerpo[CLAVE_PARSE_MODE] == FORMATO_HTML for cuerpo in cuerpos)
    assert MARCAS_DE_FORMATO not in cuerpos[0]["text"]
    assert MARCAS_ESCAPADAS in cuerpos[0]["text"]


@pytest.mark.parametrize(("cambios", "variable"), URLS_INVALIDAS)
def test_url_no_permitida_es_rechazada(escenario, telegram, cambios, variable):
    proceso = escenario.correr("probar", **cambios)

    assert proceso.returncode == SALIDA_INVALIDA
    assert variable in proceso.stderr
    assert "Traceback" not in proceso.stderr
    assert telegram.llamadas == 0


def test_zona_con_comillas_no_rompe_la_verificacion(escenario, telegram):
    escenario.renombrar_zona(ZONA_ORIGINAL, ZONA_CON_COMILLAS)

    proceso = escenario.correr("revisar", **EN_REPETICION)

    assert proceso.returncode == SALIDA_OK, proceso.stderr
    enviado = textos_enviados(telegram)[0]
    assert f"{MARCA_LLM} {ZONA_CON_COMILLAS}" in enviado
    assert escenario.origenes(escenario.log_repeticion) == [ORIGEN_LLM]
    assert escenario.consultar(escenario.bd_repeticion, SQL_ALUCINACIONES) == [(0,)]
