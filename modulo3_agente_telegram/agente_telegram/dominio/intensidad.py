"""Intensidad de lluvia (clasificación de la OMM, mm/h)."""

from agente_telegram.dominio.tipos import BandaLluvia
from motor_alertas.dominio.tipos import MmPorHora

LIMITE_LIGERA_MODERADA = 2.5
LIMITE_MODERADA_FUERTE = 7.6


def banda_de(mm: MmPorHora) -> BandaLluvia | None:
    """Banda de intensidad; None si no llueve."""
    if mm <= 0:
        return None
    if mm < LIMITE_LIGERA_MODERADA:
        return BandaLluvia.LIGERA
    if mm < LIMITE_MODERADA_FUERTE:
        return BandaLluvia.MODERADA
    return BandaLluvia.FUERTE
