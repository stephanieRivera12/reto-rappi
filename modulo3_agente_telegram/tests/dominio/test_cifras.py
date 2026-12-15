import pytest
from fabrica_avisos_agente import (
    SIN_CONTEXTO,
    aviso,
    contexto_santiago,
    grupo,
    impacto,
    impacto_dia,
)

from agente_telegram.dominio.cifras import cifras_accion, cifras_esperadas, cifras_resumen
from agente_telegram.dominio.datos_llm import datos_alerta, datos_resumen
from agente_telegram.dominio.plantilla import balance_respaldo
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


def test_cifras_de_la_accion_son_opcionales_con_nombres_visibles():
    g = grupo(aviso(zona="MTY_Apodaca_Huinalá", secundarias=("MTY_Guadalupe",)))

    cifras = cifras_accion(g, SIN_CONTEXTO)

    assert _textos(cifras, True) == set()
    assert {"Apodaca Huinalá", "Guadalupe", "ALTO", "55", "78", "19:30", "1.9"} <= _textos(cifras, False)


def test_datos_alerta_usa_nombres_visibles():
    g = grupo(aviso(zona="MTY_Apodaca_Huinalá", secundarias=("MTY_Guadalupe",)))

    bloque = datos_alerta(g, SIN_CONTEXTO)["bloques"][0]

    assert (bloque["zona"], bloque["secundarias"]) == ("Apodaca Huinalá", ["Guadalupe"])


def test_cifras_critico_usa_etiqueta_con_acento():
    cifras = cifras_esperadas(grupo(aviso(nivel=NivelRiesgo.CRITICO, pago_a=97)), SIN_CONTEXTO)

    assert "CRÍTICO" in _textos(cifras, True)


def test_cifras_resumen_son_opcionales_y_cubren_lo_que_recibe_el_llm():
    """El LLM solo escribe el balance: puede nombrar cualquier cifra del día y ninguna es obligatoria."""
    dia = impacto_dia(impacto(zona="MTY_La_Fe"))

    cifras = cifras_resumen(dia)

    assert _textos(cifras, True) == set()
    assert {"12/03", "1", "0", "19:00", "1.90", "2.10", "7.2", "6.8", "La Fe", "1.9", "2.1"} <= _textos(
        cifras, False
    )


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


def test_datos_resumen_repeticion_trae_totales_promedios_por_hora_y_desviaciones():
    dia = impacto_dia(
        impacto(),
        impacto(zona="MTY_La_Fe", hora_h=20, ratio=3.0, real_ratio=1.0, saturo=False, falso_positivo=True,
                acierto=False),
    )

    datos = datos_resumen(dia, Modo.REPETICION)

    assert datos == {
        "tipo": "resumen",
        "fecha": "12/03",
        "modo": "repeticion",
        "totales": {
            "alertas": "2", "saturaron": "1", "aciertos": "1", "falsos_positivos": "1", "en_seguimiento": "0",
        },
        "promedio": {"ratio_proyectado": "2.45", "ratio_real": "1.55"},
        "por_hora": [
            {"hora": "19:00", "ratio_proyectado": "1.90", "ratio_real": "2.10",
             "lluvia_pronosticada": "7.2", "lluvia_real": "6.8"},
            {"hora": "20:00", "ratio_proyectado": "3.00", "ratio_real": "1.00",
             "lluvia_pronosticada": "7.2", "lluvia_real": "6.8"},
        ],
        "desviaciones": [
            {"zona": "La Fe", "hora": "20:00", "ratio_proyectado": "3.0", "ratio_real": "1.0"},
            {"zona": "Santiago", "hora": "19:00", "ratio_proyectado": "1.9", "ratio_real": "2.1"},
        ],
    }


def test_datos_resumen_vivo_pone_null_en_lo_que_depende_del_ratio_real():
    dia = impacto_dia(
        impacto(real_ratio=None, saturo=None, falso_positivo=True),
        con_ratio_real=False,
    )

    datos = datos_resumen(dia, Modo.VIVO)

    assert datos["totales"] == {
        "alertas": "1", "saturaron": None, "aciertos": None, "falsos_positivos": "1", "en_seguimiento": None,
    }
    assert datos["promedio"]["ratio_real"] is None
    assert datos["por_hora"][0]["ratio_real"] is None
    assert datos["desviaciones"] == []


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
def test_el_balance_de_respaldo_pasa_la_verificacion(nombre):
    dia = _dias()[nombre]

    assert verificar(TextoMensaje(balance_respaldo(dia)), cifras_resumen(dia)).valido


def test_un_balance_con_una_cifra_inventada_no_pasa():
    dia = _dias()["repeticion"]

    resultado = verificar(TextoMensaje("Saturaron 99 de 2 alertas."), cifras_resumen(dia))

    assert resultado.inventadas == ("99",)


def test_resumen_sin_alertas_admite_el_cero_de_los_totales_que_recibe_el_llm():
    """El JSON del día vacío trae los totales en "0": el balance puede decir "0 alertas"."""
    resultado = verificar(TextoMensaje("12/03 · 0 alertas"), cifras_resumen(impacto_dia()))

    assert resultado.valido


def test_datos_alerta_intensidad_null_sin_lluvia():
    datos = datos_alerta(grupo(aviso(mm=0.0)), SIN_CONTEXTO)

    assert datos["bloques"][0]["intensidad_lluvia"] is None


def test_datos_resumen_con_ratio_real_decide_los_nulls_y_el_modo_solo_etiqueta():
    dia = impacto_dia(impacto(), con_ratio_real=False)

    datos = datos_resumen(dia, Modo.REPETICION)

    assert datos["modo"] == "repeticion"
    assert datos["totales"]["saturaron"] is None
