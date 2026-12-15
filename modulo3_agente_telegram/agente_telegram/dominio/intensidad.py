"""Intensidad de lluvia (clasificación de la OMM, mm/h)."""

from agente_telegram.dominio.tipos import BandaLluvia
from motor_alertas.dominio.tipos import MmPorHora

LIMITE_LIGERA_MODERADA = 2.5
LIMITE_MODERADA_FUERTE = 7.6
# Decimales con los que se imprimen los mm/h: la banda se calcula sobre ese mismo valor.
DECIMALES_MM = 1


def banda_de(mm: MmPorHora) -> BandaLluvia | None:
    """Banda de intensidad de los mm/h redondeados como se imprimen; None si no llueve."""
    redondeado = round(mm, DECIMALES_MM)
    if redondeado <= 0:
        return None
    if redondeado < LIMITE_LIGERA_MODERADA:
        return BandaLluvia.LIGERA
    if redondeado < LIMITE_MODERADA_FUERTE:
        return BandaLluvia.MODERADA
    return BandaLluvia.FUERTE
