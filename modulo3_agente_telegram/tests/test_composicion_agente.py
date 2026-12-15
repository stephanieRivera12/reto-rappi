"""Composición del agente: el servicio del Módulo 2 sale por el agente y cierra cada ciclo con el resumen."""

import json
import logging
from datetime import timedelta
from pathlib import Path

import pytest

from adaptadores.servidor_http import respuesta_json, servidor_http_local
from agente_telegram.adaptadores.configuracion import cargar_configuracion_agente
from agente_telegram.composicion import configurar_logging_agente, construir_agente, frecuencia_de_revision
from insumos_agente import ENTORNO_AGENTE, ENTORNO_MOTOR, TOKEN_PRUEBA, preparar_raiz
from motor_alertas.adaptadores.configuracion import cargar_configuracion

FECHA_REPETICION = "2024-03-12T19"
RESPUESTA_GEMINI = {
    "candidates": [{"content": {"role": "model", "parts": [{"text": "listo"}]}, "finishReason": "STOP"}],
    "usageMetadata": {"promptTokenCount": 600, "candidatesTokenCount": 10, "totalTokenCount": 610},
}


@pytest.fixture
def raiz(tmp_path: Path) -> Path:
    return preparar_raiz(tmp_path)


def _eventos(ruta: Path) -> list[str]:
    return [json.loads(linea)["evento"] for linea in ruta.read_text().splitlines()]


def test_construir_agente_inyecta_notificador_y_gancho(raiz, capsys):
    config = cargar_configuracion(
        {**ENTORNO_MOTOR, "MODO": "repeticion", "FECHA_REPETICION": FECHA_REPETICION}, raiz
    )
    with servidor_http_local() as gemini:
        gemini.programar(respuesta_json(RESPUESTA_GEMINI))
        config_agente = cargar_configuracion_agente(
            {**ENTORNO_AGENTE, "CANAL": "consola", "GEMINI_URL": gemini.url, "HORA_RESUMEN": "0"}
        )
        agente = construir_agente(config, config_agente)

        agente.servicio.arrancar()
        agente.servicio.ciclo()

    eventos = _eventos(config.ruta_log_repeticion)
    assert "enviado" in eventos  # el aviso salió por NotificadorAgente
    assert "resumen_enviado" in eventos  # el gancho de fin de ciclo envió el resumen del día
    assert gemini.llamadas > 0
    cuerpos = [json.dumps(p.json(), ensure_ascii=False) for p in gemini.peticiones]
    assert any("horas_parecidas" in c for c in cuerpos)  # los eventos similares se precalcularon al arrancar
    assert "📌 ACCIÓN DE OPERACIONES" in capsys.readouterr().out


@pytest.mark.usefixtures("logging_restaurado")
def test_logging_no_muestra_peticiones_con_el_token(raiz, capsys):
    config = cargar_configuracion(ENTORNO_MOTOR, raiz)
    configurar_logging_agente(config)

    logging.getLogger("httpx2").info("HTTP Request: POST https://api.telegram.org/bot%s/sendMessage", TOKEN_PRUEBA)

    assert TOKEN_PRUEBA not in capsys.readouterr().out


def test_en_repeticion_la_proxima_evaluacion_es_la_hora_siguiente(raiz):
    config = cargar_configuracion({**ENTORNO_MOTOR, "MODO": "repeticion", "FECHA_REPETICION": FECHA_REPETICION, "FRECUENCIA_MIN": "15"}, raiz)

    assert frecuencia_de_revision(config) == timedelta(hours=1)


def test_en_vivo_la_proxima_evaluacion_sigue_la_frecuencia(raiz):
    config = cargar_configuracion({**ENTORNO_MOTOR, "MODO": "vivo", "FRECUENCIA_MIN": "15"}, raiz)

    assert frecuencia_de_revision(config) == timedelta(minutes=15)
