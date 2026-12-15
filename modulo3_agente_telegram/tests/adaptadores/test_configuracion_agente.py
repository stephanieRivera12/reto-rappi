"""Configuración del agente: variables del `.env` del Módulo 3 validadas y sin filtrar secretos."""

import pytest

from agente_telegram.adaptadores.configuracion import cargar_configuracion_agente
from insumos_agente import CLAVE_PRUEBA, ENTORNO_AGENTE, TOKEN_PRUEBA
from motor_alertas.adaptadores.configuracion import ConfiguracionInvalida


def _cargar(**cambios: str):
    return cargar_configuracion_agente({**ENTORNO_AGENTE, **cambios})


def _sin(variable: str) -> dict[str, str]:
    return {clave: valor for clave, valor in ENTORNO_AGENTE.items() if clave != variable}


@pytest.mark.parametrize("entorno", [_sin("GEMINI_API_KEY"), {**ENTORNO_AGENTE, "GEMINI_API_KEY": ""}])
def test_falta_gemini_api_key_nombra_la_variable(entorno):
    with pytest.raises(ConfiguracionInvalida, match="^GEMINI_API_KEY: "):
        cargar_configuracion_agente(entorno)


def test_token_obligatorio_solo_con_canal_telegram():
    with pytest.raises(ConfiguracionInvalida, match="^TELEGRAM_BOT_TOKEN: "):
        _cargar(CANAL="telegram", TELEGRAM_BOT_TOKEN="")

    consola = _cargar(CANAL="consola", TELEGRAM_BOT_TOKEN="", TELEGRAM_CHAT_ID="")
    telegram = _cargar(CANAL="telegram")

    assert (consola.telegram_bot_token, consola.telegram_chat_id) == (None, None)
    assert telegram.telegram_bot_token.get_secret_value() == TOKEN_PRUEBA
    assert telegram.telegram_chat_id == -1001234567890


@pytest.mark.parametrize("token", ["sin-dos-puntos", "abc:texto", "123:", ":texto", "123:con espacio"])
def test_token_con_formato_invalido(token):
    with pytest.raises(ConfiguracionInvalida, match="^TELEGRAM_BOT_TOKEN: "):
        _cargar(TELEGRAM_BOT_TOKEN=token)


def test_backoff_max_menor_que_base_es_invalido():
    with pytest.raises(ConfiguracionInvalida, match="^BACKOFF_MAX_S: .*BACKOFF_BASE_S"):
        _cargar(BACKOFF_BASE_S="8", BACKOFF_MAX_S="4")

    assert _cargar(BACKOFF_BASE_S="8", BACKOFF_MAX_S="8").politica_llm.maximo == 8


@pytest.mark.parametrize("variable", ["TELEGRAM_URL", "GEMINI_URL"])
@pytest.mark.parametrize("url", ["http://ejemplo.com", "ftp://localhost", "nada"])
def test_url_http_externa_es_invalida(variable, url):
    with pytest.raises(ConfiguracionInvalida, match=f"^{variable}: "):
        _cargar(**{variable: url})


def test_url_http_local_es_valida():
    config = _cargar(TELEGRAM_URL="http://127.0.0.1:8080", GEMINI_URL="http://localhost:9000")

    assert (config.telegram_url, config.gemini_url) == ("http://127.0.0.1:8080", "http://localhost:9000")


def test_error_no_imprime_el_valor_secreto():
    token_malo = "token-secreto-sin-formato"

    with pytest.raises(ConfiguracionInvalida) as error:
        _cargar(TELEGRAM_BOT_TOKEN=token_malo)

    assert token_malo not in str(error.value)


def test_repr_oculta_secretos():
    config = _cargar()

    assert TOKEN_PRUEBA not in repr(config)
    assert CLAVE_PRUEBA not in repr(config)
    assert config.gemini_api_key.get_secret_value() == CLAVE_PRUEBA
