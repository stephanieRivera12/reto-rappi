import pytest
from fabrica_avisos_agente import (
    SIN_CONTEXTO,
    aviso,
    contexto_santiago,
    grupo,
    impacto,
    impacto_dia,
)

from agente_telegram.dominio.intensidad import banda_de
from agente_telegram.dominio.plantilla import plantilla, plantilla_resumen
from agente_telegram.dominio.tipos import BandaLluvia
from motor_alertas.dominio.tipos import MmPorHora, NivelRiesgo, TipoAviso

EJEMPLO_SPEC = (
    "🔴 ALTO · Santiago · lluvia moderada\n"
    "Sube earnings de 55 a 78 MXN antes de las 19:30\n"
    "Lluvia 7.2 mm/h en 2 h · ratio ~1.9 (se saturó en 6 de 8 horas parecidas de marzo)\n"
    "Vigila: Carretera Nacional, Santa Catarina"
)


@pytest.mark.parametrize(
    ("mm", "banda"),
    [
        (0, None),
        (2.4, BandaLluvia.LIGERA),
        (2.5, BandaLluvia.MODERADA),
        (7.6, BandaLluvia.FUERTE),
        # La banda se calcula sobre el valor redondeado que se imprime (un decimal).
        (0.04, None),
        (2.46, BandaLluvia.MODERADA),
        (7.56, BandaLluvia.FUERTE),
    ],
)
def test_banda_de_limites(mm, banda):
    assert banda_de(MmPorHora(mm)) is banda


def test_la_banda_coincide_con_los_mm_que_se_imprimen():
    texto = _texto(aviso(mm=2.46))

    assert "lluvia moderada" in texto
    assert "Lluvia 2.5 mm/h" in texto


def _texto(*avisos, contexto=None):
    return plantilla(grupo(*avisos), contexto or contexto_santiago())


def test_plantilla_alto_igual_al_ejemplo_del_spec():
    assert _texto(aviso()) == EJEMPLO_SPEC


def test_plantilla_escala_dice_el_nivel_anterior():
    texto = _texto(aviso(tipo=TipoAviso.ESCALA, nivel_anterior=NivelRiesgo.MEDIO))

    assert texto.splitlines()[0] == "🔴 ALTO (antes MEDIO) · Santiago · lluvia moderada"


def test_plantilla_critico_dice_tope():
    texto = _texto(aviso(nivel=NivelRiesgo.CRITICO, pago_a=97, mm=9.0))

    lineas = texto.splitlines()
    assert lineas[0] == "🚨 CRÍTICO · Santiago · lluvia fuerte"
    assert lineas[1] == "Sube earnings de 55 a 97 MXN (tope) antes de las 19:30"


def test_plantilla_medio_mantiene_y_vigila():
    texto = _texto(aviso(nivel=NivelRiesgo.MEDIO, pago_a=None))

    lineas = texto.splitlines()
    assert lineas[0].startswith("🟡 MEDIO · Santiago")
    assert lineas[1] == "Mantén earnings en 55 MXN y vigila hasta las 19:30"


def test_plantilla_cierra_en_un_renglon():
    texto = _texto(aviso(tipo=TipoAviso.CIERRA, pago_de=78, pago_a=55))

    assert texto == "✅ Termina · Santiago — vuelve earnings de 78 a 55 MXN"


def test_plantilla_sin_eventos_omite_el_parentesis():
    texto = _texto(aviso(horizonte_h=1), contexto=SIN_CONTEXTO)

    assert texto.splitlines()[2] == "Lluvia 7.2 mm/h en 1 h · ratio ~1.9"


def test_plantilla_sin_secundarias_omite_vigila():
    texto = _texto(aviso(secundarias=()))

    assert len(texto.splitlines()) == 3
    assert "Vigila" not in texto


def test_plantilla_catorce_zonas_tiene_catorce_bloques():
    avisos = [aviso(zona=f"Zona {i}", secundarias=()) for i in range(14)]

    texto = _texto(*avisos, contexto=SIN_CONTEXTO)

    assert len(texto.split("\n\n")) == 14


def test_plantilla_resumen_repeticion():
    dia = impacto_dia(
        impacto(),
        impacto(zona="Cumbres", hora_h=20, mm=5.0, ratio=1.8, real_mm=4.0, real_ratio=1.5, saturo=False),
        impacto(zona="Centro", hora_h=21),
    )

    assert plantilla_resumen(dia).splitlines() == [
        "📊 Resumen 12/03 · 3 alertas",
        "Santiago 19:00 · ratio 1.9 → real 2.1 · lluvia 7.2 → 6.8 mm/h",
        "Cumbres 20:00 · ratio 1.8 → real 1.5 · lluvia 5.0 → 4.0 mm/h",
        "Centro 21:00 · ratio 1.9 → real 2.1 · lluvia 7.2 → 6.8 mm/h",
        "Saturaron 2 de 3 · falsos positivos 0",
    ]


def test_plantilla_resumen_vivo_marca_falso_positivo():
    dia = impacto_dia(
        impacto(real_mm=0.0, real_ratio=None, saturo=None, falso_positivo=True),
        impacto(zona="Cumbres", real_ratio=None, saturo=None),
        impacto(zona="Centro", real_ratio=None, saturo=None),
        con_ratio_real=False,
    )

    lineas = plantilla_resumen(dia).splitlines()
    assert lineas[1] == "Santiago 19:00 · lluvia 7.2 → 0.0 mm/h · falso positivo"
    assert lineas[2] == "Cumbres 19:00 · lluvia 7.2 → 6.8 mm/h"
    assert lineas[-1] == "Falsos positivos 1 de 3 · sin pedidos reales en vivo"


def test_plantilla_resumen_sin_alertas():
    assert plantilla_resumen(impacto_dia()) == "📊 Resumen 12/03 · sin alertas"
