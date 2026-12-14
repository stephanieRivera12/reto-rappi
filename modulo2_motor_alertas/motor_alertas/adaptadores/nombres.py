"""Normalización de nombres de zona: JSON, Excel y RAW_DATA deben casar byte a byte."""

import unicodedata

FORMA_NORMAL = "NFC"


def a_nfc(texto: str) -> str:
    """Forma canónica NFC: `San Nicolás` en NFC y NFD es la misma zona."""
    return unicodedata.normalize(FORMA_NORMAL, texto)
