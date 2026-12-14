"""Pruebas de una revisión: pronóstico, decisión, guardado y auditoría."""

from datetime import datetime

import pytest
from dobles import (
    AlertasEnMemoria,
    BandejaEnMemoria,
    FuenteEnMemoria,
    Llamadas,
    MotorEspia,
    RegistroEnMemoria,
    ReferenciaEnMemoria,
    RelojFijo,
)

from motor_alertas.aplicacion.revisar_zonas import (
    EVENTO_CONFLICTO,
    EVENTO_DECISION,
    EVENTO_SIN_DATO,
    DependenciasRevision,
    RevisarZonas,
)
from motor_alertas.dominio.motor import MotorReglasModulo1
from motor_alertas.dominio.tipos import MmPorHora, Mxn, NombreZona, Percentil, Politica

SANTIAGO = NombreZona("Santiago")
AHORA = datetime(2024, 3, 4, 16, 20)
HORA_OBJETIVO = datetime(2024, 3, 4, 17)
LLUVIA_FUERTE = MmPorHora(10.0)
POLITICA = Politica(Percentil.P80, 1, Mxn(5.0), 30)
ZONAS_DEL_MODULO_1 = 14


class Escenario:
    def __init__(self, referencia, fuente=None, motor=None, falla_al_guardar=False) -> None:
        self.bandeja = BandejaEnMemoria()
        self.alertas = AlertasEnMemoria(self.bandeja, falla_al_guardar)
        self.registro = RegistroEnMemoria()
        self.fuente = fuente or FuenteEnMemoria({SANTIAGO: LLUVIA_FUERTE})
        self.caso = RevisarZonas(
            DependenciasRevision(
                referencia=ReferenciaEnMemoria(Llamadas(), referencia),
                alertas=self.alertas,
                fuente=self.fuente,
                motor=motor or MotorReglasModulo1(),
                reloj=RelojFijo(AHORA),
                registro=self.registro,
                politica=POLITICA,
            )
        )


def test_revisar_guarda_decisiones_y_avisos_juntos(referencia_real):
    escenario = Escenario(referencia_real)
    resultado = escenario.caso.ejecutar()
    assert resultado.hora_objetivo == HORA_OBJETIVO
    assert not resultado.sin_dato
    assert escenario.alertas.guardados == [AHORA]
    assert SANTIAGO in escenario.alertas.alertas
    assert len(resultado.avisos) == 1
    assert len(escenario.bandeja.pendientes()) == 1
    assert escenario.bandeja.pendientes()[0].revision_en == AHORA


def test_revisar_pide_pronostico_de_las_horas_del_horizonte(referencia_real):
    escenario = Escenario(referencia_real)
    escenario.caso.ejecutar()
    zonas, horas = escenario.fuente.llamadas[0]
    assert zonas == referencia_real.zonas
    assert horas == (HORA_OBJETIVO,)


def test_revisar_sin_dato_no_decide_ni_guarda(referencia_real):
    motor = MotorEspia()
    escenario = Escenario(referencia_real, FuenteEnMemoria(sin_dato=True), motor)
    resultado = escenario.caso.ejecutar()
    assert resultado.sin_dato
    assert resultado.decisiones == ()
    assert motor.llamadas == 0
    assert escenario.alertas.guardados == []
    assert escenario.registro.eventos() == [EVENTO_SIN_DATO]
    assert escenario.registro.entradas[0].decision is None


def test_revisar_si_guardar_falla_no_hay_pendientes(referencia_real):
    escenario = Escenario(referencia_real, falla_al_guardar=True)
    with pytest.raises(RuntimeError):
        escenario.caso.ejecutar()
    assert escenario.bandeja.pendientes() == ()
    assert escenario.registro.entradas == []


def test_revisar_registra_cada_zona(referencia_real):
    escenario = Escenario(referencia_real)
    escenario.caso.ejecutar()
    assert len(escenario.registro.entradas) == ZONAS_DEL_MODULO_1
    assert set(escenario.registro.eventos()) == {EVENTO_DECISION}
    assert [e.decision.zona for e in escenario.registro.entradas] == [
        z.nombre for z in referencia_real.zonas
    ]
    assert all(e.hora_objetivo == HORA_OBJETIVO for e in escenario.registro.entradas)


def test_misma_hora_dos_veces_un_solo_aviso(referencia_real):
    escenario = Escenario(referencia_real)
    primera = escenario.caso.ejecutar()
    segunda = escenario.caso.ejecutar()
    assert len(primera.avisos) == 1
    assert segunda.avisos == ()
    assert len(escenario.bandeja.pendientes()) == 1


class _FuenteQueCambiaLasAlertas(FuenteEnMemoria):
    """Mientras se consulta el pronóstico, otro proceso cierra la alerta de Santiago."""

    def __init__(self, alertas) -> None:
        super().__init__({SANTIAGO: LLUVIA_FUERTE})
        self._alertas = alertas

    def pronosticar(self, zonas, horas):
        self._alertas.alertas.pop(SANTIAGO, None)
        return super().pronosticar(zonas, horas)


def test_revisar_si_las_alertas_cambian_a_mitad_no_guarda_ni_avisa(referencia_real):
    escenario = Escenario(referencia_real)
    escenario.caso.ejecutar()  # abre la alerta de Santiago
    pendientes = len(escenario.bandeja.pendientes())
    fuente = _FuenteQueCambiaLasAlertas(escenario.alertas)
    caso = RevisarZonas(
        DependenciasRevision(
            referencia=ReferenciaEnMemoria(Llamadas(), referencia_real),
            alertas=escenario.alertas,
            fuente=fuente,
            motor=MotorReglasModulo1(),
            reloj=RelojFijo(AHORA),
            registro=escenario.registro,
            politica=POLITICA,
        )
    )

    resultado = caso.ejecutar()

    assert resultado.avisos == () and not resultado.sin_dato
    assert len(escenario.bandeja.pendientes()) == pendientes
    assert escenario.registro.eventos()[-1] == EVENTO_CONFLICTO
