"""Escritura segura de parametros_modulo2.json: solo si valida, solo dentro de salidas/, atómica."""

import json
import os
import tempfile
from pathlib import Path
from typing import Protocol

from contrato_modulo2 import constantes
from contrato_modulo2.construccion import a_diccionario
from contrato_modulo2.tipos import ParametrosModulo2
from contrato_modulo2.validacion import validar


class EscritorParametros(Protocol):
    def escribir(self, parametros: ParametrosModulo2) -> Path: ...


class RutaNoPermitida(ValueError):
    """El directorio de salida queda fuera de salidas/."""


class EscritorJson:
    def __init__(self, directorio: Path = constantes.DIRECTORIO_SALIDA) -> None:
        self._directorio = _resolver_dentro_de_salidas(directorio)

    def escribir(self, parametros: ParametrosModulo2) -> Path:
        datos = a_diccionario(parametros)
        validar(datos)
        texto = json.dumps(
            datos, allow_nan=False, ensure_ascii=False, indent=constantes.INDENTACION_JSON
        )
        return self._reemplazar_atomicamente(texto)

    def _reemplazar_atomicamente(self, texto: str) -> Path:
        destino = self._directorio / constantes.NOMBRE_ARCHIVO
        temporales: list[Path] = []
        try:
            temporal = self._escribir_temporal(texto, temporales)
            os.replace(temporal, destino)
        except BaseException:
            for temporal in temporales:
                temporal.unlink(missing_ok=True)
            raise
        return destino

    def _escribir_temporal(self, texto: str, creados: list[Path]) -> Path:
        with tempfile.NamedTemporaryFile(
            "w",
            encoding=constantes.CODIFICACION_SALIDA,
            dir=self._directorio,
            prefix=constantes.PREFIJO_TEMPORAL,
            suffix=constantes.SUFIJO_TEMPORAL,
            delete=False,
        ) as archivo:
            creados.append(Path(archivo.name))
            archivo.write(texto)
        return creados[-1]


def _resolver_dentro_de_salidas(directorio: Path) -> Path:
    resuelto = directorio.resolve()
    permitido = constantes.DIRECTORIO_SALIDA.resolve()
    if not resuelto.is_relative_to(permitido):
        raise RutaNoPermitida(
            constantes.MENSAJE_RUTA_NO_PERMITIDA.format(ruta=resuelto, permitido=permitido)
        )
    return resuelto
