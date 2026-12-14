"""Servidor HTTP local con respuestas programables para probar adaptadores de red (LLM, Telegram).

Escucha en 127.0.0.1 en un puerto efímero y corre en un hilo. Cada petición (GET o POST) consume
la siguiente `RespuestaProgramada`; cuando se acaban, repite la última. Con `responder_con`, una
función calcula cada respuesta a partir de la petición. Guarda método, ruta, consulta, cabeceras y
cuerpo de cada petición para comprobar qué se pidió y cuántas veces.
"""

import json
import threading
from collections.abc import Callable, Iterator, Mapping, Sequence
from contextlib import contextmanager
from dataclasses import dataclass
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from urllib.parse import urlparse

DIRECCION = "127.0.0.1"
PUERTO_EFIMERO = 0
ESTADO_OK = 200
TIPO_JSON = "application/json"
CODIFICACION = "utf-8"
ESPERA_CIERRE_S = 5.0
CABECERA_LONGITUD = "Content-Length"
SIN_CUERPO = 0


@dataclass(frozen=True, slots=True)
class RespuestaProgramada:
    estado: int = ESTADO_OK
    cuerpo: bytes = b"{}"
    demora_s: float = 0.0


@dataclass(frozen=True, slots=True)
class Peticion:
    metodo: str
    ruta: str
    consulta: str
    cabeceras: Mapping[str, str]
    cuerpo: bytes

    def json(self) -> object:
        """El cuerpo decodificado como JSON."""
        return json.loads(self.cuerpo.decode(CODIFICACION))


Responder = Callable[[Peticion], RespuestaProgramada]


def respuesta_json(contenido: object, estado: int = ESTADO_OK) -> RespuestaProgramada:
    """Respuesta con `contenido` serializado como JSON."""
    return RespuestaProgramada(estado=estado, cuerpo=json.dumps(contenido).encode(CODIFICACION))


class _Manejador(BaseHTTPRequestHandler):
    def do_GET(self) -> None:
        self._responder()

    def do_POST(self) -> None:
        self._responder()

    def _responder(self) -> None:
        servidor: _ServidorProgramable = self.server  # type: ignore[assignment]
        respuesta = servidor.siguiente(self._peticion())
        if respuesta.demora_s:
            threading.Event().wait(respuesta.demora_s)
        try:
            self.send_response(respuesta.estado)
            self.send_header("Content-Type", TIPO_JSON)
            self.send_header(CABECERA_LONGITUD, str(len(respuesta.cuerpo)))
            self.end_headers()
            self.wfile.write(respuesta.cuerpo)
        except (BrokenPipeError, ConnectionResetError):
            pass  # el cliente ya se rindió (prueba de tiempo agotado)

    def _peticion(self) -> Peticion:
        url = urlparse(self.path)
        longitud = int(self.headers.get(CABECERA_LONGITUD, SIN_CUERPO))
        return Peticion(
            metodo=self.command,
            ruta=url.path,
            consulta=url.query,
            cabeceras={clave.lower(): valor for clave, valor in self.headers.items()},
            cuerpo=self.rfile.read(longitud),
        )

    def log_message(self, *_args) -> None:
        """Silencia el registro de cada petición."""


class _ServidorProgramable(ThreadingHTTPServer):
    daemon_threads = False

    def __init__(self) -> None:
        super().__init__((DIRECCION, PUERTO_EFIMERO), _Manejador)
        self._candado = threading.Lock()
        self._respuestas: list[RespuestaProgramada] = [RespuestaProgramada()]
        self._responder: Responder | None = None
        self.peticiones: list[Peticion] = []

    def siguiente(self, peticion: Peticion) -> RespuestaProgramada:
        with self._candado:
            self.peticiones.append(peticion)
            if self._responder is not None:
                return self._responder(peticion)
            if len(self._respuestas) > 1:
                return self._respuestas.pop(0)
            return self._respuestas[0]

    def programar(self, respuestas: Sequence[RespuestaProgramada]) -> None:
        with self._candado:
            self._respuestas = list(respuestas)
            self._responder = None

    def responder_con(self, responder: Responder) -> None:
        with self._candado:
            self._responder = responder

    def handle_error(self, request, client_address) -> None:
        """Ignora los errores de conexión del cliente."""


class ServidorHttp:
    """Fachada del servidor: `url` (raíz, sin barra final), `programar(...)`, `peticiones`, `llamadas`."""

    def __init__(self, servidor: _ServidorProgramable) -> None:
        self._servidor = servidor

    @property
    def url(self) -> str:
        host, puerto = self._servidor.server_address[:2]
        return f"http://{host}:{puerto}"

    @property
    def peticiones(self) -> list[Peticion]:
        return self._servidor.peticiones

    @property
    def llamadas(self) -> int:
        return len(self._servidor.peticiones)

    def programar(self, *respuestas: RespuestaProgramada) -> None:
        """Respuestas en orden; la última se repite mientras lleguen peticiones."""
        self._servidor.programar(respuestas)

    def responder_con(self, responder: Responder) -> None:
        """Cada respuesta la calcula `responder` a partir de la petición (servicio falso con lógica)."""
        self._servidor.responder_con(responder)


@contextmanager
def servidor_http_local() -> Iterator[ServidorHttp]:
    """Levanta el servidor en un hilo y lo cierra (con su hilo) al salir."""
    servidor = _ServidorProgramable()
    hilo = threading.Thread(target=servidor.serve_forever, daemon=True)
    hilo.start()
    try:
        yield ServidorHttp(servidor)
    finally:
        servidor.shutdown()
        servidor.server_close()
        hilo.join(ESPERA_CIERRE_S)
