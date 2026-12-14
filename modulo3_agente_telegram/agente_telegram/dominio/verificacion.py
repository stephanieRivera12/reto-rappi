"""Verificación antialucinación: el texto del LLM solo puede traer las cifras permitidas."""

import re
from dataclasses import replace
from functools import reduce

from agente_telegram.dominio.tipos import (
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
PATRON_DECIMALES_CERO = re.compile(r"(\d+)\.0+")
NIVEL_CRITICO_SIN_ACENTO = "CRITICO"
NIVEL_CRITICO = "CRÍTICO"
SIGNO_PESOS = "$"
# Reemplaza una cifra de palabra más larga para que no satisfaga a la que contiene ("Mitras Centro" a "Centro").
MASCARA = "\x00"


def verificar(texto: TextoMensaje, cifras: tuple[Cifra, ...]) -> ResultadoVerificacion:
    """Faltan las obligatorias ausentes; sobran los números fuera de todas las cifras."""
    normalizado = _normalizar(texto)
    numeros = _numeros_de(normalizado)
    palabras = _palabras_de(cifras)
    faltantes = tuple(
        cifra for cifra in dict.fromkeys(cifras)
        if cifra.obligatoria and not _aparece(cifra.texto, normalizado, numeros, palabras)
    )
    permitidos = {cifra.texto for cifra in cifras}
    inventadas = tuple(
        dict.fromkeys(n for n in _numeros_literales(normalizado) if not _permitido(n, permitidos))
    )
    return ResultadoVerificacion(faltantes, inventadas)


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
    sin_pesos = texto.replace(SIGNO_PESOS, "")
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


def _aparece(texto_cifra: str, normalizado: str, numeros: set[str], palabras: frozenset[str]) -> bool:
    if PATRON_NUMERO.fullmatch(texto_cifra):
        return texto_cifra in numeros
    sin_mayores = _enmascarar(normalizado, _contenedoras(texto_cifra, palabras))
    return _patron_palabra(texto_cifra).search(sin_mayores) is not None


def _contenedoras(palabra: str, palabras: frozenset[str]) -> list[str]:
    """Las otras cifras de palabra que contienen a `palabra`, de la más larga a la más corta."""
    patron = _patron_palabra(palabra)
    otras = (p for p in palabras if p != palabra and patron.search(p))
    return sorted(otras, key=len, reverse=True)


def _enmascarar(texto: str, palabras: list[str]) -> str:
    return reduce(lambda acumulado, p: _patron_palabra(p).sub(MASCARA, acumulado), palabras, texto)
