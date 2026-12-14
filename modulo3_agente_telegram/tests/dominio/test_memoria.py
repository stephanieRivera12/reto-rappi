from dataclasses import replace
from datetime import datetime

from agente_telegram.dominio.memoria import filtrar_por_memoria
from agente_telegram.dominio.tipos import EnvioCanal, OrigenTexto, TipoEnvio
from fabrica_avisos_agente import aviso, grupo
from motor_alertas.dominio.tipos import Mxn, NivelRiesgo, NombreZona, TipoAviso


def envio(zona="Santiago", nivel=NivelRiesgo.ALTO, pago_a=78.0) -> EnvioCanal:
    return EnvioCanal(
        tipo=TipoEnvio.ABRE,
        zona=NombreZona(zona),
        nivel=nivel,
        pago_a=None if pago_a is None else Mxn(pago_a),
        fecha_resumen=None,
        origen=OrigenTexto.LLM,
        id_mensaje=None,
        publicado_en=datetime(2026, 3, 12, 16, 30),
    )


def test_memoria_silencia_mismo_nivel_y_pago():
    g = grupo(aviso(tipo=TipoAviso.SUBE))
    assert filtrar_por_memoria(g, (envio(),)).avisos == ()


def test_memoria_deja_pasar_pago_distinto():
    g = grupo(aviso(tipo=TipoAviso.SUBE, pago_a=80))
    assert filtrar_por_memoria(g, (envio(),)) == g


def test_memoria_deja_pasar_nivel_o_zona_distinta():
    g = grupo(aviso(tipo=TipoAviso.ESCALA, nivel=NivelRiesgo.CRITICO))
    assert filtrar_por_memoria(g, (envio(),)) == g
    otra = grupo(aviso(zona="Otra", tipo=TipoAviso.SUBE))
    assert filtrar_por_memoria(otra, (envio(),)) == otra


def test_memoria_nunca_silencia_cierre():
    g = grupo(aviso(tipo=TipoAviso.CIERRA))
    assert filtrar_por_memoria(g, (envio(),)) == g


def test_memoria_sin_previos_no_cambia_el_grupo():
    g = grupo(aviso(), aviso(zona="Otra"))
    assert filtrar_por_memoria(g, ()) == g


def test_memoria_puede_dejar_el_grupo_vacio():
    g = grupo(aviso(tipo=TipoAviso.SUBE), aviso(zona="Otra", tipo=TipoAviso.SUBE))
    previos = (envio(), envio(zona="Otra"))
    resultado = filtrar_por_memoria(g, previos)
    assert resultado.avisos == ()
    assert resultado.revision_en == g.revision_en


def test_memoria_conserva_los_no_silenciados_en_orden():
    g = grupo(aviso(tipo=TipoAviso.SUBE), aviso(zona="Otra", tipo=TipoAviso.SUBE))
    resultado = filtrar_por_memoria(g, (envio(),))
    assert [a.aviso.zona for a in resultado.avisos] == ["Otra"]


def test_memoria_pago_nulo_coincide_con_pago_nulo():
    g = grupo(aviso(nivel=NivelRiesgo.MEDIO, pago_a=None))
    previos = (envio(nivel=NivelRiesgo.MEDIO, pago_a=None),)
    assert filtrar_por_memoria(g, previos).avisos == ()


def test_memoria_ignora_cierres_y_resumenes_previos():
    g = grupo(aviso(tipo=TipoAviso.ABRE))
    for tipo in (TipoEnvio.CIERRA, TipoEnvio.RESUMEN):
        previo = replace(envio(), tipo=tipo)
        assert filtrar_por_memoria(g, (previo,)) == g
