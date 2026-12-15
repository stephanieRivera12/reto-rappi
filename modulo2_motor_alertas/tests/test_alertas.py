"""CLI: códigos de salida, rango de `repetir` y resumen."""

import json
import logging
import sqlite3
from datetime import datetime
from pathlib import Path
from zoneinfo import ZoneInfo

import pytest
from insumos import escribir_env, preparar_raiz

import alertas
from motor_alertas import composicion
from motor_alertas.dominio.tipos import Aviso, Decision, ResultadoRevision, TipoAviso
from motor_alertas.puertos import PronosticoNoDisponible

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


FECHA_REPETICION = "2024-03-12T19"
HORA_DESDE = "2024-03-12T19"
HORA_HASTA = "2024-03-12T20"
MINUTOS_ANTES = 30


@pytest.fixture(autouse=True)
def _restaurar_logging():
    raiz, notificador = logging.getLogger(), logging.getLogger(composicion.NOMBRE_NOTIFICADOR)
    estado = (raiz.handlers[:], raiz.level, notificador.handlers[:], notificador.propagate)
    yield
    raiz.handlers, raiz.level = estado[0], estado[1]
    notificador.handlers, notificador.propagate = estado[2], estado[3]


@pytest.fixture
def raiz_cli(tmp_path, monkeypatch) -> Path:
    """Raíz simulada con insumos reales; `alertas` lee su `.env` y resuelve rutas dentro de ella."""
    preparar_raiz(tmp_path)
    monkeypatch.setattr(alertas, "RAIZ_REPOSITORIO", tmp_path)
    return tmp_path


def _una_linea_de_error(capsys) -> str:
    error = capsys.readouterr().err
    assert error.count("\n") == 1
    assert "Traceback" not in error
    return error


def test_revisar_sin_dato_sale_con_1(raiz_cli, monkeypatch, capsys):
    escribir_env(raiz_cli, MODO="repeticion", FECHA_REPETICION=FECHA_REPETICION)

    class FuenteCaida:
        def pronosticar(self, zonas, horas):
            raise PronosticoNoDisponible("sin pronóstico")

    monkeypatch.setattr(composicion, "construir_fuente", lambda config: FuenteCaida())
    assert alertas.main(["revisar"]) == alertas.SALIDA_SIN_DATO
    assert "sin dato" in capsys.readouterr().err


def test_servir_en_modo_repeticion_sale_con_2(raiz_cli, capsys):
    escribir_env(raiz_cli, MODO="repeticion", FECHA_REPETICION=FECHA_REPETICION)
    assert alertas.main(["servir", "--ciclos", "1"]) == alertas.SALIDA_INVALIDA
    assert "MODO" in _una_linea_de_error(capsys)


def test_repetir_reinicia_la_bd_revisa_cada_hora_y_resume(raiz_cli, capsys):
    escribir_env(raiz_cli, MODO="vivo")
    base = raiz_cli / "modulo2_motor_alertas/datos/repeticion.db"
    base.parent.mkdir(parents=True)
    base.write_text("no es una base sqlite")

    codigo = alertas.main(["repetir", "--desde", HORA_DESDE, "--hasta", HORA_HASTA])

    assert codigo == alertas.SALIDA_OK
    resumen = capsys.readouterr().out.splitlines()[-1]
    assert resumen.startswith("Resumen: ") and resumen.endswith("de 2 revisiones con salida")
    assert not (raiz_cli / "modulo2_motor_alertas/datos/motor.log").exists()
    lineas = (raiz_cli / "modulo2_motor_alertas/datos/repeticion.log").read_text().splitlines()
    revisiones = {
        (e["revision_en"], e["hora_objetivo"])
        for e in map(json.loads, lineas)
        if e["evento"] == "decision"
    }
    assert revisiones == {
        ("2024-03-12T18:30:00-06:00", "2024-03-12T19:00:00-06:00"),
        ("2024-03-12T19:30:00-06:00", "2024-03-12T20:00:00-06:00"),
    }
    assert not (raiz_cli / "modulo2_motor_alertas/datos/motor_alertas.db").exists()


@pytest.mark.parametrize("modo", ["vivo", "repeticion"])
def test_excel_ausente_sale_con_2_y_una_linea(raiz_cli, capsys, modo):
    escribir_env(raiz_cli, MODO=modo, FECHA_REPETICION=FECHA_REPETICION)
    (raiz_cli / "rappi_delivery_case_data.xlsx").unlink()
    assert alertas.main(["revisar"]) == alertas.SALIDA_INVALIDA
    assert "rappi_delivery_case_data.xlsx" in _una_linea_de_error(capsys)


@pytest.mark.parametrize("modo", ["vivo", "repeticion"])
def test_excel_corrupto_sale_con_2_y_una_linea(raiz_cli, capsys, modo):
    escribir_env(raiz_cli, MODO=modo, FECHA_REPETICION=FECHA_REPETICION)
    (raiz_cli / "rappi_delivery_case_data.xlsx").write_text("no es un xlsx")
    assert alertas.main(["revisar"]) == alertas.SALIDA_INVALIDA
    _una_linea_de_error(capsys)


@pytest.mark.parametrize("fallo", [sqlite3.OperationalError("disk I/O error"), OSError("sin permiso")])
def test_fallo_de_base_o_disco_sale_con_3_y_una_linea(raiz_cli, monkeypatch, capsys, fallo):
    escribir_env(raiz_cli, MODO="repeticion", FECHA_REPETICION=FECHA_REPETICION)

    def falla(self):
        raise fallo

    monkeypatch.setattr(composicion.Servicio, "arrancar", falla)
    assert alertas.main(["revisar"]) == alertas.SALIDA_ERROR_OPERACION
    assert str(fallo) in _una_linea_de_error(capsys)


def test_main_acepta_otra_construccion(raiz_cli):
    escribir_env(raiz_cli, MODO="repeticion", FECHA_REPETICION=FECHA_REPETICION)
    usadas = []

    def fabrica_espia(config, reloj=None):
        usadas.append(config)
        return composicion.construir_servicio(config, reloj)

    assert alertas.main(["revisar"], construir=fabrica_espia) == alertas.SALIDA_OK
    assert len(usadas) == 1
