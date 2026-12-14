"""Configuración de las pruebas del Módulo 3: deja `tests/` importable (fabrica_avisos_agente)."""

import logging

import pytest

from agente_telegram.composicion import BIBLIOTECAS_RUIDOSAS
from motor_alertas.composicion import NOMBRE_NOTIFICADOR


@pytest.fixture
def logging_restaurado():
    """Deja el logging como estaba: la composición y el CLI cambian manejadores y niveles globales."""
    registros = [logging.getLogger(nombre) for nombre in ("", NOMBRE_NOTIFICADOR, *BIBLIOTECAS_RUIDOSAS)]
    estado = [(r, r.handlers[:], r.level, r.propagate) for r in registros]
    yield
    for registro, manejadores, nivel, propaga in estado:
        registro.handlers, registro.level, registro.propagate = manejadores, nivel, propaga
