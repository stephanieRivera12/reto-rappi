"""Adaptador que lee y valida el JSON del Módulo 1 y lo entrega como `DatosModulo1`."""

import json
import unicodedata
from collections import Counter
from pathlib import Path

from jsonschema import Draft202012Validator
from jsonschema.exceptions import best_match

from motor_alertas.dominio.tipos import (
    DatosModulo1,
    FuncionZona,
    Mxn,
    NombreZona,
    ParametrosModulo1,
    Ratio,
)
from motor_alertas.puertos import ReferenciaInvalida

CODIFICACION = "utf-8"
FORMA_NORMAL = "NFC"
PREFIJO_VERSION_ESQUEMA = "2."
HORAS_DEL_DIA = 24

CLAVE_VERSION = "version_esquema"
CLAVE_CATEGORIAS = "categorias_ratio"
CLAVE_CATEGORIA = "categoria"
CLAVE_DESDE = "desde"
CLAVE_VARIACION = "variacion_proyeccion_pct"
CLAVE_NIVELES_PAGO = "niveles_pago"
CLAVE_NIVEL = "nivel"
CLAVE_TIPICO = "tipico_mxn"
CLAVE_HASTA = "hasta_mxn"
CLAVE_EFECTO = "efecto_pago_repartidores_pct"
CLAVE_AGRUPADO = "agrupado"
CLAVE_VALOR = "valor"
CLAVE_ZONAS = "zonas"
CLAVE_FUNCION = "funcion_ratio"
CLAVE_BASE = "base_por_hora"
CLAVE_HORAS_PICO = "horas_pico"
CLAVE_PENDIENTE_PICO = "pendiente_pico_por_mm_h"
CLAVE_PENDIENTE_FUERA = "pendiente_fuera_pico_por_mm_h"
CLAVE_SECUNDARIAS = "zonas_secundarias"

CATEGORIA_SATURACION = "saturacion"
NIVEL_NORMAL = "normal"
NIVEL_RECARGO = "recargo"
NIVEL_ALTO = "alto"
PERCENTIL_80 = "p80"
PERCENTIL_90 = "p90"


def _nfc(texto: str) -> str:
    return unicodedata.normalize(FORMA_NORMAL, texto)


def _verificar_sin_duplicados(nombres: list[str]) -> None:
    """Dos claves que difieren solo en la forma Unicode serían la misma zona."""
    repetidas = [n for n, veces in Counter(_nfc(n) for n in nombres).items() if veces > 1]
    if repetidas:
        raise ReferenciaInvalida(
            f"zonas duplicadas en el JSON del Módulo 1: {', '.join(sorted(repetidas))}"
        )


def _cargar(ruta: Path) -> dict:
    try:
        return json.loads(ruta.read_text(encoding=CODIFICACION))
    except (OSError, ValueError) as error:
        raise ReferenciaInvalida(f"no se pudo leer {ruta}: {error}") from error


def _verificar_version(datos: dict) -> None:
    version = datos.get(CLAVE_VERSION)
    if isinstance(version, str) and not version.startswith(PREFIJO_VERSION_ESQUEMA):
        raise ReferenciaInvalida(
            f"{CLAVE_VERSION} {version} no soportada: se espera {PREFIJO_VERSION_ESQUEMA}x"
        )


def _validar(datos: dict, esquema: dict) -> None:
    _verificar_version(datos)
    error = best_match(Draft202012Validator(esquema).iter_errors(datos))
    if error is not None:
        ruta = "/".join(str(parte) for parte in error.absolute_path)
        raise ReferenciaInvalida(f"el JSON del Módulo 1 no cumple el esquema ({ruta}): {error.message}")


def _buscar(items: list[dict], clave: str, valor: str) -> dict:
    """Elemento cuyo `clave` es `valor`; si falta, falla con un error nombrado."""
    encontrado = next((item for item in items if item[clave] == valor), None)
    if encontrado is None:
        raise ReferenciaInvalida(f"el JSON del Módulo 1 no trae {clave} = {valor}")
    return encontrado


def _nivel_de_pago(datos: dict, nivel: str) -> dict:
    return _buscar(datos[CLAVE_NIVELES_PAGO], CLAVE_NIVEL, nivel)


def _corte_saturacion(datos: dict) -> Ratio:
    saturacion = _buscar(datos[CLAVE_CATEGORIAS], CLAVE_CATEGORIA, CATEGORIA_SATURACION)
    return Ratio(saturacion[CLAVE_DESDE])


def _parametros(datos: dict) -> ParametrosModulo1:
    variacion = datos[CLAVE_VARIACION]
    efecto = datos[CLAVE_EFECTO][CLAVE_AGRUPADO]
    return ParametrosModulo1(
        version_esquema=datos[CLAVE_VERSION],
        corte_saturacion=_corte_saturacion(datos),
        variacion_p80_pct=variacion[PERCENTIL_80][CLAVE_VALOR],
        variacion_p90_pct=variacion[PERCENTIL_90][CLAVE_VALOR],
        pago_normal_mxn=Mxn(_nivel_de_pago(datos, NIVEL_NORMAL)[CLAVE_TIPICO]),
        pago_recargo_mxn=Mxn(_nivel_de_pago(datos, NIVEL_RECARGO)[CLAVE_TIPICO]),
        repartidores_recargo_pct=efecto[NIVEL_RECARGO][CLAVE_VALOR],
        pago_alto_mxn=Mxn(_nivel_de_pago(datos, NIVEL_ALTO)[CLAVE_TIPICO]),
        repartidores_alto_pct=efecto[NIVEL_ALTO][CLAVE_VALOR],
        pago_tope_mxn=Mxn(_nivel_de_pago(datos, NIVEL_ALTO)[CLAVE_HASTA]),
    )


def _funcion(nombre: str, zona: dict) -> FuncionZona:
    funcion = zona[CLAVE_FUNCION]
    if funcion is None:
        raise ReferenciaInvalida(f"la zona {nombre} no trae {CLAVE_FUNCION}")
    base = funcion[CLAVE_BASE]
    return FuncionZona(
        base_por_hora=tuple(Ratio(base[str(hora)]) for hora in range(HORAS_DEL_DIA)),
        horas_pico=frozenset(funcion[CLAVE_HORAS_PICO]),
        pendiente_pico=funcion[CLAVE_PENDIENTE_PICO][CLAVE_VALOR],
        pendiente_fuera_pico=funcion[CLAVE_PENDIENTE_FUERA][CLAVE_VALOR],
        secundarias=tuple(NombreZona(_nfc(s)) for s in zona[CLAVE_SECUNDARIAS]),
    )


class JsonModulo1:
    """Implementa `FuenteParametrosModulo1` sobre el archivo del Módulo 1."""

    def __init__(self, ruta_json: Path, ruta_esquema: Path) -> None:
        self._ruta_json = ruta_json
        self._ruta_esquema = ruta_esquema

    def leer(self) -> DatosModulo1:
        datos = _cargar(self._ruta_json)
        _validar(datos, _cargar(self._ruta_esquema))
        _verificar_sin_duplicados(list(datos[CLAVE_ZONAS]))
        return DatosModulo1(
            parametros=_parametros(datos),
            funciones={
                NombreZona(_nfc(nombre)): _funcion(nombre, zona)
                for nombre, zona in datos[CLAVE_ZONAS].items()
            },
        )
