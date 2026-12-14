from datetime import date

from agente_telegram.aplicacion.preparar_agente import PrepararAgente
from agente_telegram.dominio.similares import ClaveSimilar, FilaHistorica, calcular_similares
from agente_telegram.dominio.formato import MIN_HORAS_SIMILARES
from agente_telegram.dominio.tipos import BandaLluvia
from dobles_agente import HistoricoFijo, ReferenciaFija, SimilaresGuardados
from fabrica_avisos_agente import (
    CORTE_SATURACION,
    HORAS_PICO_SANTIAGO,
    SANTIAGO,
    referencia_agente,
)
from motor_alertas.dominio.tipos import MmPorHora

MM_MODERADA = MmPorHora(4.0)
HORA_PICO = min(HORAS_PICO_SANTIAGO)


def filas(cantidad: int, hora: int) -> tuple[FilaHistorica, ...]:
    return tuple(
        FilaHistorica(SANTIAGO, date(2026, 3, dia + 1), hora, MM_MODERADA, 200, 100)
        for dia in range(cantidad)
    )


def preparar(historico: tuple[FilaHistorica, ...]):
    similares = SimilaresGuardados()
    caso = PrepararAgente(HistoricoFijo(historico), ReferenciaFija(referencia_agente()), similares)
    return caso, similares


def test_preparar_agente_guarda_las_claves_calculadas():
    historico = filas(MIN_HORAS_SIMILARES, HORA_PICO)
    caso, similares = preparar(historico)

    guardadas = caso.ejecutar()

    esperado = calcular_similares(historico, {SANTIAGO: HORAS_PICO_SANTIAGO}, CORTE_SATURACION)
    assert guardadas == len(esperado) == 1
    assert similares.guardados == esperado
    assert ClaveSimilar(SANTIAGO, True, BandaLluvia.MODERADA) in similares.guardados


def test_preparar_agente_sin_historico_suficiente_guarda_cero_claves():
    caso, similares = preparar(filas(MIN_HORAS_SIMILARES - 1, HORA_PICO))
    assert caso.ejecutar() == 0
    assert similares.guardados == {}
