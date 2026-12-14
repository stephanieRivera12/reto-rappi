"""Pruebas de los relojes y la pausa."""

from datetime import datetime, timedelta
from zoneinfo import ZoneInfo

from motor_alertas.adaptadores import reloj
from motor_alertas.adaptadores.reloj import PausaSistema, RelojRepeticion, RelojSistema

MONTERREY = ZoneInfo("America/Monterrey")
OBJETIVO = datetime(2026, 12, 14, 20, tzinfo=MONTERREY)
MINUTOS_PAUSA = 2.5
SEGUNDOS_ESPERADOS = 150


def test_reloj_repeticion():
    assert RelojRepeticion(OBJETIVO).ahora() == OBJETIVO - timedelta(minutes=30)


def test_reloj_sistema_devuelve_hora_con_zona():
    ahora = RelojSistema(MONTERREY).ahora()
    assert ahora.tzinfo is MONTERREY or ahora.utcoffset() == ahora.astimezone(MONTERREY).utcoffset()


def test_pausa_duerme_minutos_en_segundos(monkeypatch):
    dormido = []
    monkeypatch.setattr(reloj.time, "sleep", dormido.append)
    PausaSistema().esperar(MINUTOS_PAUSA)
    assert dormido == [SEGUNDOS_ESPERADOS]
