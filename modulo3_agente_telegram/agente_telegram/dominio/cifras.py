"""Cifras que el texto del LLM debe respetar (las usa `verificar`)."""

from collections.abc import Iterable
from dataclasses import replace

from agente_telegram.dominio.agregado_dia import agregado_del_dia
from agente_telegram.dominio.formato import (
    ETIQUETA_NIVEL,
    accion_de,
    cierra,
    fecha,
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
from agente_telegram.dominio.intensidad import banda_de
from agente_telegram.dominio.tipos import (
    AgregadoDia,
    Cifra,
    ContextoGrupo,
    Desviacion,
    HoraDelDia,
    ImpactoDia,
)
from motor_alertas.dominio.tipos import Aviso, GrupoAvisos, MmPorHora


def _obligatoria(etiqueta: str, texto: str) -> Cifra:
    return Cifra(etiqueta, texto, obligatoria=True)


def _opcional(etiqueta: str, texto: str) -> Cifra:
    return Cifra(etiqueta, texto, obligatoria=False)


def cifras_esperadas(grupo: GrupoAvisos, contexto: ContextoGrupo) -> tuple[Cifra, ...]:
    return tuple(
        cifra
        for pendiente in grupo.avisos
        for cifra in _cifras_aviso(grupo, pendiente.aviso, contexto)
    )


def cifras_accion(grupo: GrupoAvisos, contexto: ContextoGrupo) -> tuple[Cifra, ...]:
    """Lo que la acción del LLM puede nombrar: las cifras del grupo, ninguna obligatoria (la tabla ya las trae)."""
    return tuple(replace(c, obligatoria=False) for c in cifras_esperadas(grupo, contexto))


def _cifras_aviso(grupo: GrupoAvisos, aviso: Aviso, contexto: ContextoGrupo) -> Iterable[Cifra]:
    yield _obligatoria("zona", nombre_visible(aviso.zona))
    yield _obligatoria("pago_de", mxn(aviso.pago_de))
    if accion_de(aviso).muestra_pago_a:
        yield _obligatoria("pago_a", mxn(aviso.pago_a))
    if cierra(aviso):
        # El cierre no imprime el nivel, pero el LLM lo recibe y puede nombrarlo.
        yield _opcional("nivel", ETIQUETA_NIVEL[aviso.nivel])
        return
    yield from _cifras_vigentes(grupo, aviso, contexto)


def _cifras_vigentes(grupo: GrupoAvisos, aviso: Aviso, contexto: ContextoGrupo) -> Iterable[Cifra]:
    yield _obligatoria("nivel", ETIQUETA_NIVEL[aviso.nivel])
    if aviso.nivel_anterior is not None:
        yield _opcional("nivel_anterior", ETIQUETA_NIVEL[aviso.nivel_anterior])
    yield _obligatoria("hora_limite", hora(hora_limite(grupo.revision_en, aviso)))
    if (palabra := intensidad(aviso)) is not None:
        yield _obligatoria("intensidad", palabra)
    yield from (_obligatoria("secundaria", nombre_visible(zona)) for zona in aviso.secundarias)
    yield _opcional("mm", mm(aviso.mm))
    yield _opcional("ratio", ratio(aviso.ratio))
    yield _opcional("horizonte_h", str(aviso.horizonte_h))
    eventos = historico_de(contexto, aviso)
    if eventos is not None:
        yield _opcional("horas_saturadas", str(eventos.horas_saturadas))
        yield _opcional("horas_parecidas", str(eventos.horas_parecidas))


def cifras_resumen(impacto: ImpactoDia) -> tuple[Cifra, ...]:
    """Las cifras del día que el balance puede nombrar; ninguna obligatoria (las tablas ya las traen)."""
    agregado = agregado_del_dia(impacto)
    return (
        _opcional("fecha", fecha(impacto.fecha)),
        *_cifras_totales(impacto),
        *_cifras_promedio(agregado),
        *(c for h in agregado.por_hora for c in _cifras_hora(h)),
        *(c for d in agregado.desviaciones for c in _cifras_desviacion(d)),
    )


def _cifras_totales(impacto: ImpactoDia) -> Iterable[Cifra]:
    yield _opcional("alertas", str(len(impacto.impactos)))
    yield _opcional("falsos_positivos", str(total_falsos_positivos(impacto)))
    if impacto.con_ratio_real:
        yield _opcional("saturaron", str(total_saturaron(impacto)))
        yield _opcional("aciertos", str(total_aciertos(impacto)))
        yield _opcional("en_seguimiento", str(total_en_seguimiento(impacto)))


def _cifras_promedio(agregado: AgregadoDia) -> Iterable[Cifra]:
    if agregado.promedio_proyectado is not None:
        yield _opcional("promedio_proyectado", ratio_promedio(agregado.promedio_proyectado))
    if agregado.promedio_real is not None:
        yield _opcional("promedio_real", ratio_promedio(agregado.promedio_real))


def _cifras_hora(hora_del_dia: HoraDelDia) -> Iterable[Cifra]:
    yield _opcional("hora", hora(hora_del_dia.hora))
    yield _opcional("ratio_proyectado", ratio_promedio(hora_del_dia.ratio_proyectado))
    yield _opcional("lluvia_pronosticada", mm(hora_del_dia.mm_pronosticada))
    yield from _banda("intensidad_pronosticada", hora_del_dia.mm_pronosticada)
    if hora_del_dia.ratio_real is not None:
        yield _opcional("ratio_real", ratio_promedio(hora_del_dia.ratio_real))
    if hora_del_dia.mm_real is not None:
        yield _opcional("lluvia_real", mm(hora_del_dia.mm_real))
        yield from _banda("intensidad_real", hora_del_dia.mm_real)


def _cifras_desviacion(desviacion: Desviacion) -> Iterable[Cifra]:
    alerta = desviacion.alerta
    yield _opcional("zona", nombre_visible(alerta.zona))
    yield _opcional("hora", hora(alerta.hora))
    yield _opcional("ratio_proyectado", ratio(alerta.ratio))
    yield _opcional("ratio_real", ratio(desviacion.ratio_real))


def _banda(etiqueta: str, valor: MmPorHora) -> Iterable[Cifra]:
    """La banda de unos mm/h, si llueve: el LLM puede nombrarla aunque el JSON solo traiga los mm."""
    if (banda := banda_de(valor)) is not None:
        yield _opcional(etiqueta, banda.value)
