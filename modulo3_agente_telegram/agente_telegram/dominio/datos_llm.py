"""JSON que recibe el LLM (spec §6.12): números como texto ya formateado."""

from collections.abc import Mapping

from agente_telegram.dominio.formato import (
    ETIQUETA_NIVEL,
    cierra,
    fecha,
    hora,
    hora_limite,
    historico_de,
    intensidad,
    mm,
    mxn,
    ratio,
    total_falsos_positivos,
    total_saturaron,
)
from agente_telegram.dominio.tipos import ContextoGrupo, ImpactoAlerta, ImpactoDia
from motor_alertas.dominio.tipos import Aviso, GrupoAvisos, Modo, NivelRiesgo

ACCION_VOLVER = "volver"
ACCION_MANTENER = "mantener"
ACCION_SUBIR_TOPE = "subir_tope"
ACCION_SUBIR = "subir"

Datos = Mapping[str, object]


def accion_de(aviso: Aviso) -> str:
    if cierra(aviso):
        return ACCION_VOLVER
    if not aviso.nivel.sube_pago:
        return ACCION_MANTENER
    if aviso.nivel is NivelRiesgo.CRITICO:
        return ACCION_SUBIR_TOPE
    return ACCION_SUBIR


def datos_alerta(grupo: GrupoAvisos, contexto: ContextoGrupo) -> Datos:
    return {
        "tipo": "alerta",
        "bloques": [_bloque(grupo, p.aviso, contexto) for p in grupo.avisos],
    }


def _bloque_cierra(aviso: Aviso) -> Datos:
    return {
        "zona": aviso.zona,
        "aviso": aviso.tipo.value,
        "nivel": ETIQUETA_NIVEL[aviso.nivel],
        "accion": accion_de(aviso),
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
        "secundarias": list(aviso.secundarias),
    }


def _campos_comunes(aviso: Aviso) -> Datos:
    return {
        "zona": aviso.zona,
        "aviso": aviso.tipo.value,
        "nivel": ETIQUETA_NIVEL[aviso.nivel],
        "nivel_anterior": _etiqueta_o_none(aviso.nivel_anterior),
        "accion": accion_de(aviso),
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
    con_real = impacto.con_ratio_real
    return {
        "tipo": "resumen",
        "fecha": fecha(impacto.fecha),
        "modo": modo.value,
        "alertas": [_alerta_dia(i, con_real) for i in impacto.impactos],
        "totales": {
            "alertas": str(len(impacto.impactos)),
            "saturaron": str(total_saturaron(impacto)) if con_real else None,
            "falsos_positivos": str(total_falsos_positivos(impacto)),
        },
    }


def _alerta_dia(impacto: ImpactoAlerta, con_ratio_real: bool) -> Datos:
    alerta, real = impacto.alerta, impacto.real
    ratio_real = real.ratio if con_ratio_real and real is not None else None
    return {
        "zona": alerta.zona,
        "hora": hora(alerta.hora),
        "nivel": ETIQUETA_NIVEL[alerta.nivel],
        "ratio_proyectado": ratio(alerta.ratio),
        "ratio_real": None if ratio_real is None else ratio(ratio_real),
        "lluvia_pronosticada": mm(alerta.mm),
        "lluvia_real": None if real is None else mm(real.mm),
        "saturo": impacto.saturo if con_ratio_real else None,
        "falso_positivo": impacto.falso_positivo,
    }
