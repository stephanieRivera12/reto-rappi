"""`CanalMensajeria` de Telegram: un POST JSON a `sendMessage` en HTML, con reintentos y sin filtrar el token.

El límite de Telegram se mide sobre el texto visible (después de interpretar el HTML), así que se
parte el texto crudo y cada trozo se convierte a HTML al enviarlo.
"""

import html
from collections.abc import Iterator, Mapping
from dataclasses import dataclass

import httpx2
from pydantic import SecretStr

from agente_telegram.adaptadores.reintentos import ConReintentos, ErrorTransitorio
from agente_telegram.dominio.tabla import MARCA_MONOESPACIO
from agente_telegram.dominio.tipos import IdMensajeCanal, Segundos, TextoMensaje
from agente_telegram.puertos import PublicacionFallida

# Telegram mide el límite en unidades UTF-16: un emoji fuera del plano básico cuenta dos.
LIMITE_TELEGRAM = 4096
CODIFICACION_UTF16 = "utf-16-le"
BYTES_POR_UNIDAD_UTF16 = 2
SEPARADOR_BLOQUES = "\n\n"
RUTA_ENVIO = "{url}/bot{token}/sendMessage"
CLAVE_CHAT = "chat_id"
CLAVE_TEXTO = "text"
CLAVE_FORMATO = "parse_mode"
FORMATO_HTML = "HTML"
SALTO_DE_LINEA = "\n"
PRE_ABRE = "<pre>"
PRE_CIERRA = "</pre>"
CLAVE_OK = "ok"
CLAVE_RESULTADO = "result"
CLAVE_ID_MENSAJE = "message_id"
CLAVE_PARAMETROS = "parameters"
CLAVE_REINTENTAR_EN = "retry_after"
ESTADO_DEMASIADAS_PETICIONES = 429
ESTADOS_TRANSITORIOS = frozenset({408, ESTADO_DEMASIADAS_PETICIONES})
ESTADO_MINIMO_SERVIDOR = 500
ESTADO_MINIMO_ERROR = 400
SIN_ESPERA = 0


@dataclass(frozen=True, slots=True)
class AjustesTelegram:
    url: str
    token: SecretStr
    chat_id: int
    tiempo_espera: Segundos


class CanalTelegram:
    """Implementa `CanalMensajeria`. El token va en la ruta, así que ningún motivo nombra la URL."""

    def __init__(self, ajustes: AjustesTelegram, reintentos: ConReintentos) -> None:
        self._ajustes = ajustes
        self._reintentos = reintentos

    def publicar(self, texto: TextoMensaje) -> IdMensajeCanal:
        """Envía el texto en trozos de a lo más `LIMITE_TELEGRAM`; devuelve el id del último."""
        id_mensaje = None
        for trozo in partir(texto):
            try:
                id_mensaje = self._reintentos.ejecutar(lambda trozo=trozo: self._enviar(trozo))
            except ErrorTransitorio as error:
                raise PublicacionFallida(f"reintentos agotados: {error}") from error
        return IdMensajeCanal(str(id_mensaje))

    def _enviar(self, texto: str) -> int:
        """Una petición; traduce los errores a transitorios o definitivos con motivos sin secretos."""
        try:
            respuesta = httpx2.post(
                RUTA_ENVIO.format(url=self._ajustes.url, token=self._ajustes.token.get_secret_value()),
                json={CLAVE_CHAT: self._ajustes.chat_id, CLAVE_TEXTO: a_html(texto), CLAVE_FORMATO: FORMATO_HTML},
                timeout=self._ajustes.tiempo_espera,
            )
        except httpx2.TransportError as error:
            raise ErrorTransitorio(
                f"error de red o tiempo agotado: {type(error).__name__}"
            ) from error
        return _id_mensaje(respuesta)


def a_html(texto: str) -> str:
    """Texto escapado; lo que va entre marcas monoespaciadas, en <pre> (un bloque abierto se cierra)."""
    # Al partir por la marca, las partes de posición impar quedan entre una marca y la siguiente.
    partes = enumerate(texto.split(MARCA_MONOESPACIO))
    return "".join(_pre(p) if i % 2 else html.escape(p, quote=False) for i, p in partes)


def _pre(parte: str) -> str:
    return f"{PRE_ABRE}{html.escape(parte.strip(SALTO_DE_LINEA), quote=False)}{PRE_CIERRA}"


def partir(texto: str) -> Iterator[str]:
    """Trozos de a lo más `LIMITE_TELEGRAM` unidades UTF-16, juntando bloques enteros; un bloque largo se corta."""
    actual = ""
    for bloque in _bloques(texto):
        unido = f"{actual}{SEPARADOR_BLOQUES}{bloque}" if actual else bloque
        if unidades_utf16(unido) <= LIMITE_TELEGRAM:
            actual = unido
            continue
        yield actual
        actual = bloque
    yield actual


def unidades_utf16(texto: str) -> int:
    """Largo del texto como lo cuenta Telegram."""
    return len(texto.encode(CODIFICACION_UTF16)) // BYTES_POR_UNIDAD_UTF16


def _bloques(texto: str) -> Iterator[str]:
    for bloque in texto.split(SEPARADOR_BLOQUES):
        yield from _cortar(bloque)


def _cortar(bloque: str) -> Iterator[str]:
    """Trozos de a lo más `LIMITE_TELEGRAM` unidades, sin partir un carácter."""
    trozo, unidades = "", 0
    for caracter in bloque:
        propias = unidades_utf16(caracter)
        if unidades + propias > LIMITE_TELEGRAM:
            yield trozo
            trozo, unidades = "", 0
        trozo, unidades = trozo + caracter, unidades + propias
    yield trozo


def _id_mensaje(respuesta: httpx2.Response) -> int:
    estado = respuesta.status_code
    if estado in ESTADOS_TRANSITORIOS or estado >= ESTADO_MINIMO_SERVIDOR:
        raise ErrorTransitorio(f"error de Telegram: {estado}", _espera_pedida(respuesta))
    if estado >= ESTADO_MINIMO_ERROR:
        raise PublicacionFallida(f"Telegram rechazó el mensaje: {estado}")
    return _leer_id(respuesta)


def _espera_pedida(respuesta: httpx2.Response) -> Segundos:
    """`parameters.retry_after` del 429; sin él (u otro cuerpo) no hay espera mínima."""
    try:
        return Segundos(respuesta.json()[CLAVE_PARAMETROS][CLAVE_REINTENTAR_EN])
    except (ValueError, KeyError, TypeError):
        return Segundos(SIN_ESPERA)


def _leer_id(respuesta: httpx2.Response) -> int:
    try:
        cuerpo: Mapping = respuesta.json()
        if cuerpo[CLAVE_OK] is True:
            return cuerpo[CLAVE_RESULTADO][CLAVE_ID_MENSAJE]
    except (ValueError, KeyError, TypeError) as error:
        raise PublicacionFallida(f"respuesta inválida: {type(error).__name__}") from error
    raise PublicacionFallida("Telegram respondió ok: false")
