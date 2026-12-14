"""Memoria del agente: evita repetir una acción ya publicada (spec §6.8)."""

from collections.abc import Mapping
from dataclasses import replace
from operator import attrgetter

from agente_telegram.dominio.tipos import EnvioCanal, TipoEnvio
from motor_alertas.dominio.tipos import AvisoPendiente, GrupoAvisos, NombreZona, TipoAviso


def filtrar_por_memoria(grupo: GrupoAvisos, previos: tuple[EnvioCanal, ...]) -> GrupoAvisos:
    """Quita los avisos que repiten zona, nivel y pago destino del envío más reciente de su zona.

    Un cierre nunca se quita, y tras un cierre publicado la reapertura sí se publica."""
    ultimos = _ultimo_por_zona(previos)
    conservados = tuple(p for p in grupo.avisos if not _repite(p, ultimos.get(p.aviso.zona)))
    return replace(grupo, avisos=conservados)


def _ultimo_por_zona(previos: tuple[EnvioCanal, ...]) -> Mapping[NombreZona, EnvioCanal]:
    """El envío más reciente de cada zona; el resumen no es de ninguna zona."""
    por_fecha = sorted(previos, key=attrgetter("publicado_en"))
    return {p.zona: p for p in por_fecha if p.tipo is not TipoEnvio.RESUMEN}


def _repite(pendiente: AvisoPendiente, ultimo: EnvioCanal | None) -> bool:
    aviso = pendiente.aviso
    if ultimo is None or ultimo.tipo is TipoEnvio.CIERRA or aviso.tipo is TipoAviso.CIERRA:
        return False
    return ultimo.nivel == aviso.nivel and ultimo.pago_a == aviso.pago_a
