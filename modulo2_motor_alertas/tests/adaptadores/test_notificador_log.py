"""Pruebas de `NotificadorLog`: el texto exacto del mensaje de alerta."""

import logging
from datetime import datetime
from zoneinfo import ZoneInfo

from motor_alertas.adaptadores.notificador_log import NotificadorLog
from motor_alertas.dominio.tipos import (
    Aviso,
    AvisoPendiente,
    GrupoAvisos,
    MmPorHora,
    Mxn,
    NivelRiesgo,
    NombreZona,
    Ratio,
    TipoAviso,
)

REVISION = datetime(2026, 12, 14, 16, tzinfo=ZoneInfo("America/Monterrey"))
MINUTOS = 30


def _aviso(**cambios) -> Aviso:
    base = dict(
        zona=NombreZona("Santiago"),
        tipo=TipoAviso.ABRE,
        nivel=NivelRiesgo.ALTO,
        nivel_anterior=None,
        mm=MmPorHora(7.2),
        ratio=Ratio(2.4),
        pago_de=Mxn(55.0),
        pago_a=Mxn(74.0),
        secundarias=(NombreZona("Carretera Nacional"),),
        horizonte_h=1,
        minutos_para_actuar=MINUTOS,
    )
    return Aviso(**(base | cambios))


def _grupo(*avisos: Aviso) -> GrupoAvisos:
    pendientes = tuple(AvisoPendiente(i, REVISION, a) for i, a in enumerate(avisos, start=1))
    return GrupoAvisos(REVISION, pendientes)


def _texto(*avisos: Aviso) -> str:
    return NotificadorLog(logging.getLogger("prueba")).texto(_grupo(*avisos))


def test_texto_abre_alto():
    assert _texto(_aviso()) == (
        "Zona: Santiago\n"
        "Precipitación esperada: 7.2 mm/hr en la próxima hora\n"
        "Riesgo: ALTO (ratio proyectado ~2.4 basado en histórico)\n"
        "Acción recomendada: subir earnings de 55 a 74 MXN en los próximos 30 min\n"
        "Zonas secundarias a monitorear: Carretera Nacional"
    )


def test_texto_abre_medio():
    aviso = _aviso(
        zona=NombreZona("San Pedro"),
        nivel=NivelRiesgo.MEDIO,
        mm=MmPorHora(1.2),
        ratio=Ratio(1.7),
        pago_de=Mxn(55.0),
        pago_a=None,
        secundarias=(NombreZona("Independencia"), NombreZona("Centro")),
    )
    assert _texto(aviso) == (
        "Zona: San Pedro\n"
        "Precipitación esperada: 1.2 mm/hr en la próxima hora\n"
        "Riesgo: MEDIO (ratio proyectado ~1.7 basado en histórico)\n"
        "Acción recomendada: mantener earnings en 55 MXN y vigilar la próxima hora\n"
        "Zonas secundarias a monitorear: Independencia, Centro"
    )


def test_texto_abre_medio_con_horizonte_de_varias_horas_vigila_las_proximas_horas():
    aviso = _aviso(nivel=NivelRiesgo.MEDIO, pago_a=None, horizonte_h=3)
    lineas = _texto(aviso).splitlines()
    assert lineas[1] == "Precipitación esperada: 7.2 mm/hr en las próximas 3 horas"
    assert lineas[3] == (
        "Acción recomendada: mantener earnings en 55 MXN y vigilar las próximas 3 horas"
    )


def test_texto_escala():
    aviso = _aviso(
        zona=NombreZona("San Pedro"),
        tipo=TipoAviso.ESCALA,
        nivel_anterior=NivelRiesgo.MEDIO,
        mm=MmPorHora(3.0),
        ratio=Ratio(1.9),
        pago_a=Mxn(63.0),
        secundarias=(NombreZona("Independencia"), NombreZona("Centro")),
    )
    assert _texto(aviso) == (
        "Zona: San Pedro\n"
        "Precipitación esperada: 3.0 mm/hr en la próxima hora\n"
        "Riesgo: ALTO, antes MEDIO (ratio proyectado ~1.9 basado en histórico)\n"
        "Acción recomendada: subir earnings de 55 a 63 MXN en los próximos 30 min\n"
        "Zonas secundarias a monitorear: Independencia, Centro"
    )


def test_texto_sube():
    aviso = _aviso(tipo=TipoAviso.SUBE, mm=MmPorHora(10.3), ratio=Ratio(3.2), pago_de=Mxn(74.0), pago_a=Mxn(88.0))
    assert _texto(aviso) == (
        "Zona: Santiago\n"
        "Precipitación esperada: 10.3 mm/hr en la próxima hora\n"
        "Riesgo: ALTO (ratio proyectado ~3.2 basado en histórico)\n"
        "Acción recomendada: subir earnings de 74 a 88 MXN en los próximos 30 min\n"
        "Zonas secundarias a monitorear: Carretera Nacional"
    )


def test_texto_cierra():
    aviso = _aviso(
        tipo=TipoAviso.CIERRA,
        mm=MmPorHora(0.0),
        ratio=Ratio(1.0),
        pago_de=Mxn(88.0),
        pago_a=Mxn(55.0),
        secundarias=(),
    )
    assert _texto(aviso) == (
        "Zona: Santiago\n"
        "Precipitación esperada: 0.0 mm/hr en la próxima hora\n"
        "Riesgo: termina la alerta\n"
        "Acción recomendada: volver earnings de 88 a 55 MXN"
    )


def test_texto_horizonte_3():
    texto = _texto(_aviso(horizonte_h=3))
    assert "Precipitación esperada: 7.2 mm/hr en las próximas 3 horas\n" in texto


def test_secundarias_vacias_dice_ninguna():
    texto = _texto(_aviso(secundarias=()))
    assert texto.endswith("Zonas secundarias a monitorear: ninguna")


def test_grupo_de_dos_zonas_un_solo_mensaje(caplog):
    otra = _aviso(zona=NombreZona("San Pedro"), secundarias=())
    notificador = NotificadorLog(logging.getLogger("prueba"))
    with caplog.at_level(logging.INFO, logger="prueba"):
        notificador.enviar(_grupo(_aviso(), otra))
    assert len(caplog.records) == 1
    bloques = caplog.records[0].getMessage().split("\n\n")
    assert [b.splitlines()[0] for b in bloques] == ["Zona: Santiago", "Zona: San Pedro"]


def test_bajo_se_redacta_como_vigilar():
    aviso = _aviso(nivel=NivelRiesgo.BAJO, ratio=Ratio(1.3), pago_a=None)
    lineas = _texto(aviso).splitlines()
    assert lineas[2] == "Riesgo: BAJO (ratio proyectado ~1.3 basado en histórico)"
    assert lineas[3] == "Acción recomendada: mantener earnings en 55 MXN y vigilar la próxima hora"


def test_critico_dice_critico_con_acento_y_tope():
    aviso = _aviso(nivel=NivelRiesgo.CRITICO, ratio=Ratio(4.1), pago_a=Mxn(97.0))
    lineas = _texto(aviso).splitlines()
    assert lineas[2] == "Riesgo: CRÍTICO (ratio proyectado ~4.1 basado en histórico)"
    assert lineas[3] == (
        "Acción recomendada: subir earnings de 55 a 97 MXN (tope histórico) en los próximos 30 min"
    )


def test_escala_de_alto_a_critico():
    aviso = _aviso(
        tipo=TipoAviso.ESCALA,
        nivel=NivelRiesgo.CRITICO,
        nivel_anterior=NivelRiesgo.ALTO,
        ratio=Ratio(4.1),
        pago_de=Mxn(74.0),
        pago_a=Mxn(97.0),
    )
    lineas = _texto(aviso).splitlines()
    assert lineas[2] == "Riesgo: CRÍTICO, antes ALTO (ratio proyectado ~4.1 basado en histórico)"
    assert lineas[3] == (
        "Acción recomendada: subir earnings de 74 a 97 MXN (tope histórico) en los próximos 30 min"
    )


def test_escala_de_bajo_a_medio_solo_vigila_sin_pago():
    aviso = _aviso(
        tipo=TipoAviso.ESCALA,
        nivel=NivelRiesgo.MEDIO,
        nivel_anterior=NivelRiesgo.BAJO,
        ratio=Ratio(1.7),
        pago_a=None,
    )
    lineas = _texto(aviso).splitlines()
    assert lineas[2] == "Riesgo: MEDIO, antes BAJO (ratio proyectado ~1.7 basado en histórico)"
    assert lineas[3] == "Acción recomendada: mantener earnings en 55 MXN y vigilar la próxima hora"


def test_cierra_critico():
    aviso = _aviso(
        tipo=TipoAviso.CIERRA,
        nivel=NivelRiesgo.CRITICO,
        pago_de=Mxn(97.0),
        pago_a=Mxn(55.0),
        secundarias=(),
    )
    assert _texto(aviso).splitlines()[3] == "Acción recomendada: volver earnings de 97 a 55 MXN"
