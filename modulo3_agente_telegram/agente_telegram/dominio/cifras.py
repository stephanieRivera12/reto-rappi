"""Cifras que el texto del LLM debe respetar (las usa `verificar`)."""

from collections.abc import Iterable
from dataclasses import replace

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
    total_falsos_positivos,
    total_saturaron,
)
from agente_telegram.dominio.intensidad import banda_de
from agente_telegram.dominio.tipos import Cifra, ContextoGrupo, ImpactoAlerta, ImpactoDia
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
    fecha_resumen = _obligatoria("fecha", fecha(impacto.fecha))
    if not impacto.impactos:
        # Los totales del día vacío viajan al LLM en "0": puede decir "0 alertas".
        return (fecha_resumen, _opcional("alertas", str(len(impacto.impactos))))
    total = _obligatoria("alertas", str(len(impacto.impactos)))
    alertas = (c for i in impacto.impactos for c in _cifras_alerta_dia(i, impacto.con_ratio_real))
    return (fecha_resumen, total, *alertas, *_cifras_totales(impacto))


def _cifras_alerta_dia(impacto: ImpactoAlerta, con_ratio_real: bool) -> Iterable[Cifra]:
    alerta, real = impacto.alerta, impacto.real
    yield _obligatoria("zona", alerta.zona)
    yield _obligatoria("hora", hora(alerta.hora))
    yield _opcional("nivel", ETIQUETA_NIVEL[alerta.nivel])
    yield _obligatoria("lluvia_pronosticada", mm(alerta.mm))
    yield from _banda("intensidad_pronosticada", alerta.mm)
    if real is not None:
        yield _obligatoria("lluvia_real", mm(real.mm))
        yield from _banda("intensidad_real", real.mm)
    if con_ratio_real and real is not None and real.ratio is not None:
        yield _obligatoria("ratio_proyectado", ratio(alerta.ratio))
        yield _obligatoria("ratio_real", ratio(real.ratio))


def _banda(etiqueta: str, valor: MmPorHora) -> Iterable[Cifra]:
    """La banda de unos mm/h, si llueve: el LLM puede nombrarla aunque el JSON solo traiga los mm."""
    if (banda := banda_de(valor)) is not None:
        yield _opcional(etiqueta, banda.value)


def _cifras_totales(impacto: ImpactoDia) -> Iterable[Cifra]:
    yield _obligatoria("falsos_positivos", str(total_falsos_positivos(impacto)))
    if impacto.con_ratio_real:
        yield _obligatoria("saturaron", str(total_saturaron(impacto)))
