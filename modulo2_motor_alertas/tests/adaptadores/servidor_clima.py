"""Servidor HTTP local con respuestas programables para probar adaptadores de pronóstico.

Escucha en 127.0.0.1 en un puerto efímero y corre en un hilo. Cada petición consume la
siguiente `RespuestaProgramada`; cuando se acaban, repite la última. Guarda las peticiones
recibidas para comprobar qué se pidió y cuántas veces.
"""

import json
import threading
from collections.abc import Iterator, Mapping, Sequence
from contextlib import contextmanager
from dataclasses import dataclass
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from urllib.parse import parse_qs, urlparse

DIRECCION = "127.0.0.1"
PUERTO_EFIMERO = 0
ESTADO_OK = 200
TIPO_JSON = "application/json"
CODIFICACION = "utf-8"
ESPERA_CIERRE_S = 5.0
RUTA_PRONOSTICO = "/v1/forecast"
FORMATO_ETIQUETA = "%Y-%m-%dT%H:%M"
DESFASE_MONTERREY_S = -21600
UNIDAD_MM = "mm"


@dataclass(frozen=True, slots=True)
class RespuestaProgramada:
    estado: int = ESTADO_OK
    cuerpo: bytes = b"[]"
    demora_s: float = 0.0


@dataclass(frozen=True, slots=True)
class Peticion:
    ruta: str
    parametros: Mapping[str, str]


def respuesta_json(contenido: object, estado: int = ESTADO_OK) -> RespuestaProgramada:
    """Respuesta con `contenido` serializado como JSON."""
    return RespuestaProgramada(estado=estado, cuerpo=json.dumps(contenido).encode(CODIFICACION))


def celda_open_meteo(
    lat: float,
    lon: float,
    horarios: Mapping[object, float | None],
    desfase_s: int = DESFASE_MONTERREY_S,
    unidad: str = UNIDAD_MM,
) -> dict:
    """Un elemento de la lista de Open-Meteo; `horarios` va de datetime (ingenuo o no) a mm."""
    return {
        "latitude": lat,
        "longitude": lon,
        "utc_offset_seconds": desfase_s,
        "hourly_units": {"time": "iso8601", "precipitation": unidad},
        "hourly": {
            "time": [hora.strftime(FORMATO_ETIQUETA) for hora in horarios],
            "precipitation": list(horarios.values()),
        },
    }


class _Manejador(BaseHTTPRequestHandler):
    def do_GET(self) -> None:
        servidor: _ServidorProgramable = self.server  # type: ignore[assignment]
        url = urlparse(self.path)
        respuesta = servidor.siguiente(
            Peticion(ruta=url.path, parametros={k: v[0] for k, v in parse_qs(url.query).items()})
        )
        if respuesta.demora_s:
            threading.Event().wait(respuesta.demora_s)
        try:
            self.send_response(respuesta.estado)
            self.send_header("Content-Type", TIPO_JSON)
            self.send_header("Content-Length", str(len(respuesta.cuerpo)))
            self.end_headers()
            self.wfile.write(respuesta.cuerpo)
        except (BrokenPipeError, ConnectionResetError):
            pass  # el cliente ya se rindió (prueba de timeout)

    def log_message(self, *_args) -> None:
        """Silencia el registro de cada petición."""


class _ServidorProgramable(ThreadingHTTPServer):
    daemon_threads = False

    def __init__(self) -> None:
        super().__init__((DIRECCION, PUERTO_EFIMERO), _Manejador)
        self._candado = threading.Lock()
        self._respuestas: list[RespuestaProgramada] = [RespuestaProgramada()]
        self.peticiones: list[Peticion] = []

    def siguiente(self, peticion: Peticion) -> RespuestaProgramada:
        with self._candado:
            self.peticiones.append(peticion)
            if len(self._respuestas) > 1:
                return self._respuestas.pop(0)
            return self._respuestas[0]

    def programar(self, respuestas: Sequence[RespuestaProgramada]) -> None:
        with self._candado:
            self._respuestas = list(respuestas)

    def handle_error(self, request, client_address) -> None:
        """Ignora los errores de conexión del cliente."""


class ServidorClima:
    """Fachada del servidor: `url`, `programar(...)`, `peticiones` y `llamadas`."""

    def __init__(self, servidor: _ServidorProgramable) -> None:
        self._servidor = servidor

    @property
    def url(self) -> str:
        host, puerto = self._servidor.server_address[:2]
        return f"http://{host}:{puerto}{RUTA_PRONOSTICO}"

    @property
    def peticiones(self) -> list[Peticion]:
        return self._servidor.peticiones

    @property
    def llamadas(self) -> int:
        return len(self._servidor.peticiones)

    def programar(self, *respuestas: RespuestaProgramada) -> None:
        """Respuestas en orden; la última se repite mientras lleguen peticiones."""
        self._servidor.programar(respuestas)


@contextmanager
def servidor_clima_local() -> Iterator[ServidorClima]:
    """Levanta el servidor en un hilo y lo cierra (con su hilo) al salir."""
    servidor = _ServidorProgramable()
    hilo = threading.Thread(target=servidor.serve_forever, daemon=True)
    hilo.start()
    try:
        yield ServidorClima(servidor)
    finally:
        servidor.shutdown()
        servidor.server_close()
        hilo.join(ESPERA_CIERRE_S)
