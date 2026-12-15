"""JSON que recibe el LLM (spec §6.12): números como texto ya formateado."""

from collections.abc import Mapping

from agente_telegram.dominio.agregado_dia import agregado_del_dia

from agente_telegram.dominio.formato import (
    ETIQUETA_NIVEL,
    accion_de,
    cierra,
    fecha,
    formato_opcional,
    hora,
    hora_limite,
    historico_de,
    intensidad,
    mm,
    mxn,
    nombre_visible,
    ratio,
    ratio_promedio,
    total_aciertos,
    total_en_seguimiento,
    total_falsos_positivos,
    total_saturaron,
)
from agente_telegram.dominio.tipos import ContextoGrupo, Desviacion, HoraDelDia, ImpactoDia
from motor_alertas.dominio.tipos import Aviso, GrupoAvisos, Modo, NivelRiesgo

Datos = Mapping[str, object]


def datos_alerta(grupo: GrupoAvisos, contexto: ContextoGrupo) -> Datos:
    return {
        "tipo": "alerta",
        "bloques": [_bloque(grupo, p.aviso, contexto) for p in grupo.avisos],
    }


def _bloque_cierra(aviso: Aviso) -> Datos:
    return {
        "zona": nombre_visible(aviso.zona),
        "aviso": aviso.tipo.value,
        "nivel": ETIQUETA_NIVEL[aviso.nivel],
        "accion": accion_de(aviso).value,
        "pago_de": mxn(aviso.pago_de),
        "pago_a": mxn(aviso.pago_a),
    }


def _bloque(grupo: GrupoAvisos, aviso: Aviso, contexto: ContextoGrupo) -> Datos:
    if cierra(aviso):
        return _bloque_cierra(aviso)
    return {
        **_campos_comunes(aviso),
        "hora_limite": hora(hora_limite(grupo.revision_en, aviso)),
        "intensidad_lluvia": intensidad(aviso),
        "lluvia_mm_h": mm(aviso.mm),
        "horizonte_h": str(aviso.horizonte_h),
        "ratio": ratio(aviso.ratio),
        "historico": _historico(contexto, aviso),
        "secundarias": [nombre_visible(zona) for zona in aviso.secundarias],
    }


def _campos_comunes(aviso: Aviso) -> Datos:
    return {
        "zona": nombre_visible(aviso.zona),
        "aviso": aviso.tipo.value,
        "nivel": ETIQUETA_NIVEL[aviso.nivel],
        "nivel_anterior": _etiqueta_o_none(aviso.nivel_anterior),
        "accion": accion_de(aviso).value,
        "pago_de": mxn(aviso.pago_de),
        "pago_a": None if aviso.pago_a is None else mxn(aviso.pago_a),
    }


def _etiqueta_o_none(nivel: NivelRiesgo | None) -> str | None:
    return None if nivel is None else ETIQUETA_NIVEL[nivel]


def _historico(contexto: ContextoGrupo, aviso: Aviso) -> Datos | None:
    eventos = historico_de(contexto, aviso)
    if eventos is None:
        return None
    return {
        "horas_parecidas": str(eventos.horas_parecidas),
        "horas_saturadas": str(eventos.horas_saturadas),
    }


def datos_resumen(impacto: ImpactoDia, modo: Modo) -> Datos:
    """Lo que el LLM necesita para el balance: totales, promedios por hora y las mayores desviaciones."""
    con_real = impacto.con_ratio_real  # única fuente de verdad; `modo` solo etiqueta
    agregado = agregado_del_dia(impacto)
    return {
        "tipo": "resumen",
        "fecha": fecha(impacto.fecha),
        "modo": modo.value,
        "totales": {
            "alertas": str(len(impacto.impactos)),
            "saturaron": str(total_saturaron(impacto)) if con_real else None,
            "aciertos": str(total_aciertos(impacto)) if con_real else None,
            "falsos_positivos": str(total_falsos_positivos(impacto)),
            "en_seguimiento": str(total_en_seguimiento(impacto)) if con_real else None,
        },
        "promedio": {
            "ratio_proyectado": formato_opcional(agregado.promedio_proyectado, ratio_promedio),
            "ratio_real": formato_opcional(agregado.promedio_real, ratio_promedio),
        },
        "por_hora": [_hora_del_dia(h) for h in agregado.por_hora],
        "desviaciones": [_desviacion(d) for d in agregado.desviaciones],
    }


def _hora_del_dia(hora_del_dia: HoraDelDia) -> Datos:
    return {
        "hora": hora(hora_del_dia.hora),
        "ratio_proyectado": ratio_promedio(hora_del_dia.ratio_proyectado),
        "ratio_real": formato_opcional(hora_del_dia.ratio_real, ratio_promedio),
        "lluvia_pronosticada": mm(hora_del_dia.mm_pronosticada),
        "lluvia_real": formato_opcional(hora_del_dia.mm_real, mm),
    }


def _desviacion(desviacion: Desviacion) -> Datos:
    alerta = desviacion.alerta
    return {
        "zona": nombre_visible(alerta.zona),
        "hora": hora(alerta.hora),
        "ratio_proyectado": ratio(alerta.ratio),
        "ratio_real": ratio(desviacion.ratio_real),
    }

