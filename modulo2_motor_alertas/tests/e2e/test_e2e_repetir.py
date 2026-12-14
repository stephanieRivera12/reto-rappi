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
    "Resumen: 318 bloques = 140 aperturas + 6 escalamientos + 71 subidas + 101 cierres; "
    "32 de 720 revisiones con salida"
)
TIPOS_CON_PAGO_NUEVO = ("abre", "escala", "sube")
NIVEL_ALTO = "ALTO"
PAGO_MINIMO_ALTO = 61
PAGO_MAXIMO_ALTO = 97
PAGO_MEDIANO_ALTO = 73
ZONA_HORAS_ALTO = 283
ZONA_HORAS_MEDIO = 63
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


# Dos poblaciones distintas: (a) los avisos emitidos (172 en ALTO; las repeticiones de una alerta
# abierta no se avisan), con mediana 73; (b) las zona-horas evaluadas en el registro (283 en ALTO),
# sobre las que motor_decision.md calcula "mediana 74".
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


def test_zona_horas_de_marzo_en_el_registro_son_283_alto_y_63_medio(marzo):
    escenario, _ = marzo
    decisiones = [e for e in escenario.entradas_log(escenario.log_repeticion) if e["evento"] == EVENTO_DECISION]
    niveles = Counter(e["nivel"] for e in decisiones)
    assert (niveles["ALTO"], niveles["MEDIO"]) == (ZONA_HORAS_ALTO, ZONA_HORAS_MEDIO)


def test_no_queda_ningun_mensaje_sin_enviar(marzo):
    escenario, _ = marzo
    assert escenario.consultar(escenario.bd_repeticion, SQL_PENDIENTES) == [(0,)]


def test_repetir_no_toca_la_base_viva(marzo):
    escenario, _ = marzo
    assert not escenario.bd.exists()


def test_repetir_no_escribe_en_el_registro_vivo(marzo):
    escenario, _ = marzo
    assert not escenario.log.exists()
