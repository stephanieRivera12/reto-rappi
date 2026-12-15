import json
from pathlib import Path

from langchain_core.language_models.fake_chat_models import GenericFakeChatModel
from langchain_core.messages import AIMessage, BaseMessage
import pytest
from pydantic import Field, SecretStr

from agente_telegram.adaptadores.llm_langchain import (
    AjustesLLM,
    RedactorLangChain,
    cargar_prompts,
    construir_cadenas,
    modelo_gemini,
)
from agente_telegram.dominio.tipos import (
    Correccion,
    NombreModelo,
    Redaccion,
    Segundos,
    SolicitudRedaccion,
    TipoSolicitud,
)
from agente_telegram.puertos import RedaccionFallida
from dobles_reintentos import BitacoraEspia, con_reintentos_espia
from servidor_http import RespuestaProgramada, ServidorHttp, respuesta_json, servidor_http_local

CARPETA_PROMPTS = Path(__file__).resolve().parents[2] / "prompts"
ARCHIVOS_PROMPT = ("reglas.md", "alerta.md", "resumen.md")
MODELO = NombreModelo("gemini-flash-prueba")
CLAVE = "clave-gemini-super-secreta"
TIEMPO_ESPERA = Segundos(0.3)
DEMORA_MAYOR_AL_TIEMPO_S = 0.8
RUTA_GENERATE_CONTENT = f"/v1beta/models/{MODELO}:generateContent"
RESPUESTA_GEMINI = {
    "candidates": [
        {"content": {"role": "model", "parts": [{"text": "🔴 ALTO en San Nicolás"}]}, "finishReason": "STOP"}
    ],
    "usageMetadata": {"promptTokenCount": 640, "candidatesTokenCount": 72, "totalTokenCount": 712},
}
DATOS_ALERTA = {"tipo": "alerta", "bloques": [{"zona": "San Nicolás", "pago_a": "78"}]}


class ModeloFalso(GenericFakeChatModel):
    """Responde lo guionado y guarda los mensajes que recibe en cada llamada."""

    recibidos: list[list[BaseMessage]] = Field(default_factory=list)

    def _generate(self, messages, stop=None, run_manager=None, **kwargs):
        self.recibidos.append(list(messages))
        return super()._generate(messages, stop, run_manager, **kwargs)


def _modelo_falso(*respuestas: AIMessage) -> ModeloFalso:
    return ModeloFalso(messages=iter(respuestas))


def _texto(nombre: str) -> str:
    return (CARPETA_PROMPTS / nombre).read_text(encoding="utf-8")


def test_prompts_no_tienen_llaves():
    llaves = {nombre: [c for c in _texto(nombre) if c in "{}"] for nombre in ARCHIVOS_PROMPT}

    assert llaves == {nombre: [] for nombre in ARCHIVOS_PROMPT}


def test_cadena_alerta_usa_reglas_y_alerta():
    modelo = _modelo_falso(AIMessage(content="ok"))
    cadenas = construir_cadenas(cargar_prompts(CARPETA_PROMPTS), modelo)

    cadenas[TipoSolicitud.ALERTA].invoke({"datos": '{"tipo": "alerta"}'})

    sistema, humano = modelo.recibidos[0]
    assert (sistema.type, humano.type) == ("system", "human")
    assert sistema.content == _texto("reglas.md") + "\n\n" + _texto("alerta.md")
    assert humano.content == '{"tipo": "alerta"}'


def test_cadena_resumen_usa_reglas_y_resumen():
    modelo = _modelo_falso(AIMessage(content="ok"))
    cadenas = construir_cadenas(cargar_prompts(CARPETA_PROMPTS), modelo)

    cadenas[TipoSolicitud.RESUMEN].invoke({"datos": '{"tipo": "resumen"}'})

    sistema, humano = modelo.recibidos[0]
    assert sistema.content == _texto("reglas.md") + "\n\n" + _texto("resumen.md")
    assert humano.content == '{"tipo": "resumen"}'


def _redactor_falso(modelo: ModeloFalso, reintentos: int = 0) -> RedactorLangChain:
    cadenas = construir_cadenas(cargar_prompts(CARPETA_PROMPTS), modelo)
    return RedactorLangChain(cadenas, MODELO, con_reintentos_espia(reintentos)[0])


def _solicitud(correccion: Correccion | None = None) -> SolicitudRedaccion:
    return SolicitudRedaccion(TipoSolicitud.ALERTA, DATOS_ALERTA, (), correccion)


def test_redactor_serializa_datos_y_correccion():
    modelo = _modelo_falso(AIMessage(content="ok"), AIMessage(content="ok"))
    redactor = _redactor_falso(modelo)

    redactor.redactar(_solicitud())
    redactor.redactar(_solicitud(Correccion(faltan=("pago_a: 78",), sobran=("45",))))

    humanos = [mensajes[1].content for mensajes in modelo.recibidos]
    assert humanos[0] == json.dumps({**DATOS_ALERTA, "correccion": None}, ensure_ascii=False)
    assert json.loads(humanos[1])["correccion"] == {"faltan": ["pago_a: 78"], "sobran": ["45"]}
    assert "San Nicolás" in humanos[0]


def test_redactor_lee_texto_y_tokens():
    uso = {"input_tokens": 612, "output_tokens": 70, "total_tokens": 682}
    redactor = _redactor_falso(_modelo_falso(AIMessage(content="🔴 ALTO", usage_metadata=uso)))

    redaccion = redactor.redactar(_solicitud())

    assert redaccion == Redaccion(texto="🔴 ALTO", modelo=MODELO, tokens_entrada=612, tokens_salida=70)


def _error_api(estado: int) -> RespuestaProgramada:
    return respuesta_json({"error": {"code": estado, "message": "falla", "status": "X"}}, estado)


def _redactor_gemini(
    servidor: ServidorHttp, reintentos: int = 3, url: str | None = None
) -> tuple[RedactorLangChain, BitacoraEspia]:
    ajustes = AjustesLLM(
        url=url or servidor.url, modelo=MODELO, clave=SecretStr(CLAVE), tiempo_espera=TIEMPO_ESPERA
    )
    cadenas = construir_cadenas(cargar_prompts(CARPETA_PROMPTS), modelo_gemini(ajustes))
    con_reintentos, _, bitacora = con_reintentos_espia(reintentos)
    return RedactorLangChain(cadenas, MODELO, con_reintentos), bitacora


def test_redactor_gemini_real_contra_servidor_local():
    with servidor_http_local() as servidor:
        servidor.programar(respuesta_json(RESPUESTA_GEMINI))
        redactor, _ = _redactor_gemini(servidor)

        redaccion = redactor.redactar(_solicitud())

    assert redaccion == Redaccion(
        texto="🔴 ALTO en San Nicolás", modelo=MODELO, tokens_entrada=640, tokens_salida=72
    )
    (peticion,) = servidor.peticiones
    assert (peticion.metodo, peticion.ruta) == ("POST", RUTA_GENERATE_CONTENT)
    assert peticion.cabeceras["x-goog-api-key"] == CLAVE
    assert CLAVE not in peticion.ruta + peticion.consulta
    cuerpo = peticion.json()
    assert cuerpo["contents"][0]["parts"][0]["text"] == _serializar_esperado()
    assert cuerpo["systemInstruction"]["parts"][0]["text"].startswith(_texto("reglas.md"))
    assert cuerpo["generationConfig"]["temperature"] == 0.2
    assert cuerpo["generationConfig"]["maxOutputTokens"] == 1024
    assert cuerpo["generationConfig"]["thinkingConfig"] == {"thinking_level": "MINIMAL"}


@pytest.mark.parametrize(
    ("tipo", "limite"), [(TipoSolicitud.ALERTA, 1024), (TipoSolicitud.RESUMEN, 1024)]
)
def test_redactor_gemini_pide_el_limite_de_salida_de_cada_tipo(tipo, limite):
    with servidor_http_local() as servidor:
        servidor.programar(respuesta_json(RESPUESTA_GEMINI))
        redactor, _ = _redactor_gemini(servidor)

        redactor.redactar(SolicitudRedaccion(tipo, {"tipo": tipo.value}, ()))

    (peticion,) = servidor.peticiones
    assert peticion.json()["generationConfig"]["maxOutputTokens"] == limite


def _serializar_esperado() -> str:
    return json.dumps({**DATOS_ALERTA, "correccion": None}, ensure_ascii=False)


@pytest.mark.parametrize("estado", [429, 408])
def test_redactor_429_reintenta_y_luego_acierta(estado):
    with servidor_http_local() as servidor:
        servidor.programar(_error_api(estado), respuesta_json(RESPUESTA_GEMINI))
        redactor, bitacora = _redactor_gemini(servidor)

        redaccion = redactor.redactar(_solicitud())

    assert redaccion.texto == "🔴 ALTO en San Nicolás"
    assert servidor.llamadas == 2
    assert [evento.detalle["servicio"] for evento in bitacora.eventos] == ["llm"]


def test_redactor_500_agotado_lanza_redaccion_fallida():
    with servidor_http_local() as servidor:
        servidor.programar(_error_api(500))
        redactor, bitacora = _redactor_gemini(servidor, reintentos=3)

        with pytest.raises(RedaccionFallida, match="500"):
            redactor.redactar(_solicitud())

    assert servidor.llamadas == 4  # un intento del cliente + 3 reintentos de ConReintentos
    assert len(bitacora.eventos) == 3


def test_redactor_tiempo_agotado_es_transitorio():
    with servidor_http_local() as servidor:
        servidor.programar(
            RespuestaProgramada(cuerpo=b"{}", demora_s=DEMORA_MAYOR_AL_TIEMPO_S),
            respuesta_json(RESPUESTA_GEMINI),
        )
        redactor, bitacora = _redactor_gemini(servidor, reintentos=1)

        redaccion = redactor.redactar(_solicitud())

    assert redaccion.texto == "🔴 ALTO en San Nicolás"
    assert len(bitacora.eventos) == 1


def test_redactor_error_de_red_es_transitorio_y_agotado_falla():
    with servidor_http_local() as servidor:
        url_cerrada = servidor.url
    redactor, bitacora = _redactor_gemini(servidor, reintentos=2, url=url_cerrada)

    with pytest.raises(RedaccionFallida):
        redactor.redactar(_solicitud())

    assert len(bitacora.eventos) == 2


@pytest.mark.parametrize("estado", [400, 401, 403])
def test_redactor_400_no_reintenta(estado):
    with servidor_http_local() as servidor:
        servidor.programar(_error_api(estado))
        redactor, bitacora = _redactor_gemini(servidor)

        with pytest.raises(RedaccionFallida, match=str(estado)):
            redactor.redactar(_solicitud())

    assert servidor.llamadas == 1
    assert bitacora.eventos == []


@pytest.mark.parametrize(
    "bloqueada",
    [
        {"candidates": [{"finishReason": "SAFETY"}], "usageMetadata": {"promptTokenCount": 9}},
        {"promptFeedback": {"blockReason": "SAFETY"}, "usageMetadata": {"promptTokenCount": 9}},
    ],
    ids=["respuesta", "prompt"],
)
def test_redactor_bloqueado_por_seguridad_lanza(bloqueada):
    with servidor_http_local() as servidor:
        servidor.programar(respuesta_json(bloqueada))
        redactor, _ = _redactor_gemini(servidor)

        with pytest.raises(RedaccionFallida, match="SAFETY"):
            redactor.redactar(_solicitud())

    assert servidor.llamadas == 1


def test_redactor_texto_vacio_lanza():
    vacia = {
        "candidates": [{"content": {"role": "model", "parts": [{"text": "  "}]}, "finishReason": "STOP"}]
    }
    with servidor_http_local() as servidor:
        servidor.programar(respuesta_json(vacia))
        redactor, _ = _redactor_gemini(servidor)

        with pytest.raises(RedaccionFallida):
            redactor.redactar(_solicitud())

    assert servidor.llamadas == 1


@pytest.mark.parametrize("respuesta", [{"candidates": []}, {}], ids=["candidatos_vacios", "objeto_vacio"])
def test_redactor_sin_candidatos_lanza(respuesta):
    with servidor_http_local() as servidor:
        servidor.programar(respuesta_json(respuesta))
        redactor, _ = _redactor_gemini(servidor)

        with pytest.raises(RedaccionFallida, match="sin candidatos"):
            redactor.redactar(_solicitud())

    assert servidor.llamadas == 1


def test_redactor_respuesta_no_json_lanza_redaccion_fallida():
    pagina = b"<html>proxy caido " + CLAVE.encode() + b"</html>"
    with servidor_http_local() as servidor:
        servidor.programar(RespuestaProgramada(cuerpo=pagina))
        redactor, bitacora = _redactor_gemini(servidor)

        with pytest.raises(RedaccionFallida, match="respuesta inválida") as error:
            redactor.redactar(_solicitud())

    assert servidor.llamadas == 1
    assert bitacora.eventos == []
    assert CLAVE not in str(error.value) + repr(error.value)


@pytest.mark.parametrize("estado", [429, 500, 403])
def test_redactor_error_no_contiene_la_clave(estado):
    with servidor_http_local() as servidor:
        servidor.programar(_error_api(estado))
        redactor, bitacora = _redactor_gemini(servidor, reintentos=1)

        with pytest.raises(RedaccionFallida) as error:
            redactor.redactar(_solicitud())

    textos = [str(error.value), repr(error.value), *(str(evento.detalle) for evento in bitacora.eventos)]
    assert [texto for texto in textos if CLAVE in texto or servidor.url in texto] == []


def test_ajustes_llm_no_muestran_la_clave():
    ajustes = AjustesLLM(
        url="https://gemini.test", modelo=MODELO, clave=SecretStr(CLAVE), tiempo_espera=TIEMPO_ESPERA
    )

    assert CLAVE not in repr(ajustes) + repr(modelo_gemini(ajustes))


def test_redactor_respuesta_cortada_por_tokens_lanza():
    cortada = {
        "candidates": [
            {"content": {"role": "model", "parts": [{"text": "1. Ajusta las zonas"}]}, "finishReason": "MAX_TOKENS"}
        ],
        "usageMetadata": {"promptTokenCount": 9, "candidatesTokenCount": 1024, "totalTokenCount": 1033},
    }
    with servidor_http_local() as servidor:
        servidor.programar(respuesta_json(cortada))
        redactor, _ = _redactor_gemini(servidor)

        with pytest.raises(RedaccionFallida, match="MAX_TOKENS"):
            redactor.redactar(_solicitud())

    assert servidor.llamadas == 1
