from datetime import date

from agente_telegram.dominio.formato import MIN_HORAS_SIMILARES
from agente_telegram.dominio.similares import (
    ClaveSimilar,
    FilaHistorica,
    calcular_similares,
)
from agente_telegram.dominio.tipos import BandaLluvia, EventosSimilares
from motor_alertas.dominio.tipos import MmPorHora, NombreZona, Ratio

ZONA = NombreZona("Santiago")
PICOS = {ZONA: frozenset({19, 20})}
CORTE = Ratio(1.8)
DIA = date(2026, 3, 1)


def fila(hora: int, mm: float, ordenes: int, repartidores: int, zona=ZONA) -> FilaHistorica:
    return FilaHistorica(zona, DIA, hora, MmPorHora(mm), ordenes, repartidores)


def test_calcular_similares_cuenta_y_mediana():
    filas = [
        fila(19, 1.0, 10, 10),  # 1.0 no satura
        fila(19, 2.0, 20, 10),  # 2.0 satura
        fila(20, 0.5, 18, 10),  # 1.8 satura (>= corte)
        fila(20, 2.4, 30, 10),  # 3.0 satura
    ]
    res = calcular_similares(filas, PICOS, CORTE)
    clave = ClaveSimilar(ZONA, True, BandaLluvia.LIGERA)
    assert res == {clave: EventosSimilares(4, 3, Ratio(1.9))}


def test_calcular_similares_separa_pico_y_banda():
    filas = [fila(10, 3.0, 10, 10)] * 3 + [fila(19, 8.0, 10, 10)] * 3
    res = calcular_similares(filas, PICOS, CORTE)
    assert set(res) == {
        ClaveSimilar(ZONA, False, BandaLluvia.MODERADA),
        ClaveSimilar(ZONA, True, BandaLluvia.FUERTE),
    }


def test_calcular_similares_descarta_cero_repartidores():
    filas = [fila(19, 1.0, 10, 0)] * 5 + [fila(19, 1.0, 10, 10)] * 3
    res = calcular_similares(filas, PICOS, CORTE)
    assert res[ClaveSimilar(ZONA, True, BandaLluvia.LIGERA)].horas_parecidas == 3


def test_calcular_similares_ignora_horas_sin_lluvia():
    assert calcular_similares([fila(19, 0.0, 10, 10)] * 5, PICOS, CORTE) == {}


def test_calcular_similares_omite_combinaciones_con_pocas_horas():
    filas = [fila(19, 1.0, 10, 10)] * (MIN_HORAS_SIMILARES - 1)
    assert calcular_similares(filas, PICOS, CORTE) == {}
    filas.append(fila(19, 1.0, 10, 10))
    assert len(calcular_similares(filas, PICOS, CORTE)) == 1


def test_calcular_similares_zona_sin_horas_pico_es_fuera_de_pico():
    otra = NombreZona("Otra")
    res = calcular_similares([fila(19, 1.0, 10, 10, otra)] * 3, PICOS, CORTE)
    assert set(res) == {ClaveSimilar(otra, False, BandaLluvia.LIGERA)}
