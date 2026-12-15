"""Pruebas de `BitacoraJsonl`: una línea JSON por evento, en el mismo archivo que el Módulo 2."""

import json
from datetime import datetime
from zoneinfo import ZoneInfo

from agente_telegram.adaptadores.bitacora_jsonl import BitacoraJsonl
from agente_telegram.dominio.tipos import EventoAgente, OrigenTexto
from motor_alertas.adaptadores.registro_jsonl import RegistroJsonl
from motor_alertas.dominio.tipos import EntradaRegistro

MONTERREY = ZoneInfo("America/Monterrey")
MOMENTO = datetime(2026, 12, 14, 16, 5, tzinfo=MONTERREY)


def test_bitacora_escribe_una_linea_json_por_evento_en_el_mismo_archivo(tmp_path):
    ruta = tmp_path / "registro.jsonl"
    RegistroJsonl(ruta).registrar(EntradaRegistro(MOMENTO, MOMENTO, None, None, "sin_dato"))
    bitacora = BitacoraJsonl(ruta)
    bitacora.anotar(
        EventoAgente(
            "publicado",
            MOMENTO,
            {"zonas": ("Santiago", "Centro"), "origen_texto": OrigenTexto.LLM, "id_mensaje_canal": "42"},
        )
    )
    bitacora.anotar(EventoAgente("fallo_llm", MOMENTO, {}))

    lineas = [json.loads(linea) for linea in ruta.read_text(encoding="utf-8").splitlines()]
    assert [linea["evento"] for linea in lineas] == ["sin_dato", "publicado", "fallo_llm"]
    assert lineas[1] == {
        "evento": "publicado",
        "momento": MOMENTO.isoformat(),
        "zonas": ["Santiago", "Centro"],
        "origen_texto": "llm",
        "id_mensaje_canal": "42",
    }


def test_bitacora_no_deja_que_el_detalle_pise_evento_ni_momento(tmp_path):
    ruta = tmp_path / "registro.jsonl"
    BitacoraJsonl(ruta).anotar(EventoAgente("real", MOMENTO, {"evento": "falso", "momento": "x"}))

    (linea,) = (json.loads(l) for l in ruta.read_text(encoding="utf-8").splitlines())
    assert linea["evento"] == "real"
    assert linea["momento"] == MOMENTO.isoformat()


def test_bitacora_crea_la_carpeta_y_conserva_acentos(tmp_path):
    ruta = tmp_path / "nueva" / "registro.jsonl"
    BitacoraJsonl(ruta).anotar(EventoAgente("publicado", MOMENTO, {"zona": "San Nicolás"}))

    assert "San Nicolás" in ruta.read_text(encoding="utf-8")
