from datetime import datetime
from pathlib import Path
from zoneinfo import ZoneInfo

import pytest
from dotenv import dotenv_values
from insumos import JSON_ANIDADO, JSON_ENTERO_GIGANTE

from motor_alertas.adaptadores.configuracion import (
    ConfiguracionInvalida,
    cargar_configuracion,
    leer_entorno,
)
from motor_alertas.dominio.tipos import RIESGOS_TODOS_ACTIVOS, Modo, NivelRiesgo, Percentil, Riesgo

RUTA_ENV_EXAMPLE = Path(__file__).resolve().parents[2] / ".env.example"
ENTORNO_VALIDO = {
    clave: valor or ""
    for clave, valor in dotenv_values(RUTA_ENV_EXAMPLE).items()
}
ZONA = ZoneInfo("America/Monterrey")


def _con(**cambios: str) -> dict[str, str]:
    return {**ENTORNO_VALIDO, **cambios}


def test_entorno_valido_da_configuracion(raiz):
    config = cargar_configuracion(ENTORNO_VALIDO, raiz)
    assert config.horizonte_h == 1
    assert config.percentil is Percentil.P80
    assert config.modo is Modo.VIVO
    assert config.ruta_bd == raiz / "modulo2_motor_alertas/datos/motor_alertas.db"
    assert config.ruta_bd_activa == config.ruta_bd


def test_ruta_activa_en_repeticion(raiz):
    config = cargar_configuracion(
        _con(MODO="repeticion", FECHA_REPETICION="2024-03-12T19"), raiz
    )
    assert config.ruta_bd_activa == config.ruta_bd_repeticion


@pytest.mark.parametrize(
    ("variable", "valor"),
    [
        ("HORIZONTE_H", "0"),
        ("HORIZONTE_H", "4"),
        ("HORIZONTE_H", "x"),
        ("REINTENTOS", "-1"),
        ("TIEMPO_ESPERA_S", "0"),
        ("FRECUENCIA_MIN", "0"),
        ("PASO_SUBIDA_MXN", "0"),
        ("MINUTOS_PARA_ACTUAR", "0"),
        ("MODO", "otro"),
        ("PERCENTIL_COBERTURA", "p70"),
        ("NIVEL_LOG", "RUIDO"),
        ("ZONA_HORARIA", "Marte/Base"),
        ("ZONA_HORARIA", "UTC"),  # el adaptador de Open-Meteo exige el desfase de Monterrey
    ],
)
def test_rechaza_valor_fuera_de_rango(raiz, variable, valor):
    with pytest.raises(ConfiguracionInvalida, match=variable):
        cargar_configuracion(_con(**{variable: valor}), raiz)


@pytest.mark.parametrize("valor", ["../fuera.db", "/tmp/x.db"])
def test_rechaza_ruta_fuera_del_repositorio(raiz, valor):
    with pytest.raises(ConfiguracionInvalida, match="RUTA_BD"):
        cargar_configuracion(_con(RUTA_BD=valor), raiz)


def test_url_debe_ser_https_salvo_localhost(raiz):
    with pytest.raises(ConfiguracionInvalida, match="OPEN_METEO_URL"):
        cargar_configuracion(_con(OPEN_METEO_URL="http://ejemplo.com"), raiz)
    local = "http://127.0.0.1:8765/v1/forecast"
    assert cargar_configuracion(_con(OPEN_METEO_URL=local), raiz).open_meteo_url == local


def test_fecha_repeticion(raiz):
    config = cargar_configuracion(
        _con(MODO="repeticion", FECHA_REPETICION="2024-03-12T19"), raiz
    )
    assert config.fecha_repeticion == datetime(2024, 3, 12, 19, tzinfo=ZONA)


@pytest.mark.parametrize("valor", ["2024-04-01T00", "2024-03-12 19", ""])
def test_fecha_repeticion_invalida(raiz, valor):
    with pytest.raises(ConfiguracionInvalida, match="FECHA_REPETICION"):
        cargar_configuracion(_con(MODO="repeticion", FECHA_REPETICION=valor), raiz)


def test_variable_faltante_nombra_la_variable(raiz):
    entorno = {k: v for k, v in ENTORNO_VALIDO.items() if k != "REINTENTOS"}
    with pytest.raises(ConfiguracionInvalida, match="REINTENTOS"):
        cargar_configuracion(entorno, raiz)


def test_el_entorno_del_proceso_gana_sobre_el_env(tmp_path, monkeypatch):
    env = tmp_path / ".env"
    env.write_text("HORIZONTE_H=1\nPERCENTIL_COBERTURA=p80\n")
    monkeypatch.setenv("HORIZONTE_H", "2")
    entorno = leer_entorno(env)
    assert entorno["HORIZONTE_H"] == "2"
    assert entorno["PERCENTIL_COBERTURA"] == "p80"


ENTORNO_SIN_NIVELES = {k: v for k, v in ENTORNO_VALIDO.items() if k != "NIVELES_RIESGO"}
TODOS_ACTIVOS_JSON = '"MEDIO": true, "ALTO": true, "CRITICO": true'


def test_sin_niveles_riesgo_quedan_los_cuatro_activos(raiz):
    config = cargar_configuracion(ENTORNO_SIN_NIVELES, raiz)
    assert config.riesgos == RIESGOS_TODOS_ACTIVOS


def test_niveles_riesgo_con_bajo_desactivado(raiz):
    entorno = _con(NIVELES_RIESGO='{"CRITICO": true, "ALTO": true, "MEDIO": true, "BAJO": false}')
    config = cargar_configuracion(entorno, raiz)
    assert config.riesgos == (
        Riesgo(NivelRiesgo.BAJO, False),
        Riesgo(NivelRiesgo.MEDIO, True),
        Riesgo(NivelRiesgo.ALTO, True),
        Riesgo(NivelRiesgo.CRITICO, True),
    )


@pytest.mark.parametrize(
    ("valor", "motivo"),
    [
        ('{"BAJO": true', "no es un JSON válido"),
        pytest.param(JSON_ANIDADO, "no es un JSON válido", id="anidado-que-desborda-la-pila"),
        pytest.param(JSON_ENTERO_GIGANTE, "no es un JSON válido", id="entero-de-mas-de-4300-digitos"),
        ("[true]", "debe ser un objeto con los niveles BAJO, MEDIO, ALTO, CRITICO"),
        (
            '{"BAJO": true, ' + TODOS_ACTIVOS_JSON + ', "EXTREMO": true}',
            "nivel desconocido 'EXTREMO'",
        ),
        ('{"BAJO": true}', "faltan los niveles MEDIO, ALTO, CRITICO"),
        ('{"BAJO": 1, ' + TODOS_ACTIVOS_JSON + "}", "el valor de BAJO debe ser true o false"),
        ('{"BAJO": "true", ' + TODOS_ACTIVOS_JSON + "}", "el valor de BAJO debe ser true o false"),
    ],
)
def test_niveles_riesgo_invalidos(raiz, valor, motivo):
    with pytest.raises(ConfiguracionInvalida) as error:
        cargar_configuracion(_con(NIVELES_RIESGO=valor), raiz)
    assert str(error.value) == f"NIVELES_RIESGO: {motivo}"


def test_env_con_json_entre_comillas_simples(raiz, tmp_path):
    env = tmp_path / ".env"
    minimas = "\n".join(f"{k}={v}" for k, v in ENTORNO_SIN_NIVELES.items())
    env.write_text(
        minimas + """\nNIVELES_RIESGO='{"BAJO": false, "MEDIO": true, "ALTO": true, "CRITICO": true}'\n"""
    )
    config = cargar_configuracion(leer_entorno(env), raiz)
    assert Riesgo(NivelRiesgo.BAJO, False) in config.riesgos
