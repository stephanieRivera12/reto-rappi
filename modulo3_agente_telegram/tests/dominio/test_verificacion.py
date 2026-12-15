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
from agente_telegram.dominio.plantilla import accion_respaldo, plantilla_resumen
from agente_telegram.dominio.tipos import (
    Cifra,
    Correccion,
    ResultadoVerificacion,
    SolicitudRedaccion,
    TextoMensaje,
    TipoSolicitud,
)
from agente_telegram.dominio.verificacion import solicitud_corregida, verificar
from motor_alertas.dominio.tipos import NivelRiesgo, TipoAviso


def _cifras_alto() -> tuple[Cifra, ...]:
    return cifras_esperadas(grupo(aviso()), contexto_santiago())


TEXTO_BUENO = (
    "🔴 ALTO en Santiago por lluvia moderada\n"
    "Sube earnings de 55 a 78 MXN antes de las 19:30\n"
    "Vigila Carretera Nacional, Santa Catarina"
)


def _verificar(texto: str, cifras=None) -> ResultadoVerificacion:
    return verificar(TextoMensaje(texto), cifras if cifras is not None else _cifras_alto())


def _casos_alerta():
    return {
        "abre_alto": (grupo(aviso()), contexto_santiago()),
        "alto_sin_eventos": (grupo(aviso()), SIN_CONTEXTO),
        "escala": (grupo(aviso(tipo=TipoAviso.ESCALA, nivel_anterior=NivelRiesgo.MEDIO)), SIN_CONTEXTO),
        "critico": (grupo(aviso(nivel=NivelRiesgo.CRITICO, pago_a=97, mm=9.0, secundarias=())), SIN_CONTEXTO),
        "medio": (grupo(aviso(nivel=NivelRiesgo.MEDIO, pago_a=None, mm=1.0)), SIN_CONTEXTO),
        "cierra": (grupo(aviso(tipo=TipoAviso.CIERRA, pago_de=78, pago_a=55)), SIN_CONTEXTO),
        "catorce_zonas": (
            grupo(*(aviso(zona=f"Zona {chr(65 + i)}", pago_de=50 + i, pago_a=60 + i) for i in range(14))),
            SIN_CONTEXTO,
        ),
    }


@pytest.mark.parametrize("nombre", list(_casos_alerta()))
def test_la_accion_de_respaldo_es_valida(nombre):
    g, contexto = _casos_alerta()[nombre]

    resultado = verificar(TextoMensaje(accion_respaldo(g)), cifras_accion(g, contexto))

    assert resultado == ResultadoVerificacion((), ())


def _dias():
    return {
        "repeticion": impacto_dia(impacto(), impacto(zona="Cumbres", real_mm=0.0, falso_positivo=True, saturo=False)),
        "vivo": impacto_dia(impacto(real_ratio=None, saturo=None), con_ratio_real=False),
        "sin_alertas": impacto_dia(),
    }


@pytest.mark.parametrize("nombre", list(_dias()))
def test_texto_del_resumen_es_valido(nombre):
    dia = _dias()[nombre]

    resultado = verificar(plantilla_resumen(dia), cifras_resumen(dia))

    assert resultado == ResultadoVerificacion((), ())


def test_falta_el_pago_destino():
    texto = TEXTO_BUENO.replace("78", "")

    resultado = _verificar(texto)

    assert [c.etiqueta for c in resultado.faltantes] == ["pago_a"]
    assert resultado.inventadas == ()


def test_pago_cambiado_es_faltante_e_inventado():
    resultado = _verificar(TEXTO_BUENO.replace("78", "80"))

    assert [c.texto for c in resultado.faltantes] == ["78"]
    assert resultado.inventadas == ("80",)


def test_numero_extra_es_inventado():
    resultado = _verificar(TEXTO_BUENO + "\nse espera en 45 min")

    assert resultado.faltantes == ()
    assert resultado.inventadas == ("45",)


def test_inventada_repetida_se_informa_una_vez():
    resultado = _verificar(TEXTO_BUENO + " 45 y 45")

    assert resultado.inventadas == ("45",)


def test_signo_pesos_es_valido():
    assert _verificar(TEXTO_BUENO.replace("78", "$78")).valido


def test_decimales_cero_son_validos():
    assert _verificar(TEXTO_BUENO.replace("78", "78.00")).valido


def test_comas_de_miles_se_normalizan():
    cifras = (Cifra("pago_a", "1200", True),)

    assert verificar(TextoMensaje("Sube a $1,200"), cifras).valido


def test_coma_de_miles_no_rompe_hora_ni_decimales():
    cifras = (Cifra("hora_limite", "19:30", True), Cifra("mm", "7.2", False))

    assert verificar(TextoMensaje("A las 19:30 caen 7.2 mm"), cifras).valido


def test_hora_en_otro_formato_es_invalida():
    resultado = _verificar(TEXTO_BUENO.replace("19:30", "7:30 pm"))

    assert [c.texto for c in resultado.faltantes] == ["19:30"]
    assert resultado.inventadas == ("7:30",)


def test_numero_dentro_de_otro_no_cuenta():
    resultado = _verificar(TEXTO_BUENO.replace("78", "178"))

    assert [c.texto for c in resultado.faltantes] == ["78"]
    assert resultado.inventadas == ("178",)


def test_numero_dentro_de_hora_o_fecha_no_cuenta():
    cifras = (Cifra("pago_a", "78", True),)

    resultado = verificar(TextoMensaje("a las 19:78 del 12/78"), cifras)

    assert [c.texto for c in resultado.faltantes] == ["78"]


def test_critico_sin_acento_es_valido():
    cifras = (Cifra("nivel", "CRÍTICO", True),)

    assert verificar(TextoMensaje("🚨 CRITICO en Santiago"), cifras).valido


def test_intensidad_equivocada_es_faltante():
    resultado = _verificar(TEXTO_BUENO.replace("lluvia moderada", "tormenta fuerte"))

    assert [c.texto for c in resultado.faltantes] == ["moderada"]


def test_palabra_dentro_de_otra_no_cuenta():
    cifras = (Cifra("zona", "Santiago", True),)

    assert not verificar(TextoMensaje("Santiaguito"), cifras).valido


def test_redaccion_libre_con_cifras_correctas_es_valida():
    texto = (
        "Santa Catarina y Carretera Nacional también quedan en el radar.\n"
        "Santiago: lluvia moderada, nivel 🔴 ALTO. Antes de las 19:30 sube de 55 a 78 MXN."
    )

    assert _verificar(texto).valido


def test_fecha_del_resumen_no_es_inventada():
    cifras = (Cifra("fecha", "12/03", True),)

    assert verificar(TextoMensaje("Resumen del 12/03"), cifras).valido


def test_solicitud_corregida_lista_faltantes_e_inventadas():
    solicitud = SolicitudRedaccion(TipoSolicitud.ALERTA, {"a": 1}, _cifras_alto())
    resultado = _verificar(TEXTO_BUENO.replace("78", "80") + " 45")

    corregida = solicitud_corregida(solicitud, resultado)

    assert corregida.correccion == Correccion(faltan=("pago_a: 78",), sobran=("80", "45"))
    assert (corregida.tipo, corregida.datos, corregida.cifras) == (
        solicitud.tipo,
        solicitud.datos,
        solicitud.cifras,
    )
    assert solicitud.correccion is None


def test_zona_contenida_en_otra_no_se_satisface_con_la_mayor():
    cifras = (Cifra("zona", "Centro", True), Cifra("zona", "Mitras Centro", True))

    resultado = verificar(TextoMensaje("Lluvia en Mitras Centro"), cifras)

    assert [c.texto for c in resultado.faltantes] == ["Centro"]


def test_zona_contenida_en_otra_se_satisface_si_aparece_sola():
    cifras = (Cifra("zona", "Centro", True), Cifra("zona", "Mitras Centro", True))

    assert verificar(TextoMensaje("Mitras Centro y Centro"), cifras).valido


def _cifras_ligera_alto() -> tuple[Cifra, ...]:
    return cifras_esperadas(grupo(aviso(mm=1.0, secundarias=())), SIN_CONTEXTO)


TEXTO_LIGERA_ALTO = "🔴 ALTO en Santiago por lluvia ligera. Sube earnings de 55 a 78 MXN antes de las 19:30"


def test_nivel_intensidad_y_tormenta_inventados_se_reportan():
    texto = TEXTO_LIGERA_ALTO + ". Hay lluvia ligera, podría volverse CRÍTICO con tormenta fuerte."

    resultado = verificar(TextoMensaje(texto), _cifras_ligera_alto())

    assert resultado.faltantes == ()
    assert set(resultado.inventadas) == {"CRÍTICO", "tormenta", "fuerte"}


def test_intensidad_y_tormenta_inventadas_sin_distinguir_mayusculas_ni_acentos():
    texto = TEXTO_LIGERA_ALTO + ". Podría venir Tormenta Moderáda."

    resultado = verificar(TextoMensaje(texto), _cifras_ligera_alto())

    assert set(resultado.inventadas) == {"tormenta", "moderada"}


def test_nivel_inventado_sin_acento_se_reporta():
    texto = TEXTO_LIGERA_ALTO + ". Podría pasar a CRITICO."

    assert verificar(TextoMensaje(texto), _cifras_ligera_alto()).inventadas == ("CRÍTICO",)


def test_niveles_en_minuscula_son_palabras_comunes():
    texto = TEXTO_LIGERA_ALTO + ". Conduce con cuidado bajo la lluvia, en medio de un alto tráfico; es crítico."

    assert verificar(TextoMensaje(texto), _cifras_ligera_alto()).valido


def test_resumen_permite_las_bandas_de_sus_alertas():
    dia = impacto_dia(impacto(mm=9.0, real_mm=1.0))
    texto = plantilla_resumen(dia) + "\nSe pronosticó lluvia fuerte con tormenta y cayó lluvia ligera."

    assert verificar(TextoMensaje(texto), cifras_resumen(dia)).valido


def test_resumen_reporta_una_banda_que_no_tuvo_ninguna_alerta():
    dia = impacto_dia(impacto(mm=9.0, real_mm=8.0))
    texto = plantilla_resumen(dia) + "\nFue una lluvia moderada."

    assert verificar(TextoMensaje(texto), cifras_resumen(dia)).inventadas == ("moderada",)


def test_palabra_dentro_de_otra_no_es_inventada():
    texto = TEXTO_LIGERA_ALTO + ". Las tormentas de otros días fueron más fuertes."

    assert verificar(TextoMensaje(texto), _cifras_ligera_alto()).valido


def test_tormenta_se_permite_con_lluvia_fuerte():
    cifras = cifras_esperadas(grupo(aviso(mm=9.0, secundarias=())), SIN_CONTEXTO)
    texto = "🔴 ALTO en Santiago: tormenta, lluvia fuerte. Sube earnings de 55 a 78 MXN antes de las 19:30"

    assert verificar(TextoMensaje(texto), cifras).valido


def test_palabras_de_otra_zona_del_grupo_no_son_inventadas():
    g = grupo(
        aviso(mm=1.0, secundarias=()),
        aviso(zona="Centro", nivel=NivelRiesgo.CRITICO, mm=9.0, pago_a=97, secundarias=()),
    )
    texto = (
        "🔴 ALTO en Santiago, lluvia ligera: sube de 55 a 78 MXN antes de las 19:30\n"
        "🚨 CRÍTICO en Centro, tormenta con lluvia fuerte: sube de 55 a 97 MXN antes de las 19:30"
    )

    assert verificar(TextoMensaje(texto), cifras_esperadas(g, SIN_CONTEXTO)).valido


def test_nivel_que_recibe_el_llm_en_un_cierre_no_es_inventado():
    g = grupo(aviso(tipo=TipoAviso.CIERRA, pago_de=78, pago_a=55))
    texto = "✅ Termina la alerta ALTO en Santiago: vuelve de 78 a 55 MXN"

    assert verificar(TextoMensaje(texto), cifras_esperadas(g, SIN_CONTEXTO)).valido


def test_el_balance_no_puede_nombrar_niveles_porque_el_resumen_no_los_envia():
    dia = impacto_dia(impacto(nivel=NivelRiesgo.CRITICO))
    texto = TextoMensaje("La alerta de Santiago fue CRÍTICO.")

    assert verificar(texto, cifras_resumen(dia)).inventadas == ("CRÍTICO",)


def test_la_numeracion_de_una_lista_no_es_cifra():
    texto = "1. Ajusta Santiago antes de las 19:30.\n2. Vigila Carretera Nacional.\n3. Cuida el ratio de 1.9"

    assert verificar(TextoMensaje(texto), _cifras_ligera_alto()).inventadas == ()


def test_solo_se_ignora_la_numeracion_al_inicio_de_linea():
    texto = "4 zonas suben. 7. a mitad de línea sí cuenta, igual que 7.5"

    assert set(verificar(TextoMensaje(texto), _cifras_ligera_alto()).inventadas) == {"4", "7", "7.5"}
