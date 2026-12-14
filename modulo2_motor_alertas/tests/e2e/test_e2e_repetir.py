"""E2E de `repetir`: la simulación de marzo completo con las cifras de aceptación del spec."""

import json
import statistics
from collections import Counter

import pytest
from conftest import escenario_nuevo

pytestmark = pytest.mark.e2e

DESDE = "2024-03-01T00"
HASTA = "2024-03-30T23"
RESUMEN_ESPERADO = (
    "Resumen: 487 bloques = 266 aperturas + 51 escalamientos + 69 subidas + 101 cierres; "
    "44 de 720 revisiones con salida"
)
TIPOS_CON_PAGO_NUEVO = ("abre", "escala", "sube")
NIVEL_ALTO = "ALTO"
PAGO_MINIMO_ALTO = 61
PAGO_MAXIMO_ALTO = 97
PAGO_MEDIANO_ALTO = 73
ZONA_HORAS_POR_NIVEL = {"BAJO": 270, "MEDIO": 63, "ALTO": 275, "CRITICO": 8}
NIVEL_BAJO = "BAJO"
NIVELES_DESACTIVADO_BAJO = '{"BAJO": false, "MEDIO": true, "ALTO": true, "CRITICO": true}'
EVENTO_DECISION = "decision"
SQL_AVISOS = "SELECT tipo, aviso_json FROM mensajes"
SQL_PENDIENTES = "SELECT COUNT(*) FROM mensajes WHERE enviado_en IS NULL"


@pytest.fixture(scope="module")
def marzo():
    """Marzo completo se simula una sola vez y todas las pruebas del módulo lo leen."""
    with escenario_nuevo() as escenario:
        yield escenario, escenario.correr("repetir", "--desde", DESDE, "--hasta", HASTA)


def test_marzo_completo_da_las_cifras_de_aceptacion(marzo):
    _, proceso = marzo
    assert proceso.returncode == 0, proceso.stderr
    assert proceso.stdout.splitlines()[-1] == RESUMEN_ESPERADO


# Dos poblaciones distintas: (a) los avisos emitidos (169 en ALTO; las repeticiones de una alerta
# abierta no se avisan), con mediana 73; (b) las zona-horas evaluadas en el registro (275 en ALTO
# y 8 en CRITICO, las mismas 283 de antes partidas por el tope).
def test_pagos_a_de_los_avisos_en_alto_van_de_61_a_97_con_mediana_73(marzo):
    escenario, _ = marzo
    pagos = []
    for tipo, texto in escenario.consultar(escenario.bd_repeticion, SQL_AVISOS):
        aviso = json.loads(texto)
        if tipo in TIPOS_CON_PAGO_NUEVO and aviso["nivel"] == NIVEL_ALTO:
            pagos.append(aviso["pago_a_mxn"])
    assert (min(pagos), max(pagos), statistics.median(pagos)) == (
        PAGO_MINIMO_ALTO,
        PAGO_MAXIMO_ALTO,
        PAGO_MEDIANO_ALTO,
    )


def _niveles_del_registro(escenario) -> Counter:
    decisiones = [e for e in escenario.entradas_log(escenario.log_repeticion) if e["evento"] == EVENTO_DECISION]
    return Counter(e["nivel"] for e in decisiones if e["nivel"])


def _niveles_de_los_avisos(escenario) -> set[str]:
    avisos = (json.loads(texto) for _, texto in escenario.consultar(escenario.bd_repeticion, SQL_AVISOS))
    return {nivel for aviso in avisos for nivel in (aviso["nivel"], aviso["nivel_anterior"])}


def test_zona_horas_de_marzo_en_el_registro_por_nivel(marzo):
    escenario, _ = marzo
    assert _niveles_del_registro(escenario) == ZONA_HORAS_POR_NIVEL


def test_marzo_con_bajo_desactivado_no_emite_bajo():
    with escenario_nuevo() as escenario:
        proceso = escenario.correr(
            "repetir", "--desde", DESDE, "--hasta", HASTA, NIVELES_RIESGO=NIVELES_DESACTIVADO_BAJO
        )
        assert proceso.returncode == 0, proceso.stderr
        assert NIVEL_BAJO not in _niveles_de_los_avisos(escenario)
        assert NIVEL_BAJO not in _niveles_del_registro(escenario)
        assert _niveles_de_los_avisos(escenario)


def test_no_queda_ningun_mensaje_sin_enviar(marzo):
    escenario, _ = marzo
    assert escenario.consultar(escenario.bd_repeticion, SQL_PENDIENTES) == [(0,)]


def test_repetir_no_toca_la_base_viva(marzo):
    escenario, _ = marzo
    assert not escenario.bd.exists()


def test_repetir_no_escribe_en_el_registro_vivo(marzo):
    escenario, _ = marzo
    assert not escenario.log.exists()
