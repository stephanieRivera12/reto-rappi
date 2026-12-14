"""CLI: códigos de salida, rango de `repetir` y resumen."""

from datetime import datetime
from zoneinfo import ZoneInfo

import pytest

import alertas
from motor_alertas.dominio.tipos import Aviso, Decision, ResultadoRevision, TipoAviso

ZONA = ZoneInfo("America/Monterrey")
OBJETIVO = datetime(2024, 3, 12, 19, tzinfo=ZONA)


def _decision(tipo: TipoAviso | None) -> Decision:
    aviso = None if tipo is None else Aviso(None, tipo, None, None, None, None, None, None, (), 1, 1)
    return Decision(None, None, None, None, aviso, "")


def _revision(*tipos: TipoAviso, sin_dato: bool = False) -> ResultadoRevision:
    return ResultadoRevision(OBJETIVO, tuple(_decision(t) for t in tipos), sin_dato)


def test_resumen_cuenta_bloques_por_tipo_y_revisiones_con_salida():
    resultados = (
        _revision(TipoAviso.ABRE, TipoAviso.ABRE),
        _revision(TipoAviso.ESCALA),
        _revision(TipoAviso.SUBE, TipoAviso.CIERRA),
        _revision(None),
        _revision(sin_dato=True),
    )
    assert alertas.resumir_repeticion(resultados) == (
        "Resumen: 5 bloques = 2 aperturas + 1 escalamientos + 1 subidas + 1 cierres; "
        "3 de 5 revisiones con salida"
    )


def test_horas_del_rango_son_inclusivas():
    desde = datetime(2024, 3, 12, 19, tzinfo=ZONA)
    hasta = datetime(2024, 3, 12, 21, tzinfo=ZONA)
    assert [h.hour for h in alertas.horas_del_rango(desde, hasta)] == [19, 20, 21]


def test_configuracion_invalida_sale_con_2_y_una_linea(monkeypatch, capsys):
    monkeypatch.setenv("HORIZONTE_H", "9")
    codigo = alertas.main(["revisar"])
    error = capsys.readouterr().err
    assert codigo == alertas.SALIDA_INVALIDA
    assert error.count("\n") == 1
    assert "Traceback" not in error


def test_rango_invertido_sale_con_2(capsys):
    codigo = alertas.main(["repetir", "--desde", "2024-03-12T20", "--hasta", "2024-03-12T19"])
    assert codigo == alertas.SALIDA_INVALIDA
    assert "Traceback" not in capsys.readouterr().err
