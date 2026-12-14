"""Adaptador de configuración del agente: valida el `.env` del Módulo 3 (spec §7) sin imprimir secretos."""

import re
from collections.abc import Callable, Mapping
from dataclasses import dataclass
from datetime import timedelta
from enum import StrEnum

from pydantic import SecretStr

from agente_telegram.dominio.tipos import NombreModelo, PoliticaReintentos, Segundos
from motor_alertas.adaptadores.configuracion import (
    Rango,
    decimal_en,
    entero_en,
    invalida,
    opcion_de,
    url_valida,
)

VAR_CANAL = "CANAL"
VAR_TOKEN = "TELEGRAM_BOT_TOKEN"
VAR_CHAT = "TELEGRAM_CHAT_ID"
VAR_URL_TELEGRAM = "TELEGRAM_URL"
VAR_CLAVE = "GEMINI_API_KEY"
VAR_MODELO = "GEMINI_MODELO"
VAR_URL_GEMINI = "GEMINI_URL"
VAR_ESPERA_LLM = "TIEMPO_ESPERA_LLM_S"
VAR_REINTENTOS_LLM = "REINTENTOS_LLM"
VAR_REINTENTOS_TELEGRAM = "REINTENTOS_TELEGRAM"
VAR_BACKOFF_BASE = "BACKOFF_BASE_S"
VAR_BACKOFF_MAX = "BACKOFF_MAX_S"
VAR_VENTANA = "VENTANA_MEMORIA_MIN"
VAR_HORA_RESUMEN = "HORA_RESUMEN"

ESPERA_LLM_RANGO = Rango(0, 60, abierto=True)
REINTENTOS_RANGO = Rango(0, 5)
BACKOFF_BASE_RANGO = Rango(0, 10, abierto=True)
BACKOFF_MAX_RANGO = Rango(0, 60, abierto=True)
VENTANA_RANGO = Rango(0, 1440)
HORA_RANGO = Rango(0, 23)
MOTIVO_FALTA = "falta la variable"
MOTIVO_MAX_MENOR = f"debe ser al menos {VAR_BACKOFF_BASE}"
# Formato del token de BotFather; el motivo del error nunca repite el valor (es secreto).
FORMATO_TOKEN = re.compile(r"\d+:[A-Za-z0-9_-]+")
MOTIVO_TOKEN = "formato inválido (se espera <número>:<texto>)"


class Canal(StrEnum):
    TELEGRAM = "telegram"
    CONSOLA = "consola"


@dataclass(frozen=True, slots=True)
class ConfiguracionAgente:
    """Los secretos van como `SecretStr`: su `repr` (y el de esta clase) los muestra enmascarados."""

    canal: Canal
    telegram_bot_token: SecretStr | None
    telegram_chat_id: int | None
    telegram_url: str
    gemini_api_key: SecretStr
    gemini_modelo: NombreModelo
    gemini_url: str
    tiempo_espera_llm_s: Segundos
    reintentos_llm: int
    reintentos_telegram: int
    backoff_base_s: Segundos
    backoff_max_s: Segundos
    ventana_memoria: timedelta
    hora_resumen: int

    @property
    def politica_llm(self) -> PoliticaReintentos:
        return PoliticaReintentos(self.reintentos_llm, self.backoff_base_s, self.backoff_max_s)

    @property
    def politica_telegram(self) -> PoliticaReintentos:
        return PoliticaReintentos(self.reintentos_telegram, self.backoff_base_s, self.backoff_max_s)


def _obligatoria(entorno: Mapping[str, str], variable: str) -> str:
    """Valor sin espacios; ausente o vacío cuenta como falta (los secretos llegan vacíos del ejemplo)."""
    valor = (entorno.get(variable) or "").strip()
    if not valor:
        raise invalida(variable, MOTIVO_FALTA)
    return valor


def _token(texto: str) -> SecretStr:
    if not FORMATO_TOKEN.fullmatch(texto):
        raise invalida(VAR_TOKEN, MOTIVO_TOKEN)
    return SecretStr(texto)


def _chat_id(texto: str) -> int:
    try:
        return int(texto)
    except ValueError:
        raise invalida(VAR_CHAT, f"'{texto}' no es un entero") from None


@dataclass(frozen=True, slots=True)
class _Destino:
    token: SecretStr | None
    chat_id: int | None


SIN_DESTINO = _Destino(None, None)


def _destino(entorno: Mapping[str, str], canal: Canal) -> _Destino:
    """Token y chat solo se exigen si se publica en Telegram."""
    if canal is not Canal.TELEGRAM:
        return SIN_DESTINO
    return _Destino(_token(_obligatoria(entorno, VAR_TOKEN)), _chat_id(_obligatoria(entorno, VAR_CHAT)))


def _validadores() -> dict[str, Callable[[str], object]]:
    return {
        VAR_CANAL: opcion_de(VAR_CANAL, Canal),
        VAR_URL_TELEGRAM: url_valida(VAR_URL_TELEGRAM),
        VAR_CLAVE: SecretStr,
        VAR_MODELO: NombreModelo,
        VAR_URL_GEMINI: url_valida(VAR_URL_GEMINI),
        VAR_ESPERA_LLM: decimal_en(VAR_ESPERA_LLM, ESPERA_LLM_RANGO),
        VAR_REINTENTOS_LLM: entero_en(VAR_REINTENTOS_LLM, REINTENTOS_RANGO),
        VAR_REINTENTOS_TELEGRAM: entero_en(VAR_REINTENTOS_TELEGRAM, REINTENTOS_RANGO),
        VAR_BACKOFF_BASE: decimal_en(VAR_BACKOFF_BASE, BACKOFF_BASE_RANGO),
        VAR_BACKOFF_MAX: decimal_en(VAR_BACKOFF_MAX, BACKOFF_MAX_RANGO),
        VAR_VENTANA: entero_en(VAR_VENTANA, VENTANA_RANGO),
        VAR_HORA_RESUMEN: entero_en(VAR_HORA_RESUMEN, HORA_RANGO),
    }


def _exigir_max_desde_base(base: float, maximo: float) -> None:
    if maximo < base:
        raise invalida(VAR_BACKOFF_MAX, MOTIVO_MAX_MENOR)


def cargar_configuracion_agente(entorno: Mapping[str, str]) -> ConfiguracionAgente:
    """Valida `entorno` (puro) y arma la configuración; lanza `ConfiguracionInvalida` con la variable."""
    v = {nombre: validar(_obligatoria(entorno, nombre)) for nombre, validar in _validadores().items()}
    _exigir_max_desde_base(v[VAR_BACKOFF_BASE], v[VAR_BACKOFF_MAX])
    destino = _destino(entorno, v[VAR_CANAL])
    return ConfiguracionAgente(
        canal=v[VAR_CANAL],
        telegram_bot_token=destino.token,
        telegram_chat_id=destino.chat_id,
        telegram_url=v[VAR_URL_TELEGRAM],
        gemini_api_key=v[VAR_CLAVE],
        gemini_modelo=v[VAR_MODELO],
        gemini_url=v[VAR_URL_GEMINI],
        tiempo_espera_llm_s=Segundos(v[VAR_ESPERA_LLM]),
        reintentos_llm=v[VAR_REINTENTOS_LLM],
        reintentos_telegram=v[VAR_REINTENTOS_TELEGRAM],
        backoff_base_s=Segundos(v[VAR_BACKOFF_BASE]),
        backoff_max_s=Segundos(v[VAR_BACKOFF_MAX]),
        ventana_memoria=timedelta(minutes=v[VAR_VENTANA]),
        hora_resumen=v[VAR_HORA_RESUMEN],
    )
