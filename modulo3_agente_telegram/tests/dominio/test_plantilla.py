from datetime import datetime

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
from agente_telegram.dominio.plantilla import (
    accion_respaldo,
    balance_respaldo,
    mensaje_resumen,
    plantilla,
    plantilla_resumen,
)
from agente_telegram.dominio.tipos import BandaLluvia
from motor_alertas.dominio.tipos import MmPorHora, NivelRiesgo, TipoAviso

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

    assert texto.splitlines()[1] == "Actualización 17:00 · lluvia moderada · 2.5 mm/h · 1 zona"


PROXIMA = datetime(2026, 3, 12, 18, 0)


def _texto(*avisos):
    return plantilla(grupo(*avisos), PROXIMA)


EJEMPLO_POR_NIVEL = """🚨 ALERTA OPERATIVA | MONTERREY
Actualización 17:00 · lluvia fuerte · hasta 7.9 mm/h · 5 zonas

🔴 CRÍTICO — 1 zona
```
Zona      Earnings  Ratio
Santiago  79 → 97   3.4
```
⏰ Ajusta antes de las 19:30

🟠 ALTO — 2 zonas
```
Zona             Earnings  Ratio
Centro           64 → 72   2.1
Apodaca Huinalá  55 → 80   2.3
```
⏰ Ajusta antes de las 19:30

🟡 MEDIO — 1 zona
```
Zona   Earnings  Ratio
La Fe  55        1.8
```
👀 Mantén y vigila hasta las 19:30

✅ TERMINAN — 1 zona
```
Zona      Earnings
Escobedo  78 → 55
```

⚠️ CAMBIOS RELEVANTES
• Santiago: ALTO → CRÍTICO

📌 ACCIÓN DE OPERACIONES
1. Ajusta las zonas CRÍTICO antes de las 19:30.
2. Ajusta las zonas ALTO antes de las 19:30.
3. Vigila las zonas MEDIO hasta las 19:30.

Próxima evaluación 18:00"""


def test_plantilla_agrupa_por_nivel_con_tabla_cambios_y_accion():
    texto = _texto(
        aviso(zona="Centro", tipo=TipoAviso.SUBE, mm=7.9, ratio=2.1, pago_de=64, pago_a=72),
        aviso(
            tipo=TipoAviso.ESCALA, nivel=NivelRiesgo.CRITICO, nivel_anterior=NivelRiesgo.ALTO,
            mm=7.9, ratio=3.4, pago_de=79, pago_a=97,
        ),
        aviso(zona="MTY_Apodaca_Huinalá", mm=2.9, ratio=2.3, pago_a=80),
        aviso(zona="La Fe", nivel=NivelRiesgo.MEDIO, mm=2.9, ratio=1.8, pago_a=None),
        aviso(zona="Escobedo", tipo=TipoAviso.CIERRA, mm=0.0, pago_de=78, pago_a=55),
    )

    assert texto == EJEMPLO_POR_NIVEL


def test_plantilla_con_la_misma_lluvia_no_dice_hasta_ni_cambios():
    texto = _texto(aviso(zona="Centro", mm=2.9), aviso(mm=2.9))

    assert texto.splitlines()[1] == "Actualización 17:00 · lluvia moderada · 2.9 mm/h · 2 zonas"
    assert "CAMBIOS RELEVANTES" not in texto


def test_plantilla_separa_un_nivel_con_horas_limite_distintas():
    texto = _texto(aviso(zona="Centro"), aviso(minutos_para_actuar=30))

    assert texto.count("🟠 ALTO — 1 zona") == 2
    assert texto.index("⏰ Ajusta antes de las 17:30") < texto.index("⏰ Ajusta antes de las 19:30")


def test_plantilla_solo_cierres_no_tiene_lluvia_ni_niveles():
    texto = _texto(aviso(tipo=TipoAviso.CIERRA, mm=0.0, pago_de=78, pago_a=55))

    assert texto.splitlines()[1] == "Actualización 17:00 · 1 zona"
    assert "1. Regresa los earnings de las zonas que terminan." in texto


def test_accion_de_respaldo_tiene_a_lo_mas_tres_puntos():
    niveles = (NivelRiesgo.CRITICO, NivelRiesgo.ALTO, NivelRiesgo.MEDIO)
    avisos = [aviso(zona=n.name, nivel=n, pago_a=None if n is NivelRiesgo.MEDIO else 90) for n in niveles]
    avisos.append(aviso(zona="Escobedo", tipo=TipoAviso.CIERRA, pago_de=78, pago_a=55))

    accion = accion_respaldo(grupo(*avisos))

    assert accion.splitlines() == [
        "1. Ajusta las zonas CRÍTICO antes de las 19:30.",
        "2. Ajusta las zonas ALTO antes de las 19:30.",
        "3. Vigila las zonas MEDIO hasta las 19:30.",
    ]


def test_plantilla_nivel_bajo_dice_poca_probabilidad_y_no_pide_vigilar():
    texto = _texto(aviso(zona="Centro", nivel=NivelRiesgo.BAJO, ratio=1.0, pago_a=None))

    assert "🟢 Poca probabilidad de saturación" in texto
    assert "1. Sin cambios en las zonas BAJO: poca probabilidad de saturación." in texto
    assert "igila" not in texto


def _dia_repeticion():
    return impacto_dia(
        impacto(),
        impacto(zona="Cumbres", hora_h=20, mm=5.0, ratio=1.8, real_mm=4.0, real_ratio=1.5, saturo=False,
                nivel=NivelRiesgo.MEDIO, acierto=None),
        impacto(zona="MTY_La_Fe", hora_h=21),
    )


def test_mensaje_resumen_repeticion_pone_el_balance_tras_los_totales_y_agrupa_por_hora():
    assert mensaje_resumen(_dia_repeticion(), "Balance del LLM.").splitlines() == [
        "📊 RESUMEN DIARIO | MONTERREY",
        "12/03 · 3 alertas · 2 saturaciones · 2 aciertos · 0 falsos positivos · 1 en seguimiento",
        "",
        "🔎 BALANCE DEL DÍA",
        "Balance del LLM.",
        "",
        "📈 PROYECTADO VS. REAL",
        "```",
        "Hora   Ratio proy.  Ratio real",
        "19:00  1.90         2.10",
        "20:00  1.80         1.50",
        "21:00  1.90         2.10",
        "------------------------------",
        "Prom.  1.87         1.90",
        "```",
        "Promedios calculados sobre las alertas de cada horario.",
        "",
        "🌧️ LLUVIA PROYECTADA VS. REAL",
        "19:00 · 7.2 → 6.8 mm/h",
        "20:00 · 5.0 → 4.0 mm/h",
        "21:00 · 7.2 → 6.8 mm/h",
        "",
        "⚠️ PRINCIPALES DESVIACIONES",
        "• Cumbres 20:00: ratio 1.8 proyectado vs. 1.5 real",
        "• Santiago 19:00: 1.9 vs. 2.1",
        "• La Fe 21:00: 1.9 vs. 2.1",
    ]


def test_mensaje_resumen_en_vivo_solo_compara_la_lluvia():
    dia = impacto_dia(
        impacto(real_mm=0.0, real_ratio=None, saturo=None, falso_positivo=True),
        impacto(zona="Cumbres", hora_h=20, real_ratio=None, saturo=None),
        con_ratio_real=False,
    )

    assert mensaje_resumen(dia, "Balance.").splitlines() == [
        "📊 RESUMEN DIARIO | MONTERREY",
        "12/03 · 2 alertas · 1 falso positivo",
        "Sin pedidos reales en vivo: solo se compara la lluvia.",
        "",
        "🔎 BALANCE DEL DÍA",
        "Balance.",
        "",
        "🌧️ LLUVIA PROYECTADA VS. REAL",
        "19:00 · 7.2 → 0.0 mm/h",
        "20:00 · 7.2 → 6.8 mm/h",
    ]


def test_mensaje_resumen_quita_las_marcas_de_bloque_que_escriba_el_llm():
    texto = mensaje_resumen(impacto_dia(), "```\nSin alertas hoy.\n```")

    assert texto.splitlines()[-1] == "Sin alertas hoy."
    assert texto.count("```") == 0


def test_plantilla_resumen_usa_el_balance_de_respaldo():
    lineas = plantilla_resumen(_dia_repeticion()).splitlines()

    assert lineas[4:6] == [
        "2 de 3 alertas saturaron: 2 aciertos, 0 falsos positivos y 1 en seguimiento.",
        "Ratio promedio: 1.87 proyectado vs. 1.90 real.",
    ]


def test_balance_de_respaldo_en_vivo_habla_de_la_lluvia():
    dia = impacto_dia(impacto(real_mm=0.0, real_ratio=None, saturo=None, falso_positivo=True),
                      con_ratio_real=False)

    assert balance_respaldo(dia) == "1 de 1 alertas fueron falsos positivos: no llovió donde se pronosticó."


def test_plantilla_resumen_sin_alertas():
    assert plantilla_resumen(impacto_dia()).splitlines() == [
        "📊 RESUMEN DIARIO | MONTERREY",
        "12/03 · sin alertas",
        "",
        "🔎 BALANCE DEL DÍA",
        "No hubo alertas de lluvia.",
    ]


def test_balance_de_respaldo_sin_ratio_real_en_las_horas_alertadas_omite_el_promedio():
    dia = impacto_dia(impacto(real_ratio=None, saturo=None, falso_positivo=None, acierto=None))

    assert balance_respaldo(dia) == "0 de 1 alertas saturaron: 0 aciertos, 0 falsos positivos y 0 en seguimiento."
