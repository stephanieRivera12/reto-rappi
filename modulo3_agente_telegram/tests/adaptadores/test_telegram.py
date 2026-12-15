import pytest
from pydantic import SecretStr

from agente_telegram.adaptadores.reintentos import ServicioRemoto
from agente_telegram.adaptadores.telegram import LIMITE_TELEGRAM, AjustesTelegram, CanalTelegram
from agente_telegram.dominio.tipos import Segundos, TextoMensaje
from agente_telegram.puertos import PublicacionFallida
from dobles_reintentos import BitacoraEspia, PausaEspia, con_reintentos_espia
from servidor_http import RespuestaProgramada, ServidorHttp, respuesta_json, servidor_http_local

TOKEN = "123456:token-super-secreto"
CHAT_ID = -1001234567890
TIEMPO_ESPERA = Segundos(1.0)
RUTA_ENVIO = f"/bot{TOKEN}/sendMessage"
TEXTO = TextoMensaje("🔴 ALTO · Santiago · lluvia moderada")
BLOQUES_LARGOS = 14
LARGO_BLOQUE = 700
ESPERA_PEDIDA_S = 9
BASE_S = 1.0


def _ok(message_id: int):
    return respuesta_json({"ok": True, "result": {"message_id": message_id}})


def _canal(
    servidor: ServidorHttp, reintentos: int = 0, url: str | None = None
) -> tuple[CanalTelegram, PausaEspia, BitacoraEspia]:
    ajustes = AjustesTelegram(
        url=url or servidor.url,
        token=SecretStr(TOKEN),
        chat_id=CHAT_ID,
        tiempo_espera=TIEMPO_ESPERA,
    )
    con_reintentos, pausa, bitacora = con_reintentos_espia(reintentos, ServicioRemoto.TELEGRAM)
    return CanalTelegram(ajustes, con_reintentos), pausa, bitacora


def test_telegram_envia_html():
    with servidor_http_local() as servidor:
        servidor.programar(_ok(7))
        canal, _, _ = _canal(servidor)

        canal.publicar(TEXTO)

    peticion = servidor.peticiones[0]
    assert (peticion.metodo, peticion.ruta) == ("POST", RUTA_ENVIO)
    assert peticion.json() == {"chat_id": CHAT_ID, "text": TEXTO, "parse_mode": "HTML"}


def test_telegram_muestra_la_tabla_en_pre():
    texto = "🟠 ALTO — 1 zona\n```\nZona    Earnings\nCentro  64 → 72\n```\n⏰ Ajusta antes de las 19:30"

    assert _enviados(texto) == [
        "🟠 ALTO — 1 zona\n<pre>Zona    Earnings\nCentro  64 → 72</pre>\n⏰ Ajusta antes de las 19:30"
    ]


def test_telegram_escapa_el_html_del_texto():
    assert _enviados("Vigila <b>Centro</b> & <a href='x'>") == [
        "Vigila &lt;b&gt;Centro&lt;/b&gt; &amp; &lt;a href='x'&gt;"
    ]


def test_telegram_cierra_un_pre_que_quedo_abierto_al_partir():
    texto = "```\n" + "fila\n" * (LIMITE_TELEGRAM // 4) + "```"

    enviados = _enviados(texto)

    assert len(enviados) > 1
    assert all(t.count("<pre>") == t.count("</pre>") for t in enviados)


def test_telegram_devuelve_message_id():
    with servidor_http_local() as servidor:
        servidor.programar(_ok(42))
        canal, _, _ = _canal(servidor)

        assert canal.publicar(TEXTO) == "42"


def test_telegram_429_espera_retry_after():
    with servidor_http_local() as servidor:
        servidor.programar(
            respuesta_json(
                {"ok": False, "error_code": 429, "parameters": {"retry_after": ESPERA_PEDIDA_S}},
                estado=429,
            ),
            _ok(1),
        )
        canal, pausa, bitacora = _canal(servidor, reintentos=2)

        canal.publicar(TEXTO)

    assert pausa.segundos == [ESPERA_PEDIDA_S]
    assert [evento.detalle["servicio"] for evento in bitacora.eventos] == ["telegram"]


def test_telegram_503_reintenta_con_backoff():
    with servidor_http_local() as servidor:
        servidor.programar(
            RespuestaProgramada(estado=503), RespuestaProgramada(estado=503), _ok(1)
        )
        canal, pausa, _ = _canal(servidor, reintentos=3)

        canal.publicar(TEXTO)

    assert servidor.llamadas == 3
    assert pausa.segundos == [BASE_S, 2 * BASE_S]


@pytest.mark.parametrize("estado", [400, 401, 403])
def test_telegram_400_chat_not_found_no_reintenta_y_no_filtra_token(estado):
    with servidor_http_local() as servidor:
        servidor.programar(
            respuesta_json(
                {"ok": False, "error_code": estado, "description": "Bad Request: chat not found"},
                estado=estado,
            )
        )
        canal, _, bitacora = _canal(servidor, reintentos=3)

        with pytest.raises(PublicacionFallida) as error:
            canal.publicar(TEXTO)

    assert servidor.llamadas == 1
    assert str(estado) in str(error.value)
    assert TOKEN not in str(error.value)
    assert servidor.url not in str(error.value)
    assert bitacora.eventos == []


def test_telegram_ok_false_con_200_lanza_publicacion_fallida():
    with servidor_http_local() as servidor:
        servidor.programar(respuesta_json({"ok": False}))
        canal, _, _ = _canal(servidor)

        with pytest.raises(PublicacionFallida):
            canal.publicar(TEXTO)


def test_telegram_respuesta_no_json_lanza_publicacion_fallida():
    with servidor_http_local() as servidor:
        servidor.programar(RespuestaProgramada(cuerpo=b"<html>proxy</html>"))
        canal, _, _ = _canal(servidor)

        with pytest.raises(PublicacionFallida) as error:
            canal.publicar(TEXTO)

    assert TOKEN not in str(error.value)


def test_telegram_texto_largo_se_parte_por_bloques():
    bloques = [f"zona {n} " + "x" * LARGO_BLOQUE for n in range(BLOQUES_LARGOS)]
    with servidor_http_local() as servidor:
        servidor.programar(_ok(1), _ok(2), _ok(3), _ok(4), _ok(5))
        canal, _, _ = _canal(servidor)

        id_ultimo = canal.publicar(TextoMensaje("\n\n".join(bloques)))

    enviados = [peticion.json()["text"] for peticion in servidor.peticiones]
    assert len(enviados) > 1
    assert all(len(texto) <= LIMITE_TELEGRAM for texto in enviados)
    assert "\n\n".join(enviados).split("\n\n") == bloques
    assert id_ultimo == str(len(enviados))


def test_telegram_bloque_mas_largo_que_el_limite_se_corta():
    texto = "y" * (LIMITE_TELEGRAM + 10)
    with servidor_http_local() as servidor:
        servidor.programar(_ok(1), _ok(2))
        canal, _, _ = _canal(servidor)

        canal.publicar(TextoMensaje(texto))

    enviados = [peticion.json()["text"] for peticion in servidor.peticiones]
    assert [len(t) for t in enviados] == [LIMITE_TELEGRAM, 10]
    assert "".join(enviados) == texto


EMOJI = "🚨"  # fuera del plano básico: dos unidades UTF-16, como las cuenta Telegram


def _unidades_utf16(texto: str) -> int:
    return len(texto.encode("utf-16-le")) // 2


def _enviados(*textos: str) -> list[str]:
    with servidor_http_local() as servidor:
        servidor.programar(*(_ok(n) for n in range(1, 6)))
        canal, _, _ = _canal(servidor)
        for texto in textos:
            canal.publicar(TextoMensaje(texto))
    return [peticion.json()["text"] for peticion in servidor.peticiones]


def test_telegram_mide_el_limite_en_unidades_utf16():
    bloques = [EMOJI * 1500, EMOJI * 1000]  # 2,502 caracteres pero 5,002 unidades

    enviados = _enviados("\n\n".join(bloques))

    assert enviados == bloques


def test_telegram_corta_un_bloque_de_emojis_sin_partir_ninguno():
    texto = EMOJI * (LIMITE_TELEGRAM // 2 + 52)

    enviados = _enviados(texto)

    assert [_unidades_utf16(t) for t in enviados] == [LIMITE_TELEGRAM, 104]
    assert "".join(enviados) == texto


def test_telegram_error_de_red_agotado_lanza_publicacion_fallida():
    with servidor_http_local() as servidor:
        url_cerrada = servidor.url
    canal, _, bitacora = _canal(servidor, reintentos=2, url=url_cerrada)

    with pytest.raises(PublicacionFallida) as error:
        canal.publicar(TEXTO)

    assert len(bitacora.eventos) == 2
    assert TOKEN not in str(error.value) + "".join(str(e.detalle) for e in bitacora.eventos)
    assert url_cerrada not in str(error.value)
