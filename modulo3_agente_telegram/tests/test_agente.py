"""CLI del agente: códigos de salida, `resumen` y el ensayo `probar`."""

from pathlib import Path

import pytest

import agente
from adaptadores.servidor_http import respuesta_json, servidor_http_local
from insumos_agente import CLAVE_PRUEBA, TOKEN_PRUEBA, escribir_envs, preparar_raiz

RESPUESTA_TELEGRAM = {"ok": True, "result": {"message_id": 7}}
ERROR_GEMINI = {"error": {"code": 401, "message": "API key not valid", "status": "UNAUTHENTICATED"}}


@pytest.fixture
def raiz_cli(tmp_path: Path, monkeypatch) -> Path:
    """Raíz simulada con insumos reales; `agente` lee sus dos `.env` y resuelve rutas dentro de ella."""
    preparar_raiz(tmp_path)
    monkeypatch.setattr(agente, "RAIZ_REPOSITORIO", tmp_path)
    return tmp_path


@pytest.mark.parametrize("fecha", ["2024-13-40", "12/03/2024", "20240312"])
def test_resumen_fecha_invalida_sale_con_2(fecha, capsys):
    with pytest.raises(SystemExit) as salida:
        agente.main(["resumen", "--fecha", fecha])

    assert salida.value.code == agente.SALIDA_INVALIDA
    assert "Traceback" not in capsys.readouterr().err


@pytest.mark.usefixtures("logging_restaurado")
@pytest.mark.parametrize("fecha", ["2024-02-29", "2024-03-31", "2024-04-15"])
def test_resumen_fuera_de_marzo_en_repeticion_sale_con_2_sin_enviar(raiz_cli, fecha, capsys):
    """Igual que `repetir` del Módulo 2: fuera del dataset no hay datos que resumir."""
    with servidor_http_local() as telegram, servidor_http_local() as gemini:
        escribir_envs(
            raiz_cli,
            motor={"MODO": "repeticion", "FECHA_REPETICION": "2024-03-12T19"},
            agente={"TELEGRAM_URL": telegram.url, "GEMINI_URL": gemini.url},
        )

        codigo = agente.main(["resumen", "--fecha", fecha])

    error = capsys.readouterr().err
    assert codigo == agente.SALIDA_INVALIDA
    assert "--fecha" in error and "2024-03-01" in error and "2024-03-30" in error
    assert len(error.strip().splitlines()) == 1
    assert telegram.llamadas == gemini.llamadas == 0


@pytest.mark.usefixtures("logging_restaurado")
def test_probar_informa_ok_y_fallo(raiz_cli, capsys):
    with servidor_http_local() as telegram, servidor_http_local() as gemini:
        telegram.programar(respuesta_json(RESPUESTA_TELEGRAM))
        gemini.programar(respuesta_json(ERROR_GEMINI, estado=401))
        escribir_envs(
            raiz_cli,
            motor={},
            agente={"TELEGRAM_URL": telegram.url, "GEMINI_URL": gemini.url, "REINTENTOS_LLM": "0"},
        )

        codigo = agente.main(["probar"])

    salida = capsys.readouterr()
    lineas = salida.out.splitlines()
    assert codigo == agente.SALIDA_FALLO
    assert "Telegram: ok" in lineas
    assert any(linea.startswith("Gemini: falló (") and "401" in linea for linea in lineas)
    assert telegram.peticiones[0].json()["text"] == agente.MENSAJE_PRUEBA
    assert gemini.llamadas == 1
    assert TOKEN_PRUEBA not in salida.out + salida.err
    assert CLAVE_PRUEBA not in salida.out + salida.err
