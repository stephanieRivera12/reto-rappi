"""Formato único de cifras y etiquetas: lo comparten plantilla, cifras y datos del LLM."""

from datetime import date, datetime, timedelta

from agente_telegram.dominio.intensidad import banda_de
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
FORMATO_MM = "{:.1f}"
FORMATO_RATIO = "{:.1f}"
FORMATO_HORA = "%H:%M"
FORMATO_FECHA = "%d/%m"

# Debajo de este número de horas parecidas el dato histórico es débil y se omite.
MIN_HORAS_SIMILARES = 3

ICONO_NIVEL = {
    NivelRiesgo.BAJO: "⚪",
    NivelRiesgo.MEDIO: "🟡",
    NivelRiesgo.ALTO: "🔴",
    NivelRiesgo.CRITICO: "🚨",
}
ETIQUETA_NIVEL = {
    NivelRiesgo.BAJO: "BAJO",
    NivelRiesgo.MEDIO: "MEDIO",
    NivelRiesgo.ALTO: "ALTO",
    NivelRiesgo.CRITICO: "CRÍTICO",
}


def mxn(valor: Mxn) -> str:
    return FORMATO_MXN.format(valor)


def mm(valor: MmPorHora) -> str:
    return FORMATO_MM.format(valor)


def ratio(valor: Ratio) -> str:
    return FORMATO_RATIO.format(valor)


def hora(momento: datetime) -> str:
    return momento.strftime(FORMATO_HORA)


def fecha(dia: date) -> str:
    return dia.strftime(FORMATO_FECHA)


def hora_limite(revision_en: datetime, aviso: Aviso) -> datetime:
    return revision_en + timedelta(minutes=aviso.minutos_para_actuar)


def cierra(aviso: Aviso) -> bool:
    return aviso.tipo is TipoAviso.CIERRA


def intensidad(aviso: Aviso) -> str:
    """Palabra de intensidad; vacía si no llueve."""
    banda = banda_de(aviso.mm)
    return banda.value if banda else ""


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
