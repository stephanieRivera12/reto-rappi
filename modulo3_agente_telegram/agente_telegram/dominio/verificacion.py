"""Verificación antialucinación: el texto del LLM solo puede traer las cifras permitidas."""

import re
import unicodedata
from dataclasses import dataclass, replace
from functools import reduce

from agente_telegram.dominio.formato import ETIQUETA_NIVEL
from agente_telegram.dominio.tipos import (
    BandaLluvia,
    Cifra,
    Correccion,
    ResultadoVerificacion,
    SolicitudRedaccion,
    TextoMensaje,
)

# Fecha, hora y número, en ese orden de prioridad: `12/03` y `19:30` son un solo token.
PATRON_NUMERO = re.compile(r"\d{1,2}/\d{1,2}|\d{1,2}:\d{2}|\d+(?:\.\d+)?")
PATRON_MILES = re.compile(r"(?<=\d),(?=\d{3}(?!\d))")
PATRON_ESPACIOS = re.compile(r"\s+")
# "1. Ajusta…": la numeración de una lista al inicio de línea no es una cifra.
PATRON_NUMERACION = re.compile(r"^\s*\d+\.\s", re.MULTILINE)
PATRON_DECIMALES_CERO = re.compile(r"(\d+)\.0+")
NIVEL_CRITICO_SIN_ACENTO = "CRITICO"
NIVEL_CRITICO = "CRÍTICO"
SIGNO_PESOS = "$"
# Reemplaza una cifra de palabra más larga para que no satisfaga a la que contiene ("Mitras Centro" a "Centro").
MASCARA = "\x00"
# Palabras que el LLM no puede inventar (spec §6.6 y §6.12): solo valen las que traen las cifras.
# Los niveles solo cuentan en mayúsculas, como los imprime el sistema: "bajo la lluvia" es español común.
PALABRAS_DE_NIVEL = frozenset(ETIQUETA_NIVEL.values())
PALABRAS_DE_INTENSIDAD = tuple(banda.value for banda in BandaLluvia)
PALABRA_TORMENTA = "tormenta"
INTENSIDAD_DE_TORMENTA = BandaLluvia.FUERTE.value
FORMA_SIN_ACENTOS = "NFD"


@dataclass(frozen=True, slots=True)
class _TextoPreparado:
    """El texto del LLM normalizado, sus números y las cifras de palabra de la solicitud."""

    normalizado: str
    numeros: set[str]
    palabras: frozenset[str]


def verificar(texto: TextoMensaje, cifras: tuple[Cifra, ...]) -> ResultadoVerificacion:
    """Faltan las obligatorias ausentes; sobran los números fuera de las cifras y las palabras prohibidas."""
    normalizado = _normalizar(texto)
    preparado = _TextoPreparado(normalizado, _numeros_de(normalizado), _palabras_de(cifras))
    return ResultadoVerificacion(_faltantes(preparado, cifras), _inventadas(preparado, cifras))


def _faltantes(preparado: _TextoPreparado, cifras: tuple[Cifra, ...]) -> tuple[Cifra, ...]:
    return tuple(
        cifra for cifra in dict.fromkeys(cifras)
        if cifra.obligatoria and not _aparece(cifra.texto, preparado)
    )


def _inventadas(preparado: _TextoPreparado, cifras: tuple[Cifra, ...]) -> tuple[str, ...]:
    permitidos = {cifra.texto for cifra in cifras}
    literales = _numeros_literales(preparado.normalizado)
    numeros = (n for n in literales if not _permitido(n, permitidos))
    palabras = (p for p in _prohibidas(preparado.palabras) if _nombra(preparado.normalizado, p))
    return tuple(dict.fromkeys((*numeros, *palabras)))


def solicitud_corregida(
    solicitud: SolicitudRedaccion, resultado: ResultadoVerificacion
) -> SolicitudRedaccion:
    """La misma solicitud, más lo que el LLM debe corregir."""
    correccion = Correccion(
        faltan=tuple(f"{cifra.etiqueta}: {cifra.texto}" for cifra in resultado.faltantes),
        sobran=resultado.inventadas,
    )
    return replace(solicitud, correccion=correccion)


def _normalizar(texto: str) -> str:
    sin_numeracion = PATRON_NUMERACION.sub("", texto)
    sin_pesos = sin_numeracion.replace(SIGNO_PESOS, "")
    sin_miles = PATRON_MILES.sub("", sin_pesos)
    con_acento = sin_miles.replace(NIVEL_CRITICO_SIN_ACENTO, NIVEL_CRITICO)
    return PATRON_ESPACIOS.sub(" ", con_acento).strip()


def _numeros_literales(normalizado: str) -> list[str]:
    return PATRON_NUMERO.findall(normalizado)


def _numeros_de(normalizado: str) -> set[str]:
    """Cada token y, si termina en `.0…0`, también su forma entera."""
    literales = _numeros_literales(normalizado)
    return {*literales, *(_sin_decimales_cero(n) for n in literales)}


def _sin_decimales_cero(numero: str) -> str:
    return PATRON_DECIMALES_CERO.sub(r"\1", numero) if PATRON_DECIMALES_CERO.fullmatch(numero) else numero


def _permitido(numero: str, permitidos: set[str]) -> bool:
    return numero in permitidos or _sin_decimales_cero(numero) in permitidos


def _palabras_de(cifras: tuple[Cifra, ...]) -> frozenset[str]:
    """Cifras de palabra (zonas, nivel, intensidad), no de número."""
    return frozenset(c.texto for c in cifras if not PATRON_NUMERO.fullmatch(c.texto))


def _patron_palabra(palabra: str) -> re.Pattern[str]:
    """Palabra o frase completa, con mayúsculas como las imprime el sistema."""
    return re.compile(rf"(?<!\w){re.escape(palabra)}(?!\w)")


def _aparece(texto_cifra: str, preparado: _TextoPreparado) -> bool:
    if PATRON_NUMERO.fullmatch(texto_cifra):
        return texto_cifra in preparado.numeros
    sin_mayores = _enmascarar(preparado.normalizado, _contenedoras(texto_cifra, preparado.palabras))
    return _patron_palabra(texto_cifra).search(sin_mayores) is not None


def _contenedoras(palabra: str, palabras: frozenset[str]) -> list[str]:
    """Las otras cifras de palabra que contienen a `palabra`, de la más larga a la más corta."""
    patron = _patron_palabra(palabra)
    otras = (p for p in palabras if p != palabra and patron.search(p))
    return sorted(otras, key=len, reverse=True)


def _enmascarar(texto: str, palabras: list[str]) -> str:
    return reduce(lambda acumulado, p: _patron_palabra(p).sub(MASCARA, acumulado), palabras, texto)


def _clave(texto: str) -> str:
    """Forma sin mayúsculas ni acentos, para comparar palabras como las escribiría cualquiera."""
    descompuesto = unicodedata.normalize(FORMA_SIN_ACENTOS, texto.casefold())
    return "".join(c for c in descompuesto if not unicodedata.combining(c))


def _prohibidas(palabras: frozenset[str]) -> tuple[str, ...]:
    """Niveles, intensidades y "tormenta" que ninguna cifra de la solicitud respalda."""
    permitidas = {_clave(p) for p in palabras}
    tormenta = () if INTENSIDAD_DE_TORMENTA in permitidas else (PALABRA_TORMENTA,)
    vocabulario = (*sorted(PALABRAS_DE_NIVEL), *PALABRAS_DE_INTENSIDAD, *tormenta)
    return tuple(p for p in vocabulario if _clave(p) not in permitidas)


def _nombra(normalizado: str, palabra: str) -> bool:
    """Niveles con mayúsculas exactas; intensidades y "tormenta" sin mayúsculas ni acentos."""
    if palabra in PALABRAS_DE_NIVEL:
        return _patron_palabra(palabra).search(normalizado) is not None
    return _patron_palabra(_clave(palabra)).search(_clave(normalizado)) is not None
