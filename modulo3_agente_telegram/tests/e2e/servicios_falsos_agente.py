"""Gemini y Telegram falsos para los E2E: responden según lo que reciben, sobre el servidor HTTP local.

El Gemini falso lee el JSON de la solicitud (spec §6.12) y redacta como lo pide el prompt: escribe
las cifras obligatorias tal como llegan. Cada comportamiento (redactar bien, alucinar, caerse,
cortar la respuesta) es una función `datos -> RespuestaProgramada`.
"""

import json
from collections.abc import Callable, Iterable, Mapping
from datetime import datetime, timedelta
from itertools import count
from zoneinfo import ZoneInfo

from adaptadores.servidor_http import Peticion, RespuestaProgramada, ServidorHttp, respuesta_json
from agente_telegram.dominio.plantilla import TITULO_ACCION

MARCA_LLM = "🤖"
SEPARADOR_CAMPOS = " · "
SEPARADOR_BLOQUES = "\n\n"
NUMERO_INVENTADO = "999"
FINALIZA_BIEN = "STOP"
FINALIZA_POR_TOKENS = "MAX_TOKENS"
TOKENS_ENTRADA = 640
TOKENS_SALIDA = 72
ESTADO_NO_DISPONIBLE = 503
ERROR_NO_DISPONIBLE = {"error": {"code": 503, "message": "The model is overloaded", "status": "UNAVAILABLE"}}
ACCION_SIN_PAGO_NUEVO = "mantener"
# Campos de un bloque de alerta que el prompt exige escribir; `pago_a` solo si la acción lo nombra.
CAMPOS_ALERTA = ("zona", "nivel", "pago_de", "hora_limite", "intensidad_lluvia")
CAMPOS_ALERTA_DIA = ("zona", "hora", "lluvia_pronosticada", "lluvia_real")
CAMPOS_RATIO_REAL = ("ratio_proyectado", "ratio_real")
CAMPOS_TOTALES = ("alertas", "falsos_positivos", "saturaron")
# Bloques sin cifras que llevan el texto por encima del límite de 4096 caracteres de Telegram.
BLOQUE_DE_RELLENO = "Sigue lloviendo en la ciudad, revisa el pago de la zona. " * 30
BLOQUES_DE_RELLENO = 3
ESTADO_RECHAZO = 400
RUTA_ENVIO = "/sendMessage"
CLAVE_TEXTO = "text"
ZONA_HORARIA = ZoneInfo("America/Monterrey")
FORMATO_HORA_OPEN_METEO = "%Y-%m-%dT%H:%M"
DESFASE_MONTERREY_S = -21600
HORAS_ANTES = 24
HORAS_DESPUES = 24

Datos = Mapping[str, object]
Comportamiento = Callable[[Datos], RespuestaProgramada]


def datos_de(peticion: Peticion) -> Datos:
    """El JSON que el agente manda como mensaje humano a `generateContent`."""
    return json.loads(peticion.json()["contents"][0]["parts"][0]["text"])


def _presentes(origen: Datos, campos: Iterable[str]) -> list[str]:
    return [str(origen[campo]) for campo in campos if origen.get(campo) is not None]


def _bloque_alerta(bloque: Datos) -> str:
    pago_a = [] if bloque["accion"] == ACCION_SIN_PAGO_NUEVO else _presentes(bloque, ("pago_a",))
    campos = [*_presentes(bloque, CAMPOS_ALERTA), *pago_a, *bloque.get("secundarias", [])]
    return SEPARADOR_CAMPOS.join(campos)


def _alerta_del_dia(alerta: Datos) -> str:
    ratios = _presentes(alerta, CAMPOS_RATIO_REAL) if alerta.get("ratio_real") else []
    return SEPARADOR_CAMPOS.join([*_presentes(alerta, CAMPOS_ALERTA_DIA), *ratios])


def bloques_validos(datos: Datos) -> list[str]:
    """Un bloque por zona (alerta) o la cabecera más una línea por alerta del día (resumen)."""
    if datos["tipo"] == "alerta":
        return [f"{MARCA_LLM} {_bloque_alerta(b)}" for b in datos["bloques"]]
    cabecera = SEPARADOR_CAMPOS.join([datos["fecha"], *_presentes(datos["totales"], CAMPOS_TOTALES)])
    return [f"{MARCA_LLM} {cabecera}", *(_alerta_del_dia(a) for a in datos["alertas"])]


def texto_valido(datos: Datos) -> str:
    return SEPARADOR_BLOQUES.join(bloques_validos(datos))


def respuesta_gemini(texto: str, fin: str = FINALIZA_BIEN) -> RespuestaProgramada:
    return respuesta_json(
        {
            "candidates": [{"content": {"role": "model", "parts": [{"text": texto}]}, "finishReason": fin}],
            "usageMetadata": {
                "promptTokenCount": TOKENS_ENTRADA,
                "candidatesTokenCount": TOKENS_SALIDA,
                "totalTokenCount": TOKENS_ENTRADA + TOKENS_SALIDA,
            },
        }
    )


def redacta_bien(datos: Datos) -> RespuestaProgramada:
    return respuesta_gemini(texto_valido(datos))


def alucina(datos: Datos) -> RespuestaProgramada:
    """Añade un número que no está en los datos."""
    return respuesta_gemini(f"{texto_valido(datos)} {NUMERO_INVENTADO}")


def alucina_y_corrige(datos: Datos) -> RespuestaProgramada:
    """Alucina en el primer intento y acierta cuando la solicitud trae la corrección."""
    return alucina(datos) if datos.get("correccion") is None else redacta_bien(datos)


def no_disponible(_datos: Datos) -> RespuestaProgramada:
    return respuesta_json(ERROR_NO_DISPONIBLE, estado=ESTADO_NO_DISPONIBLE)


def cortado_por_tokens(datos: Datos) -> RespuestaProgramada:
    """Solo el primer bloque, como cuando se acaban los tokens de salida."""
    return respuesta_gemini(bloques_validos(datos)[0], FINALIZA_POR_TOKENS)


def con_formato(datos: Datos) -> RespuestaProgramada:
    """Texto con marcas de HTML y Markdown, que Telegram interpretaría con `parse_mode`."""
    return respuesta_gemini(f"<b>Aviso</b> *urgente*\n{texto_valido(datos)}")


def muy_largo(datos: Datos) -> RespuestaProgramada:
    """Texto válido seguido de bloques sin cifras: pasa la verificación y supera los 4096 caracteres."""
    relleno = [BLOQUE_DE_RELLENO] * BLOQUES_DE_RELLENO
    return respuesta_gemini(SEPARADOR_BLOQUES.join([texto_valido(datos), *relleno]))


def rechaza_mostrando(secreto: str) -> Comportamiento:
    """Gemini que rechaza la llamada y repite `secreto` en el cuerpo del error."""
    error = {"error": {"code": ESTADO_RECHAZO, "message": f"API key {secreto} not valid", "status": "INVALID_ARGUMENT"}}
    return lambda _datos: respuesta_json(error, estado=ESTADO_RECHAZO)


def que_se_comporte(servidor: ServidorHttp, comportamiento: Comportamiento) -> None:
    """Gemini falso: cada `generateContent` responde según los datos que recibe."""
    servidor.responder_con(lambda peticion: comportamiento(datos_de(peticion)))


def que_publique(servidor: ServidorHttp) -> None:
    """Telegram falso que acepta cada mensaje con un `message_id` nuevo."""
    ids = count(1)
    servidor.responder_con(lambda _peticion: respuesta_json({"ok": True, "result": {"message_id": next(ids)}}))


def que_falle(servidor: ServidorHttp) -> None:
    servidor.responder_con(lambda _peticion: respuesta_json(ERROR_NO_DISPONIBLE, estado=ESTADO_NO_DISPONIBLE))


def que_rechace_mostrando(servidor: ServidorHttp, secreto: str) -> None:
    """Telegram que rechaza cada mensaje y repite `secreto` en la descripción del error."""
    error = {"ok": False, "error_code": ESTADO_RECHAZO, "description": f"Bad Request: chat not found ({secreto})"}
    servidor.responder_con(lambda _peticion: respuesta_json(error, estado=ESTADO_RECHAZO))


def lo_escribio_el_llm(texto: str) -> bool:
    """El resumen empieza con el texto del LLM; en una alerta, el LLM escribe la sección de acción."""
    return texto.startswith(MARCA_LLM) or f"{TITULO_ACCION}\n{MARCA_LLM}" in texto


def textos_enviados(servidor: ServidorHttp) -> list[str]:
    """Textos de los `sendMessage` respondidos (incluye los intentos fallidos)."""
    return [p.json()[CLAVE_TEXTO] for p in servidor.peticiones if p.ruta.endswith(RUTA_ENVIO)]


def _horas_alrededor_de_ahora() -> list[datetime]:
    actual = datetime.now(ZONA_HORARIA).replace(minute=0, second=0, microsecond=0, tzinfo=None)
    return [actual + timedelta(hours=h) for h in range(-HORAS_ANTES, HORAS_DESPUES + 1)]


def _celda_open_meteo(lat: float, lon: float, mm: float) -> dict:
    horas = _horas_alrededor_de_ahora()
    return {
        "latitude": lat,
        "longitude": lon,
        "utc_offset_seconds": DESFASE_MONTERREY_S,
        "hourly_units": {"time": "iso8601", "precipitation": "mm"},
        "hourly": {
            "time": [hora.strftime(FORMATO_HORA_OPEN_METEO) for hora in horas],
            "precipitation": [mm] * len(horas),
        },
    }


def que_llueva(servidor: ServidorHttp, zonas: Iterable, mm: float) -> None:
    """Open-Meteo falso: `mm` en cada zona durante el día alrededor de ahora (pronóstico y observado)."""
    servidor.programar(respuesta_json([_celda_open_meteo(z.lat, z.lon, mm) for z in zonas]))
