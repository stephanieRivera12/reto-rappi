"""`RedactorMensaje` con LangChain: un prompt por tipo de mensaje encadenado (LCEL) con Gemini."""

import json
from collections.abc import Mapping
from dataclasses import dataclass
from pathlib import Path

import httpx2
from google.genai.errors import APIError
from langchain_core.language_models import BaseChatModel
from langchain_core.messages import AIMessage
from langchain_core.prompts import ChatPromptTemplate
from langchain_core.runnables import Runnable
from langchain_google_genai import ChatGoogleGenerativeAI
from langchain_google_genai.chat_models import ChatGoogleGenerativeAIError
from pydantic import SecretStr

from agente_telegram.adaptadores.reintentos import ConReintentos, ErrorTransitorio
from agente_telegram.dominio.tipos import (
    Correccion,
    NombreModelo,
    Redaccion,
    Segundos,
    SolicitudRedaccion,
    TextoMensaje,
    TipoSolicitud,
)
from agente_telegram.puertos import RedaccionFallida

ARCHIVO_REGLAS = "reglas.md"
ARCHIVO_POR_TIPO = {TipoSolicitud.ALERTA: "alerta.md", TipoSolicitud.RESUMEN: "resumen.md"}
SEPARADOR_PROMPTS = "\n\n"
CODIFICACION = "utf-8"
VARIABLE_DATOS = "datos"
CLAVE_CORRECCION = "correccion"
CLAVE_FALTAN = "faltan"
CLAVE_SOBRAN = "sobran"
ROL_SISTEMA = "system"
ROL_HUMANO = "human"
TOKENS_ENTRADA = "input_tokens"
TOKENS_SALIDA = "output_tokens"
SIN_TOKENS = 0
RAZON_DE_FIN = "finish_reason"
FIN_POR_TOKENS = "MAX_TOKENS"
RETROALIMENTACION_PROMPT = "prompt_feedback"
RAZON_DE_BLOQUEO = "block_reason"
SIN_CANDIDATOS = "sin candidatos"
TEMPERATURA = 0.2
MAX_TOKENS_SALIDA_ALERTA = 1024
# El resumen lleva una línea por alerta: la plantilla de la demo del 12/03 (40 alertas) mide ~3,400
# caracteres (~1,200 tokens); 4096 deja margen para el doble de alertas, muy por debajo del tope de Flash.
MAX_TOKENS_SALIDA_RESUMEN = 4096
MAX_TOKENS_SALIDA = {
    TipoSolicitud.ALERTA: MAX_TOKENS_SALIDA_ALERTA,
    TipoSolicitud.RESUMEN: MAX_TOKENS_SALIDA_RESUMEN,
}
# Parámetro de llamada de ChatGoogleGenerativeAI que pisa el `max_output_tokens` del modelo.
PARAMETRO_MAX_TOKENS = "max_output_tokens"
# En google-genai `attempts=1` es solo la petición inicial; el backoff lo hace `ConReintentos`.
UN_SOLO_INTENTO = 1
# "minimal" es el nivel más bajo de `thinking_level` (Gemini 3+); `thinking_budget` es el de Gemini 2.5.
RAZONAMIENTO_MINIMO = "minimal"
ESTADOS_TRANSITORIOS = frozenset({408, 429})
ESTADO_MINIMO_SERVIDOR = 500
# google-genai deja salir los errores de su cliente httpx2 (tiempo agotado, conexión) sin envolver.
ERRORES_RED = httpx2.TransportError
ERRORES_GEMINI = (APIError, ChatGoogleGenerativeAIError)


@dataclass(frozen=True, slots=True)
class AjustesLLM:
    url: str
    modelo: NombreModelo
    clave: SecretStr
    tiempo_espera: Segundos


def modelo_gemini(ajustes: AjustesLLM) -> ChatGoogleGenerativeAI:
    """Cliente de Gemini por `generateContent`, sin reintentos internos y con el razonamiento al mínimo."""
    return ChatGoogleGenerativeAI(
        model=ajustes.modelo,
        google_api_key=ajustes.clave,
        base_url=ajustes.url,
        temperature=TEMPERATURA,
        max_output_tokens=MAX_TOKENS_SALIDA_ALERTA,
        timeout=ajustes.tiempo_espera,
        max_retries=UN_SOLO_INTENTO,
        thinking_level=RAZONAMIENTO_MINIMO,
        use_interactions_api=False,
    )


def cargar_prompts(carpeta: Path) -> Mapping[TipoSolicitud, str]:
    """Mensaje de sistema por tipo: las reglas comunes y luego las del tipo."""
    reglas = _leer(carpeta / ARCHIVO_REGLAS)
    return {
        tipo: reglas + SEPARADOR_PROMPTS + _leer(carpeta / archivo)
        for tipo, archivo in ARCHIVO_POR_TIPO.items()
    }


def construir_cadenas(
    prompts: Mapping[TipoSolicitud, str], modelo: BaseChatModel
) -> Mapping[TipoSolicitud, Runnable]:
    """Por tipo: sistema fijo + humano con el JSON (`{datos}`), encadenados al modelo con su límite de salida."""
    return {
        tipo: ChatPromptTemplate.from_messages(
            [(ROL_SISTEMA, texto), (ROL_HUMANO, "{" + VARIABLE_DATOS + "}")]
        )
        | modelo.bind(**{PARAMETRO_MAX_TOKENS: MAX_TOKENS_SALIDA[tipo]})
        for tipo, texto in prompts.items()
    }


def _leer(ruta: Path) -> str:
    return ruta.read_text(encoding=CODIFICACION)


class RedactorLangChain:
    """Implementa `RedactorMensaje`: invoca la cadena del tipo pedido con el JSON de la solicitud."""

    def __init__(
        self,
        cadenas: Mapping[TipoSolicitud, Runnable],
        modelo: NombreModelo,
        reintentos: ConReintentos,
    ) -> None:
        self._cadenas = cadenas
        self._modelo = modelo
        self._reintentos = reintentos

    def redactar(self, solicitud: SolicitudRedaccion) -> Redaccion:
        cadena = self._cadenas[solicitud.tipo]
        entrada = {VARIABLE_DATOS: _serializar(solicitud)}
        try:
            mensaje = self._reintentos.ejecutar(lambda: _invocar(cadena, entrada))
        except ErrorTransitorio as error:
            raise RedaccionFallida(f"reintentos agotados: {error}") from error
        return self._redaccion(mensaje)

    def _redaccion(self, mensaje: AIMessage) -> Redaccion:
        texto = mensaje.text.strip()
        if not texto:
            raise RedaccionFallida(f"respuesta sin texto: {_razon_de_fin(mensaje)}")
        if mensaje.response_metadata.get(RAZON_DE_FIN) == FIN_POR_TOKENS:
            # Un texto a medias no se publica aunque sus cifras sean correctas.
            raise RedaccionFallida(f"respuesta cortada: {FIN_POR_TOKENS}")
        uso = mensaje.usage_metadata or {}
        return Redaccion(
            texto=TextoMensaje(texto),
            modelo=self._modelo,
            tokens_entrada=uso.get(TOKENS_ENTRADA, SIN_TOKENS),
            tokens_salida=uso.get(TOKENS_SALIDA, SIN_TOKENS),
        )


def _invocar(cadena: Runnable, entrada: Mapping[str, str]) -> AIMessage:
    """Una llamada; traduce los errores a transitorios o definitivos con motivos sin secretos.

    Los motivos nunca llevan el mensaje original: puede traer el cuerpo de la respuesta.
    """
    try:
        return cadena.invoke(entrada)
    except ERRORES_RED as error:
        raise ErrorTransitorio(f"error de red o tiempo agotado: {type(error).__name__}") from error
    except ERRORES_GEMINI as error:
        raise _error_api(_codigo_api(error)) from error
    except Exception as error:  # p. ej. un 200 con HTML de un proxy: se publica la plantilla
        raise RedaccionFallida(f"respuesta inválida: {type(error).__name__}") from error


def _error_api(codigo: int | None) -> Exception:
    """408, 429 y 5xx se reintentan; los demás 4xx o un error sin código, no."""
    motivo = f"error de la API de Gemini: {codigo}"
    transitorio = codigo is not None and (
        codigo in ESTADOS_TRANSITORIOS or codigo >= ESTADO_MINIMO_SERVIDOR
    )
    return ErrorTransitorio(motivo) if transitorio else RedaccionFallida(motivo)


def _codigo_api(error: BaseException | None) -> int | None:
    """Código HTTP del `APIError` de google-genai, que LangChain puede envolver (p. ej. el 429)."""
    if error is None:
        return None
    if isinstance(error, APIError):
        return error.code
    return _codigo_api(error.__cause__)


def _razon_de_fin(mensaje: AIMessage) -> str:
    """Por qué no hubo texto: `finishReason` del candidato, `blockReason` del prompt o ningún candidato."""
    metadatos = mensaje.response_metadata
    bloqueo = (metadatos.get(RETROALIMENTACION_PROMPT) or {}).get(RAZON_DE_BLOQUEO)
    return str(metadatos.get(RAZON_DE_FIN) or bloqueo or SIN_CANDIDATOS)


def _serializar(solicitud: SolicitudRedaccion) -> str:
    """El JSON del spec §6.12: los datos y la corrección (`null` salvo en el reintento)."""
    datos = {**solicitud.datos, CLAVE_CORRECCION: _correccion(solicitud.correccion)}
    return json.dumps(datos, ensure_ascii=False)


def _correccion(correccion: Correccion | None) -> dict[str, list[str]] | None:
    if correccion is None:
        return None
    return {CLAVE_FALTAN: list(correccion.faltan), CLAVE_SOBRAN: list(correccion.sobran)}
