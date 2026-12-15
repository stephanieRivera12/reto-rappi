"""`CanalMensajeria` para desarrollo: imprime el mensaje en vez de enviarlo (sin secretos)."""

from itertools import count
from typing import TextIO

from agente_telegram.dominio.tipos import IdMensajeCanal, TextoMensaje

PREFIJO_ID = "consola-"
PRIMER_ID = 1


class CanalConsola:
    def __init__(self, salida: TextIO) -> None:
        self._salida = salida
        self._ids = count(PRIMER_ID)

    def publicar(self, texto: TextoMensaje) -> IdMensajeCanal:
        print(texto, file=self._salida)
        return IdMensajeCanal(f"{PREFIJO_ID}{next(self._ids)}")
