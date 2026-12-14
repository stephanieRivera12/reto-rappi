import re

import pytest
from fabrica_avisos_agente import (
    SIN_CONTEXTO,
    aviso,
    contexto_santiago,
    grupo,
    impacto,
    impacto_dia,
)

from agente_telegram.dominio.cifras import cifras_esperadas, cifras_resumen
from agente_telegram.dominio.datos_llm import datos_alerta, datos_resumen
from agente_telegram.dominio.plantilla import plantilla, plantilla_resumen
from agente_telegram.dominio.tipos import TextoMensaje
from agente_telegram.dominio.verificacion import verificar
from motor_alertas.dominio.tipos import Modo, NivelRiesgo, TipoAviso


def _textos(cifras, obligatoria):
    return {c.texto for c in cifras if c.obligatoria is obligatoria}


def test_cifras_alto_obligatorias():
    cifras = cifras_esperadas(grupo(aviso()), contexto_santiago())

    assert _textos(cifras, True) == {
        "Santiago", "ALTO", "moderada", "55", "78", "19:30",
        "Carretera Nacional", "Santa Catarina",
    }
    assert _textos(cifras, False) == {"7.2", "1.9", "2", "6", "8"}


def test_cifras_cierra_no_exige_hora_ni_secundarias():
    cierre = aviso(tipo=TipoAviso.CIERRA, pago_de=78, pago_a=55)

    cifras = cifras_esperadas(grupo(cierre), SIN_CONTEXTO)

    assert _textos(cifras, True) == {"Santiago", "78", "55"}


def test_cifras_medio_no_exige_pago_a():
    medio = aviso(nivel=NivelRiesgo.MEDIO, pago_a=None)

    cifras = cifras_esperadas(grupo(medio), SIN_CONTEXTO)

    assert {"Santiago", "MEDIO", "55", "19:30"} <= _textos(cifras, True)
    assert "78" not in _textos(cifras, True)


def test_cifras_critico_usa_etiqueta_con_acento():
    cifras = cifras_esperadas(grupo(aviso(nivel=NivelRiesgo.CRITICO, pago_a=97)), SIN_CONTEXTO)

    assert "CRÍTICO" in _textos(cifras, True)


def test_cifras_resumen_incluye_fecha_hora_totales_y_valores():
    dia = impacto_dia(impacto())

    cifras = cifras_resumen(dia)

    assert {"12/03", "Santiago", "19:00", "1.9", "2.1", "7.2", "6.8", "1", "0"} <= _textos(cifras, True)


def test_datos_alerta_igual_al_json_del_spec():
    cierre = aviso(zona="Cumbres", tipo=TipoAviso.CIERRA, pago_de=78, pago_a=55)

    datos = datos_alerta(grupo(aviso(), cierre), contexto_santiago())

    assert datos == {
        "tipo": "alerta",
        "bloques": [
            {
                "zona": "Santiago",
                "aviso": "abre",
                "nivel": "ALTO",
                "nivel_anterior": None,
                "accion": "subir",
                "pago_de": "55",
                "pago_a": "78",
                "hora_limite": "19:30",
                "intensidad_lluvia": "moderada",
                "lluvia_mm_h": "7.2",
                "horizonte_h": "2",
                "ratio": "1.9",
                "historico": {"horas_parecidas": "8", "horas_saturadas": "6"},
                "secundarias": ["Carretera Nacional", "Santa Catarina"],
            },
            {
                "zona": "Cumbres",
                "aviso": "cierra",
                "nivel": "ALTO",
                "accion": "volver",
                "pago_de": "78",
                "pago_a": "55",
            },
        ],
    }


def test_datos_alerta_historico_null_sin_eventos():
    datos = datos_alerta(grupo(aviso()), SIN_CONTEXTO)

    assert datos["bloques"][0]["historico"] is None


def test_datos_alerta_acciones_por_nivel():
    avisos = [
        aviso(zona="A", nivel=NivelRiesgo.MEDIO, pago_a=None),
        aviso(zona="B", nivel=NivelRiesgo.CRITICO, pago_a=97),
    ]

    bloques = datos_alerta(grupo(*avisos), SIN_CONTEXTO)["bloques"]

    assert [b["accion"] for b in bloques] == ["mantener", "subir_tope"]


def test_datos_alerta_no_incluye_corte_ni_ids():
    claves_permitidas = {
        "zona", "aviso", "nivel", "nivel_anterior", "accion", "pago_de", "pago_a",
        "hora_limite", "intensidad_lluvia", "lluvia_mm_h", "horizonte_h", "ratio",
        "historico", "secundarias",
    }

    datos = datos_alerta(grupo(aviso()), contexto_santiago())

    assert set(datos) == {"tipo", "bloques"}
    assert set(datos["bloques"][0]) <= claves_permitidas


def test_datos_resumen_repeticion_igual_al_json_del_spec():
    dia = impacto_dia(
        impacto(),
        impacto(zona="Cumbres", saturo=True),
        impacto(zona="Centro", saturo=False),
    )

    datos = datos_resumen(dia, Modo.REPETICION)

    assert datos["tipo"] == "resumen"
    assert datos["fecha"] == "12/03"
    assert datos["modo"] == "repeticion"
    assert datos["alertas"][0] == {
        "zona": "Santiago", "hora": "19:00", "nivel": "ALTO",
        "ratio_proyectado": "1.9", "ratio_real": "2.1",
        "lluvia_pronosticada": "7.2", "lluvia_real": "6.8",
        "saturo": True, "falso_positivo": False,
    }
    assert datos["totales"] == {"alertas": "3", "saturaron": "2", "falsos_positivos": "0"}


def test_datos_resumen_vivo_pone_null_en_ratio_real():
    dia = impacto_dia(
        impacto(real_ratio=None, saturo=None, falso_positivo=True),
        con_ratio_real=False,
    )

    datos = datos_resumen(dia, Modo.VIVO)

    alerta = datos["alertas"][0]
    assert alerta["ratio_real"] is None
    assert alerta["saturo"] is None
    assert datos["totales"] == {"alertas": "1", "saturaron": None, "falsos_positivos": "1"}




def _aparece(texto: str, en: str) -> bool:
    """Coincidencia de token completo: un número no cuenta dentro de otro número o fecha."""
    patron = rf"(?<![\w.,/:]){re.escape(texto)}(?![\w/:]|[.,]\d)"
    return re.search(patron, en) is not None


def _grupos_sueltos():
    return {
        "abre_alto": (grupo(aviso()), contexto_santiago()),
        "alto_sin_eventos": (grupo(aviso()), SIN_CONTEXTO),
        "escala": (grupo(aviso(tipo=TipoAviso.ESCALA, nivel_anterior=NivelRiesgo.MEDIO)), SIN_CONTEXTO),
        "critico": (grupo(aviso(nivel=NivelRiesgo.CRITICO, pago_a=97, mm=9.0, secundarias=())), SIN_CONTEXTO),
        "medio": (grupo(aviso(nivel=NivelRiesgo.MEDIO, pago_a=None, mm=1.0)), SIN_CONTEXTO),
        "cierra": (grupo(aviso(tipo=TipoAviso.CIERRA, pago_de=78, pago_a=55)), SIN_CONTEXTO),
    }


# El nivel de un cierre es una cifra opcional que el renglón no imprime (solo la recibe el LLM).
@pytest.mark.parametrize("nombre", [n for n in _grupos_sueltos() if n != "cierra"])
def test_cada_cifra_esperada_aparece_en_su_bloque(nombre):
    g, contexto = _grupos_sueltos()[nombre]
    texto = plantilla(g, contexto)

    faltan = [c for c in cifras_esperadas(g, contexto) if not _aparece(c.texto, texto)]

    assert faltan == []


def test_cifras_cierra_solo_pide_lo_que_el_renglon_imprime():
    cierre = aviso(tipo=TipoAviso.CIERRA, pago_de=78, pago_a=55)

    textos = _textos(cifras_esperadas(grupo(cierre), SIN_CONTEXTO), True)

    assert textos == {"Santiago", "78", "55"}


def _dias():
    return {
        "repeticion": impacto_dia(impacto(), impacto(zona="Cumbres", real_mm=0.0, falso_positivo=True, saturo=False)),
        "vivo": impacto_dia(impacto(real_ratio=None, saturo=None), con_ratio_real=False),
        "sin_alertas": impacto_dia(),
    }


@pytest.mark.parametrize("nombre", list(_dias()))
def test_cada_cifra_obligatoria_del_resumen_aparece_en_su_texto(nombre):
    dia = _dias()[nombre]
    texto = plantilla_resumen(dia)

    faltan = [c for c in cifras_resumen(dia) if c.obligatoria and not _aparece(c.texto, texto)]

    assert faltan == []


def test_cifras_resumen_sin_alertas_solo_pide_la_fecha():
    assert _textos(cifras_resumen(impacto_dia()), True) == {"12/03"}


def test_resumen_sin_alertas_admite_el_cero_de_los_totales_que_recibe_el_llm():
    """El JSON del día vacío trae los totales en "0"; el prompt pide decir cuántas alertas hubo."""
    resultado = verificar(TextoMensaje("📊 12/03 · 0 alertas"), cifras_resumen(impacto_dia()))

    assert resultado.valido


def test_datos_alerta_intensidad_null_sin_lluvia():
    datos = datos_alerta(grupo(aviso(mm=0.0)), SIN_CONTEXTO)

    assert datos["bloques"][0]["intensidad_lluvia"] is None


def test_datos_resumen_con_ratio_real_decide_los_nulls_y_el_modo_solo_etiqueta():
    dia = impacto_dia(impacto(), con_ratio_real=False)

    datos = datos_resumen(dia, Modo.REPETICION)

    assert datos["modo"] == "repeticion"
    assert datos["alertas"][0]["ratio_real"] is None
    assert datos["alertas"][0]["saturo"] is None
    assert datos["totales"]["saturaron"] is None
