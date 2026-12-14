"""`Notificador` que escribe el mensaje de alerta en el registro de la aplicación (`logging`)."""

import logging

from motor_alertas.dominio.tipos import Aviso, GrupoAvisos, NivelRiesgo, TipoAviso

SEPARADOR_BLOQUES = "\n\n"
SEPARADOR_LINEAS = "\n"
SEPARADOR_SECUNDARIAS = ", "
SIN_SECUNDARIAS = "ninguna"

PLANTILLA_ZONA = "Zona: {zona}"
PLANTILLA_LLUVIA = "Precipitación esperada: {mm:.1f} mm/hr {periodo}"
PLANTILLA_SECUNDARIAS = "Zonas secundarias a monitorear: {zonas}"
PERIODO_UNA_HORA = "en la próxima hora"
PERIODO_VARIAS_HORAS = "en las próximas {horas} horas"
VIGILAR_UNA_HORA = "la próxima hora"
VIGILAR_VARIAS_HORAS = "las próximas {horas} horas"

PLANTILLA_RIESGO = "Riesgo: {nivel} (ratio proyectado ~{ratio:.1f} basado en histórico)"
PLANTILLA_RIESGO_ESCALA = (
    "Riesgo: {nivel}, antes {anterior} (ratio proyectado ~{ratio:.1f} basado en histórico)"
)
RIESGO_CIERRA = "Riesgo: termina la alerta"
ETIQUETAS_NIVEL = {
    NivelRiesgo.BAJO: "BAJO",
    NivelRiesgo.MEDIO: "MEDIO",
    NivelRiesgo.ALTO: "ALTO",
    NivelRiesgo.CRITICO: "CRÍTICO",
}

ACCION_SUBIR = "Acción recomendada: subir earnings de {de:.0f} a {a:.0f} MXN en los próximos {minutos} min"
ACCION_SUBIR_TOPE = (
    "Acción recomendada: subir earnings de {de:.0f} a {a:.0f} MXN (tope histórico) "
    "en los próximos {minutos} min"
)
ACCION_MANTENER = "Acción recomendada: mantener earnings en {de:.0f} MXN y vigilar {periodo}"
ACCION_VOLVER = "Acción recomendada: volver earnings de {de:.0f} a {a:.0f} MXN"


def _periodo(aviso: Aviso) -> str:
    if aviso.horizonte_h == 1:
        return PERIODO_UNA_HORA
    return PERIODO_VARIAS_HORAS.format(horas=aviso.horizonte_h)


def _periodo_a_vigilar(aviso: Aviso) -> str:
    if aviso.horizonte_h == 1:
        return VIGILAR_UNA_HORA
    return VIGILAR_VARIAS_HORAS.format(horas=aviso.horizonte_h)


def _riesgo(aviso: Aviso) -> str:
    if aviso.tipo is TipoAviso.CIERRA:
        return RIESGO_CIERRA
    if aviso.tipo is TipoAviso.ESCALA:
        return PLANTILLA_RIESGO_ESCALA.format(
            nivel=ETIQUETAS_NIVEL[aviso.nivel],
            anterior=ETIQUETAS_NIVEL[aviso.nivel_anterior],
            ratio=aviso.ratio,
        )
    return PLANTILLA_RIESGO.format(nivel=ETIQUETAS_NIVEL[aviso.nivel], ratio=aviso.ratio)


def _accion(aviso: Aviso) -> str:
    if aviso.tipo is TipoAviso.CIERRA:
        return ACCION_VOLVER.format(de=aviso.pago_de, a=aviso.pago_a)
    if not aviso.nivel.sube_pago:
        return ACCION_MANTENER.format(de=aviso.pago_de, periodo=_periodo_a_vigilar(aviso))
    plantilla = ACCION_SUBIR_TOPE if aviso.nivel is NivelRiesgo.CRITICO else ACCION_SUBIR
    return plantilla.format(de=aviso.pago_de, a=aviso.pago_a, minutos=aviso.minutos_para_actuar)


def _secundarias(aviso: Aviso) -> str:
    zonas = SEPARADOR_SECUNDARIAS.join(aviso.secundarias) or SIN_SECUNDARIAS
    return PLANTILLA_SECUNDARIAS.format(zonas=zonas)


def _lineas(aviso: Aviso) -> tuple[str, ...]:
    lineas = (
        PLANTILLA_ZONA.format(zona=aviso.zona),
        PLANTILLA_LLUVIA.format(mm=aviso.mm, periodo=_periodo(aviso)),
        _riesgo(aviso),
        _accion(aviso),
    )
    if aviso.tipo is TipoAviso.CIERRA:
        return lineas
    return (*lineas, _secundarias(aviso))


class NotificadorLog:
    """Implementa `Notificador`: un grupo de avisos sale como un solo mensaje de log."""

    def __init__(self, registrador: logging.Logger) -> None:
        self._registrador = registrador

    def texto(self, grupo: GrupoAvisos) -> str:
        """Bloques por zona, separados por una línea en blanco."""
        return SEPARADOR_BLOQUES.join(
            SEPARADOR_LINEAS.join(_lineas(pendiente.aviso)) for pendiente in grupo.avisos
        )

    def enviar(self, grupo: GrupoAvisos) -> None:
        self._registrador.info(self.texto(grupo))
