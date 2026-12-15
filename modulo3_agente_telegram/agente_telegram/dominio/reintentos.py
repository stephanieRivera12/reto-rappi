"""Espera entre reintentos al llamar al LLM."""

from agente_telegram.dominio.tipos import PoliticaReintentos, Segundos

FACTOR_BACKOFF = 2
INTENTO_MINIMO = 0
# Más allá de este exponente la espera ya es el máximo; evita potencias enormes.
EXPONENTE_TOPE = 62


def espera_backoff(intento: int, politica: PoliticaReintentos) -> Segundos:
    """Espera antes del reintento `intento` (desde 0): base * 2^intento, sin pasar del máximo."""
    if intento < INTENTO_MINIMO:
        raise ValueError(f"intento debe ser >= {INTENTO_MINIMO}: {intento}")
    exponente = min(intento, EXPONENTE_TOPE)
    return Segundos(min(politica.base * FACTOR_BACKOFF**exponente, politica.maximo))
