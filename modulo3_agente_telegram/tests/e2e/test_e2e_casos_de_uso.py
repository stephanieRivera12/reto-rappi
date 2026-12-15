"""E2E de los casos de uso del agente (spec §5): `agente.py` real contra Gemini y Telegram falsos."""

import pytest

from adaptadores.servidor_http import servidor_http_local
from escenario_agente import (
    DESDE_DEMO,
    DESDE_REAPERTURA,
    EN_REPETICION,
    EVENTO_RESUMEN,
    EVENTO_SILENCIADO,
    FECHA_DEMO,
    HASTA_DEMO,
    HASTA_REAPERTURA,
    MENSAJES_DE_LA_DEMO,
    ORIGEN_ALUCINACION,
    ORIGEN_LLM,
    SALIDA_OK,
    revisiones_con_salida,
)
from insumos_agente import ENTORNO_AGENTE, RUTA_EXCEL_REAL
from agente_telegram.dominio.plantilla import ENCABEZADO_RESUMEN, TITULO_BALANCE
from motor_alertas.adaptadores.excel_zonas import ExcelZonas
from servicios_falsos_agente import (
    MARCA_LLM,
    lo_escribio_el_llm,
    alucina,
    alucina_y_corrige,
    datos_de,
    no_disponible,
    que_falle,
    que_llueva,
    que_publique,
    que_se_comporte,
    texto_valido,
    textos_enviados,
)

pytestmark = pytest.mark.e2e

FECHA_CORTA_DEMO = "28/03"
VENTANA_UN_DIA = "1440"
INTENTOS_POR_MENSAJE = 4  # REINTENTOS_LLM=3 del .env.example más el primero
EVENTO_FALLO_LLM = "fallo_llm"
ORIGEN_CORREGIDO = "llm_corregido"
ORIGEN_FALLO_LLM = "plantilla_fallo_llm"
SQL_INTENTOS = "SELECT intento FROM alucinaciones ORDER BY id"
SQL_PENDIENTES = "SELECT COUNT(*) FROM mensajes WHERE enviado_en IS NULL"
SERVIR_RAPIDO = {"MODO": "vivo", "FRECUENCIA_MIN": "0.001", "HORA_RESUMEN": "0", "REINTENTOS": "0"}
MM_LLUVIA_FUERTE = 20.0
PLANTILLA_PENDIENTES = "{n} avisos pendientes de publicar"
# Una hora de resumen dentro del rango de la demo (T17–T22): a las 17:30 solo van 17 de las 31 alertas
# del día (con "18" el ciclo de las 18:30 ya las tiene todas y no se ve un resumen parcial).
HORA_RESUMEN_A_MEDIA_DEMO = "17"
TOTALES_DEMO = {
    "alertas": "31", "saturaron": "16", "aciertos": "26", "falsos_positivos": "2", "en_seguimiento": "3",
}


def _repetir_demo(escenario):
    return escenario.correr("repetir", "--desde", DESDE_DEMO, "--hasta", HASTA_DEMO)


def _intentos_de_alucinacion(escenario) -> list[int]:
    return [fila[0] for fila in escenario.consultar(escenario.bd_repeticion, SQL_INTENTOS)]


def test_repetir_tarde_lluviosa_publica_en_telegram(escenario, gemini, telegram):
    proceso = _repetir_demo(escenario)

    assert proceso.returncode == SALIDA_OK, proceso.stderr
    redactados = {texto_valido(datos_de(p)) for p in gemini.peticiones}
    enviados = textos_enviados(telegram)
    assert len(enviados) == MENSAJES_DE_LA_DEMO
    assert all(any(r in e for r in redactados) for e in enviados)  # la acción o el resumen del LLM
    assert set(escenario.origenes(escenario.log_repeticion)) == {ORIGEN_LLM}


def test_repetir_envia_resumen_de_la_fecha(escenario, telegram):
    proceso = _repetir_demo(escenario)

    assert proceso.returncode == SALIDA_OK, proceso.stderr
    resumenes = escenario.eventos(escenario.log_repeticion, EVENTO_RESUMEN)
    assert [e["fecha"] for e in resumenes] == [FECHA_DEMO]
    assert _es_resumen_del_llm(textos_enviados(telegram)[-1])


def test_repetir_envia_un_solo_resumen_completo_aunque_pase_la_hora_del_resumen(escenario, gemini):
    proceso = escenario.correr(
        "repetir", "--desde", DESDE_DEMO, "--hasta", HASTA_DEMO, HORA_RESUMEN=HORA_RESUMEN_A_MEDIA_DEMO
    )

    assert proceso.returncode == SALIDA_OK, proceso.stderr
    resumenes = escenario.eventos(escenario.log_repeticion, EVENTO_RESUMEN)
    assert [e["fecha"] for e in resumenes] == [FECHA_DEMO]
    pedidos = [d for d in map(datos_de, gemini.peticiones) if d["tipo"] == "resumen"]
    assert [d["totales"] for d in pedidos] == [TOTALES_DEMO]


def test_e2e_alucina_y_corrige(escenario, gemini, telegram):
    que_se_comporte(gemini, alucina_y_corrige)

    proceso = _repetir_demo(escenario)

    assert proceso.returncode == SALIDA_OK, proceso.stderr
    assert _intentos_de_alucinacion(escenario) == [1] * MENSAJES_DE_LA_DEMO
    assert set(escenario.origenes(escenario.log_repeticion)) == {ORIGEN_CORREGIDO}
    assert all(lo_escribio_el_llm(texto) for texto in textos_enviados(telegram))


def test_e2e_alucina_dos_veces_usa_plantilla(escenario, gemini, telegram):
    que_se_comporte(gemini, alucina)

    proceso = _repetir_demo(escenario)

    assert proceso.returncode == SALIDA_OK, proceso.stderr
    assert _intentos_de_alucinacion(escenario) == [1, 2] * MENSAJES_DE_LA_DEMO
    assert set(escenario.origenes(escenario.log_repeticion)) == {ORIGEN_ALUCINACION}
    enviados = textos_enviados(telegram)
    assert len(enviados) == MENSAJES_DE_LA_DEMO
    assert not any(lo_escribio_el_llm(texto) for texto in enviados)


def test_e2e_gemini_503_publica_plantilla(escenario, gemini, telegram):
    que_se_comporte(gemini, no_disponible)

    proceso = _repetir_demo(escenario)

    assert proceso.returncode == SALIDA_OK, proceso.stderr
    assert len(escenario.eventos(escenario.log_repeticion, EVENTO_FALLO_LLM)) == MENSAJES_DE_LA_DEMO
    assert gemini.llamadas == MENSAJES_DE_LA_DEMO * INTENTOS_POR_MENSAJE
    assert set(escenario.origenes(escenario.log_repeticion)) == {ORIGEN_FALLO_LLM}
    assert len(textos_enviados(telegram)) == MENSAJES_DE_LA_DEMO


def test_e2e_telegram_caido_deja_pendiente_y_reenvia(escenario, telegram):
    que_falle(telegram)
    caido = escenario.correr("revisar", **EN_REPETICION)
    pendientes = escenario.consultar(escenario.bd_repeticion, SQL_PENDIENTES)[0][0]
    que_publique(telegram)
    intentos_caido = telegram.llamadas

    repuesto = escenario.correr("revisar", **EN_REPETICION)

    assert "Traceback" not in caido.stderr
    assert pendientes > 0
    assert caido.returncode == SALIDA_OK
    assert caido.stderr.splitlines()[-1] == PLANTILLA_PENDIENTES.format(n=pendientes)
    assert repuesto.returncode == SALIDA_OK, repuesto.stderr
    assert "pendientes" not in repuesto.stderr
    assert telegram.llamadas > intentos_caido
    assert escenario.consultar(escenario.bd_repeticion, SQL_PENDIENTES) == [(0,)]


def test_servir_con_telegram_caido_avisa_los_pendientes(escenario, telegram):
    que_falle(telegram)
    with servidor_http_local() as clima:
        que_llueva(clima, ExcelZonas(RUTA_EXCEL_REAL).leer(), MM_LLUVIA_FUERTE)

        proceso = escenario.correr("servir", "--ciclos", "1", OPEN_METEO_URL=clima.url, **SERVIR_RAPIDO)

    pendientes = escenario.consultar(escenario.bd, SQL_PENDIENTES)[0][0]
    assert pendientes > 0
    assert proceso.returncode == SALIDA_OK
    assert proceso.stderr.splitlines()[-1] == PLANTILLA_PENDIENTES.format(n=pendientes)


def test_revisar_en_repeticion_publica(escenario, telegram):
    proceso = escenario.correr("revisar", **EN_REPETICION)

    assert proceso.returncode == SALIDA_OK, proceso.stderr
    enviados = textos_enviados(telegram)
    assert len(enviados) == 1
    assert lo_escribio_el_llm(enviados[0])


def test_servir_envia_resumen_una_vez(escenario, telegram):
    with servidor_http_local() as clima:
        que_llueva(clima, ExcelZonas(RUTA_EXCEL_REAL).leer(), MM_LLUVIA_FUERTE)

        proceso = escenario.correr("servir", "--ciclos", "2", OPEN_METEO_URL=clima.url, **SERVIR_RAPIDO)

    assert proceso.returncode == SALIDA_OK, proceso.stderr
    assert len(escenario.eventos(escenario.log, EVENTO_RESUMEN)) == 1
    assert escenario.avisos_enviados(escenario.log)


def test_resumen_por_fecha(escenario, telegram):
    escenario.correr("revisar", **EN_REPETICION)
    antes = len(textos_enviados(telegram))

    proceso = escenario.correr("resumen", "--fecha", FECHA_DEMO, **EN_REPETICION)

    assert proceso.returncode == SALIDA_OK, proceso.stderr
    nuevos = textos_enviados(telegram)[antes:]
    assert len(nuevos) == 1
    assert _es_resumen_del_llm(nuevos[0])
    assert [e["fecha"] for e in escenario.eventos(escenario.log_repeticion, EVENTO_RESUMEN)] == [FECHA_DEMO]


def test_resumen_por_fecha_ya_enviado_lo_dice(escenario, telegram):
    escenario.correr("resumen", "--fecha", FECHA_DEMO, **EN_REPETICION)
    antes = len(textos_enviados(telegram))

    proceso = escenario.correr("resumen", "--fecha", FECHA_DEMO, **EN_REPETICION)

    assert proceso.returncode == SALIDA_OK, proceso.stderr
    assert f"el resumen del {FECHA_DEMO} ya se envió" in proceso.stdout.splitlines()
    assert len(textos_enviados(telegram)) == antes


def test_probar_ok(escenario, gemini, telegram):
    proceso = escenario.correr("probar")

    assert proceso.returncode == SALIDA_OK, proceso.stderr
    assert proceso.stdout.splitlines() == ["Telegram: ok", f"Gemini: ok ({ENTORNO_AGENTE['GEMINI_MODELO']})"]
    assert len(textos_enviados(telegram)) == 1
    assert gemini.llamadas == 1


def test_memoria_silencia_reapertura_en_la_ventana(escenario):
    proceso = escenario.correr(
        "repetir", "--desde", DESDE_REAPERTURA, "--hasta", HASTA_REAPERTURA, VENTANA_MEMORIA_MIN=VENTANA_UN_DIA
    )

    assert proceso.returncode == SALIDA_OK, proceso.stderr
    silenciados = escenario.eventos(escenario.log_repeticion, EVENTO_SILENCIADO)
    assert silenciados
    avisos = escenario.avisos_enviados(escenario.log_repeticion)
    assert len(avisos) == revisiones_con_salida(proceso) - len(silenciados)


def _es_resumen_del_llm(texto: str) -> bool:
    """Resumen de la fecha de la demo con el balance escrito por el LLM bajo su título."""
    return texto.startswith(ENCABEZADO_RESUMEN) and f"{TITULO_BALANCE}\n{MARCA_LLM} {FECHA_CORTA_DEMO}" in texto
