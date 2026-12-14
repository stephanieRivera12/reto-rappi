"""Texto de respaldo: bloques de 10 segundos y resumen diario."""

from collections.abc import Iterable

from agente_telegram.dominio.formato import (
    ETIQUETA_NIVEL,
    AccionAviso,
    accion_de,
    ICONO_NIVEL,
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
from agente_telegram.dominio.tipos import (
    ContextoGrupo,
    EventosSimilares,
    ImpactoAlerta,
    ImpactoDia,
    TextoMensaje,
)
from motor_alertas.dominio.tipos import Aviso, GrupoAvisos, TipoAviso

SEPARADOR_BLOQUES = "\n\n"
SEPARADOR_LINEAS = "\n"
MES_HISTORICO = "marzo"
ETIQUETA_FALSO_POSITIVO = "falso positivo"
SEPARADOR_PARTES = " · "


def plantilla(grupo: GrupoAvisos, contexto: ContextoGrupo) -> TextoMensaje:
    bloques = (
        _bloque(grupo, pendiente.aviso, contexto) for pendiente in grupo.avisos
    )
    return TextoMensaje(SEPARADOR_BLOQUES.join(bloques))


def _bloque(grupo: GrupoAvisos, aviso: Aviso, contexto: ContextoGrupo) -> str:
    if cierra(aviso):
        return _renglon_cierre(aviso)
    limite = hora(hora_limite(grupo.revision_en, aviso))
    lineas = (
        _titulo(aviso),
        _accion(aviso, limite),
        _lluvia(aviso, historico_de(contexto, aviso)),
        _vigila(aviso),
    )
    return SEPARADOR_LINEAS.join(linea for linea in lineas if linea)


def _renglon_cierre(aviso: Aviso) -> str:
    return (
        f"✅ Termina · {aviso.zona} — vuelve earnings de "
        f"{mxn(aviso.pago_de)} a {mxn(aviso.pago_a)} MXN"
    )


def _titulo(aviso: Aviso) -> str:
    etiqueta = ETIQUETA_NIVEL[aviso.nivel]
    if aviso.tipo is TipoAviso.ESCALA and aviso.nivel_anterior is not None:
        etiqueta += f" (antes {ETIQUETA_NIVEL[aviso.nivel_anterior]})"
    partes = [f"{ICONO_NIVEL[aviso.nivel]} {etiqueta}", aviso.zona]
    palabra = intensidad(aviso)
    if palabra:
        partes.append(f"lluvia {palabra}")
    return SEPARADOR_PARTES.join(partes)


def _accion(aviso: Aviso, limite: str) -> str:
    accion = accion_de(aviso)
    if accion is AccionAviso.MANTENER:
        return f"Mantén earnings en {mxn(aviso.pago_de)} MXN y vigila hasta las {limite}"
    tope = " (tope)" if accion is AccionAviso.SUBIR_TOPE else ""
    return (
        f"Sube earnings de {mxn(aviso.pago_de)} a {mxn(aviso.pago_a)} MXN{tope} "
        f"antes de las {limite}"
    )


def _lluvia(aviso: Aviso, eventos: EventosSimilares | None) -> str:
    base = (
        f"Lluvia {mm(aviso.mm)} mm/h en {aviso.horizonte_h} h"
        f"{SEPARADOR_PARTES}ratio ~{ratio(aviso.ratio)}"
    )
    if eventos is None:
        return base
    return (
        f"{base} (se saturó en {eventos.horas_saturadas} de "
        f"{eventos.horas_parecidas} horas parecidas de {MES_HISTORICO})"
    )


def _vigila(aviso: Aviso) -> str:
    if not aviso.secundarias:
        return ""
    return "Vigila: " + ", ".join(aviso.secundarias)


def plantilla_resumen(impacto: ImpactoDia) -> TextoMensaje:
    if not impacto.impactos:
        return TextoMensaje(f"📊 Resumen {fecha(impacto.fecha)} · sin alertas")
    total = len(impacto.impactos)
    encabezado = f"📊 Resumen {fecha(impacto.fecha)} · {total} {_alertas(total)}"
    renglones = (_renglon_resumen(i, impacto.con_ratio_real) for i in impacto.impactos)
    lineas = (encabezado, *renglones, _totales(impacto))
    return TextoMensaje(SEPARADOR_LINEAS.join(lineas))


def _alertas(total: int) -> str:
    return "alerta" if total == 1 else "alertas"


def _renglon_resumen(impacto: ImpactoAlerta, con_ratio_real: bool) -> str:
    alerta = impacto.alerta
    partes = [f"{alerta.zona} {hora(alerta.hora)}"]
    partes.extend(_partes_proyeccion(impacto, con_ratio_real))
    if impacto.falso_positivo:
        partes.append(ETIQUETA_FALSO_POSITIVO)
    return SEPARADOR_PARTES.join(partes)


def _partes_proyeccion(impacto: ImpactoAlerta, con_ratio_real: bool) -> Iterable[str]:
    alerta, real = impacto.alerta, impacto.real
    if con_ratio_real and real is not None and real.ratio is not None:
        yield f"ratio {ratio(alerta.ratio)} → real {ratio(real.ratio)}"
    real_mm = mm(real.mm) if real is not None else "sin dato"
    yield f"lluvia {mm(alerta.mm)} → {real_mm} mm/h"


def _totales(impacto: ImpactoDia) -> str:
    total = len(impacto.impactos)
    falsos = total_falsos_positivos(impacto)
    if not impacto.con_ratio_real:
        return f"Falsos positivos {falsos} de {total} · sin pedidos reales en vivo"
    saturaron = total_saturaron(impacto)
    return f"Saturaron {saturaron} de {total} · falsos positivos {falsos}"

