"""Decorador de `FuentePronostico` que recuerda el último pronóstico válido y lo usa de respaldo."""

from dataclasses import replace
from datetime import datetime

from motor_alertas.dominio.tipos import OrigenPronostico, Pronostico, ZonaReferencia
from motor_alertas.puertos import FuentePronostico, PronosticoNoDisponible


def _cubre(pronostico: Pronostico, zonas: tuple[ZonaReferencia, ...], horas: tuple[datetime, ...]) -> bool:
    """El pronóstico trae todas las horas pedidas para todas las zonas pedidas."""
    return all(
        zona.nombre in pronostico.lluvias and all(h in pronostico.lluvias[zona.nombre] for h in horas)
        for zona in zonas
    )


class ConRespaldo:
    """Implementa `FuentePronostico`: si la fuente falla, devuelve el último pronóstico válido."""

    def __init__(self, fuente: FuentePronostico) -> None:
        self._fuente = fuente
        self._ultimo: Pronostico | None = None

    def pronosticar(
        self, zonas: tuple[ZonaReferencia, ...], horas: tuple[datetime, ...]
    ) -> Pronostico:
        try:
            pronostico = self._fuente.pronosticar(zonas, horas)
        except PronosticoNoDisponible:
            if self._ultimo is None or not _cubre(self._ultimo, zonas, horas):
                raise
            return replace(self._ultimo, origen=OrigenPronostico.RESPALDO)
        self._ultimo = pronostico
        return pronostico
