"""E2E de `servir`: ciclos del servicio y respaldo cuando el clima deja de responder."""

import pytest
from conftest import MM_LLUVIA_FUERTE, cuerpo_de_lluvia
from servidor_clima import RespuestaProgramada, respuesta_json

pytestmark = pytest.mark.e2e

ENTORNO_RAPIDO = {"FRECUENCIA_MIN": "0.001", "REINTENTOS": "0"}
ORIGEN_RESPALDO = "respaldo"
EVENTO_DECISION = "decision"
ESTADO_CAIDO = 500


def _origenes_por_revision(escenario) -> dict[str, set[str]]:
    origenes: dict[str, set[str]] = {}
    for entrada in escenario.entradas_log():
        if entrada["evento"] == EVENTO_DECISION:
            origenes.setdefault(entrada["revision_en"], set()).add(entrada["origen"])
    return origenes


def test_servir_hace_dos_revisiones_y_en_la_segunda_usa_el_respaldo(escenario, clima, zonas_excel):
    ok = respuesta_json(cuerpo_de_lluvia(zonas_excel, MM_LLUVIA_FUERTE))
    clima.programar(ok, RespuestaProgramada(estado=ESTADO_CAIDO))
    proceso = escenario.correr("servir", "--ciclos", "2", OPEN_METEO_URL=clima.url, **ENTORNO_RAPIDO)
    assert proceso.returncode == 0, proceso.stderr
    origenes = _origenes_por_revision(escenario)
    assert len(origenes) == 2
    primera, segunda = (origenes[revision] for revision in sorted(origenes))
    assert ORIGEN_RESPALDO not in primera
    assert segunda == {ORIGEN_RESPALDO}


def test_servir_exige_modo_vivo(escenario):
    proceso = escenario.correr("servir", "--ciclos", "1", MODO="repeticion", FECHA_REPETICION="2024-03-12T19")
    assert proceso.returncode == 2
    assert "MODO" in proceso.stderr
