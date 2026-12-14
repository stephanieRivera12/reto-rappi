"""Llamadas reales a Gemini y a Telegram (`-m red`), a mano antes de la demo.

Usan la configuración real: `modulo3_agente_telegram/.env` (o las variables del proceso, que ganan)
sobre los valores del `.env.example`. Sin clave de Gemini, o sin token y chat de Telegram, se saltan.
Gastan cuota de Gemini y publican en el grupo configurado.
"""

from pathlib import Path
from zoneinfo import ZoneInfo

import pytest
from dotenv import dotenv_values

from agente_telegram.adaptadores.bitacora_jsonl import BitacoraJsonl
from agente_telegram.adaptadores.configuracion import (
    VAR_CANAL,
    VAR_CHAT,
    VAR_CLAVE,
    VAR_TOKEN,
    Canal,
    ConfiguracionAgente,
    cargar_configuracion_agente,
)
from agente_telegram.adaptadores.reintentos import EntornoReintentos
from agente_telegram.composicion import construir_canal, construir_redactor
from agente_telegram.dominio.cifras import cifras_esperadas
from agente_telegram.dominio.datos_llm import datos_alerta
from agente_telegram.dominio.tipos import SolicitudRedaccion, TextoMensaje, TipoSolicitud
from agente_telegram.dominio.verificacion import verificar
from fabrica_avisos_agente import aviso, contexto_santiago, grupo
from insumos_agente import RAIZ_REPOSITORIO
from motor_alertas.adaptadores.configuracion import leer_entorno
from motor_alertas.adaptadores.reloj import PausaSistema, RelojSistema

pytestmark = pytest.mark.red

RUTA_EJEMPLO = RAIZ_REPOSITORIO / "modulo3_agente_telegram" / ".env.example"
RUTA_ENV = RAIZ_REPOSITORIO / "modulo3_agente_telegram" / ".env"
ZONA_HORARIA = ZoneInfo("America/Monterrey")
MENSAJE_RED = TextoMensaje("Prueba -m red del agente de alertas Rappi")
# La configuración siempre exige la clave de Gemini; la prueba de Telegram no la usa.
CLAVE_NO_USADA = "no-se-usa-en-esta-prueba"


def _entorno_real() -> dict[str, str]:
    ejemplo = {clave: valor or "" for clave, valor in dotenv_values(RUTA_EJEMPLO).items()}
    return {**ejemplo, **leer_entorno(RUTA_ENV)}


def _configuracion_con(necesarias: tuple[str, ...], fijas: dict[str, str]) -> ConfiguracionAgente:
    """La configuración real con `fijas` encima; se salta si falta alguna variable `necesarias`."""
    entorno = _entorno_real()
    faltan = [v for v in necesarias if not entorno.get(v, "").strip()]
    if faltan:
        pytest.skip(f"sin configuración real: faltan {', '.join(faltan)} en {RUTA_ENV} o en el entorno")
    return cargar_configuracion_agente({**entorno, **fijas})


def _efectos(carpeta: Path) -> EntornoReintentos:
    return EntornoReintentos(PausaSistema(), BitacoraJsonl(carpeta / "red.log"), RelojSistema(ZONA_HORARIA))


def test_langchain_gemini_real_redacta_y_pasa_la_verificacion(tmp_path):
    config = _configuracion_con((VAR_CLAVE,), {VAR_CANAL: Canal.CONSOLA})
    pendientes, contexto = grupo(aviso()), contexto_santiago()
    solicitud = SolicitudRedaccion(
        TipoSolicitud.ALERTA, datos_alerta(pendientes, contexto), cifras_esperadas(pendientes, contexto)
    )

    redaccion = construir_redactor(config, _efectos(tmp_path)).redactar(solicitud)

    assert redaccion.tokens_entrada > 0
    assert verificar(redaccion.texto, solicitud.cifras).valido, redaccion.texto


def test_telegram_real_publica(tmp_path):
    entorno = _entorno_real()
    config = _configuracion_con(
        (VAR_TOKEN, VAR_CHAT), {VAR_CANAL: Canal.TELEGRAM, VAR_CLAVE: entorno.get(VAR_CLAVE) or CLAVE_NO_USADA}
    )

    id_mensaje = construir_canal(config, _efectos(tmp_path)).publicar(MENSAJE_RED)

    assert id_mensaje
