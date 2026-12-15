"""`PrepararAgente`: precálculo de `eventos_similares` en el paso 0 (spec §6.5)."""

from collections.abc import Mapping

from agente_telegram.dominio.similares import calcular_similares
from agente_telegram.puertos import FuenteHistorico, RepositorioSimilares
from motor_alertas.dominio.tipos import NombreZona, Referencia
from motor_alertas.puertos import RepositorioReferencia


class PrepararAgente:
    def __init__(
        self,
        historico: FuenteHistorico,
        referencia: RepositorioReferencia,
        similares: RepositorioSimilares,
    ) -> None:
        self._historico = historico
        self._referencia = referencia
        self._similares = similares

    def ejecutar(self) -> int:
        """Guarda las claves calculadas y devuelve cuántas son."""
        referencia = self._referencia.leer()
        calculados = calcular_similares(
            self._historico.filas(), horas_pico_por_zona(referencia), referencia.parametros.corte_saturacion
        )
        self._similares.reemplazar(calculados)
        return len(calculados)


def horas_pico_por_zona(referencia: Referencia) -> Mapping[NombreZona, frozenset[int]]:
    return {zona.nombre: zona.horas_pico for zona in referencia.zonas}
