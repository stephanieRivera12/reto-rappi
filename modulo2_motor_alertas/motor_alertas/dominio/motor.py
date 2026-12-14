"""Motor de reglas del Módulo 1: una decisión por zona y zonas secundarias."""

from dataclasses import dataclass, replace

from motor_alertas.dominio.decision import ContextoDecision, decidir_zona
from motor_alertas.dominio.proyeccion import EntradaProyeccion, hora_objetivo, proyectar
from motor_alertas.dominio.tipos import (
    Accion,
    Decision,
    EntradaMotor,
    NombreZona,
    Referencia,
    ZonaReferencia,
)


class MotorReglasModulo1:
    """Decide por zona con la referencia, la política y el pronóstico recibidos."""

    def decidir(self, entrada: EntradaMotor) -> tuple[Decision, ...]:
        objetivo = hora_objetivo(entrada.ahora)
        proyeccion_de = EntradaProyeccion(
            entrada.referencia, entrada.politica, entrada.pronostico, objetivo
        )
        decisiones = tuple(
            self._decidir_zona(zona, proyeccion_de, entrada)
            for zona in entrada.referencia.zonas
        )
        secundarias = _Secundarias(entrada.referencia, _zonas_con_alerta_resultante(decisiones))
        return tuple(secundarias.agregar_a(decision) for decision in decisiones)

    @staticmethod
    def _decidir_zona(
        zona: ZonaReferencia, proyeccion_de: EntradaProyeccion, entrada: EntradaMotor
    ) -> Decision:
        contexto = ContextoDecision(
            proyectar(zona, proyeccion_de),
            entrada.politica,
            entrada.referencia.parametros.pago_normal_mxn,
            entrada.ahora,
        )
        return decidir_zona(entrada.abiertas.get(zona.nombre), contexto)


def _zonas_con_alerta_resultante(decisiones: tuple[Decision, ...]) -> frozenset[NombreZona]:
    return frozenset(
        d.zona for d in decisiones if d.alerta is not None and d.accion is not Accion.CERRAR
    )


@dataclass(frozen=True, slots=True)
class _Secundarias:
    referencia: Referencia
    con_alerta: frozenset[NombreZona]

    def agregar_a(self, decision: Decision) -> Decision:
        """Secundarias sin alerta propia; un aviso de cierre no lleva ninguna."""
        if decision.aviso is None or decision.accion is Accion.CERRAR:
            return decision
        zona = self.referencia.zona(decision.zona)
        secundarias = tuple(s for s in zona.secundarias if s not in self.con_alerta)
        return replace(decision, aviso=replace(decision.aviso, secundarias=secundarias))
