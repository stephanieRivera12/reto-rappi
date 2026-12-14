"""Pruebas de `RegistroJsonl`: una línea JSON por entrada de auditoría."""

import json
from datetime import datetime
from zoneinfo import ZoneInfo

from motor_alertas.adaptadores.registro_jsonl import RegistroJsonl
from motor_alertas.dominio.tipos import (
    Accion,
    Decision,
    EntradaRegistro,
    MmPorHora,
    NivelRiesgo,
    NombreZona,
    OrigenPronostico,
    Proyeccion,
    Ratio,
)

MONTERREY = ZoneInfo("America/Monterrey")
REVISION = datetime(2026, 12, 14, 16, 5, tzinfo=MONTERREY)
OBJETIVO = datetime(2026, 12, 14, 17, tzinfo=MONTERREY)
ZONA = NombreZona("San Nicolás")


def _entrada_decision() -> EntradaRegistro:
    proyeccion = Proyeccion(ZONA, OBJETIVO, MmPorHora(7.2), Ratio(2.4), NivelRiesgo.ALTO, None)
    decision = Decision(ZONA, Accion.ABRIR, proyeccion, None, None, "abre")
    return EntradaRegistro(REVISION, OBJETIVO, OrigenPronostico.VIVO, decision, "decision")


def test_registro_una_linea_json_por_entrada(tmp_path):
    ruta = tmp_path / "nueva" / "registro.jsonl"
    registro = RegistroJsonl(ruta)
    registro.registrar(_entrada_decision())
    registro.registrar(EntradaRegistro(REVISION, OBJETIVO, None, None, "sin_dato"))

    texto = ruta.read_text(encoding="utf-8")
    assert "San Nicolás" in texto
    primera, segunda = (json.loads(linea) for linea in texto.splitlines())
    assert primera == {
        "revision_en": REVISION.isoformat(),
        "hora_objetivo": OBJETIVO.isoformat(),
        "origen": "vivo",
        "zona": "San Nicolás",
        "mm": 7.2,
        "ratio": 2.4,
        "nivel": "ALTO",
        "accion": "abrir",
        "motivo": "abre",
        "evento": "decision",
    }
    assert segunda["evento"] == "sin_dato"
    assert [segunda[c] for c in ("origen", "zona", "mm", "ratio", "nivel", "accion", "motivo")] == [None] * 7


def test_registro_añade_sin_borrar_lo_anterior(tmp_path):
    ruta = tmp_path / "registro.jsonl"
    RegistroJsonl(ruta).registrar(_entrada_decision())
    RegistroJsonl(ruta).registrar(_entrada_decision())
    assert len(ruta.read_text(encoding="utf-8").splitlines()) == 2
