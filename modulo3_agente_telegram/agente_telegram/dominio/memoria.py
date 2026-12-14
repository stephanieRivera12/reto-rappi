"""Memoria del agente: evita repetir una acción ya publicada (spec §6.8)."""

from dataclasses import replace

from agente_telegram.dominio.tipos import EnvioCanal, TipoEnvio
from motor_alertas.dominio.tipos import AvisoPendiente, GrupoAvisos, TipoAviso


TIPOS_DE_ACCION = frozenset({TipoEnvio.ABRE, TipoEnvio.ESCALA, TipoEnvio.SUBE})


def filtrar_por_memoria(grupo: GrupoAvisos, previos: tuple[EnvioCanal, ...]) -> GrupoAvisos:
    """Quita los avisos cuya zona, nivel y pago destino ya se publicaron; un cierre nunca se quita.

    Solo cuentan los envíos de acción (abre, escala, sube): un cierre o resumen previo no silencia nada."""
    acciones = tuple(p for p in previos if p.tipo in TIPOS_DE_ACCION)
    conservados = tuple(p for p in grupo.avisos if not _ya_publicado(p, acciones))
    return replace(grupo, avisos=conservados)


def _ya_publicado(pendiente: AvisoPendiente, previos: tuple[EnvioCanal, ...]) -> bool:
    aviso = pendiente.aviso
    if aviso.tipo is TipoAviso.CIERRA:
        return False
    return any(
        p.zona == aviso.zona and p.nivel == aviso.nivel and p.pago_a == aviso.pago_a
        for p in previos
    )
