"""Formato único de cifras y etiquetas: lo comparten plantilla, cifras y datos del LLM."""

from collections.abc import Callable
from datetime import date, datetime, timedelta
from enum import StrEnum

from agente_telegram.dominio.intensidad import DECIMALES_MM, banda_de
from agente_telegram.dominio.tipos import ContextoGrupo, EventosSimilares, ImpactoDia
from motor_alertas.dominio.tipos import (
    Aviso,
    MmPorHora,
    Mxn,
    NivelRiesgo,
    Ratio,
    TipoAviso,
)

FORMATO_MXN = "{:.0f}"
FORMATO_MM = f"{{:.{DECIMALES_MM}f}}"
FORMATO_RATIO = "{:.1f}"
# Los promedios del resumen llevan dos decimales: con uno, 1.18 y 1.21 se leerían iguales.
FORMATO_RATIO_PROMEDIO = "{:.2f}"
FORMATO_HORA = "%H:%M"
FORMATO_FECHA = "%d/%m"

PREFIJO_CIUDAD = "MTY_"
GUION_BAJO = "_"
ESPACIO = " "

# Debajo de este número de horas parecidas el dato histórico es débil y se omite.
MIN_HORAS_SIMILARES = 3

ICONO_NIVEL = {
    NivelRiesgo.BAJO: "🟢",
    NivelRiesgo.MEDIO: "🟡",
    NivelRiesgo.ALTO: "🟠",
    NivelRiesgo.CRITICO: "🔴",
}
# Gravedad para ordenar las secciones: la más alta primero.
ORDEN_NIVEL = {
    NivelRiesgo.BAJO: 0,
    NivelRiesgo.MEDIO: 1,
    NivelRiesgo.ALTO: 2,
    NivelRiesgo.CRITICO: 3,
}
ETIQUETA_NIVEL = {
    NivelRiesgo.BAJO: "BAJO",
    NivelRiesgo.MEDIO: "MEDIO",
    NivelRiesgo.ALTO: "ALTO",
    NivelRiesgo.CRITICO: "CRÍTICO",
}


def nombre_visible(zona: str) -> str:
    """El nombre de la zona como lo lee una persona: sin prefijo de ciudad ni guiones bajos."""
    return zona.removeprefix(PREFIJO_CIUDAD).replace(GUION_BAJO, ESPACIO)


def mxn(valor: Mxn) -> str:
    return FORMATO_MXN.format(valor)


def mm(valor: MmPorHora) -> str:
    return FORMATO_MM.format(valor)


def ratio(valor: Ratio) -> str:
    return FORMATO_RATIO.format(valor)


def ratio_promedio(valor: Ratio) -> str:
    return FORMATO_RATIO_PROMEDIO.format(valor)


def formato_opcional[T](valor: T | None, formato: Callable[[T], str]) -> str | None:
    """El valor formateado, o None si falta (el dato real puede no existir)."""
    return None if valor is None else formato(valor)


def hora(momento: datetime) -> str:
    return momento.strftime(FORMATO_HORA)


def fecha(dia: date) -> str:
    return dia.strftime(FORMATO_FECHA)


def hora_limite(revision_en: datetime, aviso: Aviso) -> datetime:
    return revision_en + timedelta(minutes=aviso.minutos_para_actuar)


def cierra(aviso: Aviso) -> bool:
    return aviso.tipo is TipoAviso.CIERRA


class AccionAviso(StrEnum):
    """Qué debe hacer la persona con el pago; valores tal como viajan al LLM."""

    VOLVER = "volver"
    MANTENER = "mantener"
    SUBIR_TOPE = "subir_tope"
    SUBIR = "subir"

    @property
    def muestra_pago_a(self) -> bool:
        """El mensaje nombra el pago nuevo (al subir o al volver)."""
        return self is not AccionAviso.MANTENER


def accion_de(aviso: Aviso) -> AccionAviso:
    if cierra(aviso):
        return AccionAviso.VOLVER
    if not aviso.nivel.sube_pago:
        return AccionAviso.MANTENER
    if aviso.nivel is NivelRiesgo.CRITICO:
        return AccionAviso.SUBIR_TOPE
    return AccionAviso.SUBIR


def intensidad(aviso: Aviso) -> str | None:
    """Palabra de intensidad; None si no llueve."""
    banda = banda_de(aviso.mm)
    return banda.value if banda else None


def historico_de(contexto: ContextoGrupo, aviso: Aviso) -> EventosSimilares | None:
    """Eventos similares de la zona, o None si faltan o son pocos."""
    eventos = contexto.eventos.get(aviso.zona)
    if eventos is None or eventos.horas_parecidas < MIN_HORAS_SIMILARES:
        return None
    return eventos


def total_saturaron(impacto: ImpactoDia) -> int:
    return sum(1 for i in impacto.impactos if i.saturo)


def total_falsos_positivos(impacto: ImpactoDia) -> int:
    return sum(1 for i in impacto.impactos if i.falso_positivo)


def total_aciertos(impacto: ImpactoDia) -> int:
    return sum(1 for i in impacto.impactos if i.acierto)


def total_en_seguimiento(impacto: ImpactoDia) -> int:
    """Alertas MEDIO: piden vigilar, no cambiar el pago."""
    return sum(1 for i in impacto.impactos if i.alerta.nivel is NivelRiesgo.MEDIO)
