"""Verificación antialucinación: el texto del LLM solo puede traer las cifras permitidas."""

import re
from dataclasses import replace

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


def verificar(texto: TextoMensaje, cifras: tuple[Cifra, ...]) -> ResultadoVerificacion:
    """Faltan las obligatorias ausentes; sobran los números fuera de todas las cifras."""
    normalizado = _normalizar(texto)
    numeros = _numeros_de(normalizado)
    faltantes = tuple(
        cifra for cifra in dict.fromkeys(cifras)
        if cifra.obligatoria and not _aparece(cifra.texto, normalizado, numeros)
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


def _aparece(texto_cifra: str, normalizado: str, numeros: set[str]) -> bool:
    if PATRON_NUMERO.fullmatch(texto_cifra):
        return texto_cifra in numeros
    # Palabras (zonas, nivel, intensidad): palabra o frase completa, con mayúsculas como las imprime el sistema.
    return re.search(rf"(?<!\w){re.escape(texto_cifra)}(?!\w)", normalizado) is not None
