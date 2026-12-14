"""Pruebas de `ConRespaldo` con fuentes dobles en memoria."""

from datetime import datetime, timedelta
from zoneinfo import ZoneInfo

import pytest

from motor_alertas.adaptadores.respaldo import ConRespaldo
from motor_alertas.dominio.tipos import MmPorHora, OrigenPronostico, Pronostico
from motor_alertas.puertos import PronosticoNoDisponible

MONTERREY = ZoneInfo("America/Monterrey")
HORA = datetime(2026, 12, 14, 20, tzinfo=MONTERREY)
HORAS_GUARDADAS = 4
MM = MmPorHora(1.5)


class FuenteGuionada:
    """Devuelve en orden lo programado; una excepción se lanza."""

    def __init__(self, *resultados) -> None:
        self._resultados = list(resultados)

    def pronosticar(self, zonas, horas) -> Pronostico:
        resultado = self._resultados.pop(0)
        if isinstance(resultado, Exception):
            raise resultado
        return resultado


def _pronostico(zonas, horas_guardadas: int = HORAS_GUARDADAS) -> Pronostico:
    horas = [HORA + timedelta(hours=i) for i in range(horas_guardadas)]
    return Pronostico(
        origen=OrigenPronostico.VIVO,
        lluvias={z.nombre: {h: MM for h in horas} for z in zonas},
    )


def test_respaldo_usa_el_ultimo_valido(zonas_reales):
    fuente = FuenteGuionada(_pronostico(zonas_reales), PronosticoNoDisponible("cayó"))
    con_respaldo = ConRespaldo(fuente)

    primero = con_respaldo.pronosticar(zonas_reales, (HORA,))
    segundo = con_respaldo.pronosticar(zonas_reales, (HORA + timedelta(hours=1),))

    assert primero.origen is OrigenPronostico.VIVO
    assert segundo.origen is OrigenPronostico.RESPALDO
    assert segundo.lluvias == primero.lluvias


def test_respaldo_sin_ningun_valido_relanza(zonas_reales):
    con_respaldo = ConRespaldo(FuenteGuionada(PronosticoNoDisponible("cayó")))

    with pytest.raises(PronosticoNoDisponible):
        con_respaldo.pronosticar(zonas_reales, (HORA,))


def test_respaldo_sin_cobertura_relanza(zonas_reales):
    fuente = FuenteGuionada(_pronostico(zonas_reales), PronosticoNoDisponible("cayó"))
    con_respaldo = ConRespaldo(fuente)
    con_respaldo.pronosticar(zonas_reales, (HORA,))

    with pytest.raises(PronosticoNoDisponible):
        con_respaldo.pronosticar(zonas_reales, (HORA + timedelta(hours=HORAS_GUARDADAS),))


def test_respaldo_sin_cobertura_de_una_zona_relanza(zonas_reales):
    parcial = _pronostico(zonas_reales[:-1])
    fuente = FuenteGuionada(parcial, PronosticoNoDisponible("cayó"))
    con_respaldo = ConRespaldo(fuente)
    con_respaldo.pronosticar(zonas_reales[:-1], (HORA,))

    with pytest.raises(PronosticoNoDisponible):
        con_respaldo.pronosticar(zonas_reales, (HORA,))


def test_respaldo_no_sobrescribe_el_guardado_con_otro_respaldo(zonas_reales):
    fuente = FuenteGuionada(
        _pronostico(zonas_reales),
        PronosticoNoDisponible("cayó"),
        PronosticoNoDisponible("sigue caído"),
    )
    con_respaldo = ConRespaldo(fuente)
    con_respaldo.pronosticar(zonas_reales, (HORA,))

    con_respaldo.pronosticar(zonas_reales, (HORA,))
    tercero = con_respaldo.pronosticar(zonas_reales, (HORA,))

    assert tercero.origen is OrigenPronostico.RESPALDO
