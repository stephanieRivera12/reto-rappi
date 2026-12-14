"""Validación de parametros_modulo2.json contra su esquema (Draft 2020-12)."""

import json
from functools import cache
from typing import Any

from jsonschema import Draft202012Validator
from jsonschema.exceptions import best_match

from contrato_modulo2 import constantes


class ParametrosInvalidos(ValueError):
    """El JSON no cumple el esquema; el mensaje lleva la ruta y el motivo."""


@cache
def _validador() -> Draft202012Validator:
    esquema = json.loads(constantes.RUTA_ESQUEMA.read_text(encoding=constantes.CODIFICACION_ESQUEMA))
    return Draft202012Validator(esquema)


def validar(datos: dict[str, Any]) -> None:
    error = best_match(_validador().iter_errors(datos))
    if error is None:
        return
    ruta = constantes.SEPARADOR_RUTA.join(str(parte) for parte in error.absolute_path)
    raise ParametrosInvalidos(
        constantes.MENSAJE_PARAMETROS_INVALIDOS.format(ruta=ruta or constantes.RUTA_RAIZ, mensaje=error.message)
    )
