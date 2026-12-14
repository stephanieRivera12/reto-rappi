"""Una revisión: pronóstico, decisión, guardado (outbox) y auditoría."""

from dataclasses import dataclass
from datetime import datetime

from motor_alertas.dominio.proyeccion import hora_objetivo, horas_del_horizonte
from motor_alertas.dominio.tipos import (
    Decision,
    EntradaMotor,
    EntradaRegistro,
    Politica,
    Pronostico,
    ResultadoRevision,
)
from motor_alertas.puertos import (
    FuentePronostico,
    MotorDecision,
    PronosticoNoDisponible,
    Registro,
    Reloj,
    RepositorioAlertas,
    RepositorioReferencia,
)

EVENTO_SIN_DATO = "sin_dato"
EVENTO_DECISION = "decision"


@dataclass(frozen=True, slots=True)
class DependenciasRevision:
    referencia: RepositorioReferencia
    alertas: RepositorioAlertas
    fuente: FuentePronostico
    motor: MotorDecision
    reloj: Reloj
    registro: Registro
    politica: Politica


@dataclass(frozen=True, slots=True)
class _Revision:
    """Momentos de una revisión: cuándo se hizo y para qué hora se decide."""

    en: datetime
    objetivo: datetime


class RevisarZonas:
    def __init__(self, dependencias: DependenciasRevision) -> None:
        self._d = dependencias

    def ejecutar(self) -> ResultadoRevision:
        """Pasos 1 a 5 y 7 del spec §6.7; el despacho (6) lo hace `DespacharAvisos`."""
        ahora = self._d.reloj.ahora()
        revision = _Revision(ahora, hora_objetivo(ahora))
        referencia = self._d.referencia.leer()
        abiertas = self._d.alertas.abiertas()
        horas = horas_del_horizonte(revision.objetivo, self._d.politica)
        try:
            pronostico = self._d.fuente.pronosticar(referencia.zonas, horas)
        except PronosticoNoDisponible:
            self._registrar_sin_dato(revision)
            return ResultadoRevision(revision.objetivo, (), sin_dato=True)
        decisiones = self._d.motor.decidir(
            EntradaMotor(referencia, self._d.politica, pronostico, abiertas, ahora)
        )
        self._d.alertas.guardar(ahora, decisiones)
        self._registrar_decisiones(revision, pronostico, decisiones)
        return ResultadoRevision(revision.objetivo, decisiones, sin_dato=False)

    def _registrar_sin_dato(self, revision: _Revision) -> None:
        self._d.registro.registrar(
            EntradaRegistro(revision.en, revision.objetivo, None, None, EVENTO_SIN_DATO)
        )

    def _registrar_decisiones(
        self, revision: _Revision, pronostico: Pronostico, decisiones: tuple[Decision, ...]
    ) -> None:
        for decision in decisiones:
            self._d.registro.registrar(
                EntradaRegistro(
                    revision.en, revision.objetivo, pronostico.origen, decision, EVENTO_DECISION
                )
            )
